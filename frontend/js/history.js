// The list of this browser's sessions. Tokens stay on this device.

const KEY = "learntocare.sessions";
const LIMIT = 20;

export function createHistory(storage) {
  let memory = []; // used when browser storage is blocked
  const store = () => storage ?? globalThis.localStorage;

  function list() {
    try {
      const saved = JSON.parse(store().getItem(KEY) ?? "[]");
      return Array.isArray(saved) ? saved.filter((e) => e?.id && e?.token) : [];
    } catch {
      return memory;
    }
  }

  function write(entries) {
    memory = entries;
    try {
      store().setItem(KEY, JSON.stringify(entries));
    } catch { /* kept in memory until the page closes */ }
  }

  return {
    list,
    add: (entry) => write([entry, ...list().filter((e) => e.id !== entry.id)].slice(0, LIMIT)),
    remove: (id) => write(list().filter((e) => e.id !== id)),
  };
}
