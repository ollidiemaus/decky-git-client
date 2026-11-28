import logging
import os
import shutil
import time

from conftest import commit_file, git


def test_an_unreachable_remote_fails_fast_with_an_error(world):
    repo_id = world.add_deck()
    git(world.deck, "remote", "set-url", "origin", str(world.tmp / "gone.git"))
    started = time.monotonic()

    result = world.backend.refresh(repo_id)

    assert result["ok"] is False
    assert result["error"] == "git_failed"
    assert result["message"].startswith("Refresh failed: ")
    assert time.monotonic() - started < 10


def test_a_stalled_remote_is_stopped_with_a_timeout(world):
    world.backend = world.new_backend(timeout=2)
    repo_id = world.add_deck()
    commit_file(world.deck, "deck.txt", "deck\n", "Deck change")
    stalled_ssh = world.tmp / "stalled-ssh"
    stalled_ssh.write_text("#!/bin/sh\nsleep 60\n")
    stalled_ssh.chmod(0o755)
    git(world.deck, "config", "core.sshCommand", str(stalled_ssh))
    git(world.deck, "remote", "set-url", "origin", "ssh://git@example.invalid/settings.git")
    started = time.monotonic()

    result = world.backend.push(repo_id)

    assert result["ok"] is False
    assert result["error"] == "timeout"
    assert result["message"] == "Push timed out"
    assert time.monotonic() - started < 10


def test_actions_on_a_missing_folder_report_it(world):
    repo_id = world.add_deck()
    shutil.rmtree(world.deck)

    for action in ("refresh", "commit_all", "pull", "push", "sync", "reset_preview", "reset_to_remote"):
        result = getattr(world.backend, action)(repo_id)
        assert result["ok"] is False and result["error"] == "missing", (action, result)


def test_the_full_git_output_goes_to_the_plugin_log(world, caplog):
    logger = logging.getLogger("test-plugin-log")
    world.backend = world.new_backend(logger=logger)
    repo_id = world.add_deck()
    git(world.deck, "remote", "set-url", "origin", str(world.tmp / "gone.git"))

    with caplog.at_level(logging.INFO, logger="test-plugin-log"):
        world.backend.refresh(repo_id)

    logged = "\n".join(r.getMessage() for r in caplog.records)
    assert "git fetch" in logged
    assert "gone.git" in logged
