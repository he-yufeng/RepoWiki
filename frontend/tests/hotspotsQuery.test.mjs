import assert from "node:assert/strict";
import test from "node:test";

import { hotspotsQuery } from "../src/lib/hotspots.mts";

test("default hotspot query is empty", () => {
  assert.equal(hotspotsQuery({}), "");
});

test("window, limit and GitHub history map to API query fields", () => {
  assert.equal(
    hotspotsQuery({ limit: 20, since: "30d", githubHistory: true }),
    "?limit=20&since=30d&github_history=true",
  );
});

test("absent values are omitted instead of sent as nulls", () => {
  assert.equal(hotspotsQuery({ limit: 5, since: "", githubHistory: false }), "?limit=5");
});
