// Gives a message the same id when it is retried, so the server never records it twice.

export function createOutbox(makeId = () => crypto.randomUUID()) {
  let pending = null;
  return {
    idFor(text) {
      if (pending?.text !== text) pending = { text, id: makeId() };
      return pending.id;
    },
    clear() {
      pending = null;
    },
  };
}
