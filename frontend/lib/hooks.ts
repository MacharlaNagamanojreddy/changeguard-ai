"use client";

import { useCallback, useEffect, useState } from "react";

import { api } from "./api";

/** Fetch an API path; refetches when the path changes or reload() is called. */
export function useLoad<T>(path: string | null) {
  const [state, setState] = useState<{ path?: string; data?: T; error?: string }>({});
  const [version, setVersion] = useState(0);

  useEffect(() => {
    if (!path) return;
    let cancelled = false;
    api<T>(path)
      .then((data) => !cancelled && setState({ path, data }))
      .catch((error: Error) => !cancelled && setState({ path, error: error.message }));
    return () => {
      cancelled = true;
    };
  }, [path, version]);

  const current = state.path === path;
  return {
    data: current ? state.data : undefined,
    error: current ? state.error : undefined,
    reload: useCallback(() => setVersion((v) => v + 1), []),
  };
}

/** Call reload every two seconds while `active` is true. */
export function usePolling(active: boolean, reload: () => void) {
  useEffect(() => {
    if (!active) return;
    const timer = setInterval(reload, 2000);
    return () => clearInterval(timer);
  }, [active, reload]);
}

/** Run an action, keeping its error and busy state. */
export function useAction() {
  const [error, setError] = useState<string>();
  const [busy, setBusy] = useState(false);
  const run = async (action: () => Promise<unknown>) => {
    setBusy(true);
    setError(undefined);
    try {
      await action();
      return true;
    } catch (caught) {
      setError((caught as Error).message);
      return false;
    } finally {
      setBusy(false);
    }
  };
  return { run, error, busy };
}
