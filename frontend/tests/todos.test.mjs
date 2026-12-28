import assert from "node:assert/strict";
import test from "node:test";

import { filterTodoFindings } from "../src/lib/todos.mts";

const findings = [
  { path: "pkg/api.py", line: 12, column: 1, tag: "TODO", text: "finish endpoint" },
  { path: "pkg/api.py", line: 30, column: 5, tag: "FIXME", text: "retry later" },
  { path: "pkg/core.py", line: 7, column: 1, tag: "HACK", text: "remove workaround" },
];

test("blank query and all tags returns a shallow copy", () => {
  const filtered = filterTodoFindings(findings, " ", "all");
  assert.deepEqual(filtered, findings);
  assert.notEqual(filtered, findings);
});

test("query matches path, line, tag and comment text without case sensitivity", () => {
  assert.deepEqual(filterTodoFindings(findings, "API.PY").map((entry) => entry.line), [12, 30]);
  assert.deepEqual(filterTodoFindings(findings, "hack").map((entry) => entry.line), [7]);
  assert.deepEqual(filterTodoFindings(findings, "retry").map((entry) => entry.line), [30]);
  assert.deepEqual(filterTodoFindings(findings, "30").map((entry) => entry.line), [30]);
});

test("tag and query apply together", () => {
  assert.deepEqual(filterTodoFindings(findings, "api", "FIXME").map((entry) => entry.line), [30]);
  assert.deepEqual(filterTodoFindings(findings, "api", "HACK"), []);
});
