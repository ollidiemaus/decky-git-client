import { Repository, Status } from "./backend";

/** "WoW is running: Syncs on exit", or null when no Linked game runs. */
export function runningNote(repo: Repository): string | null {
  const running = repo.linked_games.filter((game) => game.running).map((game) => game.name);
  if (running.length === 0) return null;
  return `${running.join(", ")} ${running.length === 1 ? "is" : "are"} running: Syncs on exit`;
}

export const STATUS_NAMES = { M: "modified", A: "added", D: "deleted", "?": "untracked" } as const;

export function plural(count: number, word: string) {
  return `${count} ${word}${count === 1 ? "" : "s"}`;
}

const UNITS: [number, string][] = [
  [365 * 24 * 3600, "year"],
  [30 * 24 * 3600, "month"],
  [7 * 24 * 3600, "week"],
  [24 * 3600, "day"],
  [3600, "hour"],
  [60, "minute"],
];

/** "3 hours ago" for a time in seconds since the epoch. */
export function relativeDate(time: number, now = Date.now() / 1000): string {
  const seconds = Math.max(0, now - time);
  for (const [size, unit] of UNITS) {
    if (seconds >= size) return `${plural(Math.floor(seconds / size), unit)} ago`;
  }
  return "just now";
}

/** One line: branch, ahead/behind and changed count, or why there are none. */
export function summary(status: Status | undefined, exists: boolean): string {
  if (!exists) return "Folder is missing";
  if (!status) return "Loading…";
  if (!status.ok) return status.message;
  const branch = status.detached ? "detached HEAD" : status.branch ?? "?";
  const parts = [branch];
  if (status.upstream === null) {
    parts.push("no upstream");
  } else if (status.ahead !== null && status.behind !== null) {
    parts.push(`↑${status.ahead} ↓${status.behind}`);
  }
  parts.push(status.files.length ? plural(status.files.length, "change") : "clean");
  return parts.join(" · ");
}
