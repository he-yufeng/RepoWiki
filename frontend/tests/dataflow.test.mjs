import assert from "node:assert/strict";
import test from "node:test";

import { dataflowSummary, filterDataflowClasses, nodeFile } from "../src/lib/dataflow.mts";

const classes = [
  {
    class: "models.py:Config",
    producers: ["app.py:load"],
    consumers: ["app.py:run"],
  },
  {
    class: "models.py:Token",
    producers: ["app.py:run"],
    consumers: [],
  },
];

test("filterDataflowClasses matches class, producer and consumer names case-insensitively", () => {
  assert.deepEqual(filterDataflowClasses(classes, "TOKEN").map((entry) => entry.class), ["models.py:Token"]);
  assert.deepEqual(filterDataflowClasses(classes, "LOAD").map((entry) => entry.class), ["models.py:Config"]);
  assert.deepEqual(filterDataflowClasses(classes, "app.py:run").map((entry) => entry.class), [
    "models.py:Config",
    "models.py:Token",
  ]);
});

test("filterDataflowClasses returns all for a blank query and none for no match", () => {
  assert.deepEqual(filterDataflowClasses(classes, "  "), classes);
  assert.deepEqual(filterDataflowClasses(classes, "missing"), []);
});

test("dataflowSummary counts classes and producer/consumer links", () => {
  assert.deepEqual(dataflowSummary(classes), { classes: 2, producers: 2, consumers: 1 });
  assert.deepEqual(dataflowSummary([]), { classes: 0, producers: 0, consumers: 0 });
});

test("nodeFile extracts the file prefix from node ids", () => {
  assert.equal(nodeFile("models.py:Config"), "models.py");
  assert.equal(nodeFile("app.py:Engine.run"), "app.py");
  assert.equal(nodeFile("plain"), "");
  assert.equal(nodeFile(":leading"), "");
});
