import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { getCoupling } from "../lib/api";
import type { CouplingResponse } from "../lib/api";
import { filterCouplingModules } from "../lib/coupling.mts";

export default function CouplingView() {
  const { id } = useParams<{ id: string }>();
  const [report, setReport] = useState<CouplingResponse | null>(null);
  const [error, setError] = useState("");
  const [query, setQuery] = useState("");
  const [minimum, setMinimum] = useState(0);

  useEffect(() => {
    if (!id) return;
    let cancelled = false;
    setReport(null);
    setError("");
    getCoupling(id).then((result) => {
      if (cancelled) return;
      if (!result || result.error) setError(result?.error ?? "failed to load coupling report");
      else setReport(result);
    });
    return () => {
      cancelled = true;
    };
  }, [id]);

  const visible = report ? filterCouplingModules(report.modules, query, minimum) : [];

  return (
    <div className="flex min-h-screen flex-col bg-white">
      <div className="flex flex-wrap items-center gap-4 border-b border-slate-200 px-6 py-3">
        <Link to={`/project/${id}`} className="text-sm text-slate-500 hover:text-slate-700">← wiki</Link>
        <Link to={`/project/${id}/complexity`} className="text-sm text-slate-500 hover:text-slate-700">complexity</Link>
        <Link to={`/project/${id}/duplicates`} className="text-sm text-slate-500 hover:text-slate-700">duplicates</Link>
        <span className="text-sm font-medium text-slate-800">Module Coupling</span>
        {report && (
          <span className="text-xs text-slate-400">
            {report.root} · {report.counts.modules} modules · {report.counts.files} files ·{" "}
            {report.counts.inter_module_edges} inter-module edges
          </span>
        )}
      </div>

      <div className="flex-1 overflow-auto px-6 py-4">
        <div className="mb-4 flex flex-wrap items-center gap-3">
          <label className="text-xs text-slate-500" htmlFor="coupling-filter">Filter modules</label>
          <input
            id="coupling-filter"
            aria-label="Filter modules"
            value={query}
            onChange={(event) => setQuery(event.target.value)}
            placeholder="module or dependency name..."
            className="w-72 rounded-md border border-slate-300 px-3 py-1.5 font-mono text-sm outline-none focus:border-blue-500"
          />
          <label className="text-xs text-slate-500" htmlFor="coupling-minimum">Min instability</label>
          <input
            id="coupling-minimum"
            aria-label="Minimum instability"
            type="number"
            min={0}
            max={1}
            step={0.05}
            value={minimum}
            onChange={(event) => setMinimum(Math.min(1, Math.max(0, Number(event.target.value) || 0)))}
            className="w-24 rounded-md border border-slate-300 px-2 py-1.5 text-sm outline-none focus:border-blue-500"
          />
          <span className="text-xs text-slate-400">{visible.length} matching modules</span>
        </div>

        {error ? (
          <p className="text-sm text-red-600">{error}</p>
        ) : !report ? (
          <p className="animate-pulse text-sm text-slate-400">Calculating module coupling...</p>
        ) : report.modules.length === 0 ? (
          <p className="text-sm text-slate-500">No modules in the scanned import graph.</p>
        ) : visible.length === 0 ? (
          <p className="text-sm text-slate-500">No modules match these filters.</p>
        ) : (
          <div className="overflow-x-auto rounded-lg border border-slate-200">
            <table className="min-w-full divide-y divide-slate-200 text-left">
              <thead className="bg-slate-50 text-xs font-semibold uppercase tracking-wider text-slate-400">
                <tr>
                  <th className="px-4 py-2.5">Module</th>
                  <th className="px-4 py-2.5 text-right">Files</th>
                  <th className="px-4 py-2.5 text-right">Ca</th>
                  <th className="px-4 py-2.5 text-right">Ce</th>
                  <th className="px-4 py-2.5 text-right">Instability</th>
                  <th className="px-4 py-2.5">Imports</th>
                  <th className="px-4 py-2.5">Imported by</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {visible.map((entry) => (
                  <tr key={entry.module} className="align-top hover:bg-slate-50">
                    <td className="px-4 py-2.5">
                      <button
                        type="button"
                        onClick={() => setQuery(entry.module)}
                        className="font-mono text-xs font-medium text-slate-700 hover:text-blue-600"
                      >
                        {entry.module}
                      </button>
                    </td>
                    <td className="px-4 py-2.5 text-right font-mono text-xs text-slate-500">{entry.files}</td>
                    <td className="px-4 py-2.5 text-right font-mono text-sm text-slate-700">{entry.afferent}</td>
                    <td className="px-4 py-2.5 text-right font-mono text-sm text-slate-700">{entry.efferent}</td>
                    <td className="px-4 py-2.5 text-right font-mono text-sm font-semibold text-slate-700">
                      {entry.instability.toFixed(4)}
                    </td>
                    <td className="px-4 py-2.5">
                      {entry.imports.length === 0 ? (
                        <span className="font-mono text-xs text-slate-400">none</span>
                      ) : (
                        <div className="flex flex-wrap gap-1">
                          {entry.imports.map((name) => (
                            <button
                              key={name}
                              type="button"
                              onClick={() => setQuery(name)}
                              className="rounded border border-slate-200 bg-slate-50 px-1.5 py-0.5 font-mono text-xs text-slate-600 hover:border-blue-300 hover:text-blue-600"
                            >
                              {name}
                            </button>
                          ))}
                        </div>
                      )}
                    </td>
                    <td className="px-4 py-2.5">
                      {entry.imported_by.length === 0 ? (
                        <span className="font-mono text-xs text-slate-400">none</span>
                      ) : (
                        <div className="flex flex-wrap gap-1">
                          {entry.imported_by.map((name) => (
                            <button
                              key={name}
                              type="button"
                              onClick={() => setQuery(name)}
                              className="rounded border border-slate-200 bg-slate-50 px-1.5 py-0.5 font-mono text-xs text-slate-600 hover:border-blue-300 hover:text-blue-600"
                            >
                              {name}
                            </button>
                          ))}
                        </div>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}

        <p className="mt-4 text-xs text-slate-400">
          Ca counts distinct other modules importing this module, Ce counts modules it imports, and
          instability is Ce / (Ca + Ce). Only resolved static import edges count; a lower value sits
          closer to a stable core.
        </p>
      </div>
    </div>
  );
}
