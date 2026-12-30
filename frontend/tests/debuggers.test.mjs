import assert from "node:assert/strict";
import test from "node:test";

import { filterDebuggerFindings } from "../src/lib/debuggers.mts";

const findings = [
  { path: "pkg/app.py", line: 6, column: 5, kind: "breakpoint" },
  { path: "pkg/app.py", line: 7, column: 5, kind: "set_trace" },
  { path: "web/app.js", line: 4, column: 3, kind: "debugger" },
];

test("blank query and all kinds returns a shallow copy", () => {
  const filtered = filterDebuggerFindings(findings, " ", "all");
  assert.deepEqual(filtered, findings);
  assert.notEqual(filtered, findings);
});

test("query matches path, line and kind without case sensitivity", () => {
  assert.deepEqual(filterDebuggerFindings(findings, "APP.PY").map((entry) => entry.line), [6, 7]);
  assert.deepEqual(filterDebuggerFindings(findings, "set_trace").map((entry) => entry.line), [7]);
  assert.deepEqual(filterDebuggerFindings(findings, "web").map((entry) => entry.kind), ["debugger"]);
  assert.deepEqual(filterDebuggerFindings(findings, "4").map((entry) => entry.kind), ["debugger"]);
});

test("kind and query apply together", () => {
  assert.deepEqual(filterDebuggerFindings(findings, "app.py", "breakpoint").map((entry) => entry.line), [6]);
  assert.deepEqual(filterDebuggerFindings(findings, "app.py", "debugger"), []);
});
