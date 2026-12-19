import assert from "node:assert/strict";
import test from "node:test";

import { affectedTestsPayload, splitAffectedFiles } from "../src/lib/affectedTests.mts";

test("splitAffectedFiles trims, dedupes and accepts commas or newlines", () => {
  assert.deepEqual(
    splitAffectedFiles(" src/a.py,\n./src/b.py\n\nsrc/a.py "),
    ["src/a.py", "./src/b.py"],
  );
});

test("files mode sends files, optional depth and explain", () => {
  assert.deepEqual(
    affectedTestsPayload({
      mode: "files",
      filesText: "src/a.py\nsrc/b.py",
      refspec: "HEAD",
      depth: "2",
      explain: true,
    }),
    { files: ["src/a.py", "src/b.py"], depth: 2, explain: true },
  );
});

test("diff mode sends refspec and omits invalid depth", () => {
  assert.deepEqual(
    affectedTestsPayload({
      mode: "diff",
      filesText: "ignored",
      refspec: " main...HEAD ",
      depth: "0",
      explain: false,
    }),
    { refspec: "main...HEAD", explain: false },
  );
});

test("empty input stays empty so the server can explain what is missing", () => {
  assert.deepEqual(
    affectedTestsPayload({
      mode: "files",
      filesText: " , \n ",
      refspec: "",
      depth: "",
      explain: false,
    }),
    { explain: false },
  );
});
