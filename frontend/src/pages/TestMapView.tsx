import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { getTestMap } from "../lib/api";
import type { TestMapResponse } from "../lib/api";
import { filterTestMap } from "../lib/testmap.mts";

function FileLink({ projectId, path }: { projectId?: string; path: string }) {
  if (!projectId) {
    return <span className="break-all font-mono text-xs text-slate-700">{path}</span>;
  }
  return (
    <Link
      to={`/project/${projectId}/file/${path}`}
      className="break-all font-mono text-xs text-slate-700 hover:text-blue-600"
    >
      {path}
    </Link>
  );
}

export default function TestMapView() {
  const { id } = useParams<{ id: string }>();
  const [report, setReport] = useState<TestMapResponse | null>(null);
  const [error, setError] = useState("");
  const [query, setQuery] = useState("");

  useEffect(() => {
    if (!id) return;
    let cancelled = false;
    setReport(null);
    setError("");
    getTestMap(id).then((result) => {
      if (cancelled) return;
      if (!result || result.error) setError(result?.error ?? "failed to load test map");
      else setReport(result);
    });
    return () => {
      cancelled = true;
    };
  }, [id]);

  const filtered = report ? filterTestMap(report, query) : null;
  const hasVisible =
    !!filtered &&
    (filtered.sources.length > 0 ||
      filtered.untested_sources.length > 0 ||
      filtered.unreferencing_tests.length > 0);

  return (
    <div className="flex min-h-screen flex-col bg-white">
      <div className="flex flex-wrap items-center gap-4 border-b border-slate-200 px-6 py-3">
        <Link to={`/project/${id}`} className="text-sm text-slate-500 hover:text-slate-700">
          ← wiki
        </Link>
        <Link to={`/project/${id}/affected-tests`} className="text-sm text-slate-500 hover:text-slate-700">
          affected tests
        </Link>
        <Link to={`/project/${id}/cycles`} className="text-sm text-slate-500 hover:text-slate-700">
          import cycles
        </Link>
        <span className="text-sm font-medium text-slate-800">Test Map</span>
        {report && (
          <span className="text-xs text-slate-400">
            {report.root} · {report.counts.test_files} test files reach {report.counts.reached_sources}{" "}
            source files · {report.counts.untested_sources} untested ·{" "}
            {report.counts.unreferencing_tests} unreferencing tests
          </span>
        )}
      </div>

      <div className="flex-1 overflow-auto px-6 py-4">
        <div className="mb-4 flex flex-wrap items-center gap-3">
          <label className="text-xs text-slate-500" htmlFor="testmap-filter">
            Filter files or symbols
          </label>
          <input
            id="testmap-filter"
            aria-label="Filter test map"
            value={query}
            onChange={(event) => setQuery(event.target.value)}
            placeholder="tests/test_core.py, answer..."
            className="w-72 rounded-md border border-slate-300 px-3 py-1.5 font-mono text-sm outline-none focus:border-blue-500"
          />
          <span className="text-xs text-slate-400">
            Reach means a test imports the file; dynamic loading is not chased.
          </span>
        </div>

        {error ? (
          <p className="text-sm text-red-600">{error}</p>
        ) : !report || !filtered ? (
          <p className="animate-pulse text-sm text-slate-400">Mapping test imports...</p>
        ) : !hasVisible ? (
          <p className="text-sm text-slate-500">No files match this filter.</p>
        ) : (
          <div className="space-y-6">
            <section>
              <h2 className="mb-2 text-sm font-semibold text-slate-800">
                Source files with direct test imports ({filtered.sources.length})
              </h2>
              {filtered.sources.length === 0 ? (
                <p className="text-sm text-slate-500">
                  {query.trim() ? "No matching source-to-test links." : "No test file imports a product source file."}
                </p>
              ) : (
                <div className="space-y-3">
                  {filtered.sources.map((source) => (
                    <div key={source.path} className="rounded-lg border border-slate-200 px-4 py-3">
                      <FileLink projectId={id} path={source.path} />
                      <ul className="mt-2 space-y-1.5">
                        {source.tests.map((test) => (
                          <li key={test.path} className="flex flex-wrap items-center gap-2">
                            <FileLink projectId={id} path={test.path} />
                            {test.symbols.length > 0 && (
                              <span className="flex flex-wrap gap-1">
                                {test.symbols.map((symbol) => (
                                  <code
                                    key={symbol}
                                    className="rounded bg-slate-100 px-1.5 py-0.5 text-[11px] text-slate-700"
                                  >
                                    {symbol}
                                  </code>
                                ))}
                              </span>
                            )}
                          </li>
                        ))}
                      </ul>
                    </div>
                  ))}
                </div>
              )}
            </section>

            <section>
              <h2 className="mb-2 text-sm font-semibold text-slate-800">
                Sources no test file imports ({filtered.untested_sources.length})
              </h2>
              {filtered.untested_sources.length === 0 ? (
                <p className="text-sm text-slate-500">
                  {query.trim() ? "No matching untested sources." : "Every tracked source file has a direct test import."}
                </p>
              ) : (
                <ul className="space-y-1 rounded-lg border border-slate-200 px-4 py-3">
                  {filtered.untested_sources.map((path) => (
                    <li key={path}>
                      <FileLink projectId={id} path={path} />
                    </li>
                  ))}
                </ul>
              )}
            </section>

            <section>
              <h2 className="mb-2 text-sm font-semibold text-slate-800">
                Tests with no product imports ({filtered.unreferencing_tests.length})
              </h2>
              {filtered.unreferencing_tests.length === 0 ? (
                <p className="text-sm text-slate-500">
                  {query.trim() ? "No matching unreferencing tests." : "Every test file imports at least one product source file."}
                </p>
              ) : (
                <ul className="space-y-1 rounded-lg border border-slate-200 px-4 py-3">
                  {filtered.unreferencing_tests.map((path) => (
                    <li key={path}>
                      <FileLink projectId={id} path={path} />
                    </li>
                  ))}
                </ul>
              )}
            </section>
          </div>
        )}

        <p className="mt-4 text-xs text-slate-400">
          Deterministic Python and JS/TS import reach only. Fixture helpers, dynamic imports and test-runner
          discovery are outside the graph, so "untested" is where to look, not a coverage claim.
        </p>
      </div>
    </div>
  );
}
