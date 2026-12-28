// Data already loaded, so that going back to a page does not ask for it again. It only lives in
// memory: reloading the browser starts from scratch.
const entries = new Map(); // load function -> { data, loadedAt, pending }

/** Last data of a loader, or undefined if there is none. */
export const readCache = (load) => entries.get(load);

/** Calls the loader, unless its data is newer than `maxAge` or it is already on its way. */
export function loadCached(load, maxAge) {
  const previous = entries.get(load);
  if (previous?.pending) return previous.pending;
  if (previous && Date.now() - previous.loadedAt < maxAge) return Promise.resolve(previous.data);

  // If the cache was cleared in the meantime, the answer may be from before the change
  const settle = (entry) => {
    if (entries.get(load) !== current) return;
    if (entry) entries.set(load, entry);
    else entries.delete(load);
  };
  const pending = load().then(
    (data) => {
      settle({ data, loadedAt: Date.now() });
      return data;
    },
    (error) => {
      settle(previous);
      throw error;
    }
  );
  const current = { ...previous, pending };
  entries.set(load, current);
  return pending;
}

export const clearCache = () => entries.clear();
