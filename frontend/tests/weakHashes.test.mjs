import assert from "node:assert/strict";
import test from "node:test";

import { filterWeakHashFindings } from "../src/lib/weakHashes.mts";

const findings = [
  { path: "pkg/auth.py", line: 6, column: 5, algorithm: "md5", function: "hashlib.md5" },
  { path: "pkg/auth.py", line: 9, column: 5, algorithm: "sha1", function: "hashlib.new" },
  { path: "web/tools.py", line: 12, column: 1, algorithm: "md5", function: "hashlib.md5" },
];

test("blank query and all algorithms returns a shallow copy", () => {
  const filtered = filterWeakHashFindings(findings, " ", "all");
  assert.deepEqual(filtered, findings);
  assert.notEqual(filtered, findings);
});

test("query matches path, line, algorithm and function without case sensitivity", () => {
  assert.deepEqual(filterWeakHashFindings(findings, "AUTH.PY").map((entry) => entry.line), [6, 9]);
  assert.deepEqual(filterWeakHashFindings(findings, "SHA1").map((entry) => entry.function), ["hashlib.new"]);
  assert.deepEqual(filterWeakHashFindings(findings, "HASHLIB.MD5").map((entry) => entry.line), [6, 12]);
  assert.deepEqual(filterWeakHashFindings(findings, "12").map((entry) => entry.algorithm), ["md5"]);
});

test("algorithm and query apply together", () => {
  assert.deepEqual(filterWeakHashFindings(findings, "auth.py", "md5").map((entry) => entry.line), [6]);
  assert.deepEqual(filterWeakHashFindings(findings, "auth.py", "sha1").map((entry) => entry.line), [9]);
  assert.deepEqual(filterWeakHashFindings(findings, "web", "sha1"), []);
});
