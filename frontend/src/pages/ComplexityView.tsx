import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { getComplexity } from "../lib/api";
import type { ComplexityResponse } from "../lib/api";
import { filterComplexityFunctions } from "../lib/complexity.mts";

export default function ComplexityView() {
  const { id } = useParams<{ id: string }>();
  const [report, setReport] = useState<ComplexityResponse | null>(null);
  const [error, setError] = useState("");
  const [query, setQuery] = useState("");
  const [minimum, setMinimum] = useState(1);

  useEffect(() => {
    if (!id) return;
    let cancelled = false;
    setReport(null);
    setError("");
    getComplexity(id).then((result) => {
      if (cancelled) return;
      if (!result || result.error) setError(result?.error ?? "failed to load complexity report");
      else setReport(result);
    });
    return () => {
      cancelled = true;
    };
  }, [id]);

  const visible = report ? filterComplexityFunctions(report.functions, query, minimum) : [];

  return (
    <div className="flex min-h-screen flex-col bg-white">
      <div className="flex flex-wrap items-center gap-4 border-b border-slate-200 px-6 py-3">
        <Link to={`/project/${id}`} className="text-sm text-slate-500 hover:text-slate-700">← wiki</Link>
        <Link to={`/project/${id}/symbols`} className="text-sm text-slate-500 hover:text-slate-700">symbols</Link>
        <Link to={`/project/${id}/calls`} className="text-sm text-slate-500 hover:text-slate-700">calls</Link>
        <span className="text-sm font-medium text-slate-800">Function Complexity</span>
        {report && (
          <span className="text-xs text-slate-400">
            {report.root} · {report.counts.functions} functions · maximum {report.counts.max_complexity} across{" "}
            {report.counts.python_files} Python files
          </span>
        )}
      </div>

      <div className="flex-1 overflow-auto px-6 py-4">
        <div className="mb-4 flex flex-wrap items-center gap-3">
          <label className="text-xs text-slate-500" htmlFor="complexity-filter">Filter functions</label>
          <input
            id="complexity-filter"
            aria-label="Filter functions"
            value={query}
            onChange={(event) => setQuery(event.target.value)}
            placeholder="Workflow.run, pkg/branches.py..."
            className="w-72 rounded-md border border-slate-300 px-3 py-1.5 font-mono text-sm outline-none focus:border-blue-500"
          />
          <label className="text-xs text-slate-500" htmlFor="complexity-minimum">Minimum</label>
          <input
            id="complexity-minimum"
            aria-label="Minimum complexity"
            type="number"
            min={1}
            value={minimum}
            onChange={(event) => setMinimum(Math.max(1, Number(event.target.value) || 1))}
            className="w-20 rounded-md border border-slate-300 px-2 py-1.5 text-sm outline-none focus:border-blue-500"
          />
          <span className="text-xs text-slate-400">{visible.length} matching functions</span>
        </div>

        {error ? (
          <p className="text-sm text-red-600">{error}</p>
        ) : !report ? (
          <p className="animate-pulse text-sm text-slate-400">Calculating function complexity...</p>
        ) : report.functions.length === 0 ? (
          <p className="text-sm text-slate-500">No Python functions found in this scan.</p>
        ) : visible.length === 0 ? (
          <p className="text-sm text-slate-500">No functions match these filters.</p>
        ) : (
          <div className="overflow-hidden rounded-lg border border-slate-200">
            <table className="min-w-full divide-y divide-slate-200 text-left">
              <thead className="bg-slate-50 text-xs font-semibold uppercase tracking-wider text-slate-400">
                <tr><th className="px-4 py-2.5">Function</th><th className="px-4 py-2.5">File</th><th className="px-4 py-2.5">Kind</th><th className="px-4 py-2.5 text-right">Complexity</th></tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {visible.map((entry) => (
                  <tr key={`${entry.path}:${entry.qualified_name}`} className="hover:bg-slate-50">
                    <td className="px-4 py-2.5">
                      <Link to={`/project/${id}/file/${entry.path}#L${entry.line}-L${entry.end_line}`} className="font-mono text-xs text-slate-700 hover:text-blue-600">
                        {entry.qualified_name}
                      </Link>
                      <div className="mt-0.5 font-mono text-xs text-slate-400">{entry.signature}</div>
                    </td>
                    <td className="px-4 py-2.5">
                      <Link to={`/project/${id}/file/${entry.path}#L${entry.line}-L${entry.end_line}`} className="break-all font-mono text-xs text-slate-500 hover:text-blue-600">
                        {entry.path}:{entry.line}-{entry.end_line}
                      </Link>
                    </td>
                    <td className="px-4 py-2.5 text-xs text-slate-500">{entry.is_async ? "async " : ""}{entry.kind}</td>
                    <td className="px-4 py-2.5 text-right font-mono text-sm font-semibold text-slate-700">{entry.complexity}</td>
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
              {report.parse_errors.map((item) => <li key={item.path} className="font-mono">{item.path}:{item.line} {item.error}</li>)}
            </ul>
          </div>
        )}
        <p className="mt-4 text-xs text-slate-400">
          Cyclomatic complexity counts decision points per function. Nested functions are separate.
          It is a review guide, not a maintainability score or a claim about runtime paths.
        </p>
      </div>
    </div>
  );
}
