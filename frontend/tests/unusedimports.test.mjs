import assert from "node:assert/strict";
import test from "node:test";

import { filterUnusedImports } from "../src/lib/unusedimports.mts";

const entries = [
  { path: "src/engine.py", name: "defaultdict", source: "from collections import defaultdict", kind: "from", line: 12 },
  { path: "src/models.py", name: "np", source: "import numpy as np", kind: "import", line: 4 },
  { path: "pkg/cache.py", name: "yaml", source: "import yaml", kind: "import", line: 7 },
];

test("blank query returns a shallow copy of every entry", () => {
  const filtered = filterUnusedImports(entries, "   ");
  assert.deepEqual(filtered, entries);
  assert.notEqual(filtered, entries);
});

test("filter matches path, binding, source and kind case-insensitively", () => {
  assert.deepEqual(filterUnusedImports(entries, "ENGINE.PY").map((entry) => entry.name), ["defaultdict"]);
  assert.deepEqual(filterUnusedImports(entries, "NUMPY").map((entry) => entry.name), ["np"]);
  assert.deepEqual(filterUnusedImports(entries, "FROM").map((entry) => entry.name), ["defaultdict"]);
  assert.deepEqual(filterUnusedImports(entries, "cache").map((entry) => entry.name), ["yaml"]);
});

test("no match leaves the list empty", () => {
  assert.deepEqual(filterUnusedImports(entries, "missing"), []);
});
