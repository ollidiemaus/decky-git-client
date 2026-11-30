// Linked games: a thin adapter between Steam's app lifetime events and the
// backend (ADR 0003). It listens from plugin load, not from the panel, so it
// sees starts and exits with the Quick Access menu closed. It never holds a
// launch: the Pull runs alongside it.
import { Router } from "@decky/ui";
import { LinkedGameResults, catchUp, Game, gameExited, gameStarted } from "./backend";
import { applyLinkedGameResults, repositoriesChanged, settle } from "./store";

/** The part of Steam's app overview the picker reads. */
interface LibraryApp {
  appid: number;
  display_name: string;
  app_type: number;
}

declare global {
  interface Window {
    // Steam's library collections; not typed by @decky/ui.
    collectionStore?: {
      allAppsCollection?: { allApps: LibraryApp[] };
      deckDesktopApps?: { allApps: LibraryApp[] };
    };
  }
}

/** Steam hands app IDs around as uint32, sometimes as a signed number. */
function uint32(id: number) {
  return id >>> 0;
}

/**
 * The app ID in a game ID from the game-action start event. A shortcut's
 * 64-bit game ID has its 32-bit shortcut app ID in the upper half; a Steam
 * game's game ID is its app ID.
 */
export function appIdFromGameId(gameId: string): number {
  try {
    const id = BigInt(gameId);
    return Number(id > 0xffffffffn ? id >> 32n : id);
  } catch {
    return 0;
  }
}

// Steam's list of running apps can lag 6–12 s behind a real exit.
const RUNNING_APPS_LAG_MS = 15_000;

function runningAppIds(): number[] {
  return (Router.RunningApps ?? []).map((app) => uint32(Number(app.appid))).filter(Boolean);
}

/** Start listening; returns the function that stops it. */
export function watchLinkedGames(): () => void {
  // Shortcuts may report app ID 0 in lifetime notifications, so the app ID
  // is taken from the launch (game-action start) and remembered by instance.
  let launching = 0;
  const instances = new Map<number, number>();
  const timers = new Set<ReturnType<typeof setTimeout>>();

  // One call at a time, in the order Steam reported them, so an exit never
  // reaches the backend before its start.
  let queue: Promise<void> = Promise.resolve();
  const report = (call: () => Promise<LinkedGameResults>) => {
    queue = queue.then(async () => {
      await applyLinkedGameResults(await settle(call));
      repositoriesChanged();
    });
  };

  const action = SteamClient.Apps.RegisterForGameActionStart((_actionId, gameId) => {
    launching = appIdFromGameId(gameId);
  });

  const lifetime = SteamClient.GameSessions.RegisterForAppLifetimeNotifications((n) => {
    if (n.bRunning) {
      const appId = uint32(n.unAppID) || launching;
      launching = 0;
      if (!appId) return;
      instances.set(n.nInstanceID, appId);
      report(() => gameStarted(appId));
      return;
    }
    const appId = uint32(n.unAppID) || instances.get(n.nInstanceID) || 0;
    instances.delete(n.nInstanceID);
    if (appId) {
      report(() => gameExited(appId));
      return;
    }
    // An exit without its game (it started before the plugin loaded): once
    // Steam's running list has caught up, every marked game not in it exited.
    const timer = setTimeout(() => {
      timers.delete(timer);
      report(() => catchUp(runningAppIds()));
    }, RUNNING_APPS_LAG_MS);
    timers.add(timer);
  });

  // Exits missed while the plugin wasn't loaded (Decky restarted, power lost).
  report(() => catchUp(runningAppIds()));

  return () => {
    action.unregister();
    lifetime.unregister();
    timers.forEach(clearTimeout);
  };
}

// Steam's EAppType: Game, Application, Demo and Shortcut (non-Steam game).
const LINKABLE = new Set([1, 2, 8, 1073741824]);

/** The library, non-Steam shortcuts included, by name. */
export function libraryGames(): Game[] {
  const store = window.collectionStore;
  const apps = [
    ...(store?.allAppsCollection?.allApps ?? []),
    ...(store?.deckDesktopApps?.allApps ?? []),
  ];
  const games = new Map<number, Game>();
  for (const app of apps) {
    const appId = uint32(app.appid);
    if (appId && LINKABLE.has(app.app_type) && !games.has(appId)) {
      games.set(appId, { app_id: appId, name: app.display_name });
    }
  }
  return [...games.values()].sort((a, b) => a.name.localeCompare(b.name));
}
