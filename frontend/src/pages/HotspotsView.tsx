import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { getHotspots } from "../lib/api";
import type { HotspotsReport } from "../lib/api";

export default function HotspotsView() {
  const { id } = useParams<{ id: string }>();
  const [report, setReport] = useState<HotspotsReport | null>(null);
  const [error, setError] = useState("");
  const [since, setSince] = useState("");
  const [githubHistory, setGithubHistory] = useState(false);

  useEffect(() => {
    if (!id) return;
    let cancelled = false;
    setReport(null);
    setError("");
    getHotspots(id, { limit: 20, since: since || undefined, githubHistory }).then((result) => {
      if (cancelled) return;
      if (!result || result.error) setError(result?.error ?? "failed to load hotspots");
      else setReport(result);
    });
    return () => {
      cancelled = true;
    };
  }, [id, since, githubHistory]);

  const peak = report?.entries.length ? report.entries[0].score : 1;
  const windowLabel = report?.since ? ` · since ${report.since}` : "";
  const sourceLabel =
    report?.source === "github"
      ? `GitHub commit counts for ${report.queried_files ?? 0} files`
      : report?.source === "local"
        ? `${report.commits} commits scanned`
        : "";

  return (
    <div className="min-h-screen bg-white flex flex-col">
      <div className="px-6 py-3 border-b border-slate-200 flex flex-wrap items-center gap-4">
        <Link to={`/project/${id}`} className="text-sm text-slate-500 hover:text-slate-700">
          ← wiki
        </Link>
        <Link to={`/project/${id}/map`} className="text-sm text-slate-500 hover:text-slate-700">
          repo map
        </Link>
        <Link to={`/project/${id}/diff`} className="text-sm text-slate-500 hover:text-slate-700">
          diff review
        </Link>
        <span className="text-sm font-medium text-slate-800">Change Hotspots</span>
        {report && (
          <span className="text-xs text-slate-400">
            {report.root}
            {sourceLabel ? ` · ${sourceLabel}` : ""}
            {windowLabel}
          </span>
        )}
      </div>

      <div className="flex-1 overflow-auto px-6 py-4">
        <div className="mb-4 flex flex-wrap items-center gap-3">
          <label className="text-xs text-slate-500" htmlFor="hotspots-window">
            History window
          </label>
          <select
            id="hotspots-window"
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
            score = touches × (1 + direct importers)
          </span>
        </div>

        {error ? (
          <p className="text-sm text-red-600">{error}</p>
        ) : !report ? (
          <p className="text-sm text-slate-400 animate-pulse">Ranking change hotspots...</p>
        ) : !report.available ? (
          <div className="max-w-2xl rounded-lg border border-slate-200 px-4 py-3 text-sm text-slate-600">
            {githubHistory ? (
              <p>
                GitHub history could not be loaded for this repository. A private repository needs
                a server-side GITHUB_TOKEN, and the checkout must have a GitHub origin.
              </p>
            ) : (
              <>
                <p>
                  History is too thin for a stable ranking: {report.commits} commit
                  {report.commits === 1 ? "" : "s"} scanned
                  {report.since ? ` since ${report.since}` : ""}; hotspots need at least{" "}
                  {report.min_commits}.
                </p>
                <button
                  onClick={() => setGithubHistory(true)}
                  className="mt-3 rounded-md border border-slate-300 px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-100"
                >
                  Use GitHub history
                </button>
              </>
            )}
          </div>
        ) : report.entries.length === 0 ? (
          <p className="text-sm text-slate-500">No churn ranked against the scanned import graph.</p>
        ) : (
          <table className="w-full text-sm">
            <thead>
              <tr className="text-left text-xs uppercase tracking-wider text-slate-400 border-b border-slate-200">
                <th className="py-2 pr-4 w-10">#</th>
                <th className="py-2 pr-4 w-52">Score</th>
                <th className="py-2 pr-4 w-24 text-right">Touches</th>
                <th className="py-2 pr-4 w-24 text-right">Importers</th>
                <th className="py-2 pr-4">Path</th>
              </tr>
            </thead>
            <tbody>
              {report.entries.map((entry, index) => (
                <tr key={entry.path} className="border-b border-slate-100 hover:bg-slate-50">
                  <td className="py-1.5 pr-4 text-slate-400">{index + 1}</td>
                  <td className="py-1.5 pr-4">
                    <div className="flex items-center gap-2">
                      <div className="h-2 flex-1 rounded bg-blue-100">
                        <div
                          className="h-2 rounded bg-blue-500"
                          style={{ width: `${Math.max(4, (entry.score / peak) * 100)}%` }}
                        />
                      </div>
                      <span className="w-12 text-right text-xs text-slate-500">{entry.score}</span>
                    </div>
                  </td>
                  <td className="py-1.5 pr-4 text-right text-xs text-slate-500">{entry.touches}</td>
                  <td className="py-1.5 pr-4 text-right text-xs text-slate-500">{entry.importers}</td>
                  <td className="py-1.5 pr-4">
                    <Link
                      to={`/project/${id}/file/${entry.path}`}
                      className="font-mono text-xs text-slate-700 hover:text-blue-600"
                    >
                      {entry.path}
                    </Link>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>
    </div>
  );
}
