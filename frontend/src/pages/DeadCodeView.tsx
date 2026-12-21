import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { getDeadCode } from "../lib/api";
import type { DeadCodeResponse } from "../lib/api";
import { filterDeadCode } from "../lib/deadcode.mts";

function countLabel(count: number, noun: string): string {
  return `${count} ${noun}${count === 1 ? "" : "s"}`;
}

function DefinitionLink({ projectId, path, line, endLine }: {
  projectId?: string;
  path: string;
  line: number;
  endLine: number;
}) {
  if (!projectId) {
    return <span className="break-all font-mono text-xs text-slate-700">{path}</span>;
  }
  return (
    <Link
      to={`/project/${projectId}/file/${path}#L${line}-L${endLine}`}
      className="break-all font-mono text-xs text-slate-700 hover:text-blue-600"
    >
      {path}
    </Link>
  );
}

export default function DeadCodeView() {
  const { id } = useParams<{ id: string }>();
  const [report, setReport] = useState<DeadCodeResponse | null>(null);
  const [error, setError] = useState("");
  const [query, setQuery] = useState("");

  useEffect(() => {
    if (!id) return;
    let cancelled = false;
    setReport(null);
    setError("");
    getDeadCode(id).then((result) => {
      if (cancelled) return;
      if (!result || result.error) setError(result?.error ?? "failed to load dead code report");
      else setReport(result);
    });
    return () => {
      cancelled = true;
    };
  }, [id]);

  const visible = report ? filterDeadCode(report.unreferenced, query) : [];

  return (
    <div className="flex min-h-screen flex-col bg-white">
      <div className="flex flex-wrap items-center gap-4 border-b border-slate-200 px-6 py-3">
        <Link to={`/project/${id}`} className="text-sm text-slate-500 hover:text-slate-700">
          ← wiki
        </Link>
        <Link to={`/project/${id}/symbols`} className="text-sm text-slate-500 hover:text-slate-700">
          symbols
        </Link>
        <Link to={`/project/${id}/testmap`} className="text-sm text-slate-500 hover:text-slate-700">
          test map
        </Link>
        <Link to={`/project/${id}/cycles`} className="text-sm text-slate-500 hover:text-slate-700">
          import cycles
        </Link>
        <span className="text-sm font-medium text-slate-800">Dead Code</span>
        {report && (
          <span className="text-xs text-slate-400">
            {report.root} · {countLabel(report.counts.unreferenced, "unreferenced definition")} ·{" "}
            {report.counts.definitions} definitions in {countLabel(report.counts.python_files, "Python file")}
          </span>
        )}
      </div>

      <div className="flex-1 overflow-auto px-6 py-4">
        <div className="mb-4 flex flex-wrap items-center gap-3">
          <label className="text-xs text-slate-500" htmlFor="deadcode-filter">
            Filter definitions
          </label>
          <input
            id="deadcode-filter"
            aria-label="Filter dead code"
            value={query}
            onChange={(event) => setQuery(event.target.value)}
            placeholder="src/pkg, helper, class..."
            className="w-72 rounded-md border border-slate-300 px-3 py-1.5 font-mono text-sm outline-none focus:border-blue-500"
          />
          <span className="text-xs text-slate-400">
            Top-level Python functions and classes with no static references.
          </span>
        </div>

        {error ? (
          <p className="text-sm text-red-600">{error}</p>
        ) : !report ? (
          <p className="animate-pulse text-sm text-slate-400">Collecting static references...</p>
        ) : report.unreferenced.length === 0 ? (
          <p className="text-sm text-slate-500">
            No unreferenced top-level Python definitions found in this scan.
          </p>
        ) : visible.length === 0 ? (
          <p className="text-sm text-slate-500">No definitions match this filter.</p>
        ) : (
          <div className="overflow-hidden rounded-lg border border-slate-200">
            <table className="min-w-full divide-y divide-slate-200 text-left">
              <thead className="bg-slate-50 text-xs font-semibold uppercase tracking-wider text-slate-400">
                <tr>
                  <th className="px-4 py-2.5">File</th>
                  <th className="px-4 py-2.5">Kind</th>
                  <th className="px-4 py-2.5">Definition</th>
                  <th className="px-4 py-2.5">Lines</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {visible.map((entry) => (
                  <tr key={`${entry.path}:${entry.line}:${entry.name}`} className="hover:bg-slate-50">
                    <td className="px-4 py-2.5">
                      <DefinitionLink
                        projectId={id}
                        path={entry.path}
                        line={entry.line}
                        endLine={entry.end_line}
                      />
                    </td>
                    <td className="px-4 py-2.5">
                      <span className="rounded bg-slate-100 px-1.5 py-0.5 text-[11px] text-slate-600">
                        {entry.kind}
                      </span>
                    </td>
                    <td className="px-4 py-2.5">
                      <Link
                        to={`/project/${id}/file/${entry.path}#L${entry.line}-L${entry.end_line}`}
                        className="font-mono text-xs text-slate-800 hover:text-blue-600"
                      >
                        {entry.name}
                      </Link>
                    </td>
                    <td className="px-4 py-2.5 font-mono text-xs text-slate-500">
                      {entry.line}-{entry.end_line}
                    </td>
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
          Static Python name references only. Calls, imports, annotations, attribute access and `__all__`
          exports count as uses; decorated definitions count as used and test definitions are not
          candidates. Dynamic lookup, plugin entry points and framework conventions are not followed, so
          treat this as a shortlist to inspect, not proof that code is dead.
        </p>
      </div>
    </div>
  );
}
