import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { getRelativeImports } from "../lib/api";
import type { RelativeImportsResponse } from "../lib/api";
import { filterRelativeImports } from "../lib/relativeimports.mts";

function countLabel(count: number, noun: string): string {
  return `${count} ${noun}${count === 1 ? "" : "s"}`;
}

export default function RelativeImportsView() {
  const { id } = useParams<{ id: string }>();
  const [report, setReport] = useState<RelativeImportsResponse | null>(null);
  const [error, setError] = useState("");
  const [query, setQuery] = useState("");

  useEffect(() => {
    if (!id) return;
    let cancelled = false;
    setReport(null);
    setError("");
    getRelativeImports(id).then((result) => {
      if (cancelled) return;
      if (!result || result.error) setError(result?.error ?? "failed to load relative import report");
      else setReport(result);
    });
    return () => {
      cancelled = true;
    };
  }, [id]);

  const visible = report ? filterRelativeImports(report.unresolved, query) : [];

  return (
    <div className="flex min-h-screen flex-col bg-white">
      <div className="flex flex-wrap items-center gap-4 border-b border-slate-200 px-6 py-3">
        <Link to={`/project/${id}`} className="text-sm text-slate-500 hover:text-slate-700">
          ← wiki
        </Link>
        <Link to={`/project/${id}/dead-modules`} className="text-sm text-slate-500 hover:text-slate-700">
          dead modules
        </Link>
        <Link to={`/project/${id}/exports`} className="text-sm text-slate-500 hover:text-slate-700">
          export checks
        </Link>
        <span className="text-sm font-medium text-slate-800">Relative Imports</span>
        {report && (
          <span className="text-xs text-slate-400">
            {report.root} · {countLabel(report.unresolved.length, "unresolved target")} in{" "}
            {report.checked} checked
          </span>
        )}
      </div>

      <div className="flex-1 overflow-auto px-6 py-4">
        <div className="mb-4 flex flex-wrap items-center gap-3">
          <label className="text-xs text-slate-500" htmlFor="relativeimports-filter">
            Filter imports
          </label>
          <input
            id="relativeimports-filter"
            aria-label="Filter relative imports"
            value={query}
            onChange={(event) => setQuery(event.target.value)}
            placeholder="src/pkg, .missing, not_found..."
            className="w-72 rounded-md border border-slate-300 px-3 py-1.5 font-mono text-sm outline-none focus:border-blue-500"
          />
          <span className="text-xs text-slate-400">
            Explicit Python relative imports whose local module target is missing.
          </span>
        </div>

        {error ? (
          <p className="text-sm text-red-600">{error}</p>
        ) : !report ? (
          <p className="animate-pulse text-sm text-slate-400">Checking relative imports...</p>
        ) : report.unresolved.length === 0 ? (
          <p className="text-sm text-slate-500">
            No unresolved relative imports found in this scan.
          </p>
        ) : visible.length === 0 ? (
          <p className="text-sm text-slate-500">No relative imports match this filter.</p>
        ) : (
          <div className="overflow-hidden rounded-lg border border-slate-200">
            <table className="min-w-full divide-y divide-slate-200 text-left">
              <thead className="bg-slate-50 text-xs font-semibold uppercase tracking-wider text-slate-400">
                <tr>
                  <th className="px-4 py-2.5">File</th>
                  <th className="px-4 py-2.5">Line</th>
                  <th className="px-4 py-2.5">Import</th>
                  <th className="px-4 py-2.5">Target</th>
                  <th className="px-4 py-2.5">Reason</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {visible.map((entry) => (
                  <tr
                    key={`${entry.path}:${entry.line}:${entry.module}`}
                    className="hover:bg-slate-50"
                  >
                    <td className="px-4 py-2.5">
                      <Link
                        to={`/project/${id}/file/${entry.path}#L${entry.line}-L${entry.line}`}
                        className="break-all font-mono text-xs text-slate-700 hover:text-blue-600"
                      >
                        {entry.path}
                      </Link>
                    </td>
                    <td className="px-4 py-2.5 font-mono text-xs text-slate-500">{entry.line}</td>
                    <td className="px-4 py-2.5">
                      <span className="rounded bg-slate-100 px-1.5 py-0.5 font-mono text-[11px] text-slate-600">
                        {entry.module}
                      </span>
                    </td>
                    <td className="px-4 py-2.5 break-all font-mono text-xs text-slate-600">
                      {entry.target}
                    </td>
                    <td className="px-4 py-2.5 font-mono text-xs text-slate-500">{entry.reason}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}

        {report && report.errors && report.errors.length > 0 && (
          <section className="mt-5 rounded-lg border border-amber-200 bg-amber-50 px-4 py-3">
            <h2 className="text-xs font-semibold uppercase tracking-wider text-amber-700">
              Python files skipped ({report.errors.length})
            </h2>
            <ul className="mt-1.5 space-y-1">
              {report.errors.map((item) => (
                <li key={`${item.path}:${item.line}`} className="font-mono text-xs text-amber-900">
                  {item.path}:{item.line} {item.error}
                </li>
              ))}
            </ul>
          </section>
        )}

        <p className="mt-4 text-xs text-slate-400">
          Static relative imports only. Imported symbol names, dynamic re-exports, absolute imports
          and third-party packages are not checked, and target paths are only inspected for
          existence.
        </p>
      </div>
    </div>
  );
}
