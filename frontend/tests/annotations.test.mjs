import assert from "node:assert/strict";
import test from "node:test";

import { filterMissingAnnotations, formatCoveragePercent } from "../src/lib/annotations.mts";

const entries = [
  {
    path: "pkg/models.py",
    kind: "method",
    name: "Item._hidden",
    line: 6,
    missing_parameters: ["value"],
    missing_return: true,
  },
  {
    path: "pkg/models.py",
    kind: "function",
    name: "fetch",
    line: 17,
    missing_parameters: ["kwargs"],
    missing_return: false,
  },
  {
    path: "pkg/api.py",
    kind: "method",
    name: "Client.run",
    line: 9,
    missing_parameters: [],
    missing_return: true,
  },
];

test("blank query and all kinds returns a shallow copy", () => {
  const filtered = filterMissingAnnotations(entries, " ", "all");
  assert.deepEqual(filtered, entries);
  assert.notEqual(filtered, entries);
});

test("query matches path, name, kind and missing parameter names without case sensitivity", () => {
  assert.deepEqual(filterMissingAnnotations(entries, "FETCH").map((entry) => entry.name), ["fetch"]);
  assert.deepEqual(filterMissingAnnotations(entries, "models.py").map((entry) => entry.kind), ["method", "function"]);
  assert.deepEqual(filterMissingAnnotations(entries, "kwargs").map((entry) => entry.name), ["fetch"]);
  assert.deepEqual(filterMissingAnnotations(entries, "method").map((entry) => entry.name), ["Item._hidden", "Client.run"]);
});

test("kind and query apply together", () => {
  assert.deepEqual(filterMissingAnnotations(entries, "pkg/", "function").map((entry) => entry.name), ["fetch"]);
  assert.deepEqual(filterMissingAnnotations(entries, "fetch", "method"), []);
});

test("coverage percentages render with one decimal place", () => {
  assert.equal(formatCoveragePercent(13 / 20), "65.0%");
  assert.equal(formatCoveragePercent(1), "100.0%");
  assert.equal(formatCoveragePercent(0), "0.0%");
  assert.equal(formatCoveragePercent(Number.NaN), "0.0%");
});
