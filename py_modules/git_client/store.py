"""Keeps the list of Repositories as JSON in the plugin's settings directory."""

import json
import os
import tempfile

_FILE = "repositories.json"


class RepositoryStore:
    def __init__(self, settings_dir):
        self.settings_dir = settings_dir
        self.path = os.path.join(settings_dir, _FILE)

    def load(self):
        try:
            with open(self.path, encoding="utf-8") as f:
                data = json.load(f)
        except FileNotFoundError:
            return []
        return list(data.get("repositories", []))

    def save(self, repositories):
        os.makedirs(self.settings_dir, exist_ok=True)
        fd, tmp = tempfile.mkstemp(prefix=".repositories-", suffix=".json", dir=self.settings_dir)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump({"repositories": repositories}, f, indent=2)
                f.flush()
                os.fsync(f.fileno())
            os.replace(tmp, self.path)
        except BaseException:
            try:
                os.unlink(tmp)
            except FileNotFoundError:
                pass
            raise
