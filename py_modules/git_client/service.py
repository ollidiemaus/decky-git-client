"""The Repository service: every action the panel can run, as plain JSON results.

Each public method returns a dict with `ok` and a user-facing `message` (the
toast text). Failures add a short `error` code.
"""

import os
import re
import socket
import threading
import uuid
from datetime import datetime

from .runner import GitRunner
from .store import RepositoryStore

DEFAULT_COMMIT_MESSAGE = "Sync from {host} {date}"

_PLACEHOLDER = re.compile(r"\{(date|time|host)\}")


def _plural(count, word):
    return f"{count} {word}" if count == 1 else f"{count} {word}s"


def _fail(error, message, **extra):
    return {"ok": False, "error": error, "message": message, **extra}


class Backend:
    def __init__(self, settings_dir, home=None, timeout=60, logger=None, clock=None, hostname=None):
        self.git = GitRunner(timeout=timeout, home=home, logger=logger)
        self._clock = clock or datetime.now
        self._hostname = hostname or socket.gethostname()
        self.store = RepositoryStore(settings_dir)
        self._store_lock = threading.Lock()
        self._repo_locks = {}

    # --- Repositories -----------------------------------------------------

    @staticmethod
    def _describe(repo):
        return {
            "id": repo["id"],
            "path": repo["path"],
            "name": os.path.basename(repo["path"].rstrip(os.sep)) or repo["path"],
            "default_commit_message": repo["default_commit_message"],
            "exists": os.path.isdir(repo["path"]),
        }

    def list_repositories(self):
        repos = self.store.load()
        return {"ok": True, "message": "", "repositories": [self._describe(r) for r in repos]}

    def add_repository(self, path):
        if not path or not os.path.isdir(path):
            return _fail("not_found", f"Folder not found: {path}")
        top = self.git.run(path, "rev-parse", "--show-toplevel")
        if not top.ok or not top.stdout.strip():
            return _fail("not_a_repository", "This folder is not a git checkout")
        root = os.path.realpath(top.stdout.strip())
        with self._store_lock:
            repos = self.store.load()
            if any(os.path.realpath(r["path"]) == root for r in repos):
                return _fail("duplicate", "This Repository is already added")
            repo = {
                "id": uuid.uuid4().hex,
                "path": root,
                "default_commit_message": DEFAULT_COMMIT_MESSAGE,
            }
            repos.append(repo)
            self.store.save(repos)
        described = self._describe(repo)
        return {"ok": True, "message": f"Added {described['name']}", "repository": described}

    def remove_repository(self, repo_id):
        with self._store_lock:
            repos = self.store.load()
            kept = [r for r in repos if r["id"] != repo_id]
            if len(kept) == len(repos):
                return _unknown()
            self.store.save(kept)
        return {"ok": True, "message": "Repository removed"}

    def set_default_commit_message(self, repo_id, message):
        message = (message or "").strip()
        if not message:
            return _fail("empty_message", "The Default commit message can't be empty")
        with self._store_lock:
            repos = self.store.load()
            for repo in repos:
                if repo["id"] == repo_id:
                    repo["default_commit_message"] = message
                    self.store.save(repos)
                    return {"ok": True, "message": "Default commit message saved"}
        return _unknown()

    def preview_commit_message(self, repo_id):
        repo = self._find(repo_id)
        if repo is None:
            return _unknown()
        return {
            "ok": True,
            "message": "",
            "commit_message": self._fill(repo["default_commit_message"]),
        }

    def _fill(self, template):
        now = self._clock()
        values = {
            "date": now.strftime("%Y-%m-%d"),
            "time": now.strftime("%H:%M"),
            "host": self._hostname,
        }
        return _PLACEHOLDER.sub(lambda m: values[m.group(1)], template)

    # --- Commit all -------------------------------------------------------

    def commit_all(self, repo_id, message=None):
        repo = self._find(repo_id)
        if repo is None:
            return _unknown()
        template = message if message and message.strip() else repo["default_commit_message"]
        return self._run_action(repo_id, lambda path: self._commit_all(path, self._fill(template)))

    def _commit_all(self, path, message):
        status = self._status(path)
        if status is None:
            return _fail("git_failed", "Could not read the Repository's status")
        if not status["files"]:
            return {"ok": True, "message": "Nothing to commit", "committed": False}
        if not self._has_identity(path):
            return _fail("no_identity", "Set your git name and email in Desktop Mode")
        added = self.git.run(path, "add", "-A")
        if not added.ok:
            return _git_failure(added, "Commit all")
        committed = self.git.run(path, "commit", "-m", message)
        if not committed.ok:
            return _git_failure(committed, "Commit all")
        count = len(status["files"])
        return {
            "ok": True,
            "message": f"Committed {_plural(count, 'file')}",
            "committed": True,
            "files": count,
        }

    def _has_identity(self, path):
        for key, env_vars in (
            ("user.name", ("GIT_AUTHOR_NAME", "GIT_COMMITTER_NAME")),
            ("user.email", ("GIT_AUTHOR_EMAIL", "GIT_COMMITTER_EMAIL")),
        ):
            if all(os.environ.get(v) for v in env_vars):
                continue
            value = self.git.run(path, "config", "--get", key)
            if not value.ok or not value.stdout.strip():
                return False
        return True

    # --- Pull -------------------------------------------------------------

    def pull(self, repo_id):
        return self._run_action(repo_id, self._pull)

    def _pull(self, path):
        problem = _needs_upstream(self._status(path))
        if problem:
            return problem
        old_head = self._rev(path, "HEAD")
        old_upstream = self._rev(path, "@{upstream}")
        # Our own copy of the uncommitted changes (index included), in case git's
        # autostash can't be put back cleanly and the Pull has to be undone.
        snapshot = self.git.run(path, "stash", "create").stdout.strip()
        stashes_before = set(self._stash_entries(path))

        pulled = self.git.run(path, "pull", "--rebase", "--autostash", network=True)

        if self._rebase_in_progress(path):
            conflicts = self._conflict_count(path)
            aborted = self.git.run(path, "rebase", "--abort")
            if not aborted.ok:
                return _git_failure(aborted, "Undoing the Pull")
            if pulled.timed_out:
                return _git_failure(pulled, "Pull")
            return _conflict(conflicts)

        conflicts = self._conflict_count(path)
        if conflicts:
            # The rebase went through but the uncommitted changes didn't fit on
            # top. Go back to where we were and put the changes back as they were.
            reset = self.git.run(path, "reset", "--hard", old_head)
            if not reset.ok:
                return _git_failure(reset, "Undoing the Pull")
            if snapshot:
                restored = self.git.run(path, "stash", "apply", "--index", snapshot)
                if not restored.ok:
                    return _git_failure(restored, "Undoing the Pull")
            for sha in self._stash_entries(path):
                if sha not in stashes_before:
                    self._drop_stash(path, sha)
            return _conflict(conflicts)

        if not pulled.ok:
            return _git_failure(pulled, "Pull")
        new_upstream = self._rev(path, "@{upstream}")
        count = self._count(path, f"{old_upstream}..{new_upstream}")
        if count == 0:
            return {"ok": True, "message": "Already up to date", "pulled": 0}
        return {"ok": True, "message": f"Pulled {_plural(count, 'commit')}", "pulled": count}

    # --- Push -------------------------------------------------------------

    def push(self, repo_id):
        return self._run_action(repo_id, self._push)

    def _push(self, path):
        status = self._status(path)
        problem = _needs_upstream(status)
        if problem:
            return problem
        count = self._count(path, "@{upstream}..HEAD")
        if count == 0:
            return {"ok": True, "message": "Nothing to push", "pushed": 0}
        branch = status["branch"]
        remote = self.git.run(path, "config", "--get", f"branch.{branch}.remote").stdout.strip()
        merge = self.git.run(path, "config", "--get", f"branch.{branch}.merge").stdout.strip()
        pushed = self.git.run(path, "push", "--porcelain", remote, f"HEAD:{merge}", network=True)
        if not pushed.ok:
            if not pushed.timed_out and "[rejected]" in pushed.stdout + pushed.stderr:
                return _fail(
                    "rejected", "Push rejected: the remote has newer commits. Pull first"
                )
            return _git_failure(pushed, "Push")
        return {"ok": True, "message": f"Pushed {_plural(count, 'commit')}", "pushed": count}

    # --- Sync -------------------------------------------------------------

    def sync(self, repo_id):
        repo = self._find(repo_id)
        if repo is None:
            return _unknown()
        template = repo["default_commit_message"]

        def action(path):
            problem = _needs_upstream(self._status(path))
            if problem:
                return problem
            done = []
            steps = (
                ("commit", "Commit all", lambda: self._commit_all(path, self._fill(template))),
                ("pull", "Pull", lambda: self._pull(path)),
                ("push", "Push", lambda: self._push(path)),
            )
            for step, label, run in steps:
                result = run()
                if not result["ok"]:
                    so_far = f" ({', '.join(done)})" if done else ""
                    return {
                        **result,
                        "step": step,
                        "message": f"Sync stopped at {label}{so_far}: {result['message']}",
                    }
                if result.get("committed"):
                    done.append(f"committed {_plural(result['files'], 'file')}")
                elif result.get("pulled"):
                    done.append(f"pulled {_plural(result['pulled'], 'commit')}")
                elif result.get("pushed"):
                    done.append(f"pushed {_plural(result['pushed'], 'commit')}")
            if not done:
                return {"ok": True, "message": "Already up to date"}
            summary = ", ".join(done)
            return {"ok": True, "message": summary[0].upper() + summary[1:]}

        return self._run_action(repo_id, action)

    # --- Reset to remote --------------------------------------------------
    # Both use the remote-tracking branch as the last Refresh or Pull left it,
    # so what the preview shows is exactly what the reset throws away.

    def reset_preview(self, repo_id):
        def action(path):
            status = self._status(path)
            problem = _needs_upstream(status)
            if problem:
                return problem
            files = len(status["files"])
            commits = self._count(path, "@{upstream}..HEAD")
            return {
                "ok": True,
                "message": (
                    f"Reset to remote will discard {_plural(files, 'changed file')}"
                    f" and {_plural(commits, 'unpushed commit')}"
                ),
                "files": files,
                "commits": commits,
                "upstream": status["upstream"],
            }

        return self._run_action(repo_id, action)

    def reset_to_remote(self, repo_id):
        def action(path):
            status = self._status(path)
            problem = _needs_upstream(status)
            if problem:
                return problem
            reset = self.git.run(path, "reset", "--hard", "@{upstream}")
            if not reset.ok:
                return _git_failure(reset, "Reset to remote")
            # Untracked files the remote doesn't have go too; ignored ones stay.
            cleaned = self.git.run(path, "clean", "-fd")
            if not cleaned.ok:
                return _git_failure(cleaned, "Reset to remote")
            return {"ok": True, "message": f"Reset to {status['upstream']}"}

        return self._run_action(repo_id, action)

    def _count(self, path, revisions):
        result = self.git.run(path, "rev-list", "--count", revisions)
        return int(result.stdout.strip()) if result.ok else 0

    def _rev(self, path, ref):
        return self.git.run(path, "rev-parse", "--verify", "--quiet", ref).stdout.strip()

    def _rebase_in_progress(self, path):
        for name in ("rebase-merge", "rebase-apply"):
            rel = self.git.run(path, "rev-parse", "--git-path", name).stdout.strip()
            if rel and os.path.exists(os.path.join(path, rel)):
                return True
        return False

    def _conflict_count(self, path):
        result = self.git.run(path, "diff", "--name-only", "--diff-filter=U", "-z")
        return len([p for p in result.stdout.split("\0") if p])

    def _stash_entries(self, path):
        result = self.git.run(path, "stash", "list", "--format=%H")
        return [line for line in result.stdout.splitlines() if line]

    def _drop_stash(self, path, sha):
        entries = self._stash_entries(path)
        if sha in entries:
            self.git.run(path, "stash", "drop", f"stash@{{{entries.index(sha)}}}")

    # --- Status -----------------------------------------------------------

    def get_status(self, repo_id):
        return self._run_action(repo_id, self._status_result)

    def refresh(self, repo_id):
        def action(path):
            status = self._status(path)
            problem = _needs_upstream(status)
            if problem:
                return problem
            fetched = self.git.run(path, "fetch", network=True)
            if not fetched.ok:
                return _git_failure(fetched, "Refresh")
            return self._status_result(path, message="Refreshed")

        return self._run_action(repo_id, action)

    # --- Plumbing ---------------------------------------------------------

    def _find(self, repo_id):
        for repo in self.store.load():
            if repo["id"] == repo_id:
                return repo
        return None

    def _lock_for(self, repo_id):
        with self._store_lock:
            return self._repo_locks.setdefault(repo_id, threading.Lock())

    def _run_action(self, repo_id, action):
        """Look the Repository up and run action(path), one action per Repository at a time."""
        repo = self._find(repo_id)
        if repo is None:
            return _unknown()
        path = repo["path"]
        if not os.path.isdir(path):
            return _fail("missing", f"Folder is missing: {path}")
        with self._lock_for(repo_id):
            return action(path)

    def _status_result(self, path, message=""):
        status = self._status(path)
        if status is None:
            return _fail("git_failed", "Could not read the Repository's status")
        return {"ok": True, "message": message, **status}

    def _status(self, path):
        result = self.git.run(
            path, "status", "--porcelain=v2", "--branch", "--untracked-files=all", "-z"
        )
        if not result.ok:
            return None
        status = {
            "branch": None,
            "detached": False,
            "upstream": None,
            "ahead": None,
            "behind": None,
            "files": [],
        }
        entries = result.stdout.split("\0")
        i = 0
        while i < len(entries):
            entry = entries[i]
            i += 1
            if entry.startswith("# branch.head "):
                head = entry[len("# branch.head "):]
                if head == "(detached)":
                    status["detached"] = True
                else:
                    status["branch"] = head
            elif entry.startswith("# branch.upstream "):
                status["upstream"] = entry[len("# branch.upstream "):]
            elif entry.startswith("# branch.ab "):
                ahead, behind = entry[len("# branch.ab "):].split()
                status["ahead"] = int(ahead.lstrip("+"))
                status["behind"] = int(behind.lstrip("-"))
            elif entry.startswith("1 ") or entry.startswith("u "):
                fields = entry.split(" ", 10 if entry[0] == "u" else 8)
                status["files"].append({"path": fields[-1], "status": _letter(fields[1])})
            elif entry.startswith("2 "):
                fields = entry.split(" ", 9)
                status["files"].append({"path": fields[-1], "status": "A"})
                i += 1  # the original path of the rename follows
            elif entry.startswith("? "):
                status["files"].append({"path": entry[2:], "status": "?"})
        if status["upstream"] and status["ahead"] is None:
            # The upstream is configured but its remote-tracking branch doesn't exist yet.
            status["upstream"] = None
        return status


def _letter(xy):
    if "D" in xy:
        return "D"
    if "A" in xy:
        return "A"
    return "M"


def _needs_upstream(status):
    if status is None:
        return _fail("git_failed", "Could not read the Repository's status")
    if status["detached"]:
        return _fail("detached", "No branch is checked out (detached HEAD). Fix it in Desktop Mode")
    if not status["upstream"]:
        return _fail(
            "no_upstream",
            f"Branch {status['branch']} has no upstream branch. Set one in Desktop Mode",
        )
    return None


def _conflict(count):
    return _fail("conflict", f"Pull undone: conflict in {_plural(count, 'file')}", conflicts=count)


def _unknown():
    return _fail("unknown_repository", "This Repository is no longer in the list")


def _git_failure(result, what):
    if result.timed_out:
        return _fail("timeout", f"{what} timed out")
    return _fail("git_failed", f"{what} failed: {result.short_error()}")
