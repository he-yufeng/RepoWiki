import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { getMutableDefaults } from "../lib/api";
import type { MutableDefaultsResponse } from "../lib/api";
import { filterMutableDefaultFindings } from "../lib/mutableDefaults.mts";

const KINDS = ["list", "dict", "set", "bytearray", "deque", "defaultdict", "ordereddict", "counter"];

export default function MutableDefaultsView() {
  const { id } = useParams<{ id: string }>();
  const [report, setReport] = useState<MutableDefaultsResponse | null>(null);
  const [error, setError] = useState("");
  const [query, setQuery] = useState("");
  const [kind, setKind] = useState("all");

  useEffect(() => {
    if (!id) return;
    let cancelled = false;
    setReport(null);
    setError("");
    getMutableDefaults(id).then((result) => {
      if (cancelled) return;
      if (!result || result.error) setError(result?.error ?? "failed to load mutable default audit");
      else setReport(result);
    });
    return () => {
      cancelled = true;
    };
  }, [id]);

  const visible = report ? filterMutableDefaultFindings(report.findings, query, kind) : [];

  return (
    <div className="flex min-h-screen flex-col bg-white">
      <div className="flex flex-wrap items-center gap-4 border-b border-slate-200 px-6 py-3">
        <Link to={`/project/${id}`} className="text-sm text-slate-500 hover:text-slate-700">← wiki</Link>
        <Link to={`/project/${id}/debuggers`} className="text-sm text-slate-500 hover:text-slate-700">debuggers</Link>
        <span className="text-sm font-medium text-slate-800">Mutable defaults</span>
        {report && (
          <span className="text-xs text-slate-400">
            {report.root} · {report.counts.findings} candidates across{" "}
            {report.counts.files_analyzed} scanned files
          </span>
        )}
      </div>

      <div className="flex-1 overflow-auto px-6 py-4">
        <div className="mb-4 flex flex-wrap items-center gap-3">
          <label className="text-xs text-slate-500" htmlFor="mutable-defaults-filter">Filter candidates</label>
          <input
            id="mutable-defaults-filter"
            aria-label="Filter mutable default candidates"
            value={query}
            onChange={(event) => setQuery(event.target.value)}
            placeholder="app.py, list, function..."
            className="w-72 rounded-md border border-slate-300 px-3 py-1.5 font-mono text-sm outline-none focus:border-blue-500"
          />
          <select
            aria-label="Filter by kind"
            value={kind}
            onChange={(event) => setKind(event.target.value)}
            className="rounded-md border border-slate-300 px-2 py-1.5 text-sm outline-none focus:border-blue-500"
          >
            <option value="all">All kinds</option>
            {KINDS.map((name) => (
              <option key={name} value={name}>{name}</option>
            ))}
          </select>
          <span className="text-xs text-slate-400">{visible.length} candidates</span>
        </div>

        {report && (
          <div className="mb-4 flex flex-wrap gap-2 text-xs text-slate-600">
            {KINDS.map((name) => (
              <span key={name} className="rounded-full border border-slate-200 bg-slate-50 px-2.5 py-1">
                {name}: {report.counts.kinds[name] ?? 0}
              </span>
            ))}
          </div>
        )}

        {error ? (
          <p className="text-sm text-red-600">{error}</p>
        ) : !report ? (
          <p className="animate-pulse text-sm text-slate-400">Scanning for mutable default arguments...</p>
        ) : report.findings.length === 0 ? (
          <p className="text-sm text-slate-500">No mutable default arguments found in this scan.</p>
        ) : visible.length === 0 ? (
          <p className="text-sm text-slate-500">No candidates match these filters.</p>
        ) : (
          <div className="overflow-hidden rounded-lg border border-slate-200">
            <table className="min-w-full divide-y divide-slate-200 text-left">
              <thead className="bg-slate-50 text-xs font-semibold uppercase tracking-wider text-slate-400">
                <tr>
                  <th className="px-4 py-2.5">Kind</th>
                  <th className="px-4 py-2.5">Function</th>
                  <th className="px-4 py-2.5">Argument</th>
                  <th className="px-4 py-2.5">Location</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {visible.map((entry) => (
                  <tr key={`${entry.path}:${entry.line}:${entry.column}:${entry.function}:${entry.argument}`} className="hover:bg-slate-50">
                    <td className="px-4 py-2.5">
                      <span className="rounded bg-amber-50 px-1.5 py-0.5 font-mono text-[11px] text-amber-700">
                        {entry.kind}
                      </span>
                    </td>
                    <td className="px-4 py-2.5 font-mono text-xs text-slate-600">{entry.function}</td>
                    <td className="px-4 py-2.5 font-mono text-xs text-slate-600">{entry.argument}</td>
                    <td className="px-4 py-2.5">
                      <Link
                        to={`/project/${id}/file/${entry.path}#L${entry.line}-L${entry.line}`}
                        className="break-all font-mono text-xs text-slate-500 hover:text-blue-600"
                      >
                        {entry.path}:{entry.line}:{entry.column}
                      </Link>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}

        {report && report.partial_coverage && (
          <div className="mt-4 rounded-md border border-amber-200 bg-amber-50 px-4 py-3 text-xs text-amber-800">
            <p className="font-medium">This scan has partial coverage</p>
            <p className="mt-1 font-mono">{report.partial_coverage}</p>
          </div>
        )}

        <p className="mt-4 text-xs text-slate-400">
          {report?.notes ?? "Static audit of mutable default arguments. Files are parsed, never executed."}
        </p>
      </div>
    </div>
  );
}
