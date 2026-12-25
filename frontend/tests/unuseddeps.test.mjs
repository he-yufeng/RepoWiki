import assert from "node:assert/strict";
import test from "node:test";

import { filterUnusedDeps } from "../src/lib/unuseddeps.mts";

const entries = [
  { name: "requests", manifest: "requirements.txt", group: "runtime", requirement: "requests>=2.0" },
  { name: "jest", manifest: "frontend/package.json", group: "devDependencies", requirement: "^29.0.0" },
  { name: "pydantic", manifest: "pyproject.toml", group: "optional:web", requirement: "pydantic>=2" },
];

test("blank query returns a shallow copy of every entry", () => {
  const filtered = filterUnusedDeps(entries, "   ");
  assert.deepEqual(filtered, entries);
  assert.notEqual(filtered, entries);
});

test("filter matches name, manifest, group and requirement case-insensitively", () => {
  assert.deepEqual(filterUnusedDeps(entries, "REQUESTS").map((entry) => entry.name), ["requests"]);
  assert.deepEqual(filterUnusedDeps(entries, "PACKAGE.JSON").map((entry) => entry.name), ["jest"]);
  assert.deepEqual(filterUnusedDeps(entries, "devdependencies").map((entry) => entry.name), ["jest"]);
  assert.deepEqual(filterUnusedDeps(entries, "PYDANTIC>=2").map((entry) => entry.name), ["pydantic"]);
});

test("no match leaves the list empty", () => {
  assert.deepEqual(filterUnusedDeps(entries, "missing"), []);
});
