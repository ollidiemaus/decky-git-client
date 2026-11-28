// Panel state that must outlive the Quick Access panel being closed: which
// Repository is busy, its last error, and its last known status.
import { toaster } from "@decky/api";
import { useEffect, useState } from "react";
import { getStatus, Repository, Result, Status } from "./backend";

interface RepoState {
  busy: boolean;
  lastError?: string;
  status?: Status;
}

const states = new Map<string, RepoState>();
const listeners = new Set<() => void>();

function notify() {
  listeners.forEach((listener) => listener());
}

function update(id: string, change: Partial<RepoState>) {
  states.set(id, { busy: false, ...states.get(id), ...change });
  notify();
}

export function repoState(id: string): RepoState {
  return states.get(id) ?? { busy: false };
}

export function forget(id: string) {
  states.delete(id);
  notify();
}

/** Re-render the calling component whenever any Repository's state changes. */
export function useRepoStates() {
  const [, setVersion] = useState(0);
  useEffect(() => {
    const listener = () => setVersion((v) => v + 1);
    listeners.add(listener);
    return () => {
      listeners.delete(listener);
    };
  }, []);
}

/** Load the local status (no remote contact). Not an action: errors don't stick. */
export async function loadStatus(id: string) {
  try {
    const status = await getStatus(id);
    update(id, { status });
  } catch (e) {
    console.error("Git Client: get_status failed", e);
  }
}

/** A callable's result, or a failure result if the call itself threw. */
export async function settle<R extends Result>(call: () => Promise<R>): Promise<R> {
  try {
    return await call();
  } catch (e) {
    return { ok: false, error: "internal", message: `Unexpected error: ${e}` } as R;
  }
}

/**
 * Run an action on a Repository: one at a time per Repository, a toast with
 * the result, the error kept on the row until an action succeeds, then the
 * status reloaded. Returns the result, or undefined if it was already busy.
 *
 * A preview (the commit message, what Reset to remote would throw away) only
 * toasts when it fails and leaves the last error alone when it succeeds.
 */
export async function runAction<R extends Result>(
  repo: Repository,
  action: () => Promise<R>,
  { preview = false }: { preview?: boolean } = {},
): Promise<R | undefined> {
  if (repoState(repo.id).busy) return undefined;
  update(repo.id, { busy: true });
  const result = await settle(action);
  if (preview && result.ok) {
    update(repo.id, { busy: false });
    return result;
  }
  toaster.toast({ title: `Git Client: ${repo.name}`, body: result.message });
  const status = "branch" in result ? (result as unknown as Status) : undefined;
  update(repo.id, {
    busy: false,
    lastError: result.ok ? undefined : result.message,
    ...(status && status.ok ? { status } : {}),
  });
  if (!status) await loadStatus(repo.id);
  return result;
}
