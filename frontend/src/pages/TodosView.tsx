import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { getTodos } from "../lib/api";
import type { TodosResponse } from "../lib/api";
import { filterTodoFindings } from "../lib/todos.mts";

const TAGS = ["TODO", "FIXME", "HACK", "XXX", "BUG"];

export default function TodosView() {
  const { id } = useParams<{ id: string }>();
  const [report, setReport] = useState<TodosResponse | null>(null);
  const [error, setError] = useState("");
  const [query, setQuery] = useState("");
  const [tag, setTag] = useState("all");

  useEffect(() => {
    if (!id) return;
    let cancelled = false;
    setReport(null);
    setError("");
    getTodos(id).then((result) => {
      if (cancelled) return;
      if (!result || result.error) setError(result?.error ?? "failed to load TODO audit");
      else setReport(result);
    });
    return () => {
      cancelled = true;
    };
  }, [id]);

  const visible = report ? filterTodoFindings(report.findings, query, tag) : [];

  return (
    <div className="flex min-h-screen flex-col bg-white">
      <div className="flex flex-wrap items-center gap-4 border-b border-slate-200 px-6 py-3">
        <Link to={`/project/${id}`} className="text-sm text-slate-500 hover:text-slate-700">← wiki</Link>
        <Link to={`/project/${id}/exceptions`} className="text-sm text-slate-500 hover:text-slate-700">exceptions</Link>
        <Link to={`/project/${id}/annotations`} className="text-sm text-slate-500 hover:text-slate-700">type coverage</Link>
        <span className="text-sm font-medium text-slate-800">TODO Markers</span>
        {report && (
          <span className="text-xs text-slate-400">
            {report.root} · {report.counts.markers} markers across{" "}
            {report.counts.files_analyzed} Python files
          </span>
        )}
      </div>

      <div className="flex-1 overflow-auto px-6 py-4">
        <div className="mb-4 flex flex-wrap items-center gap-3">
          <label className="text-xs text-slate-500" htmlFor="todos-filter">Filter markers</label>
          <input
            id="todos-filter"
            aria-label="Filter TODO markers"
            value={query}
            onChange={(event) => setQuery(event.target.value)}
            placeholder="pkg/api.py, TODO, retry..."
            className="w-72 rounded-md border border-slate-300 px-3 py-1.5 font-mono text-sm outline-none focus:border-blue-500"
          />
          <select
            aria-label="Filter by tag"
            value={tag}
            onChange={(event) => setTag(event.target.value)}
            className="rounded-md border border-slate-300 px-2 py-1.5 text-sm outline-none focus:border-blue-500"
          >
            <option value="all">All tags</option>
            {TAGS.map((name) => (
              <option key={name} value={name}>{name}</option>
            ))}
          </select>
          <span className="text-xs text-slate-400">{visible.length} markers</span>
        </div>

        {report && (
          <div className="mb-4 flex flex-wrap gap-2 text-xs text-slate-600">
            {TAGS.map((name) => (
              <span key={name} className="rounded-full border border-slate-200 bg-slate-50 px-2.5 py-1">
                {name}: {report.counts.tags[name] ?? 0}
              </span>
            ))}
          </div>
        )}

        {error ? (
          <p className="text-sm text-red-600">{error}</p>
        ) : !report ? (
          <p className="animate-pulse text-sm text-slate-400">Auditing Python TODO markers...</p>
        ) : report.findings.length === 0 ? (
          <p className="text-sm text-slate-500">
            No TODO, FIXME, HACK, XXX or BUG markers found in this scan.
          </p>
        ) : visible.length === 0 ? (
          <p className="text-sm text-slate-500">No markers match these filters.</p>
        ) : (
          <div className="overflow-hidden rounded-lg border border-slate-200">
            <table className="min-w-full divide-y divide-slate-200 text-left">
              <thead className="bg-slate-50 text-xs font-semibold uppercase tracking-wider text-slate-400">
                <tr>
                  <th className="px-4 py-2.5">Tag</th>
                  <th className="px-4 py-2.5">Comment</th>
                  <th className="px-4 py-2.5">Location</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {visible.map((entry) => (
                  <tr key={`${entry.path}:${entry.line}:${entry.column}`} className="hover:bg-slate-50">
                    <td className="px-4 py-2.5">
                      <span className="rounded bg-amber-50 px-1.5 py-0.5 font-mono text-[11px] text-amber-700">
                        {entry.tag}
                      </span>
                    </td>
                    <td className="px-4 py-2.5 text-xs text-slate-700">
                      {entry.text || <span className="text-slate-400">(no text)</span>}
                    </td>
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
          {report?.notes ?? "Static tokenizer over scanned Python files. Strings, docstrings and other languages are not scanned."}
        </p>
      </div>
    </div>
  );
}
