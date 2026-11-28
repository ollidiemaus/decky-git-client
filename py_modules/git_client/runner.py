"""The only place that starts git.

Git runs as a subprocess of Decky's bundled Python, which sets up an
environment (LD_LIBRARY_PATH and friends) that breaks the system git and ssh.
This module cleans that up, makes sure git can never wait for input (Game Mode
has nothing to answer a prompt with), and stops a command that runs too long.
"""

import logging
import os
import signal
import subprocess
from dataclasses import dataclass

# Variables a bundled (PyInstaller) Python sets for itself. The system git and
# ssh must load the system's own libraries and Python must not leak into hooks.
_BUNDLE_VARS = ("LD_LIBRARY_PATH", "LD_PRELOAD", "PYTHONHOME", "PYTHONPATH")

# Variables that could make git open a password dialog instead of failing.
_PROMPT_VARS = ("GIT_ASKPASS", "SSH_ASKPASS", "SSH_ASKPASS_REQUIRE")

_BATCH_SSH = "ssh -o BatchMode=yes"


@dataclass
class GitResult:
    code: int
    stdout: str
    stderr: str
    timed_out: bool = False

    @property
    def ok(self):
        return self.code == 0 and not self.timed_out

    def short_error(self):
        """The last meaningful line git printed, without its 'fatal:' prefix."""
        for line in reversed((self.stderr or self.stdout).splitlines()):
            line = line.strip()
            if not line or line.startswith("hint:"):
                continue
            for prefix in ("fatal: ", "error: "):
                if line.startswith(prefix):
                    line = line[len(prefix):]
            return line
        return f"git exited with code {self.code}"


class GitRunner:
    def __init__(self, timeout=60, home=None, logger=None):
        self.timeout = timeout
        self.home = home
        self.logger = logger or logging.getLogger("git_client")

    def _env(self, cwd, network):
        env = dict(os.environ)
        for var in _BUNDLE_VARS:
            original = env.pop(var + "_ORIG", None)
            if original:
                env[var] = original
            else:
                env.pop(var, None)
        for var in _PROMPT_VARS:
            env.pop(var, None)
        if self.home:
            env["HOME"] = self.home
        env["LC_ALL"] = "C"
        env["LANG"] = "C"
        env["LANGUAGE"] = "C"
        env["GIT_TERMINAL_PROMPT"] = "0"
        env["GIT_EDITOR"] = ":"
        env["GIT_SEQUENCE_EDITOR"] = ":"
        env["GIT_MERGE_AUTOEDIT"] = "no"
        if network and "GIT_SSH_COMMAND" not in env and not self._user_ssh_command(cwd, env):
            env["GIT_SSH_COMMAND"] = _BATCH_SSH
        return env

    def _user_ssh_command(self, cwd, env):
        result = self._spawn(["git", "config", "--get", "core.sshCommand"], cwd, env, self.timeout)
        return result.ok and bool(result.stdout.strip())

    def run(self, cwd, *args, network=False):
        """Run `git <args>` in cwd. Never raises for git failures or timeouts."""
        env = self._env(cwd, network)
        result = self._spawn(["git", *args], cwd, env, self.timeout)
        self.logger.info(
            "git %s (in %s) -> %s%s\n--- stdout ---\n%s\n--- stderr ---\n%s",
            " ".join(args),
            cwd,
            result.code,
            " (timed out)" if result.timed_out else "",
            result.stdout.rstrip(),
            result.stderr.rstrip(),
        )
        return result

    @staticmethod
    def _spawn(argv, cwd, env, timeout):
        try:
            proc = subprocess.Popen(
                argv,
                cwd=cwd,
                env=env,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                encoding="utf-8",
                errors="replace",
                # A new session has no controlling terminal, so nothing git
                # starts (ssh included) can open /dev/tty to ask a question.
                start_new_session=True,
            )
        except OSError as exc:
            return GitResult(127, "", str(exc))
        try:
            stdout, stderr = proc.communicate(timeout=timeout)
            return GitResult(proc.returncode, stdout, stderr)
        except subprocess.TimeoutExpired:
            try:
                os.killpg(proc.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            stdout, stderr = proc.communicate()
            return GitResult(-9, stdout, stderr, timed_out=True)
