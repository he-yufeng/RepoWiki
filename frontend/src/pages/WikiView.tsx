import { useEffect, useState } from "react";
import { useParams, useNavigate } from "react-router-dom";
import { getWiki, getPage } from "../lib/api";
import { useWikiStore } from "../stores/wiki";
import WikiSidebar from "../components/WikiSidebar";
import WikiContent from "../components/WikiContent";

export default function WikiView() {
  const { id } = useParams<{ id: string }>();
  const navigate = useNavigate();
  const { wiki, setWiki, currentPageId, setCurrentPage } = useWikiStore();
  const [pageContent, setPageContent] = useState("");
  const [pageTitle, setPageTitle] = useState("");
  const [loading, setLoading] = useState(false);

  // load wiki structure if not already loaded
  useEffect(() => {
    if (!wiki && id) {
      getWiki(id).then((w) => {
        if ("error" in w) {
          navigate("/");
          return;
        }
        setWiki(w);
      });
    }
  }, [id, wiki]);

  // load page content when currentPageId changes
  useEffect(() => {
    if (!id || !currentPageId) return;
    setLoading(true);
    getPage(id, currentPageId).then((p) => {
      if ("error" in p) {
        setPageContent("Page not found");
        setPageTitle("Error");
      } else {
        setPageContent(p.content);
        setPageTitle(p.title);
      }
      setLoading(false);
    });
  }, [id, currentPageId]);

  if (!wiki) {
    return (
      <div className="min-h-screen flex items-center justify-center text-slate-500">
        Loading wiki...
      </div>
    );
  }

  return (
    <div className="flex h-screen bg-white">
      {/* sidebar */}
      <WikiSidebar
        sidebar={wiki.sidebar}
        currentPageId={currentPageId}
        projectName={wiki.project_name}
        onNavigate={(pageId) => setCurrentPage(pageId)}
        onChat={() => navigate(`/project/${id}/chat`)}
        onHome={() => navigate("/")}
        onMap={() => navigate(`/project/${id}/map`)}
        onDiff={() => navigate(`/project/${id}/diff`)}
        onCards={() => navigate(`/project/${id}/cards`)}
        onSymbols={() => navigate(`/project/${id}/symbols`)}
        onHotspots={() => navigate(`/project/${id}/hotspots`)}
        onOwners={() => navigate(`/project/${id}/owners`)}
        onAffectedTests={() => navigate(`/project/${id}/affected-tests`)}
        onDataflow={() => navigate(`/project/${id}/dataflow`)}
        onCycles={() => navigate(`/project/${id}/cycles`)}
        onTestMap={() => navigate(`/project/${id}/testmap`)}
        onDeadCode={() => navigate(`/project/${id}/dead-code`)}
        onUnusedImports={() => navigate(`/project/${id}/unused-imports`)}
        onUnusedDeps={() => navigate(`/project/${id}/unused-deps`)}
        onEnvVars={() => navigate(`/project/${id}/env-vars`)}
        onDeadModules={() => navigate(`/project/${id}/dead-modules`)}
        onExports={() => navigate(`/project/${id}/exports`)}
        onRelativeImports={() => navigate(`/project/${id}/relative-imports`)}
        onInheritance={() => navigate(`/project/${id}/inheritance`)}
        onComplexity={() => navigate(`/project/${id}/complexity`)}
        onDuplicates={() => navigate(`/project/${id}/duplicates`)}
        onCoupling={() => navigate(`/project/${id}/coupling`)}
        onDocstrings={() => navigate(`/project/${id}/docstrings`)}
        onAnnotations={() => navigate(`/project/${id}/annotations`)}
        onExceptions={() => navigate(`/project/${id}/exceptions`)}
        onTodos={() => navigate(`/project/${id}/todos`)}
        onSecrets={() => navigate(`/project/${id}/secrets`)}
        onDebuggers={() => navigate(`/project/${id}/debuggers`)}
        onMutableDefaults={() => navigate(`/project/${id}/mutable-defaults`)}
        onUnsafeCalls={() => navigate(`/project/${id}/unsafe-calls`)}
        onWeakHashes={() => navigate(`/project/${id}/weak-hashes`)}
        onIdentityComparisons={() => navigate(`/project/${id}/identity-comparisons`)}
        onBlockingCalls={() => navigate(`/project/${id}/blocking-calls`)}
        onCallCycles={() => navigate(`/project/${id}/call-cycles`)}
      />

      {/* main content */}
      <div className="flex-1 overflow-y-auto">
        {loading ? (
          <div className="p-12 text-slate-400 animate-pulse">Loading page...</div>
        ) : (
          <WikiContent content={pageContent} title={pageTitle} />
        )}
      </div>
    </div>
  );
}
