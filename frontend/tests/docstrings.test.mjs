import assert from "node:assert/strict";
import test from "node:test";

import { filterMissingDocstrings, formatCoveragePercent } from "../src/lib/docstrings.mts";

const entries = [
  { path: "pkg/models.py", kind: "module", name: "pkg/models.py", line: 1 },
  { path: "pkg/models.py", kind: "function", name: "fetch", line: 18 },
  { path: "pkg/api.py", kind: "method", name: "Client.run", line: 9 },
];

test("blank query and all kinds returns a shallow copy", () => {
  const filtered = filterMissingDocstrings(entries, " ", "all");
  assert.deepEqual(filtered, entries);
  assert.notEqual(filtered, entries);
});

test("query matches path, name and kind without case sensitivity", () => {
  assert.deepEqual(filterMissingDocstrings(entries, "FETCH").map((entry) => entry.name), ["fetch"]);
  assert.deepEqual(filterMissingDocstrings(entries, "models.py").map((entry) => entry.kind), ["module", "function"]);
  assert.deepEqual(filterMissingDocstrings(entries, "method").map((entry) => entry.name), ["Client.run"]);
});

test("kind and query apply together", () => {
  assert.deepEqual(filterMissingDocstrings(entries, "pkg/", "module").map((entry) => entry.name), ["pkg/models.py"]);
  assert.deepEqual(filterMissingDocstrings(entries, "fetch", "method"), []);
});

test("coverage percentages render with one decimal place", () => {
  assert.equal(formatCoveragePercent(5 / 7), "71.4%");
  assert.equal(formatCoveragePercent(1), "100.0%");
  assert.equal(formatCoveragePercent(0), "0.0%");
  assert.equal(formatCoveragePercent(Number.NaN), "0.0%");
});
