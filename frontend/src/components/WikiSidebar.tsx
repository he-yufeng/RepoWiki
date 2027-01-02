import type { SidebarItem } from "../lib/api";

interface Props {
  sidebar: SidebarItem[];
  currentPageId: string;
  projectName: string;
  onNavigate: (pageId: string) => void;
  onChat: () => void;
  onHome: () => void;
  onMap?: () => void;
  onDiff?: () => void;
  onCards?: () => void;
  onSymbols?: () => void;
  onHotspots?: () => void;
  onOwners?: () => void;
  onAffectedTests?: () => void;
  onDataflow?: () => void;
  onCycles?: () => void;
  onTestMap?: () => void;
  onDeadCode?: () => void;
  onUnusedImports?: () => void;
  onUnusedDeps?: () => void;
  onEnvVars?: () => void;
  onDeadModules?: () => void;
  onExports?: () => void;
  onRelativeImports?: () => void;
  onInheritance?: () => void;
  onComplexity?: () => void;
  onDuplicates?: () => void;
  onCoupling?: () => void;
  onDocstrings?: () => void;
  onAnnotations?: () => void;
  onExceptions?: () => void;
  onTodos?: () => void;
  onSecrets?: () => void;
  onDebuggers?: () => void;
  onMutableDefaults?: () => void;
  onUnsafeCalls?: () => void;
  onWeakHashes?: () => void;
  onIdentityComparisons?: () => void;
  onBlockingCalls?: () => void;
  onCallCycles?: () => void;
}

export default function WikiSidebar({ sidebar, currentPageId, projectName, onNavigate, onChat, onHome, onMap, onDiff, onCards, onSymbols, onHotspots, onOwners, onAffectedTests, onDataflow, onCycles, onTestMap, onDeadCode, onUnusedImports, onUnusedDeps, onEnvVars, onDeadModules, onExports, onRelativeImports, onInheritance, onComplexity, onDuplicates, onCoupling, onDocstrings, onAnnotations, onExceptions, onTodos, onSecrets, onDebuggers, onMutableDefaults, onUnsafeCalls, onWeakHashes, onIdentityComparisons, onBlockingCalls, onCallCycles }: Props) {
  return (
    <aside className="w-64 bg-slate-50 border-r border-slate-200 flex flex-col h-full shrink-0">
      <div className="px-4 py-4 border-b border-slate-200">
        <button onClick={onHome} className="text-lg font-bold text-slate-800 hover:text-blue-600 transition-colors">
          <span className="text-blue-600">Repo</span>Wiki
        </button>
        <p className="text-xs text-slate-500 mt-1 truncate">{projectName}</p>
      </div>

      <nav className="flex-1 overflow-y-auto py-2">
        {sidebar.map((item) => (
          <div key={item.page_id || item.title}>
            {item.page_id ? (
              <button
                onClick={() => (item.page_id === "symbols" && onSymbols ? onSymbols() : onNavigate(item.page_id))}
                className={`w-full text-left px-4 py-2 text-sm transition-colors ${
                  currentPageId === item.page_id
                    ? "bg-blue-50 text-blue-700 font-medium"
                    : "text-slate-600 hover:bg-slate-100"
                }`}
              >
                {item.title}
              </button>
            ) : (
              <div className="px-4 pt-4 pb-1 text-xs font-semibold text-slate-400 uppercase tracking-wider">
                {item.title}
              </div>
            )}
            {item.children?.map((child) => (
              <button
                key={child.page_id}
                onClick={() => onNavigate(child.page_id)}
                className={`w-full text-left pl-8 pr-4 py-1.5 text-sm transition-colors ${
                  currentPageId === child.page_id
                    ? "bg-blue-50 text-blue-700 font-medium"
                    : "text-slate-500 hover:bg-slate-100"
                }`}
              >
                {child.title}
              </button>
            ))}
          </div>
        ))}
      </nav>

      <div className="border-t border-slate-200 p-3 space-y-2">
        {(onMap || onDiff || onCards || onHotspots || onOwners || onAffectedTests || onDataflow || onCycles || onTestMap || onDeadCode || onUnusedImports || onUnusedDeps || onEnvVars || onDeadModules || onExports || onRelativeImports || onInheritance || onComplexity || onDuplicates || onCoupling || onDocstrings || onAnnotations || onExceptions || onTodos || onSecrets || onDebuggers || onMutableDefaults || onUnsafeCalls || onWeakHashes || onIdentityComparisons || onBlockingCalls || onCallCycles) && (
          <div className="grid grid-cols-2 gap-2">
            {onMap && (
              <button
                onClick={onMap}
                className="px-2 py-1.5 border border-slate-300 text-slate-600 rounded-md text-xs font-medium hover:bg-slate-100 transition-colors"
              >
                Repo Map
              </button>
            )}
            {onDiff && (
              <button
                onClick={onDiff}
                className="px-2 py-1.5 border border-slate-300 text-slate-600 rounded-md text-xs font-medium hover:bg-slate-100 transition-colors"
              >
                Diff Review
              </button>
            )}
            {onCards && (
              <button
                onClick={onCards}
                className="px-2 py-1.5 border border-slate-300 text-slate-600 rounded-md text-xs font-medium hover:bg-slate-100 transition-colors"
              >
                Cards
              </button>
            )}
            {onHotspots && (
              <button
                onClick={onHotspots}
                className="px-2 py-1.5 border border-slate-300 text-slate-600 rounded-md text-xs font-medium hover:bg-slate-100 transition-colors"
              >
                Hotspots
              </button>
            )}
            {onOwners && (
              <button
                onClick={onOwners}
                className="px-2 py-1.5 border border-slate-300 text-slate-600 rounded-md text-xs font-medium hover:bg-slate-100 transition-colors"
              >
                File Owners
              </button>
            )}
            {onAffectedTests && (
              <button
                onClick={onAffectedTests}
                className="px-2 py-1.5 border border-slate-300 text-slate-600 rounded-md text-xs font-medium hover:bg-slate-100 transition-colors"
              >
                Affected Tests
              </button>
            )}
            {onDataflow && (
              <button
                onClick={onDataflow}
                className="px-2 py-1.5 border border-slate-300 text-slate-600 rounded-md text-xs font-medium hover:bg-slate-100 transition-colors"
              >
                Data Flow
              </button>
            )}
            {onCycles && (
              <button
                onClick={onCycles}
                className="px-2 py-1.5 border border-slate-300 text-slate-600 rounded-md text-xs font-medium hover:bg-slate-100 transition-colors"
              >
                Import Cycles
              </button>
            )}
            {onTestMap && (
              <button
                onClick={onTestMap}
                className="px-2 py-1.5 border border-slate-300 text-slate-600 rounded-md text-xs font-medium hover:bg-slate-100 transition-colors"
              >
                Test Map
              </button>
            )}
            {onDeadCode && (
              <button
                onClick={onDeadCode}
                className="px-2 py-1.5 border border-slate-300 text-slate-600 rounded-md text-xs font-medium hover:bg-slate-100 transition-colors"
              >
                Dead Code
              </button>
            )}
            {onUnusedImports && (
              <button
                onClick={onUnusedImports}
                className="px-2 py-1.5 border border-slate-300 text-slate-600 rounded-md text-xs font-medium hover:bg-slate-100 transition-colors"
              >
                Unused Imports
              </button>
            )}
            {onUnusedDeps && (
              <button
                onClick={onUnusedDeps}
                className="px-2 py-1.5 border border-slate-300 text-slate-600 rounded-md text-xs font-medium hover:bg-slate-100 transition-colors"
              >
                Unused Deps
              </button>
            )}
            {onEnvVars && (
              <button
                onClick={onEnvVars}
                className="px-2 py-1.5 border border-slate-300 text-slate-600 rounded-md text-xs font-medium hover:bg-slate-100 transition-colors"
              >
                Env Vars
              </button>
            )}
            {onDeadModules && (
              <button
                onClick={onDeadModules}
                className="px-2 py-1.5 border border-slate-300 text-slate-600 rounded-md text-xs font-medium hover:bg-slate-100 transition-colors"
              >
                Dead Modules
              </button>
            )}
            {onExports && (
              <button
                onClick={onExports}
                className="px-2 py-1.5 border border-slate-300 text-slate-600 rounded-md text-xs font-medium hover:bg-slate-100 transition-colors"
              >
                Export Checks
              </button>
            )}
            {onRelativeImports && (
              <button
                onClick={onRelativeImports}
                className="px-2 py-1.5 border border-slate-300 text-slate-600 rounded-md text-xs font-medium hover:bg-slate-100 transition-colors"
              >
                Relative Imports
              </button>
            )}
            {onInheritance && (
              <button
                onClick={onInheritance}
                className="px-2 py-1.5 border border-slate-300 text-slate-600 rounded-md text-xs font-medium hover:bg-slate-100 transition-colors"
              >
                Inheritance
              </button>
            )}
            {onComplexity && (
              <button
                onClick={onComplexity}
                className="px-2 py-1.5 border border-slate-300 text-slate-600 rounded-md text-xs font-medium hover:bg-slate-100 transition-colors"
              >
                Complexity
              </button>
            )}
            {onDuplicates && (
              <button
                onClick={onDuplicates}
                className="px-2 py-1.5 border border-slate-300 text-slate-600 rounded-md text-xs font-medium hover:bg-slate-100 transition-colors"
              >
                Duplicates
              </button>
            )}
            {onCoupling && (
              <button
                onClick={onCoupling}
                className="px-2 py-1.5 border border-slate-300 text-slate-600 rounded-md text-xs font-medium hover:bg-slate-100 transition-colors"
              >
                Coupling
              </button>
            )}
            {onDocstrings && (
              <button
                onClick={onDocstrings}
                className="px-2 py-1.5 border border-slate-300 text-slate-600 rounded-md text-xs font-medium hover:bg-slate-100 transition-colors"
              >
                Docstrings
              </button>
            )}
            {onAnnotations && (
              <button
                onClick={onAnnotations}
                className="px-2 py-1.5 border border-slate-300 text-slate-600 rounded-md text-xs font-medium hover:bg-slate-100 transition-colors"
              >
                Type Coverage
              </button>
            )}
            {onExceptions && (
              <button
                onClick={onExceptions}
                className="px-2 py-1.5 border border-slate-300 text-slate-600 rounded-md text-xs font-medium hover:bg-slate-100 transition-colors"
              >
                Exceptions
              </button>
            )}
            {onTodos && (
              <button
                onClick={onTodos}
                className="px-2 py-1.5 border border-slate-300 text-slate-600 rounded-md text-xs font-medium hover:bg-slate-100 transition-colors"
              >
                TODOs
              </button>
            )}
            {onSecrets && (
              <button
                onClick={onSecrets}
                className="px-2 py-1.5 border border-slate-300 text-slate-600 rounded-md text-xs font-medium hover:bg-slate-100 transition-colors"
              >
                Secrets
              </button>
            )}
            {onDebuggers && (
              <button
                onClick={onDebuggers}
                className="px-2 py-1.5 border border-slate-300 text-slate-600 rounded-md text-xs font-medium hover:bg-slate-100 transition-colors"
              >
                Debuggers
              </button>
            )}
            {onMutableDefaults && (
              <button
                onClick={onMutableDefaults}
                className="px-2 py-1.5 border border-slate-300 text-slate-600 rounded-md text-xs font-medium hover:bg-slate-100 transition-colors"
              >
                Mutable defaults
              </button>
            )}
            {onUnsafeCalls && (
              <button
                onClick={onUnsafeCalls}
                className="px-2 py-1.5 border border-slate-300 text-slate-600 rounded-md text-xs font-medium hover:bg-slate-100 transition-colors"
              >
                Unsafe calls
              </button>
            )}
            {onWeakHashes && (
              <button
                onClick={onWeakHashes}
                className="px-2 py-1.5 border border-slate-300 text-slate-600 rounded-md text-xs font-medium hover:bg-slate-100 transition-colors"
              >
                Weak hashes
              </button>
            )}
            {onIdentityComparisons && (
              <button
                onClick={onIdentityComparisons}
                className="px-2 py-1.5 border border-slate-300 text-slate-600 rounded-md text-xs font-medium hover:bg-slate-100 transition-colors"
              >
                Identity comparisons
              </button>
            )}
            {onBlockingCalls && (
              <button
                onClick={onBlockingCalls}
                className="px-2 py-1.5 border border-slate-300 text-slate-600 rounded-md text-xs font-medium hover:bg-slate-100 transition-colors"
              >
                Blocking calls
              </button>
            )}
            {onCallCycles && (
              <button
                onClick={onCallCycles}
                className="px-2 py-1.5 border border-slate-300 text-slate-600 rounded-md text-xs font-medium hover:bg-slate-100 transition-colors"
              >
                Call cycles
              </button>
            )}
          </div>
        )}
        <button
          onClick={onChat}
          className="w-full px-3 py-2 bg-blue-600 text-white rounded-md text-sm font-medium hover:bg-blue-700 transition-colors"
        >
          Ask a Question
        </button>
      </div>
    </aside>
  );
}
