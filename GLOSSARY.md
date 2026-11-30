# decky-git-client

A Decky Loader plugin that keeps git checkouts on a Steam Deck in step with their remotes from Game Mode, such as a repo of World of Warcraft settings and addons shared between machines.

## Language

**Repository**:
An existing git checkout on the Deck that the user has added to the plugin. The plugin never creates or clones one.
_Avoid_: Repo config, project, folder

**Default commit message**:
The message a Repository's commit screen starts with. It may contain placeholders (`{date}`, `{time}`, `{host}`) that are filled in when the commit is made.
_Avoid_: Commit template, preset message

**Commit all**:
Recording every change in a Repository as one commit: new, modified and deleted files alike. It is the only way to commit, so there is no choosing single files and no amending.
_Avoid_: Stage, add untracked, amend

**Pull**:
Bringing the remote's commits into a Repository, replaying local commits on top. A Pull that would conflict is undone, leaving the Repository as it was.
_Avoid_: Update, merge

**Sync**:
Commit all (when there are changes), then Pull, then Push, stopping at the first step that fails.
_Avoid_: Update, refresh

**Reset to remote**:
Throwing away every local change and commit in a Repository so it matches its remote branch exactly. It is the way out of a Pull that was undone after a conflict.
_Avoid_: Discard, force pull, hard reset

**History**:
The commits on a Repository's checked-out branch, newest first. It is only for looking: nothing in it changes the Repository.
_Avoid_: Log, commit list, timeline

**Unpushed commit**:
A commit in a Repository that its remote branch doesn't have yet. Push sends it; Reset to remote throws it away.
_Avoid_: Local commit, ahead commit

**Incoming commit**:
A commit on a Repository's remote branch that hasn't been pulled yet, as of the last time the Deck asked the remote (Refresh, Pull or Sync).
_Avoid_: Remote commit, behind commit, new commit

**Refresh**:
Asking the remote what is new so the Repository's ahead/behind counts are current. It changes no files.
_Avoid_: Fetch, sync, reload

**Linked game**:
A game on the Deck whose start Pulls a Repository and whose exit Syncs it, using the Default commit message as it is. A Repository can have several Linked games, and a game can be linked to several Repositories.
_Avoid_: Trigger, hook, watched game, auto-sync
