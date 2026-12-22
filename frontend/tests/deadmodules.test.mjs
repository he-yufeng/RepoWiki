import assert from "node:assert/strict";
import test from "node:test";

import { filterDeadModules } from "../src/lib/deadmodules.mts";

const candidates = [
  "pkg/orphan.py",
  "tools/legacy_sync.py",
  "src/plugin/loader.py",
];

test("blank query returns a shallow copy of every candidate", () => {
  const filtered = filterDeadModules(candidates, "   ");
  assert.deepEqual(filtered, candidates);
  assert.notEqual(filtered, candidates);
});

test("filter matches module paths case-insensitively", () => {
  assert.deepEqual(filterDeadModules(candidates, "PKG/"), ["pkg/orphan.py"]);
  assert.deepEqual(filterDeadModules(candidates, "legacy"), ["tools/legacy_sync.py"]);
  assert.deepEqual(filterDeadModules(candidates, ".py"), candidates);
});

test("no match leaves the list empty", () => {
  assert.deepEqual(filterDeadModules(candidates, "missing"), []);
});
