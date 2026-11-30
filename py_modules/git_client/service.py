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
from .store import RepositoryStore, RunningGamesStore

DEFAULT_COMMIT_MESSAGE = "Sync from {host} {date} {time}"

# How many commits reachable from HEAD History lists. Incoming commits come on top.
HISTORY_LIMIT = 50

_PLACEHOLDER = re.compile(r"\{(date|time|host)\}")

# A commit id as History hands it out: full hex, never an option or a ref name.
_HASH = re.compile(r"[0-9a-f]{40}|[0-9a-f]{64}")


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
        self.running_games = RunningGamesStore(settings_dir)
        self._store_lock = threading.Lock()
        self._running_lock = threading.Lock()
        self._repo_locks = {}

    # --- Repositories -----------------------------------------------------

    @staticmethod
    def _describe(repo, running=frozenset()):
        return {
            "id": repo["id"],
            "path": repo["path"],
            "name": _name(repo),
            "default_commit_message": repo["default_commit_message"],
            "exists": os.path.isdir(repo["path"]),
            "linked_games": [
                {**game, "running": game["app_id"] in running} for game in _linked(repo)
            ],
        }

    def list_repositories(self):
        repos = self.store.load()
        running = self.running_games.load()
        return {
            "ok": True,
            "message": "",
            "repositories": [self._describe(r, running) for r in repos],
        }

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
                return _unknown_repository()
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
        return _unknown_repository()

    def set_linked_games(self, repo_id, games):
        """Replace the Repository's Linked games: [{app_id, name}], first of each app ID kept."""
        cleaned = []
        for game in games or []:
            app_id, name = game.get("app_id"), game.get("name")
            if not isinstance(app_id, int) or isinstance(app_id, bool) or app_id <= 0:
                return _fail("bad_game", f"Not a game: {game!r}")
            if any(g["app_id"] == app_id for g in cleaned):
                continue
            cleaned.append({"app_id": app_id, "name": str(name or app_id)})
        with self._store_lock:
            repos = self.store.load()
            for repo in repos:
                if repo["id"] == repo_id:
                    repo["linked_games"] = cleaned
                    self.store.save(repos)
                    return {"ok": True, "message": "Linked games saved"}
        return _unknown_repository()

    def preview_commit_message(self, repo_id):
        repo = self._find(repo_id)
        if repo is None:
            return _unknown_repository()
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
        def action(repo, status):
            template = message if message and message.strip() else repo["default_commit_message"]
            return self._commit_all(repo["path"], status, self._fill(template))

        return self._run_action(repo_id, action)

    def _commit_all(self, path, status, message):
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
        return self._run_action(repo_id, lambda repo, status: self._pull(repo["path"]), needs_upstream=True)

    def _pull(self, path):
        old_head = self._rev(path, "HEAD")
        old_upstream = self._rev(path, "@{upstream}")
        # Our own copy of the uncommitted changes (index included), in case git's
        # autostash can't be put back cleanly and the Pull has to be undone.
        snapshot = self.git.run(path, "stash", "create").stdout.strip()
        stashes_before = set(self._stash_entries(path))

        pulled = self.git.run(path, "pull", "--rebase", "--autostash", network=True)

        in_rebase = self._rebase_in_progress(path)
        conflicts = self._conflict_count(path)
        if in_rebase or conflicts:
            # Either the rebase stopped on a conflict, or it went through but the
            # uncommitted changes didn't fit on top. Both are undone the same way.
            if in_rebase:
                aborted = self.git.run(path, "rebase", "--abort")
                if not aborted.ok:
                    return _git_failure(aborted, "Undoing the Pull")
            undone = self._restore(path, old_head, snapshot, stashes_before)
            if undone:
                return undone
            if pulled.timed_out:
                return _git_failure(pulled, "Pull")
            return _conflict(conflicts)

        if not pulled.ok:
            in_the_way = _untracked_in_the_way(pulled)
            if in_the_way:
                return _fail(
                    "untracked_in_the_way",
                    "Pull failed: the remote adds files that exist here untracked: "
                    f"{', '.join(in_the_way)}. Commit all or remove them first",
                )
            return _git_failure(pulled, "Pull")
        new_upstream = self._rev(path, "@{upstream}")
        count = self._count(path, f"{old_upstream}..{new_upstream}")
        if count == 0:
            return {"ok": True, "message": "Already up to date", "pulled": 0}
        return {"ok": True, "message": f"Pulled {_plural(count, 'commit')}", "pulled": count}

    # --- Push -------------------------------------------------------------

    def push(self, repo_id):
        return self._run_action(
            repo_id, lambda repo, status: self._push(repo["path"], status["branch"]), needs_upstream=True
        )

    def _push(self, path, branch):
        count = self._count(path, "@{upstream}..HEAD")
        if count == 0:
            return {"ok": True, "message": "Nothing to push", "pushed": 0}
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
        def action(repo, status):
            path = repo["path"]
            message = self._fill(repo["default_commit_message"])
            # (step, label, run, what it did when it did something)
            steps = (
                (
                    "commit",
                    "Commit all",
                    lambda: self._commit_all(path, status, message),
                    lambda r: r.get("committed") and f"committed {_plural(r['files'], 'file')}",
                ),
                (
                    "pull",
                    "Pull",
                    lambda: self._pull(path),
                    lambda r: r["pulled"] and f"pulled {_plural(r['pulled'], 'commit')}",
                ),
                (
                    "push",
                    "Push",
                    lambda: self._push(path, status["branch"]),
                    lambda r: r["pushed"] and f"pushed {_plural(r['pushed'], 'commit')}",
                ),
            )
            done = []
            for step, label, run, describe in steps:
                result = run()
                if not result["ok"]:
                    so_far = f" ({', '.join(done)})" if done else ""
                    return {
                        **result,
                        "step": step,
                        "message": f"Sync stopped at {label}{so_far}: {result['message']}",
                    }
                if describe(result):
                    done.append(describe(result))
            if not done:
                return {"ok": True, "message": "Already up to date"}
            summary = ", ".join(done)
            return {"ok": True, "message": summary[0].upper() + summary[1:]}

        return self._run_action(repo_id, action, needs_upstream=True)

    # --- Linked games -----------------------------------------------------
    # Steam's start and exit drive these (ADR 0003). Each returns one result
    # per Repository the game is linked to, tagged with its ID and name, and
    # its message prefixed with what happened ("WoW started: ...").

    def game_started(self, app_id):
        """Mark a Linked game as running, then Pull each Repository it is linked to."""
        linked = self._repos_linking(app_id)
        if not linked:
            return _linked_game_results([])
        with self._running_lock:
            running = self.running_games.load()
            running.add(app_id)
            self.running_games.save(running)
        results = []
        for repo, game in linked:
            result = self.pull(repo["id"])
            suffix = ""
            if result.get("error") == "conflict":
                suffix = f" — {game['name']} is using the Deck's version"
            results.append(_tagged(repo, result, f"{game['name']} started: ", suffix))
        return _linked_game_results(results)

    def game_exited(self, app_id):
        """Clear a game's running mark, then Sync each Repository it is linked to
        that has no other Linked game still running."""
        return _linked_game_results(self._exited(lambda running: {app_id}))

    def catch_up(self, running_app_ids):
        """Every game marked running that Steam no longer runs has exited. Called
        at load, and when Steam reports an exit without saying which game."""
        still_running = set(running_app_ids or [])
        return _linked_game_results(self._exited(lambda running: running - still_running))

    def _exited(self, select):
        """Clear the marks of the games select(running marks) picks, then Sync."""
        with self._running_lock:
            running = self.running_games.load()
            app_ids = select(running)
            if not app_ids:
                return []
            if running & app_ids:
                running -= app_ids
                self.running_games.save(running)
        results = []
        for repo in self.store.load():
            games = _linked(repo)
            exited = [g for g in games if g["app_id"] in app_ids]
            if not exited or any(g["app_id"] in running for g in games):
                continue
            result = self.sync(repo["id"])
            names = ", ".join(g["name"] for g in exited)
            results.append(_tagged(repo, result, f"{names} exited: "))
        return results

    def _repos_linking(self, app_id):
        """(repo, game) for each Repository that links the game."""
        return [
            (repo, game)
            for repo in self.store.load()
            for game in _linked(repo)
            if game["app_id"] == app_id
        ]

    # --- Reset to remote --------------------------------------------------
    # Both ask the remote first, so the preview counts against what the remote
    # has now and the reset lands there. Offline, both fail and change nothing.

    def reset_preview(self, repo_id):
        def action(repo, status):
            fetched = self.git.run(repo["path"], "fetch", network=True)
            if not fetched.ok:
                return _git_failure(fetched, "Reset to remote")
            files = len(status["files"])
            commits = self._count(repo["path"], "@{upstream}..HEAD")
            return {
                "ok": True,
                "message": (
                    f"Reset to remote will throw away {_plural(files, 'changed file')}"
                    f" and {_plural(commits, 'unpushed commit')}"
                ),
                "files": files,
                "commits": commits,
                "upstream": status["upstream"],
            }

        return self._run_action(repo_id, action, needs_upstream=True)

    def reset_to_remote(self, repo_id):
        def action(repo, status):
            path = repo["path"]
            fetched = self.git.run(path, "fetch", network=True)
            if not fetched.ok:
                return _git_failure(fetched, "Reset to remote")
            reset = self.git.run(path, "reset", "--hard", "@{upstream}")
            if not reset.ok:
                return _git_failure(reset, "Reset to remote")
            # Untracked files the remote doesn't have go too; ignored ones stay.
            cleaned = self.git.run(path, "clean", "-fd")
            if not cleaned.ok:
                return _git_failure(cleaned, "Reset to remote")
            return {"ok": True, "message": f"Reset to {status['upstream']}"}

        return self._run_action(repo_id, action, needs_upstream=True)

    def _count(self, path, revisions):
        result = self.git.run(path, "rev-list", "--count", revisions)
        return int(result.stdout.strip()) if result.ok else 0

    def _restore(self, path, old_head, snapshot, stashes_before):
        """Put HEAD, index and working tree back exactly as before the Pull.

        git's autostash comes back without the staged/unstaged split, so our own
        snapshot is applied with --index instead, and git's copy is dropped.
        Returns a failure result, or None when everything is back.
        """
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
        return None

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
        return self._run_action(repo_id, lambda repo, status: {"ok": True, "message": "", **status})

    def refresh(self, repo_id):
        def action(repo, status):
            fetched = self.git.run(repo["path"], "fetch", network=True)
            if not fetched.ok:
                return _git_failure(fetched, "Refresh")
            fresh = self._status(repo["path"]) or status
            return {"ok": True, "message": "Refreshed", **fresh}

        return self._run_action(repo_id, action, needs_upstream=True)

    # --- History ----------------------------------------------------------
    # Only for looking: no action lock, so it never waits behind a running
    # Pull or Sync, and no network, so Incoming commits are as of the last
    # Refresh, Pull or Sync.

    def history(self, repo_id):
        repo, problem = self._readable(repo_id)
        if problem:
            return problem
        path = repo["path"]
        status = self._status(path)
        if status is None:
            return _history_failure()
        commits = []
        if self._rev(path, "HEAD"):  # an empty Repository has no commits yet
            commits = self._log(path, "pushed", f"--max-count={HISTORY_LIMIT}", "HEAD")
            if commits is None:
                return _history_failure()
        if commits and status["upstream"]:
            unpushed = self.git.run(path, "rev-list", "@{upstream}..HEAD")
            incoming = self._log(path, "incoming", "HEAD..@{upstream}")
            if not unpushed.ok or incoming is None:
                return _history_failure()
            unpushed = set(unpushed.stdout.split())
            for commit in commits:
                if commit["hash"] in unpushed:
                    commit["state"] = "unpushed"
            commits = incoming + commits
        return {
            "ok": True,
            "message": "",
            "branch": status["branch"],
            "upstream": status["upstream"],
            "commits": commits,
        }

    def commit_files(self, repo_id, commit):
        repo, problem = self._readable(repo_id)
        if problem:
            return problem
        path = repo["path"]
        sha = _HASH.fullmatch(commit or "") and self._rev(path, f"{commit}^{{commit}}")
        if not sha:
            return _fail("unknown_commit", "This commit is not in the Repository")
        # A merge is compared with its first parent, a root commit with nothing.
        parent = self._rev(path, f"{sha}^1")
        trees = (parent, sha) if parent else ("--root", sha)
        result = self.git.run(
            path, "diff-tree", "-r", "-z", "--no-commit-id", "--name-status", "--no-renames", *trees
        )
        if not result.ok:
            return _git_failure(result, "Reading the commit's files")
        fields = result.stdout.split("\0")
        return {
            "ok": True,
            "message": "",
            "files": [
                {"path": rel, "status": _file_status(letter)}
                for letter, rel in zip(*[iter(fields)] * 2)
            ],
        }

    def _log(self, path, state, *revisions):
        """The commits git log lists for revisions, newest first, or None if it fails."""
        result = self.git.run(path, "log", "-z", "--format=%H%x00%an%x00%ct%x00%s", *revisions)
        if not result.ok:
            return None
        fields = result.stdout.split("\0")
        return [
            {"hash": sha, "subject": subject, "author": author, "time": int(when), "state": state}
            for sha, author, when, subject in zip(*[iter(fields)] * 4)
        ]

    def _readable(self, repo_id):
        """The Repository and None, or None and the failure: unknown or missing folder."""
        repo = self._find(repo_id)
        if repo is None:
            return None, _unknown_repository()
        if not os.path.isdir(repo["path"]):
            return None, _fail("missing", f"Folder is missing: {repo['path']}")
        return repo, None

    # --- Plumbing ---------------------------------------------------------

    def _find(self, repo_id):
        for repo in self.store.load():
            if repo["id"] == repo_id:
                return repo
        return None

    def _lock_for(self, repo_id):
        with self._store_lock:
            return self._repo_locks.setdefault(repo_id, threading.Lock())

    def _run_action(self, repo_id, action, needs_upstream=False):
        """Run action(repo, status), one action per Repository at a time.

        The Repository is looked up, its folder checked and its local status
        read first. With needs_upstream, a detached HEAD or a branch without
        upstream is refused before the action starts.
        """
        repo, problem = self._readable(repo_id)
        if problem:
            return problem
        path = repo["path"]
        with self._lock_for(repo_id):
            status = self._status(path)
            if status is None:
                return _fail("git_failed", "Could not read the Repository's status")
            if needs_upstream:
                problem = _needs_upstream(status)
                if problem:
                    return problem
            return action(repo, status)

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
                status["files"].append({"path": fields[-1], "status": _file_status(fields[1])})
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


def _name(repo):
    return os.path.basename(repo["path"].rstrip(os.sep)) or repo["path"]


def _linked(repo):
    """A Repository's Linked games; records from before Linked games have none."""
    return repo.get("linked_games", [])


def _tagged(repo, result, prefix, suffix=""):
    """A Linked game's result for one Repository, its message saying what happened."""
    return {
        "repo_id": repo["id"],
        "name": _name(repo),
        **result,
        "message": f"{prefix}{result['message']}{suffix}",
    }


def _linked_game_results(results):
    return {"ok": True, "message": "", "results": results}


def _file_status(xy):
    if "D" in xy:
        return "D"
    if "A" in xy:
        return "A"
    return "M"


def _needs_upstream(status):
    if status["detached"]:
        return _fail("detached", "No branch is checked out (detached HEAD). Fix it in Desktop Mode")
    if not status["upstream"]:
        return _fail(
            "no_upstream",
            f"Branch {status['branch']} has no upstream branch. Set one in Desktop Mode",
        )
    return None


def _untracked_in_the_way(result):
    """The files git lists when untracked files would be overwritten, if that's why it failed."""
    lines = (result.stderr + result.stdout).splitlines()
    for i, line in enumerate(lines):
        if "untracked working tree files would be overwritten" in line:
            files = []
            for listed in lines[i + 1:]:
                if not listed.startswith("\t"):
                    break
                files.append(listed.strip())
            return files
    return []


def _conflict(count):
    return _fail("conflict", f"Pull undone: conflict in {_plural(count, 'file')}", conflicts=count)


def _history_failure():
    return _fail("git_failed", "Could not read the Repository's History")


def _unknown_repository():
    return _fail("unknown_repository", "This Repository is no longer in the list")


def _git_failure(result, what):
    if result.timed_out:
        return _fail("timeout", f"{what} timed out")
    return _fail("git_failed", f"{what} failed: {result.short_error()}")
