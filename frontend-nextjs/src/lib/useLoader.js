import { useCallback, useEffect, useState } from 'react';

/** Loads data when the page opens. `load` must be a stable function, defined outside the component. */
export function useLoader(load, initialData) {
  const [state, setState] = useState({ data: initialData, loading: true, error: '' });

  const reload = useCallback(async () => {
    try {
      const data = await load();
      setState({ data, loading: false, error: '' });
    } catch (error) {
      setState((previous) => ({ ...previous, loading: false, error: error.message }));
    }
  }, [load]);

  useEffect(() => {
    queueMicrotask(reload);
  }, [reload]);

  return { ...state, reload };
}
