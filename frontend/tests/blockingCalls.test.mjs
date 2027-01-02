import assert from "node:assert/strict";
import test from "node:test";

import { filterBlockingCallFindings } from "../src/lib/blockingCalls.mts";

const findings = [
  { path: "pkg/auth.py", line: 6, column: 5, kind: "sleep", function: "handler", callee: "time.sleep" },
  { path: "pkg/auth.py", line: 9, column: 5, kind: "sync-http", function: "Client.fetch", callee: "httpx.get" },
  { path: "web/tools.py", line: 12, column: 1, kind: "blocking-subprocess", function: "run_job", callee: "subprocess.run" },
];

test("blank query and all kinds returns a shallow copy", () => {
  const filtered = filterBlockingCallFindings(findings, " ", "all");
  assert.deepEqual(filtered, findings);
  assert.notEqual(filtered, findings);
});

test("query matches path, line, kind, function and callee without case sensitivity", () => {
  assert.deepEqual(filterBlockingCallFindings(findings, "AUTH.PY").map((entry) => entry.line), [6, 9]);
  assert.deepEqual(filterBlockingCallFindings(findings, "CLIENT.FETCH").map((entry) => entry.line), [9]);
  assert.deepEqual(filterBlockingCallFindings(findings, "TIME.SLEEP").map((entry) => entry.line), [6]);
  assert.deepEqual(filterBlockingCallFindings(findings, "SUBprocess").map((entry) => entry.kind), ["blocking-subprocess"]);
  assert.deepEqual(filterBlockingCallFindings(findings, "12").map((entry) => entry.callee), ["subprocess.run"]);
});

test("kind and query apply together", () => {
  assert.deepEqual(filterBlockingCallFindings(findings, "auth.py", "sleep").map((entry) => entry.line), [6]);
  assert.deepEqual(filterBlockingCallFindings(findings, "auth.py", "sync-http").map((entry) => entry.line), [9]);
  assert.deepEqual(filterBlockingCallFindings(findings, "web", "sleep"), []);
});
