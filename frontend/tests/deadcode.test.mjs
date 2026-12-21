import assert from "node:assert/strict";
import test from "node:test";

import { filterDeadCode } from "../src/lib/deadcode.mts";

const entries = [
  { path: "src/engine.py", name: "orphan_helper", kind: "function", line: 12, end_line: 18 },
  { path: "src/models.py", name: "Leftover", kind: "class", line: 40, end_line: 52 },
  { path: "pkg/cache.py", name: "warm_cache", kind: "function", line: 7, end_line: 10 },
];

test("blank query returns a shallow copy of every entry", () => {
  const filtered = filterDeadCode(entries, "   ");
  assert.deepEqual(filtered, entries);
  assert.notEqual(filtered, entries);
});

test("filter matches path, definition name and kind case-insensitively", () => {
  assert.deepEqual(filterDeadCode(entries, "ENGINE.PY").map((entry) => entry.name), ["orphan_helper"]);
  assert.deepEqual(filterDeadCode(entries, "leftover").map((entry) => entry.path), ["src/models.py"]);
  assert.deepEqual(filterDeadCode(entries, "CLASS").map((entry) => entry.name), ["Leftover"]);
  assert.deepEqual(filterDeadCode(entries, "cache").map((entry) => entry.name), ["warm_cache"]);
});

test("no match leaves the list empty", () => {
  assert.deepEqual(filterDeadCode(entries, "missing"), []);
});
