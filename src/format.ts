import { Status } from "./backend";

export function plural(count: number, word: string) {
  return `${count} ${word}${count === 1 ? "" : "s"}`;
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
