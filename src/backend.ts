// The backend API contract (see main.py and py_modules/git_client/service.py).
import { callable } from "@decky/api";

export interface Result {
  ok: boolean;
  message: string;
  error?: string;
}

/** A game as it is linked: Steam app ID (a shortcut's 32-bit app ID) and its name then. */
export interface Game {
  app_id: number;
  name: string;
}

export interface LinkedGame extends Game {
  /** Started and not seen exiting yet: the Repository Syncs when it exits. */
  running: boolean;
}

export interface Repository {
  id: string;
  path: string;
  name: string;
  default_commit_message: string;
  exists: boolean;
  linked_games: LinkedGame[];
}

/** One Repository's automatic Pull or Sync. */
export interface LinkedGameResult extends Result {
  repo_id: string;
  name: string;
}

/** What a Linked game's start or exit did: one result per Repository it ran on. */
export interface LinkedGameResults extends Result {
  results: LinkedGameResult[];
}

export type FileStatus = "M" | "A" | "D" | "?";

export interface ChangedFile {
  path: string;
  status: FileStatus;
}

export interface Status extends Result {
  branch: string | null;
  detached: boolean;
  upstream: string | null;
  ahead: number | null;
  behind: number | null;
  files: ChangedFile[];
}

export interface ResetPreview extends Result {
  files: number;
  commits: number;
  upstream: string;
}

/** incoming: on the remote branch, not pulled yet. unpushed: not on the remote branch yet. */
export type HistoryCommitState = "incoming" | "unpushed" | "pushed";

export interface HistoryCommit {
  /** Full hash: only an id for commitFiles, never shown. */
  hash: string;
  subject: string;
  author: string;
  /** Commit time, seconds since the epoch. */
  time: number;
  state: HistoryCommitState;
}

export interface History extends Result {
  branch: string | null;
  upstream: string | null;
  /** Incoming commits first, then the newest 50 on the branch; each newest first. */
  commits: HistoryCommit[];
}

export interface CommitFiles extends Result {
  files: ChangedFile[];
}

export const listRepositories = callable<[], Result & { repositories: Repository[] }>(
  "list_repositories",
);
export const addRepository = callable<[path: string], Result & { repository?: Repository }>(
  "add_repository",
);
export const removeRepository = callable<[id: string], Result>("remove_repository");
export const setDefaultCommitMessage = callable<[id: string, message: string], Result>(
  "set_default_commit_message",
);
export const previewCommitMessage = callable<[id: string], Result & { commit_message: string }>(
  "preview_commit_message",
);
export const getStatus = callable<[id: string], Status>("get_status");
export const refresh = callable<[id: string], Status>("refresh");
export const commitAll = callable<[id: string, message: string | null], Result>("commit_all");
export const pull = callable<[id: string], Result>("pull");
export const push = callable<[id: string], Result>("push");
export const sync = callable<[id: string], Result>("sync");
export const resetPreview = callable<[id: string], ResetPreview>("reset_preview");
export const resetToRemote = callable<[id: string], Result>("reset_to_remote");
export const history = callable<[id: string], History>("history");
export const commitFiles = callable<[id: string, commit: string], CommitFiles>("commit_files");
export const setLinkedGames = callable<[id: string, games: Game[]], Result>("set_linked_games");
export const gameStarted = callable<[appId: number], LinkedGameResults>("game_started");
export const gameExited = callable<[appId: number], LinkedGameResults>("game_exited");
export const catchUp = callable<[runningAppIds: number[]], LinkedGameResults>("catch_up");
