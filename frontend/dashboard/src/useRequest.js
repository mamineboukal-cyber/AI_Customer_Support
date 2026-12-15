import { useCallback, useEffect, useRef, useState } from "react";

// Runs `load` (a function returning a promise, usually from api.js) when the page
// opens and whenever `deps` change. Returns {data, loading, error, reload}.
// - Only the newest request may update the state, so a slow old answer never
//   overwrites a newer one.
// - reload() keeps the current data on screen while it runs; a change of `deps`
//   (another id) clears it first.
export default function useRequest(load, deps) {
  const [state, setState] = useState({ data: null, loading: true, error: null });
  const latest = useRef(0);
  const loadRef = useRef(load);
  loadRef.current = load;

  const run = useCallback(async (keepData) => {
    const id = ++latest.current;
    setState((s) => ({ data: keepData ? s.data : null, loading: true, error: null }));
    try {
      const data = await loadRef.current();
      if (id === latest.current) setState({ data, loading: false, error: null });
    } catch (error) {
      if (id === latest.current) setState((s) => ({ data: s.data, loading: false, error: error.message }));
    }
  }, []);

  useEffect(() => {
    run(false);
  }, deps); // eslint-disable-line react-hooks/exhaustive-deps

  const reload = useCallback(() => run(true), [run]);
  return { ...state, reload };
}
