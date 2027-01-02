import assert from "node:assert/strict";
import test from "node:test";

import { filterCallCycles } from "../src/lib/callCycles.mts";

const cycles = [
  {
    functions: ["pkg/a.py:first", "pkg/a.py:second"],
    witness: ["pkg/a.py:first", "pkg/a.py:second", "pkg/a.py:first"],
  },
  {
    functions: ["pkg/tools.py:recursive"],
    witness: ["pkg/tools.py:recursive", "pkg/tools.py:recursive"],
  },
];

test("blank query returns a shallow copy", () => {
  const filtered = filterCallCycles(cycles, " ");
  assert.deepEqual(filtered, cycles);
  assert.notEqual(filtered, cycles);
});

test("query matches any function or witness entry without case sensitivity", () => {
  assert.deepEqual(filterCallCycles(cycles, "SECOND").map((entry) => entry.functions.length), [2]);
  assert.deepEqual(filterCallCycles(cycles, "TOOLS.PY").map((entry) => entry.functions.length), [1]);
  assert.deepEqual(filterCallCycles(cycles, "pkg/a.py:first").map((entry) => entry.functions.length), [2]);
  assert.deepEqual(filterCallCycles(cycles, "pkg/").map((entry) => entry.functions.length), [2, 1]);
  assert.deepEqual(filterCallCycles(cycles, "missing"), []);
});
