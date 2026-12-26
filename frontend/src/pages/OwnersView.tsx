import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { getOwners } from "../lib/api";
import type { OwnersReport } from "../lib/api";
import { formatShare } from "../lib/owners.mts";

export default function OwnersView() {
  const { id } = useParams<{ id: string }>();
  const [report, setReport] = useState<OwnersReport | null>(null);
  const [error, setError] = useState("");
  const [since, setSince] = useState("");

  useEffect(() => {
    if (!id) return;
    let cancelled = false;
    setReport(null);
    setError("");
    getOwners(id, { limit: 20, perFile: 3, since: since || undefined }).then((result) => {
      if (cancelled) return;
      if (!result || result.error) setError(result?.error ?? "failed to load file owners");
      else setReport(result);
    });
    return () => {
      cancelled = true;
    };
  }, [id, since]);

  const windowLabel = report?.since ? ` · since ${report.since}` : "";

  return (
    <div className="min-h-screen bg-white flex flex-col">
      <div className="px-6 py-3 border-b border-slate-200 flex flex-wrap items-center gap-4">
        <Link to={`/project/${id}`} className="text-sm text-slate-500 hover:text-slate-700">
          ← wiki
        </Link>
        <Link to={`/project/${id}/hotspots`} className="text-sm text-slate-500 hover:text-slate-700">
          hotspots
        </Link>
        <span className="text-sm font-medium text-slate-800">File Owners</span>
        {report && (
          <span className="text-xs text-slate-400">
            {report.root} · {report.commits} commit{report.commits === 1 ? "" : "s"} scanned
            {windowLabel}
          </span>
        )}
      </div>

      <div className="flex-1 overflow-auto px-6 py-4">
        <div className="mb-4 flex flex-wrap items-center gap-3">
          <label className="text-xs text-slate-500" htmlFor="owners-window">
            History window
          </label>
          <select
            id="owners-window"
            value={since}
            onChange={(event) => setSince(event.target.value)}
            className="rounded-md border border-slate-300 px-2 py-1.5 text-sm outline-none focus:border-blue-500"
          >
            <option value="">All history</option>
            <option value="30d">Last 30 days</option>
            <option value="90d">Last 90 days</option>
            <option value="180d">Last 180 days</option>
            <option value="365d">Last 365 days</option>
          </select>
          <span className="text-xs text-slate-400">
            git commit authors for finding who to ask, not CODEOWNERS
          </span>
        </div>

        {error ? (
          <p className="text-sm text-red-600">{error}</p>
        ) : !report ? (
          <p className="text-sm text-slate-400 animate-pulse">Reading git history...</p>
        ) : !report.available ? (
          <div className="max-w-2xl rounded-lg border border-slate-200 px-4 py-3 text-sm text-slate-600">
            No file owners are available. The scanned directory must be the repository top level
            and have readable git history.
          </div>
        ) : report.files.length === 0 ? (
          <p className="text-sm text-slate-500">No git commit authors were found for scanned files.</p>
        ) : (
          <>
            {report.authors.length > 0 && (
              <div className="mb-4 flex flex-wrap items-center gap-2">
                <span className="text-xs font-medium uppercase tracking-wider text-slate-400">
                  Top authors
                </span>
                {report.authors.map((author) => (
                  <span
                    key={author.name}
                    className="rounded-full border border-slate-200 bg-slate-50 px-2.5 py-1 text-xs text-slate-600"
                  >
                    {author.name} · {author.commits}
                  </span>
                ))}
              </div>
            )}
            <table className="w-full text-sm">
              <thead>
                <tr className="text-left text-xs uppercase tracking-wider text-slate-400 border-b border-slate-200">
                  <th className="py-2 pr-4 w-10">#</th>
                  <th className="py-2 pr-4">Path</th>
                  <th className="py-2 pr-4 w-24 text-right">Commits</th>
                  <th className="py-2 pr-4">Owners</th>
                </tr>
              </thead>
              <tbody>
                {report.files.map((entry, index) => (
                  <tr key={entry.path} className="border-b border-slate-100 hover:bg-slate-50">
                    <td className="py-1.5 pr-4 text-slate-400">{index + 1}</td>
                    <td className="py-1.5 pr-4">
                      <Link
                        to={`/project/${id}/file/${entry.path}`}
                        className="font-mono text-xs text-slate-700 hover:text-blue-600"
                      >
                        {entry.path}
                      </Link>
                    </td>
                    <td className="py-1.5 pr-4 text-right text-xs text-slate-500">{entry.commits}</td>
                    <td className="py-1.5 pr-4">
                      <div className="flex flex-wrap gap-1.5">
                        {entry.owners.map((owner) => (
                          <span
                            key={owner.name}
                            className="rounded bg-blue-50 px-2 py-0.5 text-xs text-slate-700"
                          >
                            {owner.name} · {owner.commits} ({formatShare(owner.share)})
                          </span>
                        ))}
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </>
        )}
      </div>
    </div>
  );
}
