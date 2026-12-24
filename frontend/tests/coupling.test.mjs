import assert from "node:assert/strict";
import test from "node:test";

import { filterCouplingModules } from "../src/lib/coupling.mts";

const modules = [
  {
    module: "web", files: 2, afferent: 0, efferent: 2, instability: 1.0,
    imports: ["api", "core"], imported_by: [],
  },
  {
    module: "api", files: 2, afferent: 1, efferent: 1, instability: 0.5,
    imports: ["core"], imported_by: ["web"],
  },
  {
    module: "core", files: 2, afferent: 2, efferent: 0, instability: 0.0,
    imports: [], imported_by: ["api", "web"],
  },
  {
    module: "tools", files: 1, afferent: 0, efferent: 0, instability: 0.0,
    imports: [], imported_by: [],
  },
];

test("blank query and zero minimum returns a shallow copy", () => {
  const filtered = filterCouplingModules(modules, " ", 0);
  assert.deepEqual(filtered, modules);
  assert.notEqual(filtered, modules);
});

test("filter matches module names and both dependency directions", () => {
  assert.deepEqual(filterCouplingModules(modules, "web", 0).map((entry) => entry.module), ["web", "api", "core"]);
  assert.deepEqual(filterCouplingModules(modules, "core", 0).map((entry) => entry.module), ["web", "api", "core"]);
  assert.deepEqual(filterCouplingModules(modules, "api", 0).map((entry) => entry.module), ["web", "api", "core"]);
  assert.deepEqual(filterCouplingModules(modules, "tools", 0).map((entry) => entry.module), ["tools"]);
});

test("minimum instability and query apply together", () => {
  assert.deepEqual(filterCouplingModules(modules, "", 0.5).map((entry) => entry.module), ["web", "api"]);
  assert.deepEqual(filterCouplingModules(modules, "core", 0.8).map((entry) => entry.module), ["web"]);
  assert.deepEqual(filterCouplingModules(modules, "missing", 0), []);
});
