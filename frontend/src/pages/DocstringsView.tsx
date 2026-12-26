import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { getDocstrings } from "../lib/api";
import type { DocstringsResponse } from "../lib/api";
import { filterMissingDocstrings, formatCoveragePercent } from "../lib/docstrings.mts";

export default function DocstringsView() {
  const { id } = useParams<{ id: string }>();
  const [report, setReport] = useState<DocstringsResponse | null>(null);
  const [error, setError] = useState("");
  const [query, setQuery] = useState("");
  const [kind, setKind] = useState("all");

  useEffect(() => {
    if (!id) return;
    let cancelled = false;
    setReport(null);
    setError("");
    getDocstrings(id).then((result) => {
      if (cancelled) return;
      if (!result || result.error) setError(result?.error ?? "failed to load docstring coverage");
      else setReport(result);
    });
    return () => {
      cancelled = true;
    };
  }, [id]);

  const visible = report ? filterMissingDocstrings(report.missing, query, kind) : [];

  return (
    <div className="flex min-h-screen flex-col bg-white">
      <div className="flex flex-wrap items-center gap-4 border-b border-slate-200 px-6 py-3">
        <Link to={`/project/${id}`} className="text-sm text-slate-500 hover:text-slate-700">← wiki</Link>
        <Link to={`/project/${id}/symbols`} className="text-sm text-slate-500 hover:text-slate-700">symbols</Link>
        <Link to={`/project/${id}/complexity`} className="text-sm text-slate-500 hover:text-slate-700">complexity</Link>
        <span className="text-sm font-medium text-slate-800">Docstring Coverage</span>
        {report && (
          <span className="text-xs text-slate-400">
            {report.root} · {formatCoveragePercent(report.counts.coverage)} coverage ·{" "}
            {report.counts.documented} of {report.counts.total} documented across {report.counts.files_analyzed} Python files
          </span>
        )}
      </div>

      <div className="flex-1 overflow-auto px-6 py-4">
        <div className="mb-4 flex flex-wrap items-center gap-3">
          <label className="text-xs text-slate-500" htmlFor="docstrings-filter">Filter docstrings</label>
          <input
            id="docstrings-filter"
            aria-label="Filter missing docstrings"
            value={query}
            onChange={(event) => setQuery(event.target.value)}
            placeholder="fetch, pkg/models.py, module..."
            className="w-72 rounded-md border border-slate-300 px-3 py-1.5 font-mono text-sm outline-none focus:border-blue-500"
          />
          <select
            aria-label="Filter by kind"
            value={kind}
            onChange={(event) => setKind(event.target.value)}
            className="rounded-md border border-slate-300 px-2 py-1.5 text-sm outline-none focus:border-blue-500"
          >
            <option value="all">All kinds</option>
            <option value="module">Modules</option>
            <option value="class">Classes</option>
            <option value="function">Functions</option>
            <option value="method">Methods</option>
          </select>
          <span className="text-xs text-slate-400">{visible.length} missing items</span>
        </div>

        {report && (
          <div className="mb-4 flex flex-wrap gap-2 text-xs text-slate-600">
            <span className="rounded-full border border-slate-200 bg-slate-50 px-2.5 py-1">
              Modules: {report.counts.modules_documented}/{report.counts.files_analyzed}
            </span>
            <span className="rounded-full border border-slate-200 bg-slate-50 px-2.5 py-1">
              Definitions: {report.counts.definitions_documented}/{report.counts.definitions}
            </span>
            <span className="rounded-full border border-slate-200 bg-slate-50 px-2.5 py-1">
              Missing: {report.counts.missing}
            </span>
          </div>
        )}

        {error ? (
          <p className="text-sm text-red-600">{error}</p>
        ) : !report ? (
          <p className="animate-pulse text-sm text-slate-400">Checking docstring coverage...</p>
        ) : report.missing.length === 0 ? (
          <p className="text-sm text-slate-500">No missing public docstrings in this scan.</p>
        ) : visible.length === 0 ? (
          <p className="text-sm text-slate-500">No missing docstrings match these filters.</p>
        ) : (
          <div className="overflow-hidden rounded-lg border border-slate-200">
            <table className="min-w-full divide-y divide-slate-200 text-left">
              <thead className="bg-slate-50 text-xs font-semibold uppercase tracking-wider text-slate-400">
                <tr>
                  <th className="px-4 py-2.5">Kind</th>
                  <th className="px-4 py-2.5">Name</th>
                  <th className="px-4 py-2.5">Location</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {visible.map((entry) => (
                  <tr key={`${entry.path}:${entry.line}:${entry.kind}:${entry.name}`} className="hover:bg-slate-50">
                    <td className="px-4 py-2.5">
                      <span className="rounded bg-slate-100 px-1.5 py-0.5 font-mono text-[11px] text-slate-600">
                        {entry.kind}
                      </span>
                    </td>
                    <td className="px-4 py-2.5">
                      <Link
                        to={`/project/${id}/file/${entry.path}#L${entry.line}-L${entry.line}`}
                        className="font-mono text-xs text-slate-700 hover:text-blue-600"
                      >
                        {entry.name}
                      </Link>
                    </td>
                    <td className="px-4 py-2.5">
                      <Link
                        to={`/project/${id}/file/${entry.path}#L${entry.line}-L${entry.line}`}
                        className="break-all font-mono text-xs text-slate-500 hover:text-blue-600"
                      >
                        {entry.path}:{entry.line}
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

        {report && report.parse_errors.length > 0 && (
          <div className="mt-4 rounded-md border border-amber-200 bg-amber-50 px-4 py-3 text-xs text-amber-800">
            <p className="font-medium">Skipped files that could not be parsed</p>
            <ul className="mt-1 space-y-0.5">
              {report.parse_errors.map((item) => (
                <li key={item.path} className="font-mono">{item.path}:{item.line} {item.error}</li>
              ))}
            </ul>
          </div>
        )}

        <p className="mt-4 text-xs text-slate-400">
          {report?.notes ?? "Public top-level functions and classes plus public methods count. Static AST presence only, not documentation quality."}
        </p>
      </div>
    </div>
  );
}
