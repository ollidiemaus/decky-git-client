"""Keeps the plugin's state as JSON in its settings directory.

The Repository list and the running Linked games are separate files, so
editing Repositories never races with a game starting or exiting.
"""

import json
import os
import tempfile


def _load(path, key):
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
    except FileNotFoundError:
        return []
    return list(data.get(key, []))


def _save(settings_dir, path, key, items):
    """Write atomically: a crash leaves either the old file or the new one."""
    os.makedirs(settings_dir, exist_ok=True)
    name = os.path.splitext(os.path.basename(path))[0]
    fd, tmp = tempfile.mkstemp(prefix=f".{name}-", suffix=".json", dir=settings_dir)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump({key: items}, f, indent=2)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except FileNotFoundError:
            pass
        raise


class RepositoryStore:
    def __init__(self, settings_dir):
        self.settings_dir = settings_dir
        self.path = os.path.join(settings_dir, "repositories.json")

    def load(self):
        return _load(self.path, "repositories")

    def save(self, repositories):
        _save(self.settings_dir, self.path, "repositories", repositories)


class RunningGamesStore:
    """The app IDs of Linked games that started and haven't been seen exiting."""

    def __init__(self, settings_dir):
        self.settings_dir = settings_dir
        self.path = os.path.join(settings_dir, "running-games.json")

    def load(self):
        return set(_load(self.path, "running"))

    def save(self, app_ids):
        _save(self.settings_dir, self.path, "running", sorted(app_ids))
