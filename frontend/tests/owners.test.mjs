import assert from "node:assert/strict";
import test from "node:test";

import { formatShare, ownersQuery } from "../src/lib/owners.mts";

test("default owners query is empty", () => {
  assert.equal(ownersQuery({}), "");
});

test("window, limit and per-file options map to API query fields", () => {
  assert.equal(
    ownersQuery({ limit: 10, perFile: 2, since: "90d" }),
    "?limit=10&per_file=2&since=90d",
  );
});

test("absent values are omitted instead of sent as nulls", () => {
  assert.equal(ownersQuery({ limit: 5, perFile: 3, since: "" }), "?limit=5&per_file=3");
});

test("owner shares render as percentages without pretending to be exact", () => {
  assert.equal(formatShare(1), "100%");
  assert.equal(formatShare(2 / 3), "66.7%");
  assert.equal(formatShare(0.125), "12.5%");
  assert.equal(formatShare(0), "0%");
  assert.equal(formatShare(Number.NaN), "0%");
});
