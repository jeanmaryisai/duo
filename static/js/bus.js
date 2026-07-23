/* Minimal event bus. Modules talk through this instead of reaching into each
   other, so the chat never has to know a mascot exists. */
export function createBus() {
  const listeners = new Map();
  return {
    on(type, fn) {
      if (!listeners.has(type)) listeners.set(type, new Set());
      listeners.get(type).add(fn);
      return () => listeners.get(type).delete(fn);
    },
    emit(type, detail) {
      (listeners.get(type) || []).forEach((fn) => {
        try { fn(detail); } catch (err) { console.error(type, err); }
      });
      (listeners.get('*') || []).forEach((fn) => fn({ type, detail }));
    },
  };
}
