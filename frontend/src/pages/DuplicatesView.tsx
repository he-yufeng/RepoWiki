import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { getDuplicates } from "../lib/api";
import type { DuplicatesResponse } from "../lib/api";
import { filterDuplicateGroups } from "../lib/duplicates.mts";

export default function DuplicatesView() {
  const { id } = useParams<{ id: string }>();
  const [report, setReport] = useState<DuplicatesResponse | null>(null);
  const [error, setError] = useState("");
  const [query, setQuery] = useState("");
  const [minimum, setMinimum] = useState(1);

  useEffect(() => {
    if (!id) return;
    let cancelled = false;
    setReport(null);
    setError("");
    getDuplicates(id).then((result) => {
      if (cancelled) return;
      if (!result || result.error) setError(result?.error ?? "failed to load duplicate report");
      else setReport(result);
    });
    return () => {
      cancelled = true;
    };
  }, [id]);

  const visible = report ? filterDuplicateGroups(report.groups, query, minimum) : [];

  return (
    <div className="flex min-h-screen flex-col bg-white">
      <div className="flex flex-wrap items-center gap-4 border-b border-slate-200 px-6 py-3">
        <Link to={`/project/${id}`} className="text-sm text-slate-500 hover:text-slate-700">← wiki</Link>
        <Link to={`/project/${id}/complexity`} className="text-sm text-slate-500 hover:text-slate-700">complexity</Link>
        <Link to={`/project/${id}/symbols`} className="text-sm text-slate-500 hover:text-slate-700">symbols</Link>
        <span className="text-sm font-medium text-slate-800">Duplicate Functions</span>
        {report && (
          <span className="text-xs text-slate-400">
            {report.root} · {report.counts.duplicate_groups} groups · {report.counts.duplicated_functions} functions across{" "}
            {report.counts.python_files} Python files
          </span>
        )}
      </div>

      <div className="flex-1 overflow-auto px-6 py-4">
        <div className="mb-4 flex flex-wrap items-center gap-3">
          <label className="text-xs text-slate-500" htmlFor="duplicates-filter">Filter groups</label>
          <input
            id="duplicates-filter"
            aria-label="Filter duplicate groups"
            value={query}
            onChange={(event) => setQuery(event.target.value)}
            placeholder="fingerprint, path, function name..."
            className="w-72 rounded-md border border-slate-300 px-3 py-1.5 font-mono text-sm outline-none focus:border-blue-500"
          />
          <label className="text-xs text-slate-500" htmlFor="duplicates-minimum">Minimum lines</label>
          <input
            id="duplicates-minimum"
            aria-label="Minimum compared lines"
            type="number"
            min={1}
            value={minimum}
            onChange={(event) => setMinimum(Math.max(1, Number(event.target.value) || 1))}
            className="w-20 rounded-md border border-slate-300 px-2 py-1.5 text-sm outline-none focus:border-blue-500"
          />
          <span className="text-xs text-slate-400">{visible.length} matching groups</span>
        </div>

        {error ? (
          <p className="text-sm text-red-600">{error}</p>
        ) : !report ? (
          <p className="animate-pulse text-sm text-slate-400">Comparing Python function bodies...</p>
        ) : report.groups.length === 0 ? (
          <p className="text-sm text-slate-500">No cross-file duplicate functions found with the default threshold.</p>
        ) : visible.length === 0 ? (
          <p className="text-sm text-slate-500">No duplicate groups match these filters.</p>
        ) : (
          <div className="space-y-4">
            {visible.map((group) => (
              <section key={group.fingerprint} className="overflow-hidden rounded-lg border border-slate-200">
                <header className="flex flex-wrap items-center gap-3 bg-slate-50 px-4 py-2.5 text-xs text-slate-500">
                  <span className="font-mono font-semibold text-slate-700">{group.fingerprint}</span>
                  <span>{group.lines} compared lines</span>
                  <span>{group.occurrences.length} occurrences</span>
                  <span>{group.is_async ? "async" : "sync"}</span>
                </header>
                <ul className="divide-y divide-slate-100">
                  {group.occurrences.map((entry) => (
                    <li key={`${entry.path}:${entry.qualified_name}:${entry.line}`} className="flex flex-wrap items-baseline gap-3 px-4 py-2.5 hover:bg-slate-50">
                      <Link to={`/project/${id}/file/${entry.path}#L${entry.line}-L${entry.end_line}`} className="font-mono text-xs text-slate-700 hover:text-blue-600">
                        {entry.qualified_name}
                      </Link>
                      <span className="font-mono text-xs text-slate-400">{entry.signature}</span>
                      <Link to={`/project/${id}/file/${entry.path}#L${entry.line}-L${entry.end_line}`} className="ml-auto break-all font-mono text-xs text-slate-500 hover:text-blue-600">
                        {entry.path}:{entry.line}-{entry.end_line}
                      </Link>
                    </li>
                  ))}
                </ul>
              </section>
            ))}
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
          Exact AST bodies are compared without docstrings or declaration names. Only groups spanning multiple files are
          reported; review each match before refactoring.
        </p>
      </div>
    </div>
  );
}
