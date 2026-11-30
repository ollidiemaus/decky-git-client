from datetime import datetime

from conftest import commit_file, git, head, log_messages, porcelain, read, write


def test_sync_commits_pulls_and_pushes(world):
    world.backend = world.new_backend(
        clock=lambda: datetime(2026, 3, 7, 23, 30), hostname="steamdeck"
    )
    repo_id = world.add_deck()
    write(world.deck, "WTF/SavedVariables/QoL.lua", "QoLDB = { deck = true }\n")
    world.pc_pushes("pc.txt", "from pc\n", "PC change")

    result = world.backend.sync(repo_id)

    assert result["ok"], result
    assert result["message"] == "Committed 1 file, pulled 1 commit, pushed 1 commit"
    assert log_messages(world.remote, "main")[:2] == ["Sync from steamdeck 2026-03-07 23:30", "PC change"]
    assert git(world.remote, "rev-parse", "main") == head(world.deck)
    assert read(world.deck, "pc.txt") == "from pc\n"
    assert porcelain(world.deck) == ""


def test_sync_pushes_existing_commits_without_making_an_empty_one(world):
    repo_id = world.add_deck()
    commit_file(world.deck, "deck.txt", "deck\n", "Deck change")

    result = world.backend.sync(repo_id)

    assert result["ok"], result
    assert result["message"] == "Pushed 1 commit"
    assert log_messages(world.remote, "main")[0] == "Deck change"


def test_sync_with_nothing_to_do_says_already_up_to_date(world):
    repo_id = world.add_deck()
    before = head(world.deck)

    result = world.backend.sync(repo_id)

    assert result["ok"], result
    assert result["message"] == "Already up to date"
    assert head(world.deck) == before


def test_sync_stops_at_the_failing_step_and_names_it(world):
    repo_id = world.add_deck()
    write(world.deck, "README.md", "deck version\n")
    world.pc_pushes("README.md", "pc version\n", "PC edits README")
    remote_before = git(world.remote, "rev-parse", "main")

    result = world.backend.sync(repo_id)

    assert result["ok"] is False
    assert result["error"] == "conflict"
    assert result["step"] == "pull"
    assert result["message"] == (
        "Sync stopped at Pull (committed 1 file): Pull undone: conflict in 1 file"
    )
    assert log_messages(world.deck)[0].startswith("Sync from ")
    assert git(world.remote, "rev-parse", "main") == remote_before


def test_sync_stops_before_anything_when_identity_is_missing(world):
    repo_id = world.add_deck()
    git(world.deck, "config", "--unset", "user.name")
    write(world.deck, "README.md", "deck version\n")
    world.pc_pushes("pc.txt", "pc\n", "PC change")
    before = head(world.deck)

    result = world.backend.sync(repo_id)

    assert result["ok"] is False
    assert result["error"] == "no_identity"
    assert result["step"] == "commit"
    assert result["message"] == "Sync stopped at Commit all: Set your git name and email in Desktop Mode"
    assert head(world.deck) == before


def test_sync_without_upstream_is_refused_before_committing(world):
    git(world.deck, "switch", "-c", "local-only")
    repo_id = world.add_deck()
    write(world.deck, "README.md", "deck version\n")
    before = head(world.deck)

    result = world.backend.sync(repo_id)

    assert result["ok"] is False and result["error"] == "no_upstream"
    assert head(world.deck) == before
