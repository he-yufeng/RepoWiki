import { useEffect, useState } from "react";
import { Link, useParams, useSearchParams } from "react-router-dom";
import { getCallRelations } from "../lib/api";
import type { CallRelations } from "../lib/api";
import { callsPath } from "../lib/navigation.mts";

function RelationLinks({ projectId, nodes }: { projectId: string; nodes: string[] }) {
  return (
    <div className="space-y-2">
      {nodes.map((node) => (
        <Link
          key={node}
          to={callsPath(projectId, node)}
          className="block rounded-md border border-slate-200 px-3 py-2 hover:border-blue-300"
        >
          <code className="font-mono text-sm text-slate-700">{node}</code>
        </Link>
      ))}
    </div>
  );
}

export default function CallsView() {
  const { id = "" } = useParams<{ id: string }>();
  const [searchParams] = useSearchParams();
  const symbol = searchParams.get("symbol") ?? "";
  const [relations, setRelations] = useState<CallRelations | null>(null);
  const [candidates, setCandidates] = useState<string[]>([]);
  const [error, setError] = useState("");

  useEffect(() => {
    setRelations(null);
    setCandidates([]);
    setError("");
    if (!id || !symbol) {
      setError("A symbol is required.");
      return;
    }
    getCallRelations(id, symbol).then((result) => {
      if (!result || result.error) {
        setError(result?.error ?? "failed to load call relations");
        setCandidates(result?.candidates ?? []);
      } else {
        setRelations(result);
      }
    });
  }, [id, symbol]);

  return (
    <div className="min-h-screen bg-white">
      <div className="px-6 py-3 border-b border-slate-200 flex items-center gap-4">
        <Link to={`/project/${id}`} className="text-sm text-slate-500 hover:text-slate-700">
          ← wiki
        </Link>
        <Link to={`/project/${id}/symbols`} className="text-sm text-slate-500 hover:text-slate-700">
          symbols
        </Link>
        <span className="text-sm font-medium text-slate-800">Call relations</span>
      </div>

      <main className="mx-auto max-w-5xl px-6 py-6">
        <code className="font-mono text-lg font-semibold text-slate-800">{symbol}</code>
        <p className="mt-2 text-sm text-slate-500">
          Direct static Python calls only. Dynamic dispatch and unindexed calls are not inferred.
        </p>
        {error ? (
          <div className="mt-6">
            <p className="text-sm text-red-600">{error}</p>
            {candidates.length > 0 && (
              <div className="mt-4">
                <p className="mb-2 text-sm text-slate-600">Choose a qualified symbol:</p>
                <RelationLinks projectId={id} nodes={candidates} />
              </div>
            )}
          </div>
        ) : !relations ? (
          <p className="mt-6 text-sm text-slate-400 animate-pulse">Loading call relations...</p>
        ) : (
          <div className="mt-6 grid gap-6 md:grid-cols-2">
            <section>
              <h2 className="mb-3 text-sm font-semibold text-slate-800">
                Callers <span className="font-normal text-slate-400">({relations.callers.length})</span>
              </h2>
              {relations.callers.length === 0 ? (
                <p className="text-sm text-slate-500">No direct static callers.</p>
              ) : (
                <RelationLinks projectId={id} nodes={relations.callers} />
              )}
            </section>
            <section>
              <h2 className="mb-3 text-sm font-semibold text-slate-800">
                Callees <span className="font-normal text-slate-400">({relations.callees.length})</span>
              </h2>
              {relations.callees.length === 0 ? (
                <p className="text-sm text-slate-500">No direct static callees.</p>
              ) : (
                <RelationLinks projectId={id} nodes={relations.callees} />
              )}
            </section>
          </div>
        )}
      </main>
    </div>
  );
}
