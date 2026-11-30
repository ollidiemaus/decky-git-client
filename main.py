"""Decky entry point: exposes the Repository service to the frontend.

Every callable runs its git work in a thread so a slow Pull or Push never
blocks Decky's event loop. The service itself makes sure only one action runs
per Repository at a time.
"""

import asyncio
import os
import sys

import decky

_PY_MODULES = os.path.join(os.path.dirname(os.path.abspath(__file__)), "py_modules")
if _PY_MODULES not in sys.path:
    sys.path.insert(0, _PY_MODULES)

from git_client import Backend  # noqa: E402


class Plugin:
    _backend = None

    def _service(self):
        if Plugin._backend is None:
            Plugin._backend = Backend(
                decky.DECKY_PLUGIN_SETTINGS_DIR,
                home=decky.DECKY_USER_HOME,
                logger=decky.logger,
            )
        return Plugin._backend

    async def _call(self, name, *args):
        method = getattr(self._service(), name)
        try:
            return await asyncio.to_thread(method, *args)
        except Exception as exc:  # never let the panel see a raw exception
            decky.logger.exception("%s failed", name)
            return {"ok": False, "error": "internal", "message": f"Unexpected error: {exc}"}

    async def list_repositories(self):
        return await self._call("list_repositories")

    async def add_repository(self, path: str):
        return await self._call("add_repository", path)

    async def remove_repository(self, repo_id: str):
        return await self._call("remove_repository", repo_id)

    async def set_default_commit_message(self, repo_id: str, message: str):
        return await self._call("set_default_commit_message", repo_id, message)

    async def preview_commit_message(self, repo_id: str):
        return await self._call("preview_commit_message", repo_id)

    async def get_status(self, repo_id: str):
        return await self._call("get_status", repo_id)

    async def refresh(self, repo_id: str):
        return await self._call("refresh", repo_id)

    async def commit_all(self, repo_id: str, message: str = None):
        return await self._call("commit_all", repo_id, message)

    async def pull(self, repo_id: str):
        return await self._call("pull", repo_id)

    async def push(self, repo_id: str):
        return await self._call("push", repo_id)

    async def sync(self, repo_id: str):
        return await self._call("sync", repo_id)

    async def reset_preview(self, repo_id: str):
        return await self._call("reset_preview", repo_id)

    async def reset_to_remote(self, repo_id: str):
        return await self._call("reset_to_remote", repo_id)

    async def history(self, repo_id: str):
        return await self._call("history", repo_id)

    async def commit_files(self, repo_id: str, commit: str):
        return await self._call("commit_files", repo_id, commit)

    async def set_linked_games(self, repo_id: str, games: list):
        return await self._call("set_linked_games", repo_id, games)

    async def game_started(self, app_id: int):
        return await self._call("game_started", app_id)

    async def game_exited(self, app_id: int):
        return await self._call("game_exited", app_id)

    async def catch_up(self, running_app_ids: list):
        return await self._call("catch_up", running_app_ids)

    async def _main(self):
        self._service()
        decky.logger.info("Git Client loaded")

    async def _unload(self):
        decky.logger.info("Git Client unloaded")

    async def _uninstall(self):
        pass
