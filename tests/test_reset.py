from conftest import commit_file, git, head, porcelain, read, write


def lose_work_on_deck(world):
    commit_file(world.deck, "deck.txt", "unpushed\n", "Deck change")
    write(world.deck, "README.md", "uncommitted\n")
    write(world.deck, "Interface/AddOns/Local/Local.lua", "untracked\n")
    write(world.deck, "keep.bak", "ignored\n")


def test_reset_preview_counts_what_would_be_lost(world):
    repo_id = world.add_deck()
    lose_work_on_deck(world)

    preview = world.backend.reset_preview(repo_id)

    assert preview["ok"], preview
    assert (preview["files"], preview["commits"]) == (2, 1)
    assert preview["message"] == "Reset to remote will throw away 2 changed files and 1 unpushed commit"


def test_reset_preview_asks_the_remote_first(world):
    repo_id = world.add_deck()
    world.pc_pushes("pc.txt", "from pc\n", "PC change")

    world.backend.reset_preview(repo_id)

    status = world.backend.get_status(repo_id)
    assert (status["ahead"], status["behind"]) == (0, 1)


def test_reset_to_remote_fetches_and_matches_the_remote_keeping_ignored_files(world):
    repo_id = world.add_deck()
    world.pc_pushes("pc.txt", "from pc\n", "PC change")
    lose_work_on_deck(world)

    result = world.backend.reset_to_remote(repo_id)

    assert result["ok"], result
    assert result["message"] == "Reset to origin/main"
    assert head(world.deck) == git(world.remote, "rev-parse", "main")
    assert porcelain(world.deck) == ""
    assert read(world.deck, "README.md") == "settings\n"
    assert read(world.deck, "pc.txt") == "from pc\n"
    assert not (world.deck / "deck.txt").exists()
    assert not (world.deck / "Interface").exists()
    assert read(world.deck, "keep.bak") == "ignored\n"


def test_reset_to_remote_changes_nothing_when_the_remote_cant_be_reached(world):
    repo_id = world.add_deck()
    lose_work_on_deck(world)
    before_head, before_status = head(world.deck), porcelain(world.deck)
    git(world.deck, "remote", "set-url", "origin", str(world.tmp / "gone.git"))

    preview = world.backend.reset_preview(repo_id)
    result = world.backend.reset_to_remote(repo_id)

    assert preview["ok"] is False and preview["error"] == "git_failed"
    assert result["ok"] is False and result["error"] == "git_failed"
    assert result["message"].startswith("Reset to remote failed: ")
    assert head(world.deck) == before_head
    assert porcelain(world.deck) == before_status


def test_reset_without_upstream_is_refused(world):
    git(world.deck, "switch", "-c", "local-only")
    repo_id = world.add_deck()

    assert world.backend.reset_preview(repo_id)["error"] == "no_upstream"
    assert world.backend.reset_to_remote(repo_id)["error"] == "no_upstream"
