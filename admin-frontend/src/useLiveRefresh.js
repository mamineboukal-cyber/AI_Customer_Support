import { useCallback, useEffect, useRef, useState } from "react";

export const REFRESH_MS = 5000;

// Keeps `data` (from useRequest) fresh without disturbing the page: every REFRESH_MS
// while the tab is visible, and at once when it becomes visible again, `load` runs
// silently (no loading state). A failed refresh keeps the last good data. Returns
// {data, refresh}: `data` is the newest successful result for this `key` (else the
// request's), `refresh()` reloads now.
export default function useLiveRefresh(load, initial, key) {
  const [fresh, setFresh] = useState({ key, data: null });
  const loadRef = useRef(load);
  loadRef.current = load;
  const seq = useRef(0);

  const refresh = useCallback(async () => {
    const id = ++seq.current;
    try {
      const data = await loadRef.current();
      if (id === seq.current) setFresh({ key, data });
    } catch {
      // keep showing the last good data
    }
  }, [key]);

  useEffect(() => {
    const tick = () => document.visibilityState === "visible" && refresh();
    const timer = setInterval(tick, REFRESH_MS);
    document.addEventListener("visibilitychange", tick);
    return () => {
      seq.current++; // a late answer after unmount or a key change is dropped
      clearInterval(timer);
      document.removeEventListener("visibilitychange", tick);
    };
  }, [refresh]);

  const data = fresh.key === key && fresh.data ? fresh.data : initial;
  return { data, refresh };
}
