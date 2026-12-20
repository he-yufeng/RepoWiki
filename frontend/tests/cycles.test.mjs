import assert from "node:assert/strict";
import test from "node:test";

import { cyclesSummary, filterCycles } from "../src/lib/cycles.mts";

const cycles = [
  {
    files: ["src/a.py", "src/b.py", "src/c.py"],
    witness: ["src/a.py", "src/c.py", "src/b.py", "src/a.py"],
  },
  {
    files: ["src/store.py", "src/cache.py"],
    witness: ["src/cache.py", "src/store.py", "src/cache.py"],
  },
];

test("filterCycles matches files and witness paths case-insensitively", () => {
  assert.deepEqual(filterCycles(cycles, "STORE").map((entry) => entry.files), [["src/store.py", "src/cache.py"]]);
  assert.deepEqual(filterCycles(cycles, "src/c.py").map((entry) => entry.files), [
    ["src/a.py", "src/b.py", "src/c.py"],
  ]);
  assert.deepEqual(filterCycles(cycles, "b.py").map((entry) => entry.files), [
    ["src/a.py", "src/b.py", "src/c.py"],
  ]);
});

test("filterCycles returns a shallow copy for blank input and none for no match", () => {
  const all = filterCycles(cycles, "  ");
  assert.deepEqual(all, cycles);
  assert.notEqual(all, cycles);
  assert.deepEqual(filterCycles(cycles, "missing"), []);
});

test("cyclesSummary counts groups, member files and the largest group", () => {
  assert.deepEqual(cyclesSummary(cycles), { groups: 2, files: 5, largest: 3 });
  assert.deepEqual(cyclesSummary([]), { groups: 0, files: 0, largest: 0 });
});
