import os
from datetime import datetime

from conftest import commit_file, git, log_messages, porcelain, write

FIXED_NOW = datetime(2026, 3, 7, 9, 5)


def deck_backend(world):
    world.backend = world.new_backend(clock=lambda: FIXED_NOW, hostname="steamdeck")
    return world.add_deck()


def test_preview_fills_in_date_time_and_host_and_keeps_unknown_placeholders(world):
    repo_id = deck_backend(world)
    world.backend.set_default_commit_message(repo_id, "{host}: {date} {time} {foo}")

    preview = world.backend.preview_commit_message(repo_id)

    assert preview["ok"], preview
    assert preview["commit_message"] == "steamdeck: 2026-03-07 09:05 {foo}"


def test_the_built_in_default_commit_message_works_without_setup(world):
    repo_id = deck_backend(world)

    preview = world.backend.preview_commit_message(repo_id)

    assert preview["commit_message"] == "Sync from steamdeck 2026-03-07 09:05"


def test_commit_all_records_new_modified_and_deleted_files_but_not_ignored_ones(world):
    commit_file(world.deck, "Old.lua", "old\n", "Add old")
    repo_id = deck_backend(world)
    write(world.deck, "README.md", "changed\n")
    os.remove(world.deck / "Old.lua")
    write(world.deck, "WTF/Account/SavedVariables/QoL.lua", "QoLDB = {}\n")
    write(world.deck, "QoL.lua.bak", "backup\n")

    result = world.backend.commit_all(repo_id)

    assert result["ok"], result
    assert log_messages(world.deck)[0] == "Sync from steamdeck 2026-03-07 09:05"
    committed = git(world.deck, "show", "--name-status", "--format=", "HEAD").splitlines()
    assert sorted(committed) == [
        "A\tWTF/Account/SavedVariables/QoL.lua",
        "D\tOld.lua",
        "M\tREADME.md",
    ]
    assert porcelain(world.deck) == ""
    assert (world.deck / "QoL.lua.bak").exists()


def test_commit_all_uses_an_edited_message(world):
    repo_id = deck_backend(world)
    write(world.deck, "README.md", "changed\n")

    result = world.backend.commit_all(repo_id, "Raid night {date}")

    assert result["ok"], result
    assert log_messages(world.deck)[0] == "Raid night 2026-03-07"


def test_commit_all_with_nothing_to_commit_says_so_and_makes_no_commit(world):
    repo_id = deck_backend(world)
    before = git(world.deck, "rev-parse", "HEAD")
    write(world.deck, "only-ignored.bak", "x\n")

    result = world.backend.commit_all(repo_id)

    assert result["ok"] is True
    assert result["committed"] is False
    assert result["message"] == "Nothing to commit"
    assert git(world.deck, "rev-parse", "HEAD") == before


def test_commit_all_without_git_identity_asks_for_it_in_desktop_mode(world):
    repo_id = deck_backend(world)
    git(world.deck, "config", "--unset", "user.name")
    git(world.deck, "config", "--unset", "user.email")
    before = git(world.deck, "rev-parse", "HEAD")
    write(world.deck, "README.md", "changed\n")

    result = world.backend.commit_all(repo_id)

    assert result["ok"] is False
    assert result["error"] == "no_identity"
    assert result["message"] == "Set your git name and email in Desktop Mode"
    assert git(world.deck, "rev-parse", "HEAD") == before
    assert porcelain(world.deck) == " M README.md"
