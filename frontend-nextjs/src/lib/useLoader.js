import { useCallback, useEffect, useState } from 'react';
import { loadCached, readCache } from './cache';

// Own changes are seen right away; this is only the delay for the changes of other users
const FIVE_MINUTES = 5 * 60_000;

/**
 * Loads data when the page opens. `load` must be a stable function, defined outside the component,
 * or null to load nothing. Data newer than `maxAge` is reused; older data is shown while the new
 * one arrives. With a `maxAge` of 0 it always waits for the server.
 */
export function useLoader(load, initialData, { maxAge = FIVE_MINUTES } = {}) {
  const [state, setState] = useState(() => {
    const cached = maxAge > 0 ? readCache(load) : undefined;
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
    if (load) queueMicrotask(() => refresh(maxAge));
  }, [load, maxAge, refresh]);

  const reload = useCallback(() => refresh(0), [refresh]);

  return { ...state, reload };
}
