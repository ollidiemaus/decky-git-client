import shutil
from datetime import datetime

from conftest import commit_file, git, head, log_messages, porcelain, read, set_identity, write

WOW = {"app_id": 3123456789, "name": "WoW"}
EMU = {"app_id": 1147940, "name": "RetroArch"}


def clone_second_repository(world):
    """A second Repository on the Deck (WoW's addons), with its own remote."""
    remote = world.tmp / "addons.git"
    git(world.tmp, "init", "--bare", "-b", "main", str(remote))
    addons = world.tmp / "deck" / "wow-addons"
    git(world.tmp, "clone", str(remote), str(addons))
    set_identity(addons, "Deck")
    commit_file(addons, "README.md", "addons\n", "Initial commit")
    git(addons, "push", "-u", "origin", "main")
    return addons


def linked(backend, repo_id):
    [repo] = [r for r in backend.list_repositories()["repositories"] if r["id"] == repo_id]
    return repo["linked_games"]


def test_linking_and_unlinking_games_shows_in_the_list_and_survives_a_new_backend(world):
    repo_id = world.add_deck()

    assert linked(world.backend, repo_id) == []

    result = world.backend.set_linked_games(repo_id, [WOW, EMU])

    assert result["ok"], result
    assert linked(world.new_backend(), repo_id) == [
        {**WOW, "running": False},
        {**EMU, "running": False},
    ]

    assert world.backend.set_linked_games(repo_id, [EMU])["ok"]

    assert linked(world.new_backend(), repo_id) == [{**EMU, "running": False}]


def test_a_start_pulls_and_an_exit_syncs_with_the_default_commit_message(world):
    world.backend = world.new_backend(
        clock=lambda: datetime(2026, 3, 7, 23, 30), hostname="steamdeck"
    )
    repo_id = world.add_deck()
    world.backend.set_linked_games(repo_id, [WOW])
    world.pc_pushes("pc.txt", "from pc\n", "PC change")

    started = world.backend.game_started(WOW["app_id"])

    assert started["ok"], started
    assert started["results"] == [
        {"repo_id": repo_id, "name": "wow-settings", "ok": True, "message": "WoW started: Pulled 1 commit", "pulled": 1}
    ]
    assert read(world.deck, "pc.txt") == "from pc\n"
    assert linked(world.backend, repo_id) == [{**WOW, "running": True}]

    write(world.deck, "WTF/SavedVariables/QoL.lua", "QoLDB = {}\n")
    exited = world.backend.game_exited(WOW["app_id"])

    [result] = exited["results"]
    assert result["ok"], result
    assert result["message"] == "WoW exited: Committed 1 file, pushed 1 commit"
    assert log_messages(world.remote, "main")[0] == "Sync from steamdeck 2026-03-07 23:30"
    assert porcelain(world.deck) == ""
    assert linked(world.backend, repo_id) == [{**WOW, "running": False}]


def test_a_game_no_repository_links_does_nothing(world):
    repo_id = world.add_deck()
    world.backend.set_linked_games(repo_id, [EMU])
    world.pc_pushes("pc.txt", "from pc\n", "PC change")
    write(world.deck, "deck.txt", "deck\n")
    before = head(world.deck)

    started = world.backend.game_started(WOW["app_id"])
    exited = world.backend.game_exited(WOW["app_id"])

    assert started == {"ok": True, "message": "", "results": []}
    assert exited == {"ok": True, "message": "", "results": []}
    assert head(world.deck) == before
    assert porcelain(world.deck) == "?? deck.txt"


def test_one_game_linked_to_two_repositories_pulls_and_syncs_both(world):
    deck_id = world.add_deck()
    addons = clone_second_repository(world)
    addons_id = world.backend.add_repository(str(addons))["repository"]["id"]
    for repo_id in (deck_id, addons_id):
        world.backend.set_linked_games(repo_id, [WOW])
    world.pc_pushes("pc.txt", "from pc\n", "PC change")

    started = world.backend.game_started(WOW["app_id"])

    assert [(r["repo_id"], r["ok"]) for r in started["results"]] == [(deck_id, True), (addons_id, True)]
    assert read(world.deck, "pc.txt") == "from pc\n"

    write(world.deck, "deck.txt", "deck\n")
    write(addons, "addon.lua", "-- addon\n")
    exited = world.backend.game_exited(WOW["app_id"])

    assert [(r["repo_id"], r["ok"]) for r in exited["results"]] == [(deck_id, True), (addons_id, True)]
    assert porcelain(world.deck) == "" and porcelain(addons) == ""
    assert git(addons, "rev-parse", "HEAD") == git(addons, "rev-parse", "@{upstream}")


def test_a_repository_syncs_only_when_its_last_running_linked_game_exits(world):
    repo_id = world.add_deck()
    world.backend.set_linked_games(repo_id, [WOW, EMU])
    world.backend.game_started(WOW["app_id"])
    world.backend.game_started(EMU["app_id"])
    write(world.deck, "deck.txt", "deck\n")
    remote_before = git(world.remote, "rev-parse", "main")

    first = world.backend.game_exited(EMU["app_id"])

    assert first["results"] == []
    assert porcelain(world.deck) == "?? deck.txt"
    assert git(world.remote, "rev-parse", "main") == remote_before
    assert linked(world.backend, repo_id) == [{**WOW, "running": True}, {**EMU, "running": False}]

    last = world.backend.game_exited(WOW["app_id"])

    [result] = last["results"]
    assert result["ok"], result
    assert result["message"] == "WoW exited: Committed 1 file, pushed 1 commit"
    assert porcelain(world.deck) == ""


def test_a_start_conflict_is_undone_and_names_the_game_and_the_exit_keeps_an_unpushed_commit(world):
    repo_id = world.add_deck()
    world.backend.set_linked_games(repo_id, [WOW])
    write(world.deck, "README.md", "deck version\n")
    world.pc_pushes("README.md", "pc version\n", "PC edits README")
    before = head(world.deck)
    remote_before = git(world.remote, "rev-parse", "main")

    [started] = world.backend.game_started(WOW["app_id"])["results"]

    assert started["ok"] is False
    assert started["message"] == (
        "WoW started: Pull undone: conflict in 1 file — WoW is using the Deck's version"
    )
    assert head(world.deck) == before
    assert read(world.deck, "README.md") == "deck version\n"

    [exited] = world.backend.game_exited(WOW["app_id"])["results"]

    assert exited["ok"] is False
    assert exited["message"] == (
        "WoW exited: Sync stopped at Pull (committed 1 file): Pull undone: conflict in 1 file"
    )
    assert log_messages(world.deck)[0].startswith("Sync from ")
    assert git(world.deck, "rev-list", "--count", "@{upstream}..HEAD") == "1"
    assert git(world.remote, "rev-parse", "main") == remote_before


def test_offline_the_start_fails_and_the_exit_still_commits(world):
    repo_id = world.add_deck()
    world.backend.set_linked_games(repo_id, [WOW])
    world.remote.rename(world.tmp / "unreachable.git")

    [started] = world.backend.game_started(WOW["app_id"])["results"]

    assert started["ok"] is False
    assert started["message"].startswith("WoW started: Pull failed: ")

    write(world.deck, "WTF/SavedVariables/QoL.lua", "QoLDB = {}\n")
    [exited] = world.backend.game_exited(WOW["app_id"])["results"]

    assert exited["ok"] is False
    assert exited["message"].startswith(
        "WoW exited: Sync stopped at Pull (committed 1 file): Pull failed: "
    )
    assert porcelain(world.deck) == ""
    assert log_messages(world.deck)[0].startswith("Sync from ")


def test_catch_up_syncs_a_missed_exit_once(world):
    repo_id = world.add_deck()
    world.backend.set_linked_games(repo_id, [WOW])
    world.backend.game_started(WOW["app_id"])
    write(world.deck, "WTF/SavedVariables/QoL.lua", "QoLDB = {}\n")

    # Decky restarted (or the Deck lost power) while WoW ran; WoW is gone now.
    reloaded = world.new_backend()
    [result] = reloaded.catch_up([EMU["app_id"]])["results"]

    assert result["ok"], result
    assert result["message"] == "WoW exited: Committed 1 file, pushed 1 commit"
    assert porcelain(world.deck) == ""
    assert linked(reloaded, repo_id) == [{**WOW, "running": False}]

    write(world.deck, "later.txt", "later\n")
    assert reloaded.catch_up([])["results"] == []
    assert world.new_backend().catch_up([])["results"] == []
    assert porcelain(world.deck) == "?? later.txt"


def test_catch_up_leaves_a_game_that_is_still_running_alone(world):
    repo_id = world.add_deck()
    world.backend.set_linked_games(repo_id, [WOW])
    world.backend.game_started(WOW["app_id"])
    write(world.deck, "deck.txt", "deck\n")

    reloaded = world.new_backend()
    caught_up = reloaded.catch_up([WOW["app_id"]])

    assert caught_up["results"] == []
    assert porcelain(world.deck) == "?? deck.txt"
    assert linked(reloaded, repo_id) == [{**WOW, "running": True}]

    [result] = reloaded.game_exited(WOW["app_id"])["results"]
    assert result["ok"], result
    assert porcelain(world.deck) == ""


def test_a_removed_repository_is_never_pulled_or_synced_again(world):
    repo_id = world.add_deck()
    world.backend.set_linked_games(repo_id, [WOW])
    world.backend.game_started(WOW["app_id"])
    write(world.deck, "deck.txt", "deck\n")
    world.backend.remove_repository(repo_id)
    world.pc_pushes("pc.txt", "pc\n", "PC change")
    before = head(world.deck)

    assert world.backend.game_exited(WOW["app_id"])["results"] == []
    assert world.backend.game_started(WOW["app_id"])["results"] == []
    assert world.new_backend().catch_up([])["results"] == []
    assert head(world.deck) == before
    assert porcelain(world.deck) == "?? deck.txt"


def test_a_repository_whose_folder_is_missing_fails_with_the_usual_message(world):
    repo_id = world.add_deck()
    world.backend.set_linked_games(repo_id, [WOW])
    shutil.rmtree(world.deck)

    [started] = world.backend.game_started(WOW["app_id"])["results"]
    [exited] = world.backend.game_exited(WOW["app_id"])["results"]

    assert started["ok"] is False and started["error"] == "missing"
    assert started["message"] == f"WoW started: Folder is missing: {world.deck}"
    assert exited["ok"] is False and exited["error"] == "missing"
    assert exited["message"] == f"WoW exited: Folder is missing: {world.deck}"


def test_linking_games_to_an_unknown_repository_is_reported(world):
    result = world.backend.set_linked_games("nope", [WOW])

    assert result["ok"] is False and result["error"] == "unknown_repository"
