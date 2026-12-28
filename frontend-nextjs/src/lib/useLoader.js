import { useCallback, useEffect, useState } from 'react';
import { loadCached, readCache } from './cache';

// Own changes are seen right away; this is only the delay for the changes of other users
const DELAY_CHANGES = 5 * 60_000;

/**
 * Loads data when the page opens. `load` must be a stable function, defined outside the component,
 * or null to load nothing. Recent data is reused; older data is shown while the new one arrives.
 * `reload` always asks the server.
 */
export function useLoader(load, initialData) {
  const [state, setState] = useState(() => {
    const cached = readCache(load);
    const hasData = cached?.loadedAt !== undefined;
    return { data: hasData ? cached.data : initialData, loading: !hasData, error: '' };
  });

  const refresh = useCallback(
    async (age) => {
      try {
        const data = await loadCached(load, age);
        setState({ data, loading: false, error: '' });
      } catch (error) {
        setState((previous) => ({ ...previous, loading: false, error: error.message }));
      }
    },
    [load]
  );

  useEffect(() => {
    if (load) queueMicrotask(() => refresh(DELAY_CHANGES));
  }, [load, refresh]);

  const reload = useCallback(() => refresh(0), [refresh]);

  return { ...state, reload };
}
