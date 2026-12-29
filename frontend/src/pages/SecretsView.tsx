import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { getSecrets } from "../lib/api";
import type { SecretsResponse } from "../lib/api";
import { filterSecretFindings } from "../lib/secrets.mts";

const KINDS = [
  "private-key",
  "github-token",
  "aws-access-key",
  "slack-token",
  "google-api-key",
  "api-key",
  "assigned-secret",
];

export default function SecretsView() {
  const { id } = useParams<{ id: string }>();
  const [report, setReport] = useState<SecretsResponse | null>(null);
  const [error, setError] = useState("");
  const [query, setQuery] = useState("");
  const [kind, setKind] = useState("all");

  useEffect(() => {
    if (!id) return;
    let cancelled = false;
    setReport(null);
    setError("");
    getSecrets(id).then((result) => {
      if (cancelled) return;
      if (!result || result.error) setError(result?.error ?? "failed to load secret audit");
      else setReport(result);
    });
    return () => {
      cancelled = true;
    };
  }, [id]);

  const visible = report ? filterSecretFindings(report.findings, query, kind) : [];

  return (
    <div className="flex min-h-screen flex-col bg-white">
      <div className="flex flex-wrap items-center gap-4 border-b border-slate-200 px-6 py-3">
        <Link to={`/project/${id}`} className="text-sm text-slate-500 hover:text-slate-700">← wiki</Link>
        <Link to={`/project/${id}/todos`} className="text-sm text-slate-500 hover:text-slate-700">todos</Link>
        <span className="text-sm font-medium text-slate-800">Hardcoded Secrets</span>
        {report && (
          <span className="text-xs text-slate-400">
            {report.root} · {report.counts.findings} candidates across{" "}
            {report.counts.files_scanned} scanned files
          </span>
        )}
      </div>

      <div className="flex-1 overflow-auto px-6 py-4">
        <div className="mb-4 flex flex-wrap items-center gap-3">
          <label className="text-xs text-slate-500" htmlFor="secrets-filter">Filter candidates</label>
          <input
            id="secrets-filter"
            aria-label="Filter secret candidates"
            value={query}
            onChange={(event) => setQuery(event.target.value)}
            placeholder="app.py, password, github-token..."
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
          <p className="animate-pulse text-sm text-slate-400">Scanning for hardcoded secret patterns...</p>
        ) : report.findings.length === 0 ? (
          <p className="text-sm text-slate-500">
            No hardcoded secret patterns found in this scan.
          </p>
        ) : visible.length === 0 ? (
          <p className="text-sm text-slate-500">No candidates match these filters.</p>
        ) : (
          <div className="overflow-hidden rounded-lg border border-slate-200">
            <table className="min-w-full divide-y divide-slate-200 text-left">
              <thead className="bg-slate-50 text-xs font-semibold uppercase tracking-wider text-slate-400">
                <tr>
                  <th className="px-4 py-2.5">Kind</th>
                  <th className="px-4 py-2.5">Identifier</th>
                  <th className="px-4 py-2.5">Location</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {visible.map((entry) => (
                  <tr key={`${entry.path}:${entry.line}:${entry.column}:${entry.kind}`} className="hover:bg-slate-50">
                    <td className="px-4 py-2.5">
                      <span className="rounded bg-rose-50 px-1.5 py-0.5 font-mono text-[11px] text-rose-700">
                        {entry.kind}
                      </span>
                    </td>
                    <td className="px-4 py-2.5 font-mono text-xs text-slate-700">
                      {entry.identifier ?? <span className="text-slate-400">-</span>}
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

        <p className="mt-4 text-xs text-slate-400">
          {report?.notes ?? "Static pattern audit over scanned text files. Matched values are never displayed."}
        </p>
      </div>
    </div>
  );
}
