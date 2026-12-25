import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { getEnvVars } from "../lib/api";
import type { EnvVarsResponse } from "../lib/api";
import { filterEnvVars } from "../lib/envvars.mts";

function countLabel(count: number, noun: string): string {
  return `${count} ${noun}${count === 1 ? "" : "s"}`;
}

export default function EnvVarsView() {
  const { id } = useParams<{ id: string }>();
  const [report, setReport] = useState<EnvVarsResponse | null>(null);
  const [error, setError] = useState("");
  const [query, setQuery] = useState("");

  useEffect(() => {
    if (!id) return;
    let cancelled = false;
    setReport(null);
    setError("");
    getEnvVars(id).then((result) => {
      if (cancelled) return;
      if (!result || result.error) setError(result?.error ?? "failed to load environment variable report");
      else setReport(result);
    });
    return () => {
      cancelled = true;
    };
  }, [id]);

  const visible = report ? filterEnvVars(report.variables, query) : [];

  return (
    <div className="flex min-h-screen flex-col bg-white">
      <div className="flex flex-wrap items-center gap-4 border-b border-slate-200 px-6 py-3">
        <Link to={`/project/${id}`} className="text-sm text-slate-500 hover:text-slate-700">
          ← wiki
        </Link>
        <Link to={`/project/${id}/unused-deps`} className="text-sm text-slate-500 hover:text-slate-700">
          unused deps
        </Link>
        <span className="text-sm font-medium text-slate-800">Environment Variables</span>
        {report && (
          <span className="text-xs text-slate-400">
            {report.root} · {countLabel(report.counts.variables, "variable")} ·{" "}
            {countLabel(report.counts.usages, "read")} across {countLabel(report.counts.python_files, "Python file")}{" "}
            and {countLabel(report.counts.js_files, "JS/TS file")}
          </span>
        )}
      </div>

      <div className="flex-1 overflow-auto px-6 py-4">
        <div className="mb-4 flex flex-wrap items-center gap-3">
          <label className="text-xs text-slate-500" htmlFor="envvars-filter">
            Filter variables
          </label>
          <input
            id="envvars-filter"
            aria-label="Filter environment variables"
            value={query}
            onChange={(event) => setQuery(event.target.value)}
            placeholder="API_KEY, src/config.py, typescript..."
            className="w-72 rounded-md border border-slate-300 px-3 py-1.5 font-mono text-sm outline-none focus:border-blue-500"
          />
          <span className="text-xs text-slate-400">
            Literal environment reads found in Python and JS/TS source.
          </span>
        </div>

        {error ? (
          <p className="text-sm text-red-600">{error}</p>
        ) : !report ? (
          <p className="animate-pulse text-sm text-slate-400">Collecting environment variable reads...</p>
        ) : report.variables.length === 0 ? (
          <p className="text-sm text-slate-500">No environment variable reads found in this scan.</p>
        ) : visible.length === 0 ? (
          <p className="text-sm text-slate-500">No variables match this filter.</p>
        ) : (
          <div className="space-y-3">
            {visible.map((entry) => (
              <section key={entry.name} className="rounded-lg border border-slate-200">
                <header className="flex flex-wrap items-center gap-3 border-b border-slate-100 bg-slate-50 px-4 py-2.5">
                  <span className="font-mono text-sm font-semibold text-slate-800">{entry.name}</span>
                  <span className="text-xs text-slate-400">
                    {countLabel(entry.usages.length, "read")} in {countLabel(entry.files.length, "file")}
                  </span>
                </header>
                <ul className="divide-y divide-slate-100">
                  {entry.usages.map((usage) => (
                    <li key={`${usage.path}:${usage.line}`} className="flex flex-wrap items-center gap-3 px-4 py-2">
                      <Link
                        to={`/project/${id}/file/${usage.path}#L${usage.line}-L${usage.line}`}
                        className="shrink-0 font-mono text-xs text-slate-700 hover:text-blue-600"
                      >
                        {usage.path}:{usage.line}
                      </Link>
                      <span className="rounded bg-slate-100 px-1.5 py-0.5 font-mono text-[11px] text-slate-600">
                        {usage.language}
                      </span>
                      <code className="break-all text-xs text-slate-500">{usage.source}</code>
                    </li>
                  ))}
                </ul>
              </section>
            ))}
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
          Static literal reads only; dynamic names, computed access and JS/TS comments or strings are
          not resolved.
          {report && report.counts.dynamic_reads > 0
            ? ` ${countLabel(report.counts.dynamic_reads, "dynamic read")} skipped.`
            : ""}
        </p>
      </div>
    </div>
  );
}
