import assert from "node:assert/strict";
import test from "node:test";

import { filterDuplicateGroups } from "../src/lib/duplicates.mts";

const groups = [
  {
    fingerprint: "abc123def456", lines: 8,
    occurrences: [
      { path: "pkg/first.py", name: "normalize", qualified_name: "normalize", signature: "def normalize(value)" },
      { path: "pkg/second.py", name: "clean", qualified_name: "clean", signature: "def clean(value)" },
    ],
  },
  {
    fingerprint: "789abc123def", lines: 3,
    occurrences: [
      { path: "pkg/a.py", name: "short", qualified_name: "short", signature: "def short()" },
      { path: "pkg/b.py", name: "brief", qualified_name: "brief", signature: "def brief()" },
    ],
  },
];

test("blank query and minimum one returns a shallow copy", () => {
  const filtered = filterDuplicateGroups(groups, " ", 1);
  assert.deepEqual(filtered, groups);
  assert.notEqual(filtered, groups);
});

test("filter matches fingerprints, paths, names and signatures", () => {
  assert.deepEqual(filterDuplicateGroups(groups, "456", 1).map((group) => group.fingerprint), ["abc123def456"]);
  assert.deepEqual(filterDuplicateGroups(groups, "second.py", 1).map((group) => group.fingerprint), ["abc123def456"]);
  assert.deepEqual(filterDuplicateGroups(groups, "def brief()", 1).map((group) => group.fingerprint), ["789abc123def"]);
});

test("minimum lines and query apply together", () => {
  assert.deepEqual(filterDuplicateGroups(groups, "pkg/", 5).map((group) => group.fingerprint), ["abc123def456"]);
  assert.deepEqual(filterDuplicateGroups(groups, "nothing", 1), []);
});
