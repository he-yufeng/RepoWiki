import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { getCallCycles } from "../lib/api";
import type { CallCyclesResponse } from "../lib/api";
import { filterCallCycles } from "../lib/callCycles.mts";
import { callsPath } from "../lib/navigation.mts";

function countLabel(count: number, noun: string): string {
  return `${count} ${noun}${count === 1 ? "" : "s"}`;
}

function CallNode({ projectId, node }: { projectId?: string; node: string }) {
  if (!projectId) {
    return <span className="break-all font-mono text-xs text-slate-700">{node}</span>;
  }
  return (
    <Link to={callsPath(projectId, node)} className="break-all font-mono text-xs text-slate-700 hover:text-blue-600">
      {node}
    </Link>
  );
}

export default function CallCyclesView() {
  const { id } = useParams<{ id: string }>();
  const [report, setReport] = useState<CallCyclesResponse | null>(null);
  const [error, setError] = useState("");
  const [query, setQuery] = useState("");

  useEffect(() => {
    if (!id) return;
    let cancelled = false;
    setReport(null);
    setError("");
    getCallCycles(id).then((result) => {
      if (cancelled) return;
      if (!result || result.error) setError(result?.error ?? "failed to load call cycles");
      else setReport(result);
    });
    return () => {
      cancelled = true;
    };
  }, [id]);

  const visible = report ? filterCallCycles(report.cycles, query) : [];

  return (
    <div className="flex min-h-screen flex-col bg-white">
      <div className="flex flex-wrap items-center gap-4 border-b border-slate-200 px-6 py-3">
        <Link to={`/project/${id}`} className="text-sm text-slate-500 hover:text-slate-700">← wiki</Link>
        <Link to={`/project/${id}/cycles`} className="text-sm text-slate-500 hover:text-slate-700">import cycles</Link>
        <Link to={`/project/${id}/symbols`} className="text-sm text-slate-500 hover:text-slate-700">symbols</Link>
        <span className="text-sm font-medium text-slate-800">Call cycles</span>
        {report && (
          <span className="text-xs text-slate-400">
            {report.root} · {countLabel(report.counts.cycles, "cycle")} across{" "}
            {report.counts.functions} functions in {report.counts.files_analyzed} files
          </span>
        )}
      </div>

      <div className="flex-1 overflow-auto px-6 py-4">
        <div className="mb-4 flex flex-wrap items-center gap-3">
          <label className="text-xs text-slate-500" htmlFor="call-cycles-filter">Filter call cycles</label>
          <input
            id="call-cycles-filter"
            aria-label="Filter call cycles"
            value={query}
            onChange={(event) => setQuery(event.target.value)}
            placeholder="app.py:first, recursive..."
            className="w-72 rounded-md border border-slate-300 px-3 py-1.5 font-mono text-sm outline-none focus:border-blue-500"
          />
          <span className="text-xs text-slate-400">Each witness is one closed path of static calls.</span>
        </div>

        {error ? (
          <p className="text-sm text-red-600">{error}</p>
        ) : !report ? (
          <p className="animate-pulse text-sm text-slate-400">Finding static call cycles...</p>
        ) : report.cycles.length === 0 ? (
          <p className="text-sm text-slate-500">No static call cycles found in the scanned Python call graph.</p>
        ) : visible.length === 0 ? (
          <p className="text-sm text-slate-500">No call cycles match this filter.</p>
        ) : (
          <div className="space-y-4">
            {visible.map((entry, index) => (
              <section key={entry.functions.join("\n")} className="rounded-lg border border-slate-200">
                <div className="flex flex-wrap items-baseline gap-2 border-b border-slate-100 px-4 py-2.5">
                  <h2 className="text-sm font-semibold text-slate-800">Cycle {index + 1}</h2>
                  <span className="text-xs text-slate-400">{countLabel(entry.functions.length, "function")}</span>
                </div>
                <div className="grid gap-4 px-4 py-3 md:grid-cols-2">
                  <div>
                    <h3 className="mb-1.5 text-xs font-semibold uppercase tracking-wider text-slate-400">Functions in group</h3>
                    <ul className="space-y-1">
                      {entry.functions.map((node) => (
                        <li key={node}><CallNode projectId={id} node={node} /></li>
                      ))}
                    </ul>
                  </div>
                  <div>
                    <h3 className="mb-1.5 text-xs font-semibold uppercase tracking-wider text-slate-400">Closed call path</h3>
                    <div className="flex flex-wrap items-center gap-1.5">
                      {entry.witness.map((node, step) => (
                        <span key={`${step}-${node}`} className="flex items-center gap-1.5">
                          {step > 0 && <span className="text-xs text-slate-400">-&gt;</span>}
                          <CallNode projectId={id} node={node} />
                        </span>
                      ))}
                    </div>
                  </div>
                </div>
              </section>
            ))}
          </div>
        )}

        {report && <p className="mt-4 text-xs text-slate-400">{report.notes}</p>}
      </div>
    </div>
  );
}
