import assert from "node:assert/strict";
import test from "node:test";

import { filterUnsafeCallFindings } from "../src/lib/unsafeCalls.mts";

const findings = [
  { path: "pkg/app.py", line: 6, column: 5, kind: "shell", function: "os.system" },
  { path: "pkg/app.py", line: 9, column: 5, kind: "deserialization", function: "pickle.loads" },
  { path: "web/tools.py", line: 12, column: 1, kind: "eval", function: "builtins.eval" },
];

test("blank query and all kinds returns a shallow copy", () => {
  const filtered = filterUnsafeCallFindings(findings, " ", "all");
  assert.deepEqual(filtered, findings);
  assert.notEqual(filtered, findings);
});

test("query matches path, line, kind and function without case sensitivity", () => {
  assert.deepEqual(filterUnsafeCallFindings(findings, "APP.PY").map((entry) => entry.line), [6, 9]);
  assert.deepEqual(filterUnsafeCallFindings(findings, "pickle").map((entry) => entry.kind), ["deserialization"]);
  assert.deepEqual(filterUnsafeCallFindings(findings, "OS.SYSTEM").map((entry) => entry.line), [6]);
  assert.deepEqual(filterUnsafeCallFindings(findings, "12").map((entry) => entry.kind), ["eval"]);
});

test("kind and query apply together", () => {
  assert.deepEqual(filterUnsafeCallFindings(findings, "app.py", "shell").map((entry) => entry.line), [6]);
  assert.deepEqual(filterUnsafeCallFindings(findings, "app.py", "eval"), []);
});
