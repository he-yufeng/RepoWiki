import assert from "node:assert/strict";
import test from "node:test";

import { cardsQuery } from "../src/lib/cards.mts";

test("default cards query is empty", () => {
  assert.equal(cardsQuery({}), "");
});

test("GitHub history maps to the API query field", () => {
  assert.equal(cardsQuery({ githubHistory: true }), "?github_history=true");
});

test("absent GitHub history is omitted", () => {
  assert.equal(cardsQuery({ githubHistory: false }), "");
});
