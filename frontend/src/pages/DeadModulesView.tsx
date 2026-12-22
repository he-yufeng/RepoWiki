import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { getDeadModules } from "../lib/api";
import type { DeadModulesResponse } from "../lib/api";
import { filterDeadModules } from "../lib/deadmodules.mts";

function countLabel(count: number, noun: string): string {
  return `${count} ${noun}${count === 1 ? "" : "s"}`;
}

export default function DeadModulesView() {
  const { id } = useParams<{ id: string }>();
  const [report, setReport] = useState<DeadModulesResponse | null>(null);
  const [error, setError] = useState("");
  const [query, setQuery] = useState("");

  useEffect(() => {
    if (!id) return;
    let cancelled = false;
    setReport(null);
    setError("");
    getDeadModules(id).then((result) => {
      if (cancelled) return;
      if (!result || result.error) setError(result?.error ?? "failed to load dead module report");
      else setReport(result);
    });
    return () => {
      cancelled = true;
    };
  }, [id]);

  const visible = report ? filterDeadModules(report.candidates, query) : [];

  return (
    <div className="flex min-h-screen flex-col bg-white">
      <div className="flex flex-wrap items-center gap-4 border-b border-slate-200 px-6 py-3">
        <Link to={`/project/${id}`} className="text-sm text-slate-500 hover:text-slate-700">
          ← wiki
        </Link>
        <Link to={`/project/${id}/dead-code`} className="text-sm text-slate-500 hover:text-slate-700">
          dead code
        </Link>
        <Link to={`/project/${id}/unused-imports`} className="text-sm text-slate-500 hover:text-slate-700">
          unused imports
        </Link>
        <Link to={`/project/${id}/exports`} className="text-sm text-slate-500 hover:text-slate-700">
          export checks
        </Link>
        <span className="text-sm font-medium text-slate-800">Dead Modules</span>
        {report && (
          <span className="text-xs text-slate-400">
            {report.root} · {countLabel(report.counts.candidates, "candidate module")} ·{" "}
            {report.counts.python_files} Python files ({report.counts.initializers_skipped} initializers,{" "}
            {report.counts.tests_skipped} tests, {report.counts.entrypoints_skipped} entry points skipped)
          </span>
        )}
      </div>

      <div className="flex-1 overflow-auto px-6 py-4">
        <div className="mb-4 flex flex-wrap items-center gap-3">
          <label className="text-xs text-slate-500" htmlFor="deadmodules-filter">
            Filter modules
          </label>
          <input
            id="deadmodules-filter"
            aria-label="Filter dead modules"
            value={query}
            onChange={(event) => setQuery(event.target.value)}
            placeholder="src/pkg, legacy.py, plugin..."
            className="w-72 rounded-md border border-slate-300 px-3 py-1.5 font-mono text-sm outline-none focus:border-blue-500"
          />
          <span className="text-xs text-slate-400">
            Regular Python modules no other scanned file imports.
          </span>
        </div>

        {error ? (
          <p className="text-sm text-red-600">{error}</p>
        ) : !report ? (
          <p className="animate-pulse text-sm text-slate-400">Checking inbound imports...</p>
        ) : report.candidates.length === 0 ? (
          <p className="text-sm text-slate-500">
            No unimported regular Python modules found in this scan.
          </p>
        ) : visible.length === 0 ? (
          <p className="text-sm text-slate-500">No modules match this filter.</p>
        ) : (
          <div className="overflow-hidden rounded-lg border border-slate-200">
            <table className="min-w-full divide-y divide-slate-200 text-left">
              <thead className="bg-slate-50 text-xs font-semibold uppercase tracking-wider text-slate-400">
                <tr>
                  <th className="px-4 py-2.5">Module</th>
                  <th className="px-4 py-2.5">Inbound imports</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {visible.map((path) => (
                  <tr key={path} className="hover:bg-slate-50">
                    <td className="px-4 py-2.5">
                      <Link
                        to={`/project/${id}/file/${path}#L1-L1`}
                        className="break-all font-mono text-xs text-slate-700 hover:text-blue-600"
                      >
                        {path}
                      </Link>
                    </td>
                    <td className="px-4 py-2.5 text-xs text-slate-500">none</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}

        <p className="mt-4 text-xs text-slate-400">
          Static import edges only. Package initializers, tests and scanner-known entry points are
          skipped; dynamic loading, packaging entry points and plugin registration are not followed,
          so review each candidate before deleting it.
        </p>
      </div>
    </div>
  );
}
