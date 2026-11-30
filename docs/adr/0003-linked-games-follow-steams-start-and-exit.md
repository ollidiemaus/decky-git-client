# Linked games follow Steam's start and exit, never hold a launch

A Linked game Pulls its Repositories when Steam reports that it started, and Syncs them when Steam reports that it exited. The plugin never cancels, holds or freezes a launch, even though other Decky plugins do (cancel-and-relaunch, or `SIGSTOP` on the game process). Those tricks rely on undocumented Steam calls and are fragile under Proton. A Pull is quick, and a game reads its settings and saves well after the launch begins, so the Pull runs alongside the launch. A failed or undone Pull shows up as a toast and a mark on the Repository, not as a prompt before playing.

## Consequences

- "Exited" means Steam's whole process tree for the shortcut has ended, not just the game. With a launcher that stays open, like Battle.net in front of WoW, the Sync runs when the launcher closes. Setting Battle.net to exit completely when it launches a game makes it run when WoW closes. The plugin doesn't watch for a game's own process.
- A Repository with several Linked games running at once Syncs when the last one exits.
- The exit Sync runs even after the start Pull was undone because of a conflict, so the session is recorded as an Unpushed commit rather than left as loose changes.
- An exit missed because Decky restarted or the Deck lost power is remembered on disk, and the owed Sync runs the next time the plugin loads.
- No retries: an automatic Pull or Sync that fails offline is caught up by the next start and exit, or by hand.
- Games launched from Desktop Mode get no Pull or Sync, because Decky only runs in Game Mode.
