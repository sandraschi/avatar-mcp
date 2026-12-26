import { useEffect, useState } from "react";
import { API_BASE } from "./api";

export type ConnectionState = "connecting" | "connected" | "offline";

const RETRY_SECONDS = [1, 1, 2, 4, 8, 15];
const CONNECTED_POLL_SECONDS = 10;
const STARTUP_GRACE_MS = 30_000;

/**
 * Whether the backend answers, asked for real.
 *
 * `loadKey` changes once, when the backend first answers after a failed try. The layout uses
 * it to load the page again: in the installed app the window opens before the backend is up.
 */
export function useBackendConnection() {
  const [state, setState] = useState<ConnectionState>("connecting");
  const [loadKey, setLoadKey] = useState(0);

  useEffect(() => {
    let timer = 0;
    let failures = 0;
    let everConnected = false;
    let stopped = false;
    const started = Date.now();

    const check = async () => {
      let ok = false;
      try {
        ok = (await fetch(`${API_BASE}/api/v1/health`, { signal: AbortSignal.timeout(5000) })).ok;
      } catch {
        // not reachable
      }
      if (stopped) return;
      if (ok) {
        if (!everConnected && failures > 0) setLoadKey(1);
        everConnected = true;
        failures = 0;
        setState("connected");
      } else {
        const starting = !everConnected && Date.now() - started < STARTUP_GRACE_MS;
        setState(starting ? "connecting" : "offline");
        failures += 1;
      }
      const wait = ok ? CONNECTED_POLL_SECONDS : RETRY_SECONDS[Math.min(failures, RETRY_SECONDS.length) - 1];
      timer = window.setTimeout(check, wait * 1000);
    };
    check();
    return () => {
      stopped = true;
      window.clearTimeout(timer);
    };
  }, []);

  return { state, loadKey };
}

/** Start the backend again. Only the installed app can do this. */
export async function restartBackend() {
  const { invoke } = await import("@tauri-apps/api/core");
  await invoke("start_backend");
}
