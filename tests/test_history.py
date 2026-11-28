import shutil
import threading
import time

from conftest import commit_file, git, set_identity


def subjects(result):
    return [c["subject"] for c in result["commits"]]


def states(result):
    return [(c["subject"], c["state"]) for c in result["commits"]]


def test_history_lists_commits_newest_first_with_subject_author_and_time(world):
    commit_file(world.deck, "deck.txt", "1\n", "Deck 1")
    repo_id = world.add_deck()

    result = world.backend.history(repo_id)

    assert result["ok"], result
    assert result["branch"] == "main"
    assert result["upstream"] == "origin/main"
    assert subjects(result) == ["Deck 1", "Ignore backups", "Initial commit"]
    newest = result["commits"][0]
    assert newest["author"] == "Deck"
    assert newest["hash"] == git(world.deck, "rev-parse", "HEAD")
    assert abs(newest["time"] - time.time()) < 60
    assert [c["author"] for c in result["commits"][1:]] == ["Seed", "Seed"]


def test_history_shows_the_newest_50_local_commits_plus_every_incoming_one(world):
    repo_id = world.add_deck()
    for n in range(1, 53):
        git(world.deck, "commit", "--allow-empty", "-m", f"Deck {n}")
    for n in range(1, 56):
        git(world.pc, "commit", "--allow-empty", "-m", f"PC {n}")
    git(world.pc, "push", "origin", "main")
    git(world.deck, "fetch")

    result = world.backend.history(repo_id)

    incoming = [c for c in result["commits"] if c["state"] == "incoming"]
    local = [c for c in result["commits"] if c["state"] != "incoming"]
    assert len(incoming) == 55
    assert len(local) == 50
    assert local[0]["subject"] == "Deck 52" and local[-1]["subject"] == "Deck 3"


def test_deck_only_commits_are_unpushed(world):
    repo_id = world.add_deck()
    commit_file(world.deck, "deck.txt", "1\n", "Deck 1")
    commit_file(world.deck, "deck.txt", "2\n", "Deck 2")

    result = world.backend.history(repo_id)

    assert states(result) == [
        ("Deck 2", "unpushed"),
        ("Deck 1", "unpushed"),
        ("Ignore backups", "pushed"),
        ("Initial commit", "pushed"),
    ]


def test_incoming_commits_appear_first_only_after_the_remote_was_asked(world):
    repo_id = world.add_deck()
    commit_file(world.deck, "deck.txt", "1\n", "Deck 1")
    world.pc_pushes("pc.txt", "1\n", "PC 1")
    world.pc_pushes("pc.txt", "2\n", "PC 2")

    before_fetch = world.backend.history(repo_id)
    git(world.deck, "fetch")
    after_fetch = world.backend.history(repo_id)

    assert subjects(before_fetch) == ["Deck 1", "Ignore backups", "Initial commit"]
    assert states(after_fetch) == [
        ("PC 2", "incoming"),
        ("PC 1", "incoming"),
        ("Deck 1", "unpushed"),
        ("Ignore backups", "pushed"),
        ("Initial commit", "pushed"),
    ]


def test_a_branch_without_upstream_shows_plain_commits(world):
    git(world.deck, "switch", "-c", "local-only")
    commit_file(world.deck, "deck.txt", "1\n", "Deck 1")
    world.pc_pushes("pc.txt", "1\n", "PC 1")
    git(world.deck, "fetch")
    repo_id = world.add_deck()

    result = world.backend.history(repo_id)

    assert result["ok"], result
    assert result["branch"] == "local-only" and result["upstream"] is None
    assert states(result) == [
        ("Deck 1", "pushed"),
        ("Ignore backups", "pushed"),
        ("Initial commit", "pushed"),
    ]


def test_a_detached_head_shows_plain_commits(world):
    commit_file(world.deck, "deck.txt", "1\n", "Deck 1")
    git(world.deck, "switch", "--detach", "HEAD")
    repo_id = world.add_deck()

    result = world.backend.history(repo_id)

    assert result["ok"], result
    assert result["branch"] is None and result["upstream"] is None
    assert states(result) == [
        ("Deck 1", "pushed"),
        ("Ignore backups", "pushed"),
        ("Initial commit", "pushed"),
    ]


def test_an_empty_repository_has_no_commits(world):
    empty = world.tmp / "empty"
    git(world.tmp, "init", "-b", "main", str(empty))
    set_identity(empty)
    added = world.backend.add_repository(str(empty))

    result = world.backend.history(added["repository"]["id"])

    assert result["ok"], result
    assert result["commits"] == []


def test_history_of_a_missing_folder_or_unknown_repository_fails(world):
    repo_id = world.add_deck()
    shutil.rmtree(world.deck)

    missing = world.backend.history(repo_id)
    unknown = world.backend.history("no-such-id")

    assert missing["ok"] is False and missing["error"] == "missing"
    assert unknown["ok"] is False and unknown["error"] == "unknown_repository"


def test_history_does_not_wait_for_a_running_action(world):
    repo_id = world.add_deck()
    commit = git(world.deck, "rev-parse", "HEAD")
    results = {}

    def look():
        results["history"] = world.backend.history(repo_id)
        results["files"] = world.backend.commit_files(repo_id, commit)

    with world.backend._lock_for(repo_id):  # as if a Sync were running
        looker = threading.Thread(target=look)
        looker.start()
        looker.join(timeout=10)

    assert results["history"]["ok"], results
    assert results["files"]["ok"], results


def test_an_upstream_whose_remote_branch_is_gone_shows_plain_commits(world):
    repo_id = world.add_deck()
    commit_file(world.deck, "deck.txt", "1\n", "Deck 1")
    git(world.deck, "update-ref", "-d", "refs/remotes/origin/main")

    result = world.backend.history(repo_id)

    assert result["ok"], result
    assert result["upstream"] is None
    assert states(result) == [
        ("Deck 1", "pushed"),
        ("Ignore backups", "pushed"),
        ("Initial commit", "pushed"),
    ]
