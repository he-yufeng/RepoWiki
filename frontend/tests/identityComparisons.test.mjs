import assert from "node:assert/strict";
import test from "node:test";

import { filterIdentityComparisonFindings } from "../src/lib/identityComparisons.mts";

const findings = [
  { path: "pkg/auth.py", line: 6, column: 5, operator: "is", kind: "string" },
  { path: "pkg/auth.py", line: 9, column: 5, operator: "is not", kind: "number" },
  { path: "web/tools.py", line: 12, column: 1, operator: "is", kind: "container" },
];

test("blank query and all operators returns a shallow copy", () => {
  const filtered = filterIdentityComparisonFindings(findings, " ", "all");
  assert.deepEqual(filtered, findings);
  assert.notEqual(filtered, findings);
});

test("query matches path, line, operator and kind without case sensitivity", () => {
  assert.deepEqual(filterIdentityComparisonFindings(findings, "AUTH.PY").map((entry) => entry.line), [6, 9]);
  assert.deepEqual(filterIdentityComparisonFindings(findings, "IS NOT").map((entry) => entry.kind), ["number"]);
  assert.deepEqual(filterIdentityComparisonFindings(findings, "CONTAINER").map((entry) => entry.line), [12]);
  assert.deepEqual(filterIdentityComparisonFindings(findings, "12").map((entry) => entry.kind), ["container"]);
});

test("operator and query apply together", () => {
  assert.deepEqual(filterIdentityComparisonFindings(findings, "auth.py", "is").map((entry) => entry.line), [6]);
  assert.deepEqual(filterIdentityComparisonFindings(findings, "auth.py", "is not").map((entry) => entry.line), [9]);
  assert.deepEqual(filterIdentityComparisonFindings(findings, "web", "is not"), []);
});
