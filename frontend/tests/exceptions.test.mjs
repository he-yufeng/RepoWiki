import assert from "node:assert/strict";
import test from "node:test";

import { filterExceptionFindings } from "../src/lib/exceptions.mts";

const findings = [
  { path: "pkg/handlers.py", line: 7, exception: null, kinds: ["bare", "pass-only"] },
  { path: "pkg/handlers.py", line: 11, exception: "Exception", kinds: ["broad"] },
  { path: "pkg/api.py", line: 19, exception: "ValueError", kinds: ["pass-only"] },
];

test("blank query and all kinds returns a shallow copy", () => {
  const filtered = filterExceptionFindings(findings, " ", "all");
  assert.deepEqual(filtered, findings);
  assert.notEqual(filtered, findings);
});

test("query matches path, line, exception and kinds without case sensitivity", () => {
  assert.deepEqual(filterExceptionFindings(findings, "API.PY").map((entry) => entry.line), [19]);
  assert.deepEqual(filterExceptionFindings(findings, "exception").map((entry) => entry.line), [11]);
  assert.deepEqual(filterExceptionFindings(findings, "pass-only").map((entry) => entry.line), [7, 19]);
  assert.deepEqual(filterExceptionFindings(findings, "7").map((entry) => entry.line), [7]);
  assert.deepEqual(filterExceptionFindings(findings, "bare").map((entry) => entry.line), [7]);
});

test("kind and query apply together", () => {
  assert.deepEqual(filterExceptionFindings(findings, "handlers.py", "pass-only").map((entry) => entry.line), [7]);
  assert.deepEqual(filterExceptionFindings(findings, "API", "broad"), []);
});
