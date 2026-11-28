import os

from conftest import commit_file, git, head, write


def files(result):
    return sorted((f["path"], f["status"]) for f in result["files"])


def test_a_commit_lists_its_modified_added_and_deleted_files(world):
    commit_file(world.deck, "Old.lua", "old\n", "Add old")
    repo_id = world.add_deck()
    write(world.deck, "README.md", "changed\n")
    write(world.deck, "Interface/AddOns/New/New.toc", "## Title: New\n")
    os.remove(world.deck / "Old.lua")
    git(world.deck, "add", "-A")
    git(world.deck, "commit", "-m", "Mixed")

    result = world.backend.commit_files(repo_id, head(world.deck))

    assert result["ok"], result
    assert files(result) == [
        ("Interface/AddOns/New/New.toc", "A"),
        ("Old.lua", "D"),
        ("README.md", "M"),
    ]


def test_the_root_commit_lists_the_files_it_added(world):
    repo_id = world.add_deck()
    root = git(world.deck, "rev-list", "--max-parents=0", "HEAD")

    result = world.backend.commit_files(repo_id, root)

    assert result["ok"], result
    assert files(result) == [("README.md", "A")]


def test_an_incoming_commit_lists_the_files_a_pull_would_change(world):
    repo_id = world.add_deck()
    world.pc_pushes("pc.txt", "from pc\n", "PC adds a file")
    git(world.deck, "fetch")
    incoming = world.backend.history(repo_id)["commits"][0]

    result = world.backend.commit_files(repo_id, incoming["hash"])

    assert incoming["state"] == "incoming"
    assert files(result) == [("pc.txt", "A")]


def test_a_merge_commit_is_compared_with_its_first_parent(world):
    repo_id = world.add_deck()
    commit_file(world.deck, "deck.txt", "deck\n", "Deck change")
    world.pc_pushes("pc.txt", "from pc\n", "PC change")
    git(world.deck, "fetch")
    git(world.deck, "merge", "--no-ff", "--no-edit", "origin/main")

    result = world.backend.commit_files(repo_id, head(world.deck))

    assert result["ok"], result
    assert files(result) == [("pc.txt", "A")]


def test_a_renamed_file_shows_as_added_and_deleted(world):
    repo_id = world.add_deck()
    git(world.deck, "mv", "README.md", "README.txt")
    git(world.deck, "commit", "-m", "Rename")

    result = world.backend.commit_files(repo_id, head(world.deck))

    assert files(result) == [("README.md", "D"), ("README.txt", "A")]


def test_an_unknown_commit_is_a_failure(world):
    repo_id = world.add_deck()

    for commit in ("0" * 40, "HEAD", "--output=x", ""):
        result = world.backend.commit_files(repo_id, commit)
        assert result["ok"] is False and result["error"] == "unknown_commit", (commit, result)
