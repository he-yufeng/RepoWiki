import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { getImportCycles } from "../lib/api";
import type { ImportCyclesResponse } from "../lib/api";
import { cyclesSummary, filterCycles } from "../lib/cycles.mts";

function countLabel(count: number, noun: string): string {
  return `${count} ${noun}${count === 1 ? "" : "s"}`;
}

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

export default function CyclesView() {
  const { id } = useParams<{ id: string }>();
  const [report, setReport] = useState<ImportCyclesResponse | null>(null);
  const [error, setError] = useState("");
  const [query, setQuery] = useState("");

  useEffect(() => {
    if (!id) return;
    let cancelled = false;
    setReport(null);
    setError("");
    getImportCycles(id).then((result) => {
      if (cancelled) return;
      if (!result || result.error) setError(result?.error ?? "failed to load import cycles");
      else setReport(result);
    });
    return () => {
      cancelled = true;
    };
  }, [id]);

  const summary = report ? cyclesSummary(report.cycles) : null;
  const visible = report ? filterCycles(report.cycles, query) : [];

  return (
    <div className="flex min-h-screen flex-col bg-white">
      <div className="flex flex-wrap items-center gap-4 border-b border-slate-200 px-6 py-3">
        <Link to={`/project/${id}`} className="text-sm text-slate-500 hover:text-slate-700">
          ← wiki
        </Link>
        <Link to={`/project/${id}/map`} className="text-sm text-slate-500 hover:text-slate-700">
          repo map
        </Link>
        <Link to={`/project/${id}/dataflow`} className="text-sm text-slate-500 hover:text-slate-700">
          data flow
        </Link>
        <span className="text-sm font-medium text-slate-800">Import Cycles</span>
        {report && summary && (
          <span className="text-xs text-slate-400">
            {report.root} · {countLabel(summary.groups, "group")} · {countLabel(summary.files, "file")}
            {summary.largest > 0 ? ` · largest group ${summary.largest} files` : ""}
          </span>
        )}
      </div>

      <div className="flex-1 overflow-auto px-6 py-4">
        <div className="mb-4 flex flex-wrap items-center gap-3">
          <label className="text-xs text-slate-500" htmlFor="cycles-filter">
            Filter cycle files
          </label>
          <input
            id="cycles-filter"
            aria-label="Filter import cycles"
            value={query}
            onChange={(event) => setQuery(event.target.value)}
            placeholder="src/pkg, loader.py..."
            className="w-72 rounded-md border border-slate-300 px-3 py-1.5 font-mono text-sm outline-none focus:border-blue-500"
          />
          <span className="text-xs text-slate-400">
            Each witness is one closed path with real import edges.
          </span>
        </div>

        {error ? (
          <p className="text-sm text-red-600">{error}</p>
        ) : !report ? (
          <p className="animate-pulse text-sm text-slate-400">Finding circular imports...</p>
        ) : report.cycles.length === 0 ? (
          <p className="text-sm text-slate-500">No circular imports found in the scanned import graph.</p>
        ) : visible.length === 0 ? (
          <p className="text-sm text-slate-500">No cycles match this filter.</p>
        ) : (
          <div className="space-y-4">
            {visible.map((entry, index) => (
              <section key={entry.files.join("\n")} className="rounded-lg border border-slate-200">
                <div className="flex flex-wrap items-baseline gap-2 border-b border-slate-100 px-4 py-2.5">
                  <h2 className="text-sm font-semibold text-slate-800">Cycle {index + 1}</h2>
                  <span className="text-xs text-slate-400">{countLabel(entry.files.length, "file")}</span>
                </div>
                <div className="grid gap-4 px-4 py-3 md:grid-cols-2">
                  <div>
                    <h3 className="mb-1.5 text-xs font-semibold uppercase tracking-wider text-slate-400">
                      Files in group
                    </h3>
                    <ul className="space-y-1">
                      {entry.files.map((path) => (
                        <li key={path}>
                          <FileLink projectId={id} path={path} />
                        </li>
                      ))}
                    </ul>
                  </div>
                  <div>
                    <h3 className="mb-1.5 text-xs font-semibold uppercase tracking-wider text-slate-400">
                      Closed path
                    </h3>
                    <div className="flex flex-wrap items-center gap-1.5">
                      {entry.witness.map((path, step) => (
                        <span key={`${step}-${path}`} className="flex items-center gap-1.5">
                          {step > 0 && <span className="text-xs text-slate-400">-&gt;</span>}
                          <FileLink projectId={id} path={path} />
                        </span>
                      ))}
                    </div>
                  </div>
                </div>
              </section>
            ))}
          </div>
        )}

        <p className="mt-4 text-xs text-slate-400">
          Static Python import graph only. Each group is a strongly connected component that can reach
          every file in it, and the closed path is one real loop, not every possible loop. Dynamic or
          unresolved imports are outside the graph.
        </p>
      </div>
    </div>
  );
}
