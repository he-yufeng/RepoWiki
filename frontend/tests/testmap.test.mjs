import assert from "node:assert/strict";
import test from "node:test";

import { filterTestMap } from "../src/lib/testmap.mts";

const report = {
  root: "demo",
  sources: [
    {
      path: "core/engine.py",
      tests: [
        { path: "tests/test_engine.py", symbols: ["run", "Engine"] },
        { path: "tests/test_store.py", symbols: ["save"] },
      ],
    },
    {
      path: "core/store.py",
      tests: [{ path: "tests/test_store.py", symbols: ["save"] }],
    },
  ],
  untested_sources: ["notes/orphan.py", "core/models.py"],
  unreferencing_tests: ["tests/test_fixture_helpers.py"],
  counts: {
    test_files: 3,
    reached_sources: 2,
    untested_sources: 2,
    unreferencing_tests: 1,
  },
};

test("blank query returns a copy with every section unchanged", () => {
  const filtered = filterTestMap(report, "   ");
  assert.deepEqual(filtered, {
    sources: report.sources,
    untested_sources: report.untested_sources,
    unreferencing_tests: report.unreferencing_tests,
  });
  assert.notEqual(filtered.sources, report.sources);
  assert.notEqual(filtered.sources[0], report.sources[0]);
});

test("source path match keeps all of that source's tests", () => {
  const filtered = filterTestMap(report, "ENGINE.PY");
  assert.deepEqual(filtered.sources.map((source) => source.path), ["core/engine.py"]);
  assert.equal(filtered.sources[0].tests.length, 2);
  assert.deepEqual(filtered.untested_sources, []);
  assert.deepEqual(filtered.unreferencing_tests, []);
});

test("test path, symbol and gap matches filter the relevant sections", () => {
  const bySymbol = filterTestMap(report, "save");
  assert.deepEqual(bySymbol.sources.map((source) => source.path), ["core/engine.py", "core/store.py"]);
  assert.deepEqual(bySymbol.sources[0].tests, [{ path: "tests/test_store.py", symbols: ["save"] }]);

  const gaps = filterTestMap(report, "ORPHAN");
  assert.deepEqual(gaps.sources, []);
  assert.deepEqual(gaps.untested_sources, ["notes/orphan.py"]);
  assert.deepEqual(gaps.unreferencing_tests, []);
});

test("no match leaves every section empty", () => {
  assert.deepEqual(filterTestMap(report, "missing"), {
    sources: [],
    untested_sources: [],
    unreferencing_tests: [],
  });
});
