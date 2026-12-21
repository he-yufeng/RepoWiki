import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { getUnusedImports } from "../lib/api";
import type { UnusedImportsResponse } from "../lib/api";
import { filterUnusedImports } from "../lib/unusedimports.mts";

function countLabel(count: number, noun: string): string {
  return `${count} ${noun}${count === 1 ? "" : "s"}`;
}

export default function UnusedImportsView() {
  const { id } = useParams<{ id: string }>();
  const [report, setReport] = useState<UnusedImportsResponse | null>(null);
  const [error, setError] = useState("");
  const [query, setQuery] = useState("");

  useEffect(() => {
    if (!id) return;
    let cancelled = false;
    setReport(null);
    setError("");
    getUnusedImports(id).then((result) => {
      if (cancelled) return;
      if (!result || result.error) setError(result?.error ?? "failed to load unused import report");
      else setReport(result);
    });
    return () => {
      cancelled = true;
    };
  }, [id]);

  const visible = report ? filterUnusedImports(report.unused, query) : [];

  return (
    <div className="flex min-h-screen flex-col bg-white">
      <div className="flex flex-wrap items-center gap-4 border-b border-slate-200 px-6 py-3">
        <Link to={`/project/${id}`} className="text-sm text-slate-500 hover:text-slate-700">
          ← wiki
        </Link>
        <Link to={`/project/${id}/dead-code`} className="text-sm text-slate-500 hover:text-slate-700">
          dead code
        </Link>
        <span className="text-sm font-medium text-slate-800">Unused Imports</span>
        {report && (
          <span className="text-xs text-slate-400">
            {report.root} · {countLabel(report.counts.unused, "unused import")} ·{" "}
            {report.counts.imports} bindings in {countLabel(report.counts.python_files, "Python file")}
          </span>
        )}
      </div>

      <div className="flex-1 overflow-auto px-6 py-4">
        <div className="mb-4 flex flex-wrap items-center gap-3">
          <label className="text-xs text-slate-500" htmlFor="unusedimports-filter">
            Filter imports
          </label>
          <input
            id="unusedimports-filter"
            aria-label="Filter unused imports"
            value={query}
            onChange={(event) => setQuery(event.target.value)}
            placeholder="src/pkg, defaultdict, pathlib..."
            className="w-72 rounded-md border border-slate-300 px-3 py-1.5 font-mono text-sm outline-none focus:border-blue-500"
          />
          <span className="text-xs text-slate-400">
            Imported Python names with no static name load in their module.
          </span>
        </div>

        {error ? (
          <p className="text-sm text-red-600">{error}</p>
        ) : !report ? (
          <p className="animate-pulse text-sm text-slate-400">Collecting import bindings...</p>
        ) : report.unused.length === 0 ? (
          <p className="text-sm text-slate-500">
            No unused imports found in this scan.
          </p>
        ) : visible.length === 0 ? (
          <p className="text-sm text-slate-500">No imports match this filter.</p>
        ) : (
          <div className="overflow-hidden rounded-lg border border-slate-200">
            <table className="min-w-full divide-y divide-slate-200 text-left">
              <thead className="bg-slate-50 text-xs font-semibold uppercase tracking-wider text-slate-400">
                <tr>
                  <th className="px-4 py-2.5">File</th>
                  <th className="px-4 py-2.5">Import</th>
                  <th className="px-4 py-2.5">Binding</th>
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
                    <td className="px-4 py-2.5 font-mono text-xs text-slate-800">{entry.source}</td>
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
          Static Python name loads only. Package initializers, star-import modules and try-block
          imports are skipped; string literals count conservatively as uses. Shadowing and dynamic
          lookup are not modelled, so inspect each candidate before removing it.
          {report && report.counts.skipped_files > 0
            ? ` ${report.counts.skipped_files} files were skipped for package init or star imports.`
            : ""}
        </p>
      </div>
    </div>
  );
}
