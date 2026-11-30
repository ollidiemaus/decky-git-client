import os
import shutil

from conftest import git


def test_adding_a_folder_that_is_not_a_git_checkout_is_refused(world):
    plain = world.tmp / "not-a-repo"
    plain.mkdir()

    result = world.backend.add_repository(str(plain))

    assert result["ok"] is False
    assert result["error"] == "not_a_repository"
    assert world.backend.list_repositories()["repositories"] == []


def test_a_new_repository_is_listed_under_its_folder_name_with_the_built_in_message(world):
    world.add_deck()

    [repo] = world.backend.list_repositories()["repositories"]

    assert repo["name"] == "wow-settings"
    assert os.path.realpath(repo["path"]) == os.path.realpath(world.deck)
    assert repo["default_commit_message"] == "Sync from {host} {date} {time}"
    assert repo["exists"] is True


def test_adding_the_same_checkout_twice_is_refused_even_from_a_subfolder(world):
    world.add_deck()
    (world.deck / "Interface").mkdir()

    again = world.backend.add_repository(str(world.deck))
    from_subfolder = world.backend.add_repository(str(world.deck / "Interface"))

    assert again["ok"] is False and again["error"] == "duplicate"
    assert from_subfolder["ok"] is False and from_subfolder["error"] == "duplicate"
    assert len(world.backend.list_repositories()["repositories"]) == 1


def test_more_than_one_repository_can_be_added(world):
    world.add_deck()
    result = world.backend.add_repository(str(world.pc))

    assert result["ok"], result
    assert len(world.backend.list_repositories()["repositories"]) == 2


def test_repositories_and_their_messages_survive_a_new_backend_instance(world):
    repo_id = world.add_deck()
    assert world.backend.set_default_commit_message(repo_id, "Deck {date} {time}")["ok"]

    reloaded = world.new_backend().list_repositories()["repositories"]

    assert [(r["id"], r["default_commit_message"]) for r in reloaded] == [
        (repo_id, "Deck {date} {time}")
    ]


def test_removing_a_repository_keeps_its_folder_on_disk(world):
    repo_id = world.add_deck()

    result = world.backend.remove_repository(repo_id)

    assert result["ok"], result
    assert world.backend.list_repositories()["repositories"] == []
    assert (world.deck / "README.md").exists()
    assert git(world.deck, "rev-parse", "--is-inside-work-tree") == "true"


def test_a_repository_whose_folder_disappeared_shows_as_missing(world):
    repo_id = world.add_deck()
    shutil.rmtree(world.deck)

    [repo] = world.backend.list_repositories()["repositories"]
    status = world.backend.get_status(repo_id)

    assert repo["exists"] is False
    assert status["ok"] is False and status["error"] == "missing"
    assert world.backend.remove_repository(repo_id)["ok"]


def test_an_unknown_repository_id_is_reported(world):
    result = world.backend.get_status("nope")

    assert result["ok"] is False and result["error"] == "unknown_repository"
