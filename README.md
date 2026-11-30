# Git Client

A [Decky Loader](https://github.com/SteamDeckHomebrew/decky-loader) plugin that keeps git checkouts on the Steam Deck in step with their remotes from Game Mode. It was made for a repo of World of Warcraft settings and addons shared between a PC and the Deck, and it works for any folder you sync with git (emulator saves, for example).

## What it does

Add a **Repository** once by picking its folder. The Quick Access menu then shows each Repository's branch, how far it is ahead of or behind its remote, and how many files changed. Each Repository has:

- **Sync**: Commit all (if there are changes), then Pull, then Push. It stops at the first step that fails and says which.
- **Commit all**: records every new, modified and deleted file in one commit. The message starts as the Repository's **Default commit message** (`Sync from {host} {date} {time}` until you change it), with `{date}`, `{time}` and `{host}` filled in. You can edit it before committing.
- **Pull**: brings in the remote's commits and replays yours on top. Uncommitted changes are set aside and put back. A Pull that would conflict is undone completely and tells you how many files conflicted.
- **Push**: sends your commits. If the remote has newer commits, it asks you to Pull first.
- **Refresh**: asks the remote what is new, so the ahead/behind numbers are current. It changes no files.
- **Reset to remote**: throws away local changes and commits so the Repository matches its remote branch, after showing what would be lost. Use it after a Pull was undone and you want the PC's version. Ignored files are kept. It asks the remote first, so it needs a connection.
- **History**: the newest 50 commits on the branch, each with its subject, how long ago and who made it. Commits a Push would still send are marked "unpushed"; commits a Pull would bring in come first, marked "not pulled yet" (as of the last Refresh, Pull or Sync). Select a commit to see the files it changed. History is only for looking: it can't check out, revert or reset to a commit.

Opening the panel or History only reads local state, so it is fast and works offline.

## Setup stays in Desktop Mode

The plugin never asks for input. Do these once in Desktop Mode:

- clone the repository,
- set up SSH keys or credentials for the remote,
- set your git name and email (`git config --global user.name ...` and `user.email`),
- check out the branch you want and make sure it has an upstream (`git push -u` or `git branch -u`).

Conflicts are also resolved in Desktop Mode (or with Reset to remote). git runs as the `deck` user with your own `~/.ssh` and `~/.gitconfig`, using the git that ships with SteamOS. Prompts are switched off, so a missing key shows up as an error, and an action that takes longer than a minute is stopped. The full git output of every action is in the plugin log.

WoW writes SavedVariables only when you log out or quit, so Sync after quitting the game.

## Install and updates

Releases are on [GitHub](https://github.com/ollidiemaus/decky-git-client/releases). Install `decky-git-client.zip` from Decky's developer settings, or let [deckyup](https://github.com/nukeador/deckyup) install it and offer updates.

## Development

```bash
pnpm install
pnpm run build        # frontend -> dist/index.js
pnpm run typecheck
python3 -m venv .venv && .venv/bin/pip install -r requirements-dev.txt
.venv/bin/pytest      # backend tests, against real git repos in temp folders
```

The backend lives in `py_modules/git_client/` (`runner.py` starts git, `store.py` keeps the Repository list, `service.py` has the actions) and `main.py` exposes it to the frontend. Vocabulary follows [GLOSSARY.md](GLOSSARY.md), decisions are in [docs/adr/](docs/adr/).

To release, push a `vX.Y.Z` tag:

```bash
git tag v0.2.0 && git push origin v0.2.0
```

Or publish a release from GitHub's web interface with a new `vX.Y.Z` tag on `main`; the release workflow attaches `decky-git-client.zip` to it about a minute later. Until then the release has no zip, so deckyup can't install it.

The release workflow writes the tag's version into the zip's `package.json`, so `version` on `main` needn't be bumped. It refuses a tag that isn't `vX.Y.Z`; from the web interface the release then stays without a zip: delete it and its tag and try again.

## License

BSD-3-Clause, based on the [Decky plugin template](https://github.com/SteamDeckHomebrew/decky-plugin-template).
