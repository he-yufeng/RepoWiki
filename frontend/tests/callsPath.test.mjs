import assert from "node:assert/strict";
import test from "node:test";

import { callsPath } from "../src/lib/navigation.mts";

test("qualified call node is encoded exactly once", () => {
  assert.equal(
    callsPath("p1", "alpha/core.py:Class.method"),
    "/project/p1/calls?symbol=alpha%2Fcore.py%3AClass.method",
  );
});

test("spaces, unicode and project ids stay inside their respective route fields", () => {
  assert.equal(
    callsPath("demo project", "模块/运行.py:run all"),
    "/project/demo%20project/calls?symbol=%E6%A8%A1%E5%9D%97%2F%E8%BF%90%E8%A1%8C.py%3Arun%20all",
  );
});

test("an already qualified Windows path uses the supplied separators without another route", () => {
  assert.equal(
    callsPath("p1", "alpha\\core.py:caller"),
    "/project/p1/calls?symbol=alpha%5Ccore.py%3Acaller",
  );
});
