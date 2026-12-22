import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { getExports } from "../lib/api";
import type { ExportsResponse } from "../lib/api";
import { filterExports } from "../lib/exports.mts";

function countLabel(count: number, noun: string): string {
  return `${count} ${noun}${count === 1 ? "" : "s"}`;
}

export default function ExportsView() {
  const { id } = useParams<{ id: string }>();
  const [report, setReport] = useState<ExportsResponse | null>(null);
  const [error, setError] = useState("");
  const [query, setQuery] = useState("");

  useEffect(() => {
    if (!id) return;
    let cancelled = false;
    setReport(null);
    setError("");
    getExports(id).then((result) => {
      if (cancelled) return;
      if (!result || result.error) setError(result?.error ?? "failed to load export report");
      else setReport(result);
    });
    return () => {
      cancelled = true;
    };
  }, [id]);

  const visible = report ? filterExports(report.violations, query) : [];

  return (
    <div className="flex min-h-screen flex-col bg-white">
      <div className="flex flex-wrap items-center gap-4 border-b border-slate-200 px-6 py-3">
        <Link to={`/project/${id}`} className="text-sm text-slate-500 hover:text-slate-700">
          ← wiki
        </Link>
        <Link to={`/project/${id}/dead-modules`} className="text-sm text-slate-500 hover:text-slate-700">
          dead modules
        </Link>
        <Link to={`/project/${id}/unused-imports`} className="text-sm text-slate-500 hover:text-slate-700">
          unused imports
        </Link>
        <span className="text-sm font-medium text-slate-800">Export Checks</span>
        {report && (
          <span className="text-xs text-slate-400">
            {report.root} · {countLabel(report.counts.violations, "undefined export")} ·{" "}
            {report.counts.modules_checked} modules with literal __all__ of{" "}
            {report.counts.python_files} Python files ({report.counts.dynamic_all_skipped} dynamic skipped)
          </span>
        )}
      </div>

      <div className="flex-1 overflow-auto px-6 py-4">
        <div className="mb-4 flex flex-wrap items-center gap-3">
          <label className="text-xs text-slate-500" htmlFor="exports-filter">
            Filter exports
          </label>
          <input
            id="exports-filter"
            aria-label="Filter export checks"
            value={query}
            onChange={(event) => setQuery(event.target.value)}
            placeholder="src/pkg, run, helper..."
            className="w-72 rounded-md border border-slate-300 px-3 py-1.5 font-mono text-sm outline-none focus:border-blue-500"
          />
          <span className="text-xs text-slate-400">
            Names in literal Python __all__ lists with no module-level binding.
          </span>
        </div>

        {error ? (
          <p className="text-sm text-red-600">{error}</p>
        ) : !report ? (
          <p className="animate-pulse text-sm text-slate-400">Checking literal __all__ exports...</p>
        ) : report.violations.length === 0 ? (
          <p className="text-sm text-slate-500">
            No undefined __all__ exports found in this scan.
          </p>
        ) : visible.length === 0 ? (
          <p className="text-sm text-slate-500">No exports match this filter.</p>
        ) : (
          <div className="overflow-hidden rounded-lg border border-slate-200">
            <table className="min-w-full divide-y divide-slate-200 text-left">
              <thead className="bg-slate-50 text-xs font-semibold uppercase tracking-wider text-slate-400">
                <tr>
                  <th className="px-4 py-2.5">File</th>
                  <th className="px-4 py-2.5">Exported name</th>
                  <th className="px-4 py-2.5">Line</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {visible.map((entry) => (
                  <tr key={`${entry.path}:${entry.line}:${entry.name}`} className="hover:bg-slate-50">
                    <td className="px-4 py-2.5">
                      <Link
                        to={`/project/${id}/file/${entry.path}#L${entry.line}-L${entry.line}`}
                        className="break-all font-mono text-xs text-slate-700 hover:text-blue-600"
                      >
                        {entry.path}
                      </Link>
                    </td>
                    <td className="px-4 py-2.5">
                      <span className="rounded bg-slate-100 px-1.5 py-0.5 font-mono text-[11px] text-slate-600">
                        {entry.name}
                      </span>
                    </td>
                    <td className="px-4 py-2.5 font-mono text-xs text-slate-500">{entry.line}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}

        {report && report.parse_errors.length > 0 && (
          <section className="mt-5 rounded-lg border border-amber-200 bg-amber-50 px-4 py-3">
            <h2 className="text-xs font-semibold uppercase tracking-wider text-amber-700">
              Python files skipped ({report.parse_errors.length})
            </h2>
            <ul className="mt-1.5 space-y-1">
              {report.parse_errors.map((item) => (
                <li key={item.path} className="font-mono text-xs text-amber-900">
                  {item.path}: {item.error}
                </li>
              ))}
            </ul>
          </section>
        )}

        <p className="mt-4 text-xs text-slate-400">
          Static __all__ checks only. Literal lists, tuples, sets and string concatenations are
          inspected; dynamic __all__ expressions are skipped, and names bound at module scope
          including imports count as defined. Runtime star imports and dynamic getattr are not
          followed.
        </p>
      </div>
    </div>
  );
}
