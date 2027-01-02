import { cardsQuery } from "./cards.mts";
import { hotspotsQuery } from "./hotspots.mts";
import { ownersQuery } from "./owners.mts";

const BASE = "/api";

function getHeaders(): Record<string, string> {
  const headers: Record<string, string> = { "Content-Type": "application/json" };
  const apiKey = localStorage.getItem("repowiki_api_key");
  if (apiKey) headers["x-api-key"] = apiKey;
  return headers;
}

export interface ScanRequest {
  path?: string;
  url?: string;
  language?: string;
  model?: string;
}

export interface ProjectInfo {
  id: string;
  name: string;
  status: string;
  total_files: number;
  total_lines: number;
  error?: string;
}

export interface WikiStructure {
  project_name: string;
  sidebar: SidebarItem[];
  pages: PageMeta[];
}

export interface SidebarItem {
  title: string;
  page_id: string;
  children?: SidebarItem[];
}

export interface PageMeta {
  id: string;
  title: string;
  order: number;
  parent_id: string;
}

export interface WikiPage {
  id: string;
  title: string;
  content: string;
}

export async function scanProject(req: ScanRequest): Promise<ProjectInfo> {
  const res = await fetch(`${BASE}/scan`, {
    method: "POST",
    headers: getHeaders(),
    body: JSON.stringify(req),
  });
  return res.json();
}

export function streamScanProgress(
  projectId: string,
  onProgress: (step: string) => void,
  onDone: (status: string) => void,
) {
  const es = new EventSource(`${BASE}/project/${projectId}/status`);
  es.onmessage = (e) => {
    const data = JSON.parse(e.data);
    if (data.step) onProgress(data.step);
    if (data.status) {
      onDone(data.status);
      es.close();
    }
    if (data.error) {
      onDone("error");
      es.close();
    }
  };
  es.onerror = () => {
    es.close();
    onDone("error");
  };
  return es;
}

export async function getWiki(projectId: string): Promise<WikiStructure> {
  const res = await fetch(`${BASE}/project/${projectId}/wiki`, { headers: getHeaders() });
  return res.json();
}

export async function getPage(projectId: string, pageId: string): Promise<WikiPage> {
  const res = await fetch(`${BASE}/project/${projectId}/wiki/${pageId}`, { headers: getHeaders() });
  return res.json();
}

export async function getFileContent(projectId: string, filePath: string) {
  const res = await fetch(`${BASE}/project/${projectId}/file/${filePath}`, { headers: getHeaders() });
  return res.json();
}

export interface ChatTurn {
  role: string;
  content: string;
}

export function streamChat(
  projectId: string,
  question: string,
  history: ChatTurn[],
  onChunk: (data: any) => void,
  onDone: () => void,
) {
  fetch(`${BASE}/project/${projectId}/chat`, {
    method: "POST",
    headers: getHeaders(),
    body: JSON.stringify({ question, history }),
  }).then(async (res) => {
    const reader = res.body?.getReader();
    const decoder = new TextDecoder();
    if (!reader) return;

    let buffer = "";
    while (true) {
      const { done, value } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });
      const lines = buffer.split("\n");
      buffer = lines.pop() || "";
      for (const line of lines) {
        if (line.startsWith("data: ")) {
          try {
            const data = JSON.parse(line.slice(6));
            onChunk(data);
            if (data.done) onDone();
          } catch {}
        }
      }
    }
    onDone();
  });
}

export interface MapEntry {
  rank: number;
  path: string;
  score: number;
  language: string;
  lines: number;
}

export interface RepoMap {
  root: string;
  file_count: number;
  entries: MapEntry[];
  error?: string;
}

export async function getRepoMap(projectId: string, top = 50): Promise<RepoMap> {
  const res = await fetch(`${BASE}/project/${projectId}/map?top=${top}`, { headers: getHeaders() });
  return res.json();
}

export interface HotspotEntry {
  path: string;
  touches: number;
  importers: number;
  score: number;
}

export interface HotspotsReport {
  root: string;
  commits: number;
  source: "local" | "github" | null;
  available: boolean;
  min_commits: number;
  entries: HotspotEntry[];
  since?: string;
  queried_files?: number;
  error?: string;
}

export async function getHotspots(
  projectId: string,
  options: { limit?: number; since?: string; githubHistory?: boolean } = {},
): Promise<HotspotsReport> {
  const res = await fetch(`${BASE}/project/${projectId}/hotspots${hotspotsQuery(options)}`, {
    headers: getHeaders(),
  });
  return res.json();
}

export interface OwnerCount {
  name: string;
  commits: number;
}

export interface FileOwnersEntry {
  path: string;
  commits: number;
  owners: Array<OwnerCount & { share: number }>;
}

export interface OwnersReport {
  root: string;
  commits: number;
  available: boolean;
  authors: OwnerCount[];
  files: FileOwnersEntry[];
  since?: string;
  partial_coverage?: string;
  error?: string;
}

export async function getOwners(
  projectId: string,
  options: { limit?: number; perFile?: number; since?: string } = {},
): Promise<OwnersReport> {
  const res = await fetch(`${BASE}/project/${projectId}/owners${ownersQuery(options)}`, {
    headers: getHeaders(),
  });
  return res.json();
}

export interface SymbolEntry {
  name: string;
  kind: string;
  description: string;
  module: string;
  page_id: string;
}

export interface SymbolsResponse {
  project_name: string;
  symbols: SymbolEntry[];
  error?: string;
}

export async function getSymbols(projectId: string): Promise<SymbolsResponse> {
  const res = await fetch(`${BASE}/project/${projectId}/symbols`, { headers: getHeaders() });
  return res.json();
}

export interface CallRelations {
  symbol: string;
  callers: string[];
  callees: string[];
  error?: string;
  candidates?: string[];
}

export async function getCallRelations(projectId: string, symbol: string): Promise<CallRelations> {
  const res = await fetch(`${BASE}/project/${projectId}/calls?symbol=${encodeURIComponent(symbol)}`, {
    headers: getHeaders(),
  });
  return res.json();
}

export interface ModuleCard {
  name: string;
  purpose: string;
  file_count: number;
  key_symbols: string[];
  extra_symbols: number;
  key_concepts: string[];
  entry_files: string[];
  extra_entries: number;
  in_cycle: boolean;
  hotspots: [string, number][];
  relationships: [string, string][];
  page_id: string;
}

export interface CardsHotspotsInfo {
  source: "local" | "github" | null;
  commits: number;
  available: boolean;
  min_commits: number;
  github_history_available: boolean;
  queried_files?: number;
}

export interface CardsResponse {
  project_name: string;
  cards: ModuleCard[];
  hotspots?: CardsHotspotsInfo;
  error?: string;
}

export async function getCards(
  projectId: string,
  options: { githubHistory?: boolean } = {},
): Promise<CardsResponse> {
  const res = await fetch(`${BASE}/project/${projectId}/cards${cardsQuery(options)}`, {
    headers: getHeaders(),
  });
  return res.json();
}

export interface DiffEntry {
  path: string;
  change: string; // M / A / D / R
  old_path?: string;
  rank: number | null; // position in the repo-wide PageRank order; null = unranked
  score: number;
  direct_dependents: number;
  transitive_dependents: number;
}

export interface DiffReview {
  root: string;
  refspec: string;
  file_count: number;
  changed: number;
  entries: DiffEntry[];
  error?: string;
}

export async function getDiffReview(projectId: string, refspec: string): Promise<DiffReview> {
  const res = await fetch(`${BASE}/project/${projectId}/diff`, {
    method: "POST",
    headers: getHeaders(),
    body: JSON.stringify({ refspec }),
  });
  return res.json();
}

export interface AffectedTestHit {
  path: string;
  hops: number;
  witness?: string[];
}

export interface AffectedChangedEntry {
  path: string;
  change: string;
  old_path?: string;
  tests: AffectedTestHit[];
}

export interface AffectedTestsResponse {
  root: string;
  changed: AffectedChangedEntry[];
  tests: string[];
  unindexed: string[];
  error?: string;
}

export interface AffectedTestsRequest {
  files?: string[];
  refspec?: string;
  depth?: number;
  explain?: boolean;
}

export async function getAffectedTests(
  projectId: string,
  req: AffectedTestsRequest,
): Promise<AffectedTestsResponse> {
  const res = await fetch(`${BASE}/project/${projectId}/affected-tests`, {
    method: "POST",
    headers: getHeaders(),
    body: JSON.stringify(req),
  });
  return res.json();
}

export interface DataflowClass {
  class: string;
  producers: string[];
  consumers: string[];
}

export interface DataflowResponse {
  root: string;
  classes: DataflowClass[];
  error?: string;
}

export async function getDataflow(projectId: string): Promise<DataflowResponse> {
  const res = await fetch(`${BASE}/project/${projectId}/dataflow`, { headers: getHeaders() });
  return res.json();
}

export interface ImportCycle {
  files: string[];
  witness: string[];
}

export interface ImportCyclesResponse {
  root: string;
  cycles: ImportCycle[];
  error?: string;
}

export async function getImportCycles(projectId: string): Promise<ImportCyclesResponse> {
  const res = await fetch(`${BASE}/project/${projectId}/cycles`, { headers: getHeaders() });
  return res.json();
}

export interface TestMapTestRef {
  path: string;
  symbols: string[];
}

export interface TestMapSource {
  path: string;
  tests: TestMapTestRef[];
}

export interface TestMapResponse {
  root: string;
  sources: TestMapSource[];
  untested_sources: string[];
  unreferencing_tests: string[];
  counts: {
    test_files: number;
    reached_sources: number;
    untested_sources: number;
    unreferencing_tests: number;
  };
  error?: string;
}

export async function getTestMap(projectId: string): Promise<TestMapResponse> {
  const res = await fetch(`${BASE}/project/${projectId}/testmap`, { headers: getHeaders() });
  return res.json();
}

export interface DeadCodeEntry {
  path: string;
  name: string;
  kind: "function" | "class";
  line: number;
  end_line: number;
}

export interface DeadCodeResponse {
  root: string;
  unreferenced: DeadCodeEntry[];
  counts: {
    python_files: number;
    definitions: number;
    unreferenced: number;
    parse_errors: number;
  };
  parse_errors: { path: string; error: string }[];
  error?: string;
}

export async function getDeadCode(projectId: string): Promise<DeadCodeResponse> {
  const res = await fetch(`${BASE}/project/${projectId}/dead-code`, { headers: getHeaders() });
  return res.json();
}

export interface UnusedImportEntry {
  path: string;
  name: string;
  source: string;
  kind: "import" | "from";
  line: number;
}

export interface UnusedImportsResponse {
  root: string;
  unused: UnusedImportEntry[];
  counts: {
    python_files: number;
    imports: number;
    unused: number;
    skipped_files: number;
    parse_errors: number;
  };
  parse_errors: { path: string; error: string }[];
  error?: string;
}

export async function getUnusedImports(projectId: string): Promise<UnusedImportsResponse> {
  const res = await fetch(`${BASE}/project/${projectId}/unused-imports`, { headers: getHeaders() });
  return res.json();
}

export interface UnusedDependencyEntry {
  name: string;
  manifest: string;
  group: string;
  requirement: string;
}

export interface UnusedDepsResponse {
  root: string;
  include_dev: boolean;
  unused: UnusedDependencyEntry[];
  counts: {
    manifests: number;
    declared: number;
    considered: number;
    unused: number;
    python_files: number;
    js_files: number;
    errors: number;
  };
  errors: { path: string; kind: string; error: string }[];
  partial_coverage?: string;
  error?: string;
}

export async function getUnusedDeps(projectId: string, includeDev = false): Promise<UnusedDepsResponse> {
  const query = includeDev ? "?include_dev=true" : "";
  const res = await fetch(`${BASE}/project/${projectId}/unused-deps${query}`, { headers: getHeaders() });
  return res.json();
}

export interface DeadModulesResponse {
  root: string;
  candidates: string[];
  counts: {
    python_files: number;
    candidates: number;
    entrypoints_skipped: number;
    tests_skipped: number;
    initializers_skipped: number;
  };
  notes: string;
  error?: string;
}

export async function getDeadModules(projectId: string): Promise<DeadModulesResponse> {
  const res = await fetch(`${BASE}/project/${projectId}/dead-modules`, { headers: getHeaders() });
  return res.json();
}

export interface ExportViolation {
  path: string;
  name: string;
  line: number;
}

export interface ExportsResponse {
  root: string;
  violations: ExportViolation[];
  counts: {
    python_files: number;
    modules_checked: number;
    violations: number;
    dynamic_all_skipped: number;
    parse_errors: number;
  };
  parse_errors: { path: string; error: string }[];
  notes: string;
  error?: string;
}

export async function getExports(projectId: string): Promise<ExportsResponse> {
  const res = await fetch(`${BASE}/project/${projectId}/exports`, { headers: getHeaders() });
  return res.json();
}

export interface RelativeImportEntry {
  path: string;
  line: number;
  module: string;
  target: string;
  reason: "not_found" | "outside_repository";
}

export interface RelativeImportError {
  path: string;
  line: number | null;
  error: string;
}

export interface RelativeImportsResponse {
  root: string;
  checked: number;
  unresolved: RelativeImportEntry[];
  errors?: RelativeImportError[];
  partial_coverage?: string;
  error?: string;
}

export async function getRelativeImports(projectId: string): Promise<RelativeImportsResponse> {
  const res = await fetch(`${BASE}/project/${projectId}/relative-imports`, { headers: getHeaders() });
  return res.json();
}

export interface ComplexityFunctionEntry {
  path: string;
  name: string;
  qualified_name: string;
  kind: string;
  signature: string;
  line: number;
  end_line: number;
  complexity: number;
  is_async: boolean;
}

export interface ComplexityResponse {
  root: string;
  counts: {
    python_files: number;
    functions: number;
    max_complexity: number;
    parse_errors: number;
    matched?: number;
    reported?: number;
  };
  functions: ComplexityFunctionEntry[];
  parse_errors: { path: string; line: number; error: string }[];
  notes: string;
  truncated?: boolean;
  partial_coverage?: string;
  error?: string;
}

export async function getComplexity(projectId: string): Promise<ComplexityResponse> {
  const res = await fetch(`${BASE}/project/${projectId}/complexity`, { headers: getHeaders() });
  return res.json();
}

export interface DuplicateOccurrence {
  path: string;
  name: string;
  qualified_name: string;
  kind: string;
  signature: string;
  line: number;
  end_line: number;
  is_async: boolean;
}

export interface DuplicateGroup {
  fingerprint: string;
  lines: number;
  is_async: boolean;
  occurrences: DuplicateOccurrence[];
}

export interface DuplicatesResponse {
  root: string;
  counts: {
    python_files: number;
    functions: number;
    duplicate_groups: number;
    duplicated_functions: number;
    parse_errors: number;
    matched?: number;
    reported?: number;
  };
  groups: DuplicateGroup[];
  parse_errors: { path: string; line: number; error: string }[];
  notes: string;
  truncated?: boolean;
  partial_coverage?: string;
  error?: string;
}

export async function getDuplicates(projectId: string): Promise<DuplicatesResponse> {
  const res = await fetch(`${BASE}/project/${projectId}/duplicates`, { headers: getHeaders() });
  return res.json();
}

export interface InheritanceClassEntry {
  path: string;
  name: string;
  qualified_name: string;
  line: number;
  bases: string[];
  resolved_bases: string[];
  unresolved_bases: string[];
}

export interface InheritanceResponse {
  root: string;
  classes: InheritanceClassEntry[];
  counts: {
    python_files: number;
    classes: number;
    resolved_bases: number;
    unresolved_bases: number;
    parse_errors: number;
  };
  parse_errors: { path: string; line: number; error: string }[];
  notes: string;
  error?: string;
}

export async function getInheritance(projectId: string): Promise<InheritanceResponse> {
  const res = await fetch(`${BASE}/project/${projectId}/inheritance`, { headers: getHeaders() });
  return res.json();
}

export interface CouplingModuleEntry {
  module: string;
  files: number;
  afferent: number;
  efferent: number;
  instability: number;
  imports: string[];
  imported_by: string[];
}

export interface CouplingResponse {
  root: string;
  counts: {
    modules: number;
    files: number;
    inter_module_edges: number;
  };
  modules: CouplingModuleEntry[];
  error?: string;
}

export async function getCoupling(projectId: string): Promise<CouplingResponse> {
  const res = await fetch(`${BASE}/project/${projectId}/coupling`, { headers: getHeaders() });
  return res.json();
}

export interface EnvVarUsage {
  path: string;
  line: number;
  language: string;
  source: string;
}

export interface EnvVarEntry {
  name: string;
  files: string[];
  usages: EnvVarUsage[];
}

export interface EnvVarsResponse {
  root: string;
  variables: EnvVarEntry[];
  counts: {
    python_files: number;
    js_files: number;
    variables: number;
    usages: number;
    dynamic_reads: number;
    parse_errors: number;
  };
  parse_errors: { path: string; error: string }[];
  partial_coverage?: string;
  error?: string;
}

export async function getEnvVars(projectId: string): Promise<EnvVarsResponse> {
  const res = await fetch(`${BASE}/project/${projectId}/env-vars`, { headers: getHeaders() });
  return res.json();
}

export interface MissingDocstringEntry {
  path: string;
  kind: string;
  name: string;
  line: number;
}

export interface DocstringsResponse {
  root: string;
  counts: {
    python_files: number;
    files_analyzed: number;
    modules_documented: number;
    modules_missing: number;
    definitions: number;
    definitions_documented: number;
    total: number;
    documented: number;
    missing: number;
    coverage: number;
    parse_errors: number;
  };
  missing: MissingDocstringEntry[];
  parse_errors: { path: string; line: number; error: string }[];
  notes: string;
  partial_coverage?: string;
  error?: string;
}

export async function getDocstrings(projectId: string): Promise<DocstringsResponse> {
  const res = await fetch(`${BASE}/project/${projectId}/docstrings`, { headers: getHeaders() });
  return res.json();
}

export interface MissingAnnotationEntry {
  path: string;
  kind: string;
  name: string;
  line: number;
  missing_parameters: string[];
  missing_return: boolean;
}

export interface AnnotationsResponse {
  root: string;
  counts: {
    python_files: number;
    files_analyzed: number;
    functions: number;
    fully_annotated: number;
    parameters: number;
    annotated_parameters: number;
    returns: number;
    annotated_returns: number;
    total: number;
    annotated: number;
    missing: number;
    coverage: number;
    parse_errors: number;
  };
  missing: MissingAnnotationEntry[];
  parse_errors: { path: string; line: number; error: string }[];
  notes: string;
  partial_coverage?: string;
  error?: string;
}

export async function getAnnotations(projectId: string): Promise<AnnotationsResponse> {
  const res = await fetch(`${BASE}/project/${projectId}/annotations`, { headers: getHeaders() });
  return res.json();
}

export interface TodoFindingEntry {
  path: string;
  line: number;
  column: number;
  tag: string;
  text: string;
}

export interface TodosResponse {
  root: string;
  counts: {
    python_files: number;
    files_analyzed: number;
    markers: number;
    tags: Record<string, number>;
    parse_errors: number;
  };
  findings: TodoFindingEntry[];
  parse_errors: { path: string; line: number; error: string }[];
  notes: string;
  partial_coverage?: string;
  error?: string;
}

export async function getTodos(projectId: string): Promise<TodosResponse> {
  const res = await fetch(`${BASE}/project/${projectId}/todos`, { headers: getHeaders() });
  return res.json();
}

export interface ExceptionFindingEntry {
  path: string;
  line: number;
  exception: string | null;
  kinds: string[];
}

export interface ExceptionsResponse {
  root: string;
  counts: {
    python_files: number;
    files_analyzed: number;
    handlers: number;
    flagged: number;
    bare: number;
    broad: number;
    pass_only: number;
    parse_errors: number;
  };
  findings: ExceptionFindingEntry[];
  parse_errors: { path: string; line: number; error: string }[];
  notes: string;
  partial_coverage?: string;
  error?: string;
}

export async function getExceptions(projectId: string): Promise<ExceptionsResponse> {
  const res = await fetch(`${BASE}/project/${projectId}/exceptions`, { headers: getHeaders() });
  return res.json();
}

export interface SecretFindingEntry {
  path: string;
  line: number;
  column: number;
  kind: string;
  identifier: string | null;
}

export interface SecretsResponse {
  root: string;
  counts: {
    files_scanned: number;
    findings: number;
    kinds: Record<string, number>;
  };
  findings: SecretFindingEntry[];
  notes: string;
  partial_coverage?: string;
  error?: string;
}

export async function getSecrets(projectId: string): Promise<SecretsResponse> {
  const res = await fetch(`${BASE}/project/${projectId}/secrets`, { headers: getHeaders() });
  return res.json();
}

export interface DebuggerFindingEntry {
  path: string;
  line: number;
  column: number;
  kind: string;
}

export interface DebuggersResponse {
  root: string;
  counts: {
    python_files: number;
    script_files: number;
    files_analyzed: number;
    findings: number;
    kinds: Record<string, number>;
    parse_errors: number;
  };
  findings: DebuggerFindingEntry[];
  parse_errors: { path: string; line: number; error: string }[];
  notes: string;
  partial_coverage?: string;
  error?: string;
}

export async function getDebuggers(projectId: string): Promise<DebuggersResponse> {
  const res = await fetch(`${BASE}/project/${projectId}/debuggers`, { headers: getHeaders() });
  return res.json();
}

export interface MutableDefaultFindingEntry {
  path: string;
  line: number;
  column: number;
  function: string;
  argument: string;
  kind: string;
}

export interface MutableDefaultsResponse {
  root: string;
  counts: {
    python_files: number;
    files_analyzed: number;
    findings: number;
    kinds: Record<string, number>;
    parse_errors: number;
  };
  findings: MutableDefaultFindingEntry[];
  parse_errors: { path: string; line: number; error: string }[];
  notes: string;
  partial_coverage?: string;
  error?: string;
}

export async function getMutableDefaults(projectId: string): Promise<MutableDefaultsResponse> {
  const res = await fetch(`${BASE}/project/${projectId}/mutable-defaults`, { headers: getHeaders() });
  return res.json();
}

export interface UnsafeCallFindingEntry {
  path: string;
  line: number;
  column: number;
  kind: string;
  function: string;
}

export interface UnsafeCallsResponse {
  root: string;
  counts: {
    python_files: number;
    files_analyzed: number;
    findings: number;
    kinds: Record<string, number>;
    parse_errors: number;
  };
  findings: UnsafeCallFindingEntry[];
  parse_errors: { path: string; line: number; error: string }[];
  notes: string;
  partial_coverage?: string;
  error?: string;
}

export async function getUnsafeCalls(projectId: string): Promise<UnsafeCallsResponse> {
  const res = await fetch(`${BASE}/project/${projectId}/unsafe-calls`, { headers: getHeaders() });
  return res.json();
}

export interface WeakHashFindingEntry {
  path: string;
  line: number;
  column: number;
  algorithm: string;
  function: string;
}

export interface WeakHashesResponse {
  root: string;
  counts: {
    python_files: number;
    files_analyzed: number;
    findings: number;
    algorithms: Record<string, number>;
    parse_errors: number;
  };
  findings: WeakHashFindingEntry[];
  parse_errors: { path: string; line: number; error: string }[];
  notes: string;
  partial_coverage?: string;
  error?: string;
}

export async function getWeakHashes(projectId: string): Promise<WeakHashesResponse> {
  const res = await fetch(`${BASE}/project/${projectId}/weak-hashes`, { headers: getHeaders() });
  return res.json();
}

export interface IdentityComparisonFindingEntry {
  path: string;
  line: number;
  column: number;
  operator: string;
  kind: string;
}

export interface IdentityComparisonsResponse {
  root: string;
  counts: {
    python_files: number;
    files_analyzed: number;
    findings: number;
    kinds: Record<string, number>;
    parse_errors: number;
  };
  findings: IdentityComparisonFindingEntry[];
  parse_errors: { path: string; line: number; error: string }[];
  notes: string;
  partial_coverage?: string;
  error?: string;
}

export async function getIdentityComparisons(projectId: string): Promise<IdentityComparisonsResponse> {
  const res = await fetch(`${BASE}/project/${projectId}/identity-comparisons`, { headers: getHeaders() });
  return res.json();
}

export interface BlockingCallFindingEntry {
  path: string;
  line: number;
  column: number;
  kind: string;
  function: string;
  callee: string;
}

export interface BlockingCallsResponse {
  root: string;
  counts: {
    python_files: number;
    files_analyzed: number;
    findings: number;
    kinds: Record<string, number>;
    parse_errors: number;
  };
  findings: BlockingCallFindingEntry[];
  parse_errors: { path: string; line: number; error: string }[];
  notes: string;
  partial_coverage?: string;
  error?: string;
}

export async function getBlockingCalls(projectId: string): Promise<BlockingCallsResponse> {
  const res = await fetch(`${BASE}/project/${projectId}/blocking-calls`, { headers: getHeaders() });
  return res.json();
}

export interface CallCycleEntry {
  functions: string[];
  witness: string[];
}

export interface CallCyclesResponse {
  root: string;
  counts: {
    python_files: number;
    files_analyzed: number;
    functions: number;
    cycles: number;
    parse_errors: number;
  };
  cycles: CallCycleEntry[];
  parse_errors: { path: string; line: number; error: string }[];
  notes: string;
  partial_coverage?: string;
  error?: string;
}

export async function getCallCycles(projectId: string): Promise<CallCyclesResponse> {
  const res = await fetch(`${BASE}/project/${projectId}/call-cycles`, { headers: getHeaders() });
  return res.json();
}
