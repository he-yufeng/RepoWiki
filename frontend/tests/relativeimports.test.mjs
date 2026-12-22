import assert from "node:assert/strict";
import test from "node:test";

import { filterRelativeImports } from "../src/lib/relativeimports.mts";

const unresolved = [
  { path: "pkg/entry.py", line: 1, module: ".missing", target: "pkg/missing", reason: "not_found" },
  { path: "pkg/api/routes.py", line: 12, module: "..outside", target: "../outside", reason: "outside_repository" },
  { path: "src/app/mod.py", line: 3, module: ".second", target: "src/app/second", reason: "not_found" },
];

test("blank query returns a shallow copy of every unresolved import", () => {
  const filtered = filterRelativeImports(unresolved, "  ");
  assert.deepEqual(filtered, unresolved);
  assert.notEqual(filtered, unresolved);
});

test("filter matches path, module, target, reason and line case-insensitively", () => {
  assert.deepEqual(filterRelativeImports(unresolved, "ENTRY.PY").map((entry) => entry.module), [".missing"]);
  assert.deepEqual(filterRelativeImports(unresolved, "..outside").map((entry) => entry.path), ["pkg/api/routes.py"]);
  assert.deepEqual(filterRelativeImports(unresolved, "OUTSIDE_REPOSITORY").map((entry) => entry.line), [12]);
  assert.deepEqual(filterRelativeImports(unresolved, "app/second").map((entry) => entry.path), ["src/app/mod.py"]);
});

test("no match leaves the list empty", () => {
  assert.deepEqual(filterRelativeImports(unresolved, "missing-target"), []);
});
