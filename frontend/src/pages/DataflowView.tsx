import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { getDataflow } from "../lib/api";
import type { DataflowResponse } from "../lib/api";
import { dataflowSummary, filterDataflowClasses, nodeFile } from "../lib/dataflow.mts";

function FlowNode({ projectId, node }: { projectId?: string; node: string }) {
  const file = nodeFile(node);
  if (!projectId || !file) {
    return <span className="break-all font-mono text-xs text-slate-600">{node}</span>;
  }
  return (
    <Link
      to={`/project/${projectId}/file/${file}`}
      className="break-all font-mono text-xs text-slate-700 hover:text-blue-600"
    >
      {node}
    </Link>
  );
}

function countLabel(count: number, noun: string): string {
  return `${count} ${noun}${count === 1 ? "" : "s"}`;
}

export default function DataflowView() {
  const { id } = useParams<{ id: string }>();
  const [report, setReport] = useState<DataflowResponse | null>(null);
  const [error, setError] = useState("");
  const [query, setQuery] = useState("");

  useEffect(() => {
    if (!id) return;
    let cancelled = false;
    setReport(null);
    setError("");
    getDataflow(id).then((result) => {
      if (cancelled) return;
      if (!result || result.error) setError(result?.error ?? "failed to load data flow");
      else setReport(result);
    });
    return () => {
      cancelled = true;
    };
  }, [id]);

  const summary = report ? dataflowSummary(report.classes) : null;
  const visible = report ? filterDataflowClasses(report.classes, query) : [];

  return (
    <div className="flex min-h-screen flex-col bg-white">
      <div className="flex flex-wrap items-center gap-4 border-b border-slate-200 px-6 py-3">
        <Link to={`/project/${id}`} className="text-sm text-slate-500 hover:text-slate-700">
          ← wiki
        </Link>
        <Link to={`/project/${id}/map`} className="text-sm text-slate-500 hover:text-slate-700">
          repo map
        </Link>
        <Link to={`/project/${id}/diff`} className="text-sm text-slate-500 hover:text-slate-700">
          diff review
        </Link>
        <Link to={`/project/${id}/affected-tests`} className="text-sm text-slate-500 hover:text-slate-700">
          affected tests
        </Link>
        <span className="text-sm font-medium text-slate-800">Data Flow</span>
        {report && summary && (
          <span className="text-xs text-slate-400">
            {report.root} · {countLabel(summary.classes, "class")} · {countLabel(summary.producers, "producer")} ·{" "}
            {countLabel(summary.consumers, "consumer")}
          </span>
        )}
      </div>

      <div className="flex-1 overflow-auto px-6 py-4">
        <div className="mb-4 flex flex-wrap items-center gap-3">
          <label className="text-xs text-slate-500" htmlFor="dataflow-filter">
            Filter classes or functions
          </label>
          <input
            id="dataflow-filter"
            aria-label="Filter data-flow classes"
            value={query}
            onChange={(event) => setQuery(event.target.value)}
            placeholder="Config, load, app.py..."
            className="w-72 rounded-md border border-slate-300 px-3 py-1.5 font-mono text-sm outline-none focus:border-blue-500"
          />
          <span className="text-xs text-slate-400">
            Constructor calls and return annotations create; parameter annotations receive.
          </span>
        </div>

        {error ? (
          <p className="text-sm text-red-600">{error}</p>
        ) : !report ? (
          <p className="animate-pulse text-sm text-slate-400">Loading data-flow classes...</p>
        ) : report.classes.length === 0 ? (
          <p className="text-sm text-slate-500">No static data-flow edges in the scanned Python graph.</p>
        ) : visible.length === 0 ? (
          <p className="text-sm text-slate-500">No classes match this filter.</p>
        ) : (
          <div className="space-y-4">
            {visible.map((entry) => (
              <section key={entry.class} className="rounded-lg border border-slate-200">
                <div className="flex flex-wrap items-baseline gap-2 border-b border-slate-100 px-4 py-2.5">
                  <FlowNode projectId={id} node={entry.class} />
                  <span className="text-xs text-slate-400">
                    {countLabel(entry.producers.length, "producer")} ·{" "}
                    {countLabel(entry.consumers.length, "consumer")}
                  </span>
                </div>
                <div className="grid gap-4 px-4 py-3 md:grid-cols-2">
                  <div>
                    <h2 className="mb-1.5 text-xs font-semibold uppercase tracking-wider text-slate-400">
                      Producers (create)
                    </h2>
                    {entry.producers.length === 0 ? (
                      <p className="text-xs text-slate-400">None</p>
                    ) : (
                      <ul className="space-y-1">
                        {entry.producers.map((node) => (
                          <li key={node}>
                            <FlowNode projectId={id} node={node} />
                          </li>
                        ))}
                      </ul>
                    )}
                  </div>
                  <div>
                    <h2 className="mb-1.5 text-xs font-semibold uppercase tracking-wider text-slate-400">
                      Consumers (receive)
                    </h2>
                    {entry.consumers.length === 0 ? (
                      <p className="text-xs text-slate-400">None</p>
                    ) : (
                      <ul className="space-y-1">
                        {entry.consumers.map((node) => (
                          <li key={node}>
                            <FlowNode projectId={id} node={node} />
                          </li>
                        ))}
                      </ul>
                    )}
                  </div>
                </div>
              </section>
            ))}
          </div>
        )}

        <p className="mt-4 text-xs text-slate-400">
          Static Python AST only: constructor calls and return annotations mark producers, parameter
          annotations mark consumers. Dynamic construction, factory indirection and non-Python languages
          are not included.
        </p>
      </div>
    </div>
  );
}
