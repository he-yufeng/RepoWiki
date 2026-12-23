import assert from "node:assert/strict";
import test from "node:test";

import { filterComplexityFunctions } from "../src/lib/complexity.mts";

const entries = [
  {
    path: "pkg/branches.py", name: "scan", qualified_name: "scan", kind: "function",
    signature: "def scan(items)", line: 8, end_line: 13, complexity: 6, is_async: false,
  },
  {
    path: "pkg/workflow.py", name: "run", qualified_name: "Workflow.run", kind: "method",
    signature: "def run(self, node)", line: 2, end_line: 7, complexity: 2, is_async: false,
  },
  {
    path: "pkg/simple.py", name: "plain", qualified_name: "plain", kind: "function",
    signature: "def plain()", line: 1, end_line: 2, complexity: 1, is_async: false,
  },
];

test("blank query and minimum one returns a shallow copy", () => {
  const filtered = filterComplexityFunctions(entries, " ", 1);
  assert.deepEqual(filtered, entries);
  assert.notEqual(filtered, entries);
});

test("filter matches path, names and signature without case sensitivity", () => {
  assert.deepEqual(filterComplexityFunctions(entries, "WORKFLOW.RUN", 1).map((entry) => entry.name), ["run"]);
  assert.deepEqual(filterComplexityFunctions(entries, "branches.py", 1).map((entry) => entry.name), ["scan"]);
  assert.deepEqual(filterComplexityFunctions(entries, "def plain()", 1).map((entry) => entry.name), ["plain"]);
});

test("minimum complexity and query apply together", () => {
  assert.deepEqual(filterComplexityFunctions(entries, "pkg/", 3).map((entry) => entry.name), ["scan"]);
  assert.deepEqual(filterComplexityFunctions(entries, "nothing", 1), []);
});
