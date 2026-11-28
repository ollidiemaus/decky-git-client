"""Fixtures: real git repositories in temporary directories.

A bare repo plays the remote, a "deck" clone is the checkout added as a
Repository, and a "pc" clone pushes competing changes. Global and system git
config are cut off so the tests don't depend on the machine they run on.
"""

import os
import subprocess
from pathlib import Path

import pytest

from git_client import Backend


def git(cwd, *args, check=True):
    result = subprocess.run(
        ["git", *args],
        cwd=cwd,
        capture_output=True,
        text=True,
        stdin=subprocess.DEVNULL,
    )
    if check and result.returncode != 0:
        raise AssertionError(f"git {' '.join(args)} failed:\n{result.stderr}")
    return result.stdout.rstrip("\n")


def write(repo, rel, text):
    path = Path(repo) / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)


def read(repo, rel):
    return (Path(repo) / rel).read_text()


def set_identity(repo, name="Tester"):
    git(repo, "config", "user.name", name)
    git(repo, "config", "user.email", f"{name.lower()}@example.com")


def commit_file(repo, rel, text, message):
    write(repo, rel, text)
    git(repo, "add", "-A")
    git(repo, "commit", "-m", message)


def head(repo):
    return git(repo, "rev-parse", "HEAD")


def log_messages(repo, ref="HEAD"):
    return git(repo, "log", "--format=%s", ref).splitlines()


def porcelain(repo):
    return git(repo, "status", "--porcelain", "--untracked-files=all")


class World:
    def __init__(self, tmp_path):
        self.tmp = tmp_path
        self.home = tmp_path / "home"
        self.settings = tmp_path / "settings"
        self.remote = tmp_path / "remote.git"
        self.deck = tmp_path / "deck" / "wow-settings"
        self.pc = tmp_path / "pc" / "wow-settings"

        git(tmp_path, "init", "--bare", "-b", "main", str(self.remote))
        seed = tmp_path / "seed"
        git(tmp_path, "clone", str(self.remote), str(seed))
        set_identity(seed, "Seed")
        commit_file(seed, "README.md", "settings\n", "Initial commit")
        write(seed, ".gitignore", "*.bak\n")
        git(seed, "add", "-A")
        git(seed, "commit", "-m", "Ignore backups")
        git(seed, "push", "origin", "main")

        for clone in (self.deck, self.pc):
            clone.parent.mkdir(parents=True, exist_ok=True)
            git(tmp_path, "clone", str(self.remote), str(clone))
        set_identity(self.deck, "Deck")
        set_identity(self.pc, "PC")

        self.backend = self.new_backend()

    def new_backend(self, **kwargs):
        kwargs.setdefault("home", str(self.home))
        kwargs.setdefault("timeout", 20)
        return Backend(str(self.settings), **kwargs)

    def add_deck(self):
        result = self.backend.add_repository(str(self.deck))
        assert result["ok"], result
        return result["repository"]["id"]

    def pc_pushes(self, rel, text, message):
        commit_file(self.pc, rel, text, message)
        git(self.pc, "push", "origin", "main")


@pytest.fixture
def world(tmp_path, monkeypatch):
    home = tmp_path / "home"
    home.mkdir()
    empty_config = home / ".gitconfig"
    empty_config.write_text("")
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(empty_config))
    for var in (
        "GIT_AUTHOR_NAME",
        "GIT_AUTHOR_EMAIL",
        "GIT_COMMITTER_NAME",
        "GIT_COMMITTER_EMAIL",
        "EMAIL",
    ):
        monkeypatch.delenv(var, raising=False)
    return World(tmp_path)
