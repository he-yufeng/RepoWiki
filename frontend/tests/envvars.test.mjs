import assert from "node:assert/strict";
import test from "node:test";

import { filterEnvVars } from "../src/lib/envvars.mts";

const entries = [
  {
    name: "OPENAI_API_KEY",
    files: ["src/config.py"],
    usages: [{ path: "src/config.py", line: 4, language: "python", source: 'os.getenv("OPENAI_API_KEY")' }],
  },
  {
    name: "DATABASE_URL",
    files: ["web/server.ts"],
    usages: [{ path: "web/server.ts", line: 9, language: "typescript", source: "process.env.DATABASE_URL" }],
  },
];

test("blank query returns a shallow copy of every variable", () => {
  const filtered = filterEnvVars(entries, "   ");
  assert.deepEqual(filtered, entries);
  assert.notEqual(filtered, entries);
});

test("filter matches variable, file, language and source case-insensitively", () => {
  assert.deepEqual(filterEnvVars(entries, "openai").map((entry) => entry.name), ["OPENAI_API_KEY"]);
  assert.deepEqual(filterEnvVars(entries, "WEB/SERVER").map((entry) => entry.name), ["DATABASE_URL"]);
  assert.deepEqual(filterEnvVars(entries, "TYPESCRIPT").map((entry) => entry.name), ["DATABASE_URL"]);
  assert.deepEqual(filterEnvVars(entries, "OS.GETENV").map((entry) => entry.name), ["OPENAI_API_KEY"]);
});

test("no match leaves the list empty", () => {
  assert.deepEqual(filterEnvVars(entries, "missing"), []);
});
