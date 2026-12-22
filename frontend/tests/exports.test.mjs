import assert from "node:assert/strict";
import test from "node:test";

import { filterExports } from "../src/lib/exports.mts";

const violations = [
  { path: "pkg/api.py", name: "run_server", line: 4 },
  { path: "pkg/models.py", name: "LegacyConfig", line: 17 },
  { path: "src/__init__.py", name: "helper", line: 2 },
];

test("blank query returns a shallow copy of every violation", () => {
  const filtered = filterExports(violations, "  ");
  assert.deepEqual(filtered, violations);
  assert.notEqual(filtered, violations);
});

test("filter matches path and exported name case-insensitively", () => {
  assert.deepEqual(filterExports(violations, "MODELS.PY").map((entry) => entry.name), ["LegacyConfig"]);
  assert.deepEqual(filterExports(violations, "run_server").map((entry) => entry.path), ["pkg/api.py"]);
  assert.deepEqual(filterExports(violations, "__init__").map((entry) => entry.name), ["helper"]);
});

test("no match leaves the list empty", () => {
  assert.deepEqual(filterExports(violations, "missing"), []);
});
