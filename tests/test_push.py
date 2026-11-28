from conftest import commit_file, git, head, log_messages


def test_push_sends_local_commits_and_says_how_many(world):
    repo_id = world.add_deck()
    commit_file(world.deck, "a.txt", "a\n", "Deck A")
    commit_file(world.deck, "b.txt", "b\n", "Deck B")

    result = world.backend.push(repo_id)

    assert result["ok"], result
    assert result["message"] == "Pushed 2 commits"
    assert git(world.remote, "rev-parse", "main") == head(world.deck)
    status = world.backend.get_status(repo_id)
    assert (status["ahead"], status["behind"]) == (0, 0)


def test_push_with_nothing_to_push_says_so(world):
    repo_id = world.add_deck()

    result = world.backend.push(repo_id)

    assert result["ok"], result
    assert result["message"] == "Nothing to push"


def test_a_push_the_remote_rejects_asks_to_pull_first(world):
    repo_id = world.add_deck()
    commit_file(world.deck, "deck.txt", "deck\n", "Deck change")
    world.pc_pushes("pc.txt", "pc\n", "PC change")

    result = world.backend.push(repo_id)

    assert result["ok"] is False
    assert result["error"] == "rejected"
    assert result["message"] == "Push rejected: the remote has newer commits. Pull first"
    assert log_messages(world.remote, "main")[0] == "PC change"


def test_push_without_upstream_is_refused(world):
    git(world.deck, "switch", "-c", "local-only")
    commit_file(world.deck, "deck.txt", "deck\n", "Deck change")
    repo_id = world.add_deck()

    result = world.backend.push(repo_id)

    assert result["ok"] is False and result["error"] == "no_upstream"
