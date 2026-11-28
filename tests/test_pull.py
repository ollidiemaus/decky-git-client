from pathlib import Path

from conftest import commit_file, git, head, log_messages, porcelain, read, write


def assert_untouched(world, before_head, before_status, files):
    assert head(world.deck) == before_head
    assert porcelain(world.deck) == before_status
    for rel, text in files.items():
        assert read(world.deck, rel) == text
    rebase_dir = Path(git(world.deck, "rev-parse", "--git-path", "rebase-merge"))
    assert not (world.deck / rebase_dir).exists()
    assert git(world.deck, "stash", "list") == ""


def test_pull_fast_forwards_to_the_remote(world):
    repo_id = world.add_deck()
    world.pc_pushes("pc.txt", "from pc\n", "PC change")

    result = world.backend.pull(repo_id)

    assert result["ok"], result
    assert result["message"] == "Pulled 1 commit"
    assert read(world.deck, "pc.txt") == "from pc\n"
    assert head(world.deck) == git(world.deck, "rev-parse", "origin/main")


def test_pull_replays_local_commits_on_top_of_the_remote(world):
    repo_id = world.add_deck()
    commit_file(world.deck, "deck.txt", "from deck\n", "Deck change")
    world.pc_pushes("pc.txt", "from pc\n", "PC change")

    result = world.backend.pull(repo_id)

    assert result["ok"], result
    assert log_messages(world.deck)[:2] == ["Deck change", "PC change"]
    assert git(world.deck, "rev-list", "--merges", "--count", "HEAD") == "0"
    status = world.backend.get_status(repo_id)
    assert (status["ahead"], status["behind"]) == (1, 0)


def test_pull_with_nothing_new_says_already_up_to_date(world):
    repo_id = world.add_deck()

    result = world.backend.pull(repo_id)

    assert result["ok"], result
    assert result["message"] == "Already up to date"


def test_pull_keeps_uncommitted_changes(world):
    repo_id = world.add_deck()
    write(world.deck, "README.md", "edited on deck\n")
    write(world.deck, "new.txt", "untracked\n")
    world.pc_pushes("pc.txt", "from pc\n", "PC change")

    result = world.backend.pull(repo_id)

    assert result["ok"], result
    assert read(world.deck, "pc.txt") == "from pc\n"
    assert read(world.deck, "README.md") == "edited on deck\n"
    assert read(world.deck, "new.txt") == "untracked\n"
    assert sorted(porcelain(world.deck).splitlines()) == [" M README.md", "?? new.txt"]
    assert git(world.deck, "stash", "list") == ""


def test_a_pull_whose_rebase_conflicts_is_undone_completely(world):
    repo_id = world.add_deck()
    commit_file(world.deck, "README.md", "deck version\n", "Deck edits README")
    commit_file(world.deck, "Config.wtf", "deck config\n", "Deck edits config")
    write(world.deck, "notes.txt", "uncommitted on deck\n")
    git(world.deck, "add", "notes.txt")
    write(world.deck, "Config.wtf", "uncommitted config\n")
    world.pc_pushes("README.md", "pc version\n", "PC edits README")
    before_head, before_status = head(world.deck), porcelain(world.deck)

    result = world.backend.pull(repo_id)

    assert result["ok"] is False
    assert result["error"] == "conflict"
    assert result["conflicts"] == 1
    assert result["message"] == "Pull undone: conflict in 1 file"
    assert_untouched(
        world,
        before_head,
        before_status,
        {
            "README.md": "deck version\n",
            "Config.wtf": "uncommitted config\n",
            "notes.txt": "uncommitted on deck\n",
        },
    )


def test_a_pull_whose_uncommitted_changes_conflict_is_undone_completely(world):
    repo_id = world.add_deck()
    write(world.deck, "README.md", "uncommitted deck version\n")
    world.pc_pushes("README.md", "pc version\n", "PC edits README")
    before_head, before_status = head(world.deck), porcelain(world.deck)

    result = world.backend.pull(repo_id)

    assert result["ok"] is False
    assert result["error"] == "conflict"
    assert result["conflicts"] == 1
    assert_untouched(
        world, before_head, before_status, {"README.md": "uncommitted deck version\n"}
    )


def test_an_undone_pull_keeps_staged_and_unstaged_changes_apart(world):
    repo_id = world.add_deck()
    commit_file(world.deck, "README.md", "deck version\n", "Deck edits README")
    write(world.deck, "a.txt", "staged\n")
    git(world.deck, "add", "a.txt")
    write(world.deck, "a.txt", "working tree\n")
    world.pc_pushes("README.md", "pc version\n", "PC edits README")
    before_head, before_status = head(world.deck), porcelain(world.deck)
    assert before_status == "AM a.txt"

    result = world.backend.pull(repo_id)

    assert result["error"] == "conflict"
    assert_untouched(world, before_head, before_status, {"a.txt": "working tree\n"})
    assert git(world.deck, "show", ":a.txt") == "staged"


def test_a_pull_blocked_by_an_untracked_file_names_it(world):
    repo_id = world.add_deck()
    write(world.deck, "Config.wtf", "deck only\n")
    world.pc_pushes("Config.wtf", "pc\n", "PC adds config")
    before_head = head(world.deck)

    result = world.backend.pull(repo_id)

    assert result["ok"] is False
    assert result["error"] == "untracked_in_the_way"
    assert result["message"] == (
        "Pull failed: the remote adds files that exist here untracked: Config.wtf. "
        "Commit all or remove them first"
    )
    assert head(world.deck) == before_head
    assert read(world.deck, "Config.wtf") == "deck only\n"


def test_pull_without_upstream_is_refused(world):
    git(world.deck, "switch", "-c", "local-only")
    repo_id = world.add_deck()

    result = world.backend.pull(repo_id)

    assert result["ok"] is False and result["error"] == "no_upstream"
