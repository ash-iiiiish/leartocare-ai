import assert from "node:assert/strict";
import { test } from "node:test";

import { createHistory } from "../js/history.js";

function fakeStorage() {
  const data = new Map();
  return { getItem: (k) => data.get(k) ?? null, setItem: (k, v) => data.set(k, v) };
}

test("newest first, no duplicates, removable", () => {
  const history = createHistory(fakeStorage());
  history.add({ id: "a", token: "1" });
  history.add({ id: "b", token: "2" });
  history.add({ id: "a", token: "1" });
  assert.deepEqual(history.list().map((e) => e.id), ["a", "b"]);
  history.remove("a");
  assert.deepEqual(history.list().map((e) => e.id), ["b"]);
});

test("works when storage is blocked", () => {
  const blocked = () => { throw new Error("blocked"); };
  const history = createHistory({ getItem: blocked, setItem: blocked });
  history.add({ id: "a", token: "1" });
  assert.equal(history.list().length, 1);
});
