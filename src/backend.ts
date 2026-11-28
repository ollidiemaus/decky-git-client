// The backend API contract (see main.py and py_modules/git_client/service.py).
import { callable } from "@decky/api";

export interface Result {
  ok: boolean;
  message: string;
  error?: string;
}

export interface Repository {
  id: string;
  path: string;
  name: string;
  default_commit_message: string;
  exists: boolean;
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
