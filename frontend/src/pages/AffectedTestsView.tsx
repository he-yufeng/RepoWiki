import { useState } from "react";
import { Link, useParams } from "react-router-dom";
import { getAffectedTests } from "../lib/api";
import type { AffectedTestsResponse } from "../lib/api";
import { affectedTestsPayload } from "../lib/affectedTests.mts";

const CHANGE_STYLE: Record<string, string> = {
  M: "bg-amber-100 text-amber-700",
  A: "bg-green-100 text-green-700",
  D: "bg-red-100 text-red-700",
  R: "bg-blue-100 text-blue-700",
};

export default function AffectedTestsView() {
  const { id } = useParams<{ id: string }>();
  const [mode, setMode] = useState<"files" | "diff">("files");
  const [filesText, setFilesText] = useState("");
  const [refspec, setRefspec] = useState("HEAD");
  const [depth, setDepth] = useState("");
  const [explain, setExplain] = useState(false);
  const [report, setReport] = useState<AffectedTestsResponse | null>(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);

  const run = () => {
    if (!id) return;
    setLoading(true);
    setError("");
    const payload = affectedTestsPayload({ mode, filesText, refspec, depth, explain });
    getAffectedTests(id, payload).then((result) => {
      setLoading(false);
      if (!result || result.error) {
        setReport(null);
        setError(result?.error ?? "affected tests failed");
      } else {
        setReport(result);
      }
    });
  };

  return (
    <div className="min-h-screen bg-white flex flex-col">
      <div className="px-6 py-3 border-b border-slate-200 flex flex-wrap items-center gap-4">
        <Link to={`/project/${id}`} className="text-sm text-slate-500 hover:text-slate-700">
          ← wiki
        </Link>
        <Link to={`/project/${id}/diff`} className="text-sm text-slate-500 hover:text-slate-700">
          diff review
        </Link>
        <Link to={`/project/${id}/map`} className="text-sm text-slate-500 hover:text-slate-700">
          repo map
        </Link>
        <span className="text-sm font-medium text-slate-800">Affected Tests</span>
        {report && (
          <span className="text-xs text-slate-400">
            {report.changed.length} changed paths · {report.tests.length} tests to run
          </span>
        )}
      </div>

      <div className="px-6 py-3 border-b border-slate-100 space-y-3">
        <div className="flex flex-wrap items-center gap-3 text-sm">
          <label className="flex items-center gap-1.5">
            <input
              type="radio"
              name="affected-mode"
              checked={mode === "files"}
              onChange={() => setMode("files")}
            />
            Changed files
          </label>
          <label className="flex items-center gap-1.5">
            <input
              type="radio"
              name="affected-mode"
              checked={mode === "diff"}
              onChange={() => setMode("diff")}
            />
            Git refspec
          </label>
          <label className="ml-2 flex items-center gap-1.5 text-xs text-slate-500" htmlFor="affected-depth">
            Max hops
            <input
              id="affected-depth"
              value={depth}
              onChange={(event) => setDepth(event.target.value)}
              inputMode="numeric"
              placeholder="any"
              className="w-16 rounded-md border border-slate-300 px-2 py-1 text-sm text-slate-700 outline-none focus:border-blue-500"
            />
          </label>
          <label className="flex items-center gap-1.5 text-xs text-slate-500">
            <input
              type="checkbox"
              checked={explain}
              onChange={(event) => setExplain(event.target.checked)}
            />
            Explain witness paths
          </label>
        </div>

        {mode === "files" ? (
          <textarea
            aria-label="Changed files"
            value={filesText}
            onChange={(event) => setFilesText(event.target.value)}
            placeholder="src/pkg/module.py&#10;src/pkg/other.py"
            rows={3}
            className="w-full max-w-3xl rounded-md border border-slate-300 px-3 py-2 font-mono text-sm outline-none focus:border-blue-500"
          />
        ) : (
          <input
            aria-label="Git refspec"
            value={refspec}
            onChange={(event) => setRefspec(event.target.value)}
            onKeyDown={(event) => event.key === "Enter" && run()}
            placeholder="HEAD, HEAD~3, main...feature, a sha..."
            className="w-96 rounded-md border border-slate-300 px-3 py-1.5 font-mono text-sm outline-none focus:border-blue-500"
          />
        )}

        <button
          onClick={run}
          disabled={loading}
          className="px-3 py-1.5 bg-blue-600 text-white rounded-md text-sm font-medium hover:bg-blue-700 transition-colors disabled:opacity-50"
        >
          {loading ? "Tracing imports..." : "Find affected tests"}
        </button>
      </div>

      <div className="flex-1 overflow-auto px-6 py-4">
        {error ? (
          <p className="text-sm text-red-600 whitespace-pre-wrap">{error}</p>
        ) : !report ? (
          <p className="text-sm text-slate-500">
            Pick changed files or a refspec to see which test files reach them through static imports.
          </p>
        ) : report.changed.length === 0 && report.unindexed.length === 0 ? (
          <p className="text-sm text-slate-500">No changed paths.</p>
        ) : (
          <div className="space-y-5">
            {report.changed.map((entry) => (
              <section key={entry.path} className="rounded-lg border border-slate-200">
                <div className="flex flex-wrap items-center gap-2 border-b border-slate-100 px-4 py-2.5">
                  <span
                    className={`inline-block w-6 text-center text-xs font-semibold rounded px-1 py-0.5 ${CHANGE_STYLE[entry.change] ?? "bg-slate-100 text-slate-600"}`}
                  >
                    {entry.change}
                  </span>
                  {entry.change === "D" ? (
                    <span className="font-mono text-xs text-slate-400 line-through">{entry.path}</span>
                  ) : (
                    <Link
                      to={`/project/${id}/file/${entry.path}`}
                      className="font-mono text-xs text-slate-700 hover:text-blue-600"
                    >
                      {entry.path}
                    </Link>
                  )}
                  {entry.old_path && (
                    <span className="font-mono text-xs text-slate-400">(was {entry.old_path})</span>
                  )}
                </div>
                {entry.tests.length === 0 ? (
                  <p className="px-4 py-3 text-sm text-slate-500">
                    No indexed test imports this file.
                  </p>
                ) : (
                  <ul className="divide-y divide-slate-100">
                    {entry.tests.map((hit) => (
                      <li key={hit.path} className="px-4 py-2.5 text-sm">
                        <div className="flex items-center gap-3">
                          <span className="w-8 text-xs text-slate-400">{hit.hops} hop{hit.hops === 1 ? "" : "s"}</span>
                          <Link
                            to={`/project/${id}/file/${hit.path}`}
                            className="font-mono text-xs text-slate-700 hover:text-blue-600"
                          >
                            {hit.path}
                          </Link>
                        </div>
                        {hit.witness && hit.witness.length > 0 && (
                          <p className="mt-1 pl-11 font-mono text-xs text-slate-400">
                            via {hit.witness.join(" -> ")}
                          </p>
                        )}
                      </li>
                    ))}
                  </ul>
                )}
              </section>
            ))}

            {report.unindexed.length > 0 && (
              <section>
                <h2 className="mb-2 text-sm font-semibold text-slate-700">Not indexed</h2>
                <ul className="space-y-1 font-mono text-xs text-slate-500">
                  {report.unindexed.map((path) => (
                    <li key={path}>{path}</li>
                  ))}
                </ul>
              </section>
            )}

            {report.tests.length > 0 && (
              <section>
                <h2 className="mb-2 text-sm font-semibold text-slate-700">
                  Tests to run ({report.tests.length})
                </h2>
                <ul className="space-y-1 font-mono text-xs text-slate-600">
                  {report.tests.map((path) => (
                    <li key={path}>{path}</li>
                  ))}
                </ul>
              </section>
            )}

            <p className="text-xs text-slate-400">
              Static import reach only; dynamic imports, fixture auto-loading and untracked test runners are not included.
            </p>
          </div>
        )}
      </div>
    </div>
  );
}
