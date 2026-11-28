# Git setup and conflict resolution stay in Desktop Mode

The plugin only runs everyday git actions (Commit all, Pull, Push, Sync, Refresh, Reset to remote) on checkouts that already exist. Cloning, credentials (SSH keys, tokens), git identity (`user.name`/`user.email`), switching branches and resolving merge conflicts are all done once in Desktop Mode. It never asks for input during an action: git runs with prompts turned off, and a missing setup shows up as an error. The reason is that Game Mode only has a controller and an on-screen keyboard. A prompt there would hang the plugin, and conflict resolution needs a proper editor. The backend runs as the `deck` user, not root, so it uses the same keys and config as Desktop Mode, and files it writes stay owned by `deck`.

## Consequences

- A Pull that would conflict is undone, not left half-finished. The only Game Mode way out is Reset to remote, which throws local work away after a confirmation.
- History is only for looking. Going back to, reverting or checking out an older commit is a Desktop Mode job too.
