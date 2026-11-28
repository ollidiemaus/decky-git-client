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


def test_reset_to_remote_matches_the_remote_and_keeps_ignored_files(world):
    repo_id = world.add_deck()
    world.pc_pushes("pc.txt", "from pc\n", "PC change")
    git(world.deck, "fetch")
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


def test_reset_without_upstream_is_refused(world):
    git(world.deck, "switch", "-c", "local-only")
    repo_id = world.add_deck()

    assert world.backend.reset_preview(repo_id)["error"] == "no_upstream"
    assert world.backend.reset_to_remote(repo_id)["error"] == "no_upstream"
