import assert from "node:assert/strict";
import test from "node:test";

import { basePath, filterInheritanceClasses } from "../src/lib/inheritance.mts";

const classes = [
  {
    path: "pkg/dog.py", name: "Dog", qualified_name: "Dog", line: 4,
    bases: ["Animal"], resolved_bases: ["pkg/base.py:Animal"], unresolved_bases: [],
  },
  {
    path: "pkg/platypus.py", name: "Platypus", qualified_name: "Platypus", line: 1,
    bases: ["UnknownBase"], resolved_bases: [], unresolved_bases: ["UnknownBase"],
  },
];

test("blank query returns a shallow copy of every class", () => {
  const filtered = filterInheritanceClasses(classes, "  ");
  assert.deepEqual(filtered, classes);
  assert.notEqual(filtered, classes);
});

test("filter matches path, name, qualified name and both base lists", () => {
  assert.deepEqual(filterInheritanceClasses(classes, "DOG.PY").map((entry) => entry.name), ["Dog"]);
  assert.deepEqual(filterInheritanceClasses(classes, "pkg/base.py:animal").map((entry) => entry.name), ["Dog"]);
  assert.deepEqual(filterInheritanceClasses(classes, "unknownbase").map((entry) => entry.name), ["Platypus"]);
});

test("no match leaves the list empty", () => {
  assert.deepEqual(filterInheritanceClasses(classes, "nothing"), []);
});

test("basePath splits the node id at the last colon", () => {
  assert.equal(basePath("pkg/base.py:Animal"), "pkg/base.py");
  assert.equal(basePath("weird:name.py:Outer.Inner"), "weird:name.py");
});
