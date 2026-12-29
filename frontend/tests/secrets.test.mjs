import assert from "node:assert/strict";
import test from "node:test";

import { filterSecretFindings } from "../src/lib/secrets.mts";

const findings = [
  { path: "pkg/config.py", line: 5, column: 11, kind: "github-token", identifier: null },
  { path: "pkg/config.py", line: 1, column: 1, kind: "assigned-secret", identifier: "password" },
  { path: "scripts/deploy.js", line: 1, column: 16, kind: "slack-token", identifier: null },
];

test("blank query and all kinds returns a shallow copy", () => {
  const filtered = filterSecretFindings(findings, " ", "all");
  assert.deepEqual(filtered, findings);
  assert.notEqual(filtered, findings);
});

test("query matches path, line, kind and identifier without case sensitivity", () => {
  assert.deepEqual(filterSecretFindings(findings, "CONFIG.PY").map((entry) => entry.line), [5, 1]);
  assert.deepEqual(filterSecretFindings(findings, "password").map((entry) => entry.line), [1]);
  assert.deepEqual(filterSecretFindings(findings, "deploy").map((entry) => entry.line), [1]);
  assert.deepEqual(filterSecretFindings(findings, "5").map((entry) => entry.kind), ["github-token"]);
});

test("kind and query apply together", () => {
  assert.deepEqual(filterSecretFindings(findings, "config", "assigned-secret").map((entry) => entry.line), [1]);
  assert.deepEqual(filterSecretFindings(findings, "config", "slack-token"), []);
});
