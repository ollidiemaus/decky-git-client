import os

from conftest import commit_file, git, write


def test_status_shows_branch_upstream_and_a_clean_checkout(world):
    repo_id = world.add_deck()

    status = world.backend.get_status(repo_id)

    assert status["ok"], status
    assert status["branch"] == "main"
    assert status["upstream"] == "origin/main"
    assert (status["ahead"], status["behind"]) == (0, 0)
    assert status["files"] == []


def test_status_lists_modified_added_deleted_and_untracked_files(world):
    commit_file(world.deck, "WTF/Config.wtf", "a\n", "Add config")
    commit_file(world.deck, "Old.lua", "old\n", "Add old")
    repo_id = world.add_deck()
    write(world.deck, "README.md", "changed\n")
    write(world.deck, "Staged.lua", "new\n")
    git(world.deck, "add", "Staged.lua")
    os.remove(world.deck / "Old.lua")
    write(world.deck, "Interface/AddOns/New/New.toc", "## Title: New\n")
    write(world.deck, "scratch.bak", "ignored\n")

    status = world.backend.get_status(repo_id)

    assert sorted((f["path"], f["status"]) for f in status["files"]) == [
        ("Interface/AddOns/New/New.toc", "?"),
        ("Old.lua", "D"),
        ("README.md", "M"),
        ("Staged.lua", "A"),
    ]


def test_status_counts_commits_ahead_and_behind_without_contacting_the_remote(world):
    repo_id = world.add_deck()
    commit_file(world.deck, "deck.txt", "1\n", "Deck 1")
    commit_file(world.deck, "deck.txt", "2\n", "Deck 2")
    world.pc_pushes("pc.txt", "pc\n", "PC 1")

    local_only = world.backend.get_status(repo_id)
    git(world.deck, "fetch")
    after_fetch = world.backend.get_status(repo_id)

    assert (local_only["ahead"], local_only["behind"]) == (2, 0)
    assert (after_fetch["ahead"], after_fetch["behind"]) == (2, 1)


def test_refresh_asks_the_remote_and_returns_current_counts(world):
    repo_id = world.add_deck()
    world.pc_pushes("pc.txt", "pc\n", "PC 1")

    result = world.backend.refresh(repo_id)

    assert result["ok"], result
    assert (result["ahead"], result["behind"]) == (0, 1)
    assert not (world.deck / "pc.txt").exists()


def test_a_branch_without_upstream_says_so(world):
    git(world.deck, "switch", "-c", "local-only")
    repo_id = world.add_deck()

    status = world.backend.get_status(repo_id)
    refresh = world.backend.refresh(repo_id)

    assert status["ok"], status
    assert status["branch"] == "local-only"
    assert status["upstream"] is None
    assert status["ahead"] is None and status["behind"] is None
    assert refresh["ok"] is False and refresh["error"] == "no_upstream"


def test_a_detached_head_is_reported(world):
    git(world.deck, "switch", "--detach", "HEAD")
    repo_id = world.add_deck()

    status = world.backend.get_status(repo_id)
    refresh = world.backend.refresh(repo_id)

    assert status["ok"], status
    assert status["branch"] is None and status["detached"] is True
    assert refresh["ok"] is False and refresh["error"] == "detached"
