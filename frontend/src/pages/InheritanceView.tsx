import { useEffect, useMemo, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { getInheritance } from "../lib/api";
import type { InheritanceClassEntry, InheritanceResponse } from "../lib/api";
import { filterInheritanceClasses } from "../lib/inheritance.mts";

function countLabel(count: number, noun: string): string {
  return `${count} ${noun}${count === 1 ? "" : "s"}`;
}

export default function InheritanceView() {
  const { id } = useParams<{ id: string }>();
  const [report, setReport] = useState<InheritanceResponse | null>(null);
  const [error, setError] = useState("");
  const [query, setQuery] = useState("");

  useEffect(() => {
    if (!id) return;
    let cancelled = false;
    setReport(null);
    setError("");
    getInheritance(id).then((result) => {
      if (cancelled) return;
      if (!result || result.error) setError(result?.error ?? "failed to load inheritance report");
      else setReport(result);
    });
    return () => {
      cancelled = true;
    };
  }, [id]);

  const visible = report ? filterInheritanceClasses(report.classes, query) : [];
  const byId = useMemo(() => {
    const map = new Map<string, InheritanceClassEntry>();
    for (const entry of report?.classes ?? []) {
      map.set(`${entry.path}:${entry.qualified_name}`, entry);
    }
    return map;
  }, [report]);

  return (
    <div className="flex min-h-screen flex-col bg-white">
      <div className="flex flex-wrap items-center gap-4 border-b border-slate-200 px-6 py-3">
        <Link to={`/project/${id}`} className="text-sm text-slate-500 hover:text-slate-700">
          ← wiki
        </Link>
        <Link to={`/project/${id}/symbols`} className="text-sm text-slate-500 hover:text-slate-700">
          symbols
        </Link>
        <Link to={`/project/${id}/calls`} className="text-sm text-slate-500 hover:text-slate-700">
          calls
        </Link>
        <span className="text-sm font-medium text-slate-800">Class Inheritance</span>
        {report && (
          <span className="text-xs text-slate-400">
            {report.root} · {countLabel(report.counts.classes, "class")} ·{" "}
            {countLabel(report.counts.resolved_bases, "local base edge")} ·{" "}
            {countLabel(report.counts.unresolved_bases, "unresolved base")} across{" "}
            {report.counts.python_files} Python files
          </span>
        )}
      </div>

      <div className="flex-1 overflow-auto px-6 py-4">
        <div className="mb-4 flex flex-wrap items-center gap-3">
          <label className="text-xs text-slate-500" htmlFor="inheritance-filter">
            Filter classes
          </label>
          <input
            id="inheritance-filter"
            aria-label="Filter classes"
            value={query}
            onChange={(event) => setQuery(event.target.value)}
            placeholder="Base, Dog, pkg/base.py..."
            className="w-72 rounded-md border border-slate-300 px-3 py-1.5 font-mono text-sm outline-none focus:border-blue-500"
          />
          <span className="text-xs text-slate-400">
            Classes with the scanned classes they inherit from.
          </span>
        </div>

        {error ? (
          <p className="text-sm text-red-600">{error}</p>
        ) : !report ? (
          <p className="animate-pulse text-sm text-slate-400">Resolving class bases...</p>
        ) : report.classes.length === 0 ? (
          <p className="text-sm text-slate-500">No Python classes found in this scan.</p>
        ) : visible.length === 0 ? (
          <p className="text-sm text-slate-500">No classes match this filter.</p>
        ) : (
          <div className="overflow-hidden rounded-lg border border-slate-200">
            <table className="min-w-full divide-y divide-slate-200 text-left">
              <thead className="bg-slate-50 text-xs font-semibold uppercase tracking-wider text-slate-400">
                <tr>
                  <th className="px-4 py-2.5">Class</th>
                  <th className="px-4 py-2.5">File</th>
                  <th className="px-4 py-2.5">Local bases</th>
                  <th className="px-4 py-2.5">Other bases</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {visible.map((entry) => (
                  <tr key={`${entry.path}:${entry.qualified_name}`} className="hover:bg-slate-50">
                    <td className="px-4 py-2.5">
                      <Link
                        to={`/project/${id}/file/${entry.path}#L${entry.line}-L${entry.line}`}
                        className="font-mono text-xs text-slate-700 hover:text-blue-600"
                      >
                        {entry.qualified_name}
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
                    <td className="px-4 py-2.5 text-xs">
                      {entry.resolved_bases.length === 0 ? (
                        <span className="text-slate-400">none</span>
                      ) : (
                        <span className="flex flex-col gap-0.5">
                          {entry.resolved_bases.map((baseId) => {
                            const target = byId.get(baseId);
                            return target ? (
                              <Link
                                key={baseId}
                                to={`/project/${id}/file/${target.path}#L${target.line}-L${target.line}`}
                                className="font-mono text-slate-700 hover:text-blue-600"
                              >
                                {target.qualified_name}
                              </Link>
                            ) : (
                              <span key={baseId} className="font-mono text-slate-500">
                                {baseId}
                              </span>
                            );
                          })}
                        </span>
                      )}
                    </td>
                    <td className="px-4 py-2.5 text-xs text-slate-500">
                      {entry.unresolved_bases.length === 0 ? (
                        <span className="text-slate-400">none</span>
                      ) : (
                        <span className="font-mono">{entry.unresolved_bases.join(", ")}</span>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}

        {report && report.parse_errors.length > 0 && (
          <div className="mt-4 rounded-md border border-amber-200 bg-amber-50 px-4 py-3 text-xs text-amber-800">
            <p className="font-medium">Skipped files that could not be parsed</p>
            <ul className="mt-1 space-y-0.5">
              {report.parse_errors.map((item) => (
                <li key={item.path} className="font-mono">
                  {item.path}:{item.line} {item.error}
                </li>
              ))}
            </ul>
          </div>
        )}

        <p className="mt-4 text-xs text-slate-400">
          Static AST only. A base resolves when it names a class in the same file, comes from an
          explicit import that resolves inside the scanned tree, or uses a module-qualified name
          whose module resolves inside the tree. Third-party bases, dynamically built bases and
          runtime patching are not resolved.
        </p>
      </div>
    </div>
  );
}
