import assert from "node:assert/strict";
import test from "node:test";

import { filterMutableDefaultFindings } from "../src/lib/mutableDefaults.mts";

const findings = [
  { path: "pkg/app.py", line: 5, column: 17, function: "basic", argument: "items", kind: "list" },
  { path: "pkg/app.py", line: 9, column: 20, function: "constructors", argument: "b", kind: "dict" },
  { path: "pkg/app.py", line: 17, column: 25, function: "async_defaults", argument: "c", kind: "set" },
];

test("blank query and all kinds returns a shallow copy", () => {
  const filtered = filterMutableDefaultFindings(findings, " ", "all");
  assert.deepEqual(filtered, findings);
  assert.notEqual(filtered, findings);
});

test("query matches path, line, function, argument and kind without case sensitivity", () => {
  assert.deepEqual(filterMutableDefaultFindings(findings, "APP.PY").map((entry) => entry.line), [5, 9, 17]);
  assert.deepEqual(filterMutableDefaultFindings(findings, "basic").map((entry) => entry.argument), ["items"]);
  assert.deepEqual(filterMutableDefaultFindings(findings, "items").map((entry) => entry.kind), ["list"]);
  assert.deepEqual(filterMutableDefaultFindings(findings, "SET").map((entry) => entry.line), [17]);
  assert.deepEqual(filterMutableDefaultFindings(findings, "9").map((entry) => entry.function), ["constructors"]);
});

test("kind and query apply together", () => {
  assert.deepEqual(
    filterMutableDefaultFindings(findings, "app.py", "dict").map((entry) => entry.function),
    ["constructors"],
  );
  assert.deepEqual(filterMutableDefaultFindings(findings, "app.py", "set").map((entry) => entry.function), ["async_defaults"]);
  assert.deepEqual(filterMutableDefaultFindings(findings, "pkg/app.py", "deque"), []);
});
