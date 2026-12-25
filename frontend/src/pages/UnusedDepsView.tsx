import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { getUnusedDeps } from "../lib/api";
import type { UnusedDepsResponse } from "../lib/api";
import { filterUnusedDeps } from "../lib/unuseddeps.mts";

function countLabel(count: number, noun: string): string {
  return `${count} ${noun}${count === 1 ? "" : "s"}`;
}

export default function UnusedDepsView() {
  const { id } = useParams<{ id: string }>();
  const [report, setReport] = useState<UnusedDepsResponse | null>(null);
  const [error, setError] = useState("");
  const [query, setQuery] = useState("");
  const [includeDev, setIncludeDev] = useState(false);

  useEffect(() => {
    if (!id) return;
    let cancelled = false;
    setReport(null);
    setError("");
    getUnusedDeps(id, includeDev).then((result) => {
      if (cancelled) return;
      if (!result || result.error) setError(result?.error ?? "failed to load unused dependency report");
      else setReport(result);
    });
    return () => {
      cancelled = true;
    };
  }, [id, includeDev]);

  const visible = report ? filterUnusedDeps(report.unused, query) : [];

  return (
    <div className="flex min-h-screen flex-col bg-white">
      <div className="flex flex-wrap items-center gap-4 border-b border-slate-200 px-6 py-3">
        <Link to={`/project/${id}`} className="text-sm text-slate-500 hover:text-slate-700">
          ← wiki
        </Link>
        <Link to={`/project/${id}/unused-imports`} className="text-sm text-slate-500 hover:text-slate-700">
          unused imports
        </Link>
        <span className="text-sm font-medium text-slate-800">Unused Dependencies</span>
        {report && (
          <span className="text-xs text-slate-400">
            {report.root} · {countLabel(report.counts.unused, "unused dependency")} ·{" "}
            {report.counts.considered} of {report.counts.declared} declared across{" "}
            {countLabel(report.counts.manifests, "manifest")}
          </span>
        )}
      </div>

      <div className="flex-1 overflow-auto px-6 py-4">
        <div className="mb-4 flex flex-wrap items-center gap-3">
          <label className="text-xs text-slate-500" htmlFor="unuseddeps-filter">
            Filter dependencies
          </label>
          <input
            id="unuseddeps-filter"
            aria-label="Filter unused dependencies"
            value={query}
            onChange={(event) => setQuery(event.target.value)}
            placeholder="requests, pyproject.toml, optional..."
            className="w-72 rounded-md border border-slate-300 px-3 py-1.5 font-mono text-sm outline-none focus:border-blue-500"
          />
          <label className="flex items-center gap-1.5 text-xs text-slate-500" htmlFor="unuseddeps-include-dev">
            <input
              id="unuseddeps-include-dev"
              type="checkbox"
              checked={includeDev}
              onChange={(event) => setIncludeDev(event.target.checked)}
            />
            Include dev and optional groups
          </label>
          <span className="text-xs text-slate-400">
            Declared packages with no matching Python or JS/TS import in the scan.
          </span>
        </div>

        {error ? (
          <p className="text-sm text-red-600">{error}</p>
        ) : !report ? (
          <p className="animate-pulse text-sm text-slate-400">Collecting declared dependencies...</p>
        ) : report.unused.length === 0 ? (
          <p className="text-sm text-slate-500">
            No unused dependencies found in this scan.
          </p>
        ) : visible.length === 0 ? (
          <p className="text-sm text-slate-500">No dependencies match this filter.</p>
        ) : (
          <div className="overflow-hidden rounded-lg border border-slate-200">
            <table className="min-w-full divide-y divide-slate-200 text-left">
              <thead className="bg-slate-50 text-xs font-semibold uppercase tracking-wider text-slate-400">
                <tr>
                  <th className="px-4 py-2.5">Package</th>
                  <th className="px-4 py-2.5">Manifest</th>
                  <th className="px-4 py-2.5">Group</th>
                  <th className="px-4 py-2.5">Requirement</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {visible.map((entry) => (
                  <tr key={`${entry.manifest}:${entry.group}:${entry.name}`} className="hover:bg-slate-50">
                    <td className="px-4 py-2.5 font-mono text-xs text-slate-800">{entry.name}</td>
                    <td className="px-4 py-2.5 font-mono text-xs text-slate-700">{entry.manifest}</td>
                    <td className="px-4 py-2.5">
                      <span className="rounded bg-slate-100 px-1.5 py-0.5 font-mono text-[11px] text-slate-600">
                        {entry.group}
                      </span>
                    </td>
                    <td className="px-4 py-2.5 font-mono text-xs text-slate-500">{entry.requirement}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}

        {report && report.partial_coverage && (
          <section className="mt-5 rounded-lg border border-amber-200 bg-amber-50 px-4 py-3">
            <h2 className="text-xs font-semibold uppercase tracking-wider text-amber-700">
              Partial coverage
            </h2>
            <p className="mt-1 font-mono text-xs text-amber-900">{report.partial_coverage}</p>
          </section>
        )}

        {report && report.errors.length > 0 && (
          <section className="mt-5 rounded-lg border border-amber-200 bg-amber-50 px-4 py-3">
            <h2 className="text-xs font-semibold uppercase tracking-wider text-amber-700">
              Manifests skipped ({report.errors.length})
            </h2>
            <ul className="mt-1.5 space-y-1">
              {report.errors.map((item) => (
                <li key={`${item.path}:${item.kind}`} className="font-mono text-xs text-amber-900">
                  {item.path}: {item.error}
                </li>
              ))}
            </ul>
          </section>
        )}

        <p className="mt-4 text-xs text-slate-400">
          Static import scan only. Dynamic imports, plugin entry points, type packages and build-time
          configs are not modelled, so inspect each candidate before removing it.
          {report && report.counts.python_files + report.counts.js_files > 0
            ? ` Scanned ${countLabel(report.counts.python_files, "Python file")} and ${countLabel(report.counts.js_files, "JS/TS file")}.`
            : ""}
        </p>
      </div>
    </div>
  );
}
