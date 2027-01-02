# RepoWiki feature and command reference

## Features

- **Structured wiki** — project overview, per-module docs, auto-detected architecture with Mermaid diagrams, and a PageRank "start here" reading path.
- **Cross-linked pages**: a backticked symbol or file path that matches another wiki page becomes a link to it, as a relative `.md` link in Markdown and as in-page navigation in the HTML export. Fenced code blocks stay untouched, and a name defined on several pages links to the first one.
- **Symbol index**: a global index page collects every key symbol the analysis documents, grouped by kind and then by module, with each entry linking back to the module page that owns it. A project with no documented symbols skips the page.
- **Test map**: a page that lists, for each source file, the test files that import it and the names they pull from it, plus the source files no test imports and the test files that reach no product code at all. `repowiki testmap` exposes the same analysis in text or JSON, with `--check` exit codes for CI; the web Test Map page calls `GET /api/project/{id}/testmap` for the same report, links every file into the viewer, and filters sources, tests and symbols locally. Deterministic, like the call and data-flow views: "untested" here means "nothing imports it from a test", which is where to look, not a coverage claim.
- **Dead-code candidates**: `repowiki dead-code` lists top-level Python functions and classes with no static reference outside their own definition in the scanned Python files. Calls, imports, annotations, attribute access and `__all__` exports count as uses; decorated definitions count as used and test definitions are not candidates. `--format json` gives paths and exact line ranges; `--check` exits 1 for candidates or 2 for partial coverage or parse errors with none found. The web Dead Code page reads `GET /api/project/{id}/dead-code`, links each row into the file viewer and filters locally. Dynamic lookup and plugin entry points are not followed, so treat the list as a review shortlist, not proof of dead code.
- **Dead-module candidates**: `repowiki dead-modules` lists scanned regular Python modules with no inbound import edge from any other scanned file. Package `__init__.py` files, test code and scanner-known entry points are skipped; a test-only import still counts as a use. `--format json` gives sorted paths plus skip counts; `--check` exits 1 for candidates or 2 for partial coverage with none found, and `GET /api/project/{id}/dead-modules` serves the same report. The web Dead Modules page reads that endpoint, links every path into the file viewer and filters locally. Dynamic loading, packaging entry points and plugin registration are not followed, so this is a review shortlist, not proof a file can be deleted.
- **Unused-import candidates**: `repowiki unused-imports` lists imported names in regular Python modules that never appear as a name load in the same file. Aliases and dotted imports bind the local name correctly; string literals count conservatively because forward annotations may reference an import only by name. Package `__init__.py` files, star-import modules, `__future__` imports and imports inside `try` blocks are skipped and counted, so optional dependencies and re-exports do not flood the report. `--format json` gives path, binding, source statement, kind and line; `--check` exits 1 for candidates or 2 for incomplete analysis with none found. The web Unused Imports page reads `GET /api/project/{id}/unused-imports`, links each row to its line and filters locally. Shadowing and dynamic lookup are not modelled, so inspect each candidate before removing it.
- **Unused-dependency candidates**: `repowiki unused-deps` reads `pyproject.toml` project dependencies, `requirements*.txt` and `package.json` runtime dependencies, then reports declared packages whose Python AST imports or JavaScript/TypeScript import specifiers never mention them. `--include-dev` adds optional-dependencies, devDependencies and requirements-dev files; `--format json` gives name, manifest, group and requirement; `--check` exits 1 for candidates or 2 for incomplete analysis with none found, and `GET /api/project/{id}/unused-deps` (with `?include_dev=true`) serves the same report. The web Unused Dependencies page reads that endpoint, offers an include-dev toggle, links every row into the file viewer and filters locally by package, manifest, group or requirement. Common Python distribution aliases such as `python-dotenv`, `pyyaml` and `pillow` are mapped. Dynamic imports, plugin entry points, type packages and build-time configs are not modelled, so treat the list as a review shortlist.
- **Environment-variable usage**: `repowiki env-vars` reports literal `os.getenv`, `os.environ.get`, `os.environ.pop`, `os.environ.setdefault`, `os.environ[...]` and matching `from os import ...` aliases in Python AST, plus literal `process.env` and `import.meta.env` reads in JS/TS. `--format json` groups variables with files and per-line usages; `--declared FILE` compares them with a dotenv-style file and adds `undeclared`, and `--check` exits 1 for undeclared reads or 2 for partial coverage with none missing. `GET /api/project/{id}/env-vars` serves the same grouped report, and the web Env Vars page links each read to its source line and filters locally. Dynamic names, computed access and JS/TS comments or strings stay outside this static shortlist.
- **File owners**: `repowiki owners` ranks scanned files and their git commit authors from one bounded local `git log` pass over at most 500 non-merge commits, requiring the scanned directory to be the repository top level. JSON returns top files with per-file author counts and shares plus overall author counts; `--limit`, `--per-file` and `--since 30d`/`YYYY-MM-DD` (committer time) focus the report, and `GET /api/project/{id}/owners` serves the same payload. The sidebar's File Owners page reads that endpoint, filters by history window and shows top authors plus per-file shares linked into the file viewer. These are git commit authors for finding who to ask, not CODEOWNERS; a directory without usable local history returns `available: false`.
- **Export checks**: `repowiki check-exports` parses literal `__all__` lists, tuples, sets and string concatenations in Python modules and reports exported names with no matching module-level binding. Definitions, assignments inside module-level `if`/`try` blocks, and imports (including re-exports) count as defined; dynamic `__all__` expressions are skipped and counted. `--format json` gives path, name and line for each violation; `--check` exits 1 for violations or 2 for incomplete analysis with none found, and `GET /api/project/{id}/exports` serves the same report. The web Export Checks page reads that endpoint, links each violation to its source line and filters locally. Runtime star imports and dynamic `getattr` are not followed.
- **Affected tests**: `repowiki affected-tests` maps changed files to the test files that reach them through the static import graph. Pass repo-relative files or `--diff REFSPEC`, cap traversal with `--depth`, and choose text or JSON. Add `--explain` to include one shortest import path from each test to the changed file. Intermediate helpers are traversed but only test files are listed; paths missing from the index are reported separately. The same report is available in the web UI from the sidebar or Diff Review page.
- **Static callers**: `repowiki callers` answers which functions call a Python symbol, using the same-file, `self.` method and explicit-import rules of the deterministic call graph. Add `--transitive` (optionally with `--depth N`) to reach indirect callers, sorted by shortest hop count and carrying one shortest witness path each. Ambiguous bare names must be qualified, and CLI queries see the complete graph rather than the Mermaid rendering budget.
- **Static callees**: `repowiki callees` answers which functions a Python symbol calls, using the same deterministic graph. Direct mode lists only immediate callees; `--transitive` (with optional `--depth N`) lists every reachable callee nearest first with a shortest witness path from the queried symbol to each one. It is the forward counterpart of `callers`, not a claim about runtime dispatch.
- **Web call relations**: every entry in the web Symbol Index now has a `calls` link to a direct caller/callee view. Follow a qualified node in either direction without losing the static-call context; ambiguous short names offer the exact candidates instead of guessing. The page uses the same scanner-resolved graph as the CLI and clearly excludes dynamic dispatch.
- **Web hotspots**: the sidebar's Hotspots button shows the same churn × blast radius ranking as `repowiki hotspots`, with touches, direct importers, the score formula, and links into each file. Filter the view to a recent window, and when local history is thin ask the server to fetch bounded GitHub commit counts. A remote project scanned from a URL can use that fallback without a full clone.
- **Static call path**: `repowiki callpath` follows that same call graph from one function to another and prints one stable shortest route. Indexed definitions with no route return `null` instead of an error, so an honest "no path" is distinguishable from an unknown symbol. It reports scanner-resolved calls, not runtime dispatch.
- **Class data flow**: `repowiki dataflow` lists, for each project class, the functions that create it (constructor calls or return annotations) and the functions that receive it (parameter annotations), using the same deterministic Python AST as the wiki data-flow diagram. JSON gives each class with sorted `producers` and `consumers` lists; zero LLM calls, and no Mermaid rendering budget truncates the CLI or web view. The sidebar's Data Flow page shows the same report with links into the file viewer and a local filter over classes, producers and consumers.
- **Circular import view**: `repowiki cycles` reports every strongly connected group of files plus one real closed import path per group. The sidebar's Import Cycles page serves the same report through `GET /api/project/{id}/cycles`, links each member and witness path into the file viewer, and filters groups locally. It reads the resolved static import graph only, not every possible loop or runtime import.
- **Static call cycles**: `repowiki call-cycles` reuses the deterministic Python call graph with direct self-recursion included and reports every strongly connected group of functions plus one closed witness path per group. `--format json` gives functions, witness, function and cycle counts, parse errors and coverage notices; `--check` exits 1 for a cycle or 2 for partial coverage with none found. The web Call cycles page reads `GET /api/project/{id}/call-cycles`, links each function to its call relations and filters groups locally. Dynamic dispatch and unresolved calls stay outside the graph, so the report is a review shortlist, not proof of recursion.
- **Offline symbol search**: `repowiki symbols` finds Python classes, functions and class methods by a case-insensitive name substring, with signatures and exact source line ranges. Filter by kind or cap the result count; JSON includes the total and whether it was truncated. No LLM calls.
- **Relative import check**: `repowiki relative-imports` finds explicit Python relative imports whose local module target is missing, with source lines and CI exit codes. It accepts empty modules and namespace packages without executing the repository. The web Relative Imports page reads `GET /api/project/{id}/relative-imports` for the same report, links each unresolved import to its source line and filters by file, module, target, reason or line.
- **Class inheritance**: `repowiki inheritance` lists Python classes with the scanned classes they inherit from, resolving same-file bases, explicit imports that stay inside the scanned tree, and module-qualified bases. Other bases stay listed as unresolved. The web Class Inheritance page shows the same table with links to each class.
- **Module coupling**: `repowiki coupling` reports each module's afferent coupling (distinct other modules importing it), efferent coupling (distinct other modules it imports), instability Ce / (Ca + Ce) and the sorted `imports` / `imported_by` module names from the resolved import graph, using the same module grouping as the Mermaid module diagram. `GET /api/project/{id}/coupling` serves the same report, and the Module Coupling web page lists both dependency directions with local filtering and clickable module chips.
- **Function complexity**: `repowiki complexity` ranks Python functions and methods by cyclomatic complexity, starting at one and adding branches, loops, exception handlers, boolean decisions, comprehension filters and non-default match cases. Nested functions get their own entries instead of inflating the parent. `--min-complexity` and `--limit` focus the terminal report; JSON includes signatures and exact line ranges. The web Function Complexity page calls `GET /api/project/{id}/complexity`, links every function into the viewer and filters locally by name, path, signature and threshold. It is a review guide, not a maintainability score.
- **Duplicate functions**: `repowiki duplicates` reports identical Python function bodies shared across files, ignoring docstrings and declaration names. `--min-lines` sets the size floor and `--limit` caps groups; JSON includes stable fingerprints, compared line counts and exact source ranges. The web Duplicate Functions page reads `GET /api/project/{id}/duplicates` and filters locally by fingerprint, path, function name or threshold. Only exact AST shapes match, so review each group before refactoring.
- **Docstring coverage**: `repowiki docstrings` measures non-empty docstrings on Python modules, public top-level functions and classes, and public methods directly inside those classes, through static AST inspection. Names starting with an underscore, nested functions, nested classes and non-Python files are skipped; parse failures are reported instead of counted as missing. JSON lists every missing item with path, kind, name and line, plus coverage counts; `--check` exits 1 below `--min-coverage PERCENT` (default 100), or 2 for partial coverage or parse errors when the threshold passes. The web Docstring Coverage page reads `GET /api/project/{id}/docstrings`, links each item to the file viewer and filters by query and kind.
- **Type annotation coverage**: `repowiki annotations` measures annotated Python function and method parameters and return values with static AST inspection, including nested functions and private names. The first `self` or `cls` parameter of a method and lambdas are skipped; parse failures are reported instead of counted as unannotated. JSON lists every incomplete function with missing parameter names and return flag, plus coverage counts; `--check` exits 1 below `--min-coverage PERCENT` (default 100), or 2 for partial coverage or parse errors when the threshold passes. The web Type Coverage page reads `GET /api/project/{id}/annotations`, links each row to the file viewer and filters by query and kind.
- **TODO/FIXME comment audit**: `repowiki todos` tokenizes scanned Python files and reports case-sensitive whole-word TODO, FIXME, HACK, XXX and BUG markers in COMMENT tokens only, with path, line, column and trimmed comment text. Strings, docstrings and other languages are untouched; only the first marker in each comment is reported. JSON includes per-tag counts and parse errors. The web TODO Markers page reads `GET /api/project/{id}/todos`, links each marker to its source line and filters by query and tag.
- **Exception-handler audit**: `repowiki exceptions` parses scanned Python files with the standard AST and flags every `except` or `except*` handler that is bare, explicitly catches `Exception` or `BaseException`, or has a body made only of `pass` statements. JSON lists each flagged handler with path, line, written exception type and kinds, plus handler totals and parse errors; aliases and control flow are not resolved. The web Exception Handlers page reads `GET /api/project/{id}/exceptions`, links every row to its source line and filters by query and kind.
- **Hardcoded-secret pattern audit**: `repowiki secrets` scans scanned text files line by line for common credential formats and literal password, secret, token or API-key assignments. Placeholder values are skipped, matched values are never included in output, and sensitive files such as `.env` stay excluded by the scanner. JSON reports path, line, column, kind and optional identifier plus kind counts; `--check` exits 1 for findings or 2 for partial coverage with no findings. The web Secrets page reads `GET /api/project/{id}/secrets`, links each candidate to its source line and filters by query and kind. This is a static shortlist, not proof of a leaked credential.
- **Debugger entry-point audit**: `repowiki debuggers` parses scanned Python files with the standard AST and flags `breakpoint()` plus `set_trace`/`post_mortem` calls on imported `pdb`, `ipdb`, `pudb`, `web_pdb`, `rpdb` or `pdbpp` modules and their direct imports. JavaScript and TypeScript files match line-leading `debugger` statements only; strings, inline expressions and multi-line comments are not fully parsed. JSON reports path, line, column and kind plus kind counts, parse errors and coverage notices; `--check` exits 1 for findings or 2 for partial coverage with no findings. The web Debuggers page reads `GET /api/project/{id}/debuggers`, links each row to its source line and filters by query and kind. Findings are a static review shortlist, not a runtime proof.
- **Mutable default argument audit**: `repowiki mutable-defaults` parses scanned Python files with the standard AST and flags mutable list, dict and set literals and comprehensions, calls to `list`, `dict`, `set` or `bytearray`, and calls to directly or module-imported `collections.deque`, `defaultdict`, `OrderedDict` or `Counter` used as parameter defaults. JSON reports path, line, column, function, argument and kind plus kind counts, parse errors and coverage notices; `--check` exits 1 for findings or 2 for partial coverage with no findings. Findings do not prove the function mutates the default; class attributes and factory-based defaults are out of scope. The web Mutable Defaults page reads `GET /api/project/{id}/mutable-defaults`, links each row to its source line and filters by query and kind.
- **Unsafe call audit**: `repowiki unsafe-calls` parses scanned Python files with the standard AST and flags direct `eval`/`exec` calls, `os.system`/`os.popen`, `subprocess.run`/`Popen`/`call`/`check_call`/`check_output` with a literal truthy `shell` keyword, and `pickle`/`marshal` `load`/`loads` calls. Common module and symbol import aliases are resolved; local shadowing, indirect references and computed shell arguments are not modelled. JSON reports path, line, column, kind and function plus kind counts, parse errors and coverage notices; `--check` exits 1 for findings or 2 for partial coverage with no findings. The web Unsafe Calls page reads `GET /api/project/{id}/unsafe-calls`, links each row to its source line and filters by query and kind. Findings are a static review shortlist, not a runtime proof.
- **Weak hash audit**: `repowiki weak-hashes` parses scanned Python files with the standard AST and flags direct `hashlib.md5` / `hashlib.sha1` calls and `hashlib.new` with a literal `md5` or `sha1` name. Common module and symbol import aliases are resolved; calls marked `usedforsecurity=False` are skipped, while HMAC digest callables, local shadowing and indirect references are not modelled. JSON reports path, line, column, algorithm and function plus algorithm counts, parse errors and coverage notices; `--check` exits 1 for findings or 2 for partial coverage with no findings. The web Weak Hashes page reads `GET /api/project/{id}/weak-hashes`, links each row to its source line and filters by query and algorithm. Findings are a static review shortlist, not a runtime proof.
- **Identity comparison audit**: `repowiki identity-comparisons` parses scanned Python files with the standard AST and flags `is` / `is not` comparisons where either side is a literal other than `None` or a boolean, covering strings, bytes, numbers (including unary sign), containers and f-strings. Chained comparisons are checked pairwise; runtime aliasing and custom identity semantics are not modelled. JSON reports path, line, column, operator and kind plus kind counts, parse errors and coverage notices; `--check` exits 1 for findings or 2 for partial coverage with no findings. The web Identity Comparisons page reads `GET /api/project/{id}/identity-comparisons`, links each row to its source line and filters by query and operator. Findings are a static review shortlist, not a runtime proof.
- **Blocking async call audit**: `repowiki blocking-calls` parses scanned Python files with the standard AST and flags known synchronous blocking calls in the executable body of `async def` functions: `time.sleep`, `requests`/`httpx` synchronous helpers, `urllib.request.urlopen`, `subprocess.run`/`call`/`check_call`/`check_output`, `os.system`/`os.popen`, `input()` and direct `Popen(...).wait()`/`communicate()` chains. Nested regular functions, classes, lambdas, decorators, annotations and defaults are not attributed to the enclosing coroutine. Common import aliases are resolved; local shadowing, helper wrappers and variable-mediated waits are not modelled. JSON reports path, line, column, kind, async function and callee plus kind counts, parse errors and coverage notices; `--check` exits 1 for findings or 2 for partial coverage with no findings. The web Blocking Async Calls page reads `GET /api/project/{id}/blocking-calls`, links each row to its source line and filters by query and kind. Findings are a static review shortlist, not a runtime proof.
- **Knowledge cards**: a cards page distills every module to one card: purpose, file count, the symbols and concepts it exposes, its internal links, the entry file to open first, and, when the repo has usable git history, the files with the most commits. `GET /api/project/{id}/cards` serves the same structured cards. When local history is below the 10-commit floor and the checkout's origin is on GitHub, `?github_history=true` fills per-module hotspots from at most 10 indexed files, one bounded commits request each: modules take turns, files with more direct importers go first, and each card keeps its top three. Any failed request leaves the thin-history cards unchanged. The response's `hotspots` block reports `source` (`local`, `github` or `null`), `commits`, `min_commits`, `available`, `github_history_available` and, for GitHub counts, `queried_files`; the web Cards page shows where hotspots came from and offers a `Use GitHub history` button instead of calling the API on load. It is the fastest way to pick a starting point before reading anything longer.
- **Incremental re-runs**: the output directory keeps a `.repowiki-state.json` mapping each page to the inputs that generated it, so re-scanning only regenerates pages whose source changed and deletes pages of removed modules. JSON and HTML exports skip the write entirely when nothing changed. Pass `--full` to force a full rebuild. Unchanged pages also skip the LLM call itself: analysis results sit in a content-keyed SQLite cache (`~/.repowiki/cache.db`), so a re-scan after a small edit costs no API calls for untouched modules. To auto-refresh on commit, trigger a scan from `.git/hooks/post-commit` (`repowiki scan . --site -o docs/wiki &`) or from CI on push — the caches make that cheap, so no watcher daemon is needed.
- **Review order for a diff** — `repowiki diff . main...HEAD` ranks a change's files by real importance (repo-wide PageRank plus each file's blast radius: how many files import it), so a reviewer starts where the change actually matters. Deleted files sort last but stay listed; `--format json` hands the same review order to an agent.
- **Change hotspots** — `repowiki hotspots .` ranks the files that keep changing and that many files import: score = commits × (1 + direct importers), from local git history and the scanned import graph only, zero LLM calls. A file that churns often is likely to break next, and a widely imported one is expensive when it does; multiplying the two keeps noisy docs and stable foundations off the top of the list. It needs at least 10 commits of history and says so when the repo has less. A shallow clone can pass `--github-history` to ask the origin's GitHub API for per-file commit counts instead: at most 10 files, one request each, and the report says when it used GitHub counts. `--limit` caps the list and `--format json` hands the ranking to an agent. Pass `--since 30d` or `--since YYYY-MM-DD` to restrict both local and GitHub counts to one UTC window; the report includes the normalized timestamp, and the same 10-commit floor applies inside the window.
- **Import-aware ranking** — resolves Python and JS/TS imports before ranking files, and skips minified/generated bundles so they don't burn LLM context.
- **Symbol skeletons for oversized files** — a Python module too big for the per-file context budget used to contribute only its first 4,096 characters. Now the analyzer sees an ast-derived skeleton instead: every top-level class and function with its signature and docstring, so a 2,000-line module is read by structure, not by head.
- **Honest coverage reporting** — when the scan can't take the whole repo, it says so: the overview page and the CLI both flag partial coverage (files kept vs. candidates, oversized and excluded paths), so a wiki never quietly claims to be complete.
- **Failure-honest LLM calls** — rate limits and connection drops get retried with backoff; if a module still can't be analyzed, the run ends with a warning naming every placeholder module instead of quietly shipping a half-empty wiki.
- **Three output formats** — a Markdown directory to commit, structured JSON, or a self-contained HTML file to share (diagrams included).
- **Static site publishing**: `repowiki scan . --site` drops a docsify loader (`index.html` + `.nojekyll`) into the Markdown export, so the output directory can go straight onto GitHub Pages.
- **Web viewer + terminal chat**: a three-column browser UI, or `repowiki chat .` for grounded Q&A in the terminal. Chat is multi-turn: the conversation so far goes into each prompt, so follow-up questions work in both the web UI and the CLI. Every answer carries its sources at line precision: the CLI prints a `file:start-end` footer under each reply, and the web UI links each reference into a file viewer that opens the exact line range (`/project/<id>/file/<path>#L120-L140`-style links survive refresh and sharing). The zero-LLM analyses are in the web UI too: the sidebar's Repo Map, Diff Review, Hotspots, Affected Tests, Data Flow, Import Cycles, Test Map, Dead Code, Unused Imports, Unused Deps, Env Vars, Dead Modules, Export Checks, Complexity, Duplicates, Coupling, Docstrings, Type Coverage, TODOs, Exceptions, Debuggers, Mutable Defaults, Unsafe Calls and Secrets buttons serve the same ranked map, review order, churn ranking, test selection, class data-flow, circular-import, test-import, dead-code, unused-import, unused-dependency, environment-variable, dead-module, export-check, complexity, duplicate-function, module-coupling, docstring-coverage, type-annotation-coverage, TODO-marker, exception-handler, debugger-entry-point, mutable-default-argument, unsafe-call and secret-pattern reports the CLI prints, each row linking into the file viewer. A repo scanned from a URL is cached as a shallow clone, so diff refspecs there only reach the shallow history; scan a local full clone to diff arbitrary ranges. The built-in TF-IDF index (no embeddings service) persists across runs and reuses per-file chunks, so a second session on an unchanged repo starts warm and an edit to a few files rebuilds only their chunks instead of the whole index.
- **CLI-first** — no Docker, no database server, no browser required.

```bash
repowiki scan .                    # generate wiki
repowiki scan . --full             # rebuild every page, ignoring incremental state
repowiki scan . -f html --open     # open in browser
repowiki scan . -l zh              # Chinese output
repowiki chat .                    # multi-turn Q&A about the code, remembers the session
repowiki map .                     # ranked repo map, zero LLM calls
repowiki map . --format json       # prompt-ready ranked list for agents
repowiki diff . main...HEAD        # review order for a diff: importance + blast radius
repowiki diff . main...HEAD --importers 5  # show up to five direct importers per changed file
repowiki affected-tests . --diff main...HEAD  # tests that reach changed files through imports
repowiki hotspots .                # files that keep changing and many files import
repowiki hotspots . --format json  # churn x blast radius for agents
repowiki hotspots . --since 30d    # rank churn inside the last 30 days
repowiki dataflow . --format json  # which functions create and receive each class
repowiki dead-code . --format json # unreferenced top-level Python definitions
repowiki dead-code . --check       # CI exit code for dead-code candidates
repowiki dead-modules . --format json # scanned Python modules nobody imports
repowiki dead-modules . --check       # CI exit code for dead-module candidates
repowiki unused-imports . --format json # imported names with no static name load
repowiki unused-imports . --check       # CI exit code for unused imports
repowiki unused-deps . --format json    # declared dependencies never imported
repowiki unused-deps . --include-dev --check # include dev/optional groups in CI
repowiki env-vars . --format json       # environment variables read by Python and JS/TS
repowiki env-vars . --declared .env.example --check # CI check for undeclared reads
repowiki owners .                      # scanned files ranked by git commit authors
repowiki owners . --format json        # per-file owners and shares for agents
repowiki owners . --since 90d --limit 10 # recent history only, top ten files
repowiki check-exports . --format json # literal __all__ names missing from their module
repowiki check-exports . --check       # CI exit code for undefined exports
repowiki inheritance . --format json   # Python classes and their scanned base classes
repowiki coupling . --format json      # module afferent/efferent coupling and instability
repowiki complexity . --min-complexity 5 --format json # Python functions ranked by decision points
repowiki duplicates . --min-lines 4 --format json # identical Python function bodies across files
repowiki docstrings . --format json    # missing public Python docstrings
repowiki docstrings . --check --min-coverage 80 # CI coverage threshold
repowiki annotations . --format json   # missing Python parameter and return annotations
repowiki annotations . --check --min-coverage 80 # CI annotation coverage threshold
repowiki exceptions . --format json    # bare, broad and pass-only exception handlers
repowiki todos . --format json         # TODO/FIXME/HACK/XXX/BUG markers in Python comments
repowiki debuggers . --format json     # leftover breakpoint/pdb/debugger entry points
repowiki debuggers . --check           # CI exit code for debugger entry points
repowiki mutable-defaults . --format json # mutable Python default arguments
repowiki mutable-defaults . --check    # CI exit code for mutable defaults
repowiki unsafe-calls . --format json  # eval/exec, shell and unsafe deserialization candidates
repowiki unsafe-calls . --check        # CI exit code for unsafe call candidates
repowiki weak-hashes . --format json   # md5/sha1 hash constructor candidates
repowiki weak-hashes . --check         # CI exit code for weak hash candidates
repowiki identity-comparisons . --format json # is/is not comparisons against non-singleton literals
repowiki identity-comparisons . --check       # CI exit code for identity comparison candidates
repowiki blocking-calls . --format json # blocking calls inside async Python functions
repowiki blocking-calls . --check       # CI exit code for blocking async call candidates
repowiki call-cycles . --format json   # mutual and direct static Python call cycles
repowiki call-cycles . --check         # CI exit code for call cycles
repowiki secrets . --format json       # hardcoded secret pattern candidates, values redacted
repowiki secrets . --check             # CI exit code for secret candidates
repowiki scan . --site             # markdown export plus a GitHub Pages-ready loader
```

### Trace an import chain

Run this from a local RepoWiki checkout, or substitute paths from your own repository:

```bash
repowiki trace . src/repowiki/core/graph.py src/repowiki/core/models.py --format json
```

`trace` follows imports from the source file to the target file and returns one shortest chain. Use paths relative to the repository root. It makes no LLM calls and sees only the imports the static scan resolves. With `--format json`, `path` and `hops` are `null` when both files are indexed but no chain is found. An unindexed endpoint is a usage error. If the scan is partial, the warning goes to stderr so stdout remains JSON.

### Find static callers

```bash
repowiki callers . src/repowiki/core/graph.py:shortest_import_path --format json
```

`callers` uses the deterministic Python call graph rather than the file-level import graph. Pass `file.py:function` or `file.py:Class.method` when a bare name is defined more than once. By default only direct callers are listed: JSON contains the resolved `symbol` and a sorted `callers` array. An indexed symbol with no callers returns an empty list; unknown symbols and ambiguous names are usage errors. The analysis covers same-file calls, `self.` methods, explicit `from x import f` calls (including aliases), imported class methods called as `Class.method`, and functions called through a direct `import m [as alias]` binding. It does not guess instance attributes, chained attributes, dynamic dispatch or local shadowing. CLI queries use the complete graph, not the capped Mermaid rendering.

Add `--transitive` to follow calls through intermediate functions:

```bash
repowiki callers . src/repowiki/core/callgraph.py:_collect_defs --transitive --depth 2 --format json
```

In transitive mode JSON `callers` becomes an array of `{caller, hops, path}` entries, ordered by shortest `hops` and then caller id. `path` is one shortest call chain from the caller to the queried symbol, picking the alphabetically first next hop on ties, so cycles and longer branches cannot take over the witness. Text mode prints the hop count, caller, and witness path for each match. `--depth N` limits results to N hops and requires `--transitive`; without it the walk reaches every caller. The queried symbol is never listed as its own caller, an indexed symbol with no reachable callers returns an empty list, and the default direct text and JSON output is byte-for-byte unchanged. Partial scans still warn on stderr so JSON on stdout stays clean.

### Find static callees

```bash
repowiki callees . src/repowiki/core/callgraph.py:transitive_callers --transitive --depth 2 --format json
```

`callees` resolves the symbol with the same rules as `callers`. Direct JSON contains a sorted `callees` array; transitive mode returns `{callee, hops, path}` entries, ordered by shortest `hops` and then callee id. Each `path` starts at the queried symbol and ends at that callee, choosing the alphabetically first next hop on ties, so cycles and longer branches cannot take over the witness. `--depth N` requires `--transitive`; the queried symbol is never listed as its own callee, and partial scan warnings stay on stderr so stdout remains JSON.

### Trace a static call path

```bash
repowiki callpath . src/repowiki/core/callgraph.py:build_call_edges src/repowiki/core/callgraph.py:_collect_defs --format json
```

`callpath` answers how one function reaches another through calls, where `trace` only follows file imports. It resolves both endpoints with the same rules as `callers` and returns one deterministic shortest route, so a loop or a longer lexicographically earlier branch cannot take over the answer. JSON contains `source`, `target`, `path` and `hops`; a function reaching itself is a single-node path with `0` hops, and an indexed pair with no route returns `null` for both fields. Unknown or ambiguous endpoints are usage errors that name the side to fix. The result describes edges found by the static scanner, not runtime dispatch or execution reachability, and partial scans still warn on stderr so stdout stays JSON.

### Trace data flow through classes

```bash
repowiki dataflow . --format json
```

`dataflow` reads the same deterministic Python AST view that the wiki architecture page renders: for each project class it reports the functions that create it (a constructor call or a return annotation) and the functions that receive it (a parameter annotation). JSON contains `root` and a `classes` array sorted by class node id, each with sorted `producers` and `consumers` lists. Only classes that take part in at least one edge are listed, a function that both creates and receives the same class is treated as a transform and omitted from that class's edges, and the CLI sees the complete graph rather than the Mermaid rendering budget. Ambiguous names or dynamic construction stay unresolved instead of being guessed, and partial scans still warn on stderr so stdout stays JSON. In the web UI, the Data Flow page calls `GET /api/project/{id}/dataflow` for the same `{root, classes}` report, links class and function nodes into the file viewer, and filters classes, producers and consumers locally.

### Search Python symbols

```bash
repowiki symbols . shortest_import --format json
repowiki symbols . Parser --kind class --limit 20
```

`symbols` searches top-level Python functions, classes and methods by a case-insensitive substring of the name or qualified name. Each result includes the file, qualified name, kind, signature and source line range. Sorting is deterministic; `--kind` accepts `class`, `function` or `method`, and `--limit` defaults to 50. JSON reports `total`, `count` and `truncated`. Nested functions, dynamic attributes and non-Python symbols are outside this static view. Invalid Python files appear in `errors` and on stderr; partial scan coverage also stays off stdout in JSON mode.

### See what a file affects

```bash
repowiki impact . src/repowiki/core/models.py --depth 2 --format json
```

`impact` follows imports in reverse to find which files depend on the target. It lists each importer once, sorted by the number of import hops and then by path. Use `--depth 1` for direct importers or omit it for every reachable importer. JSON includes `dependents` with each `path` and `distance`, plus `direct` and `total` counts within the requested depth. An indexed file with no importers returns an empty list; an unindexed file is a usage error. Like `trace`, this is a local static scan, not a list of runtime callers.

### Find circular imports

```bash
repowiki cycles .
repowiki cycles . --check --format json
```

`cycles` groups files that can reach one another through imports. Each group includes a real loop you can follow to decide which import to break. The JSON `files` list is the full group; `witness` is one closed path, not every possible loop. In the web UI, the Import Cycles page calls `GET /api/project/{id}/cycles` for the same `{root, cycles}` report, shows every group with links into the file viewer, and filters groups by file or witness path.

Use `--check` in CI: exit `1` if a loop was found, `2` if coverage is partial and no loop was found, or `0` if the scan finished without finding a loop. Without `--check`, a report with loops still exits successfully. This checks resolved imports in the local scan, not runtime or dynamic imports.

### Keep imports pointing the right way

An import can break your layering without creating a cycle. For example, check that RepoWiki's core does not import its web server:

```bash
repowiki check-imports . --from src/repowiki/core --to src/repowiki/server --format json
```

Each scope is a file or directory relative to the repository root. The check reports the exact importer and dependency paths, in sorted order. Reverse imports are not violations, and without `--transitive` neither are chains through a third scope. A `1` means at least one direct import broke the rule; `2` means the scan was partial with no known violation, or the rule is invalid. Both scopes must match indexed files and must not overlap. A `0` means no violation in the completed scan, not that dynamic imports, ignored files or unresolved module aliases were checked.

When the boundary must hold at any distance, add `--transitive`:

```bash
repowiki check-imports . --from src/repowiki/core --to src/repowiki/server --transitive
```

Every file in `--from` that reaches `--to` through resolved imports is then a violation, and each one reports a single shortest chain as its witness (`path` in JSON, including the endpoints and every intermediate file), picking the alphabetically first next hop on ties so the output is stable. Exit codes match the direct check, the flag combines with `--rules`, and the default direct-only output is byte-for-byte unchanged. A clean transitive pass still only covers the scanned static graph.

For several architecture boundaries, keep an ordered JSON array in a file and check all of them with one scan:

```json
[
  {"from": "src/repowiki/core", "to": "src/repowiki/server"},
  {"from": "src/repowiki/ingest", "to": "src/repowiki/server"}
]
```

```bash
repowiki check-imports . --rules architecture-rules.json --format json
```

The JSON result contains a `rules` array in the same order, each with its own `from`, `to` and `violations`. Invalid, empty or duplicate rules are rejected before scanning, and `--rules` cannot be combined with `--from` or `--to`. Any real violation exits `1`, even when coverage is partial; otherwise partial coverage exits `2`. The original two-option form and its output are unchanged.

### Find broken relative imports

```bash
repowiki relative-imports . --check --format json
```

`relative-imports` parses Python with the standard AST, including imports inside functions and multiline statements. For `from .foo import bar`, it checks the `foo` module target. For `from . import foo`, it checks the explicit `foo` submodule. Existing Python source, stub, bytecode or native-extension files, package initializers and directories that can act as namespace packages all count as targets, including empty files. Target paths are only inspected for existence; no repository code is executed.

JSON contains `root`, the number of `checked` targets and an `unresolved` array with `path`, `line`, `module`, `target` and `reason`. A target outside the repository is reported as `outside_repository`. Invalid Python appears in `errors` and on stderr. This check does not validate imported symbol names, dynamic re-exports, absolute imports or third-party packages. With `--check`, known unresolved targets exit `1`; otherwise incomplete scanning or parsing exits `2`; a complete analysis with no known unresolved target exits `0`. Viewing the report without `--check` succeeds even when findings exist. The same report is available from `GET /api/project/{id}/relative-imports`; the web Relative Imports page links every unresolved import to its source line, shows parse errors and partial coverage, and filters rows locally.

### Export the whole import graph

```bash
repowiki graph . --format json
```

`graph` exports every indexed file with its language and line count, plus every resolved import edge as an `{importer, dependency}` pair. Files and edges are sorted for byte-stable output, including files that have no imports. JSON also contains `root`; if coverage is partial, `partial_coverage` gives the reason. Text mode prints the same edges after a file/edge count. This is a read-only view of the local static scan, not a runtime or dynamic-import model, and it does not turn partial coverage into a command failure.

### Inspect test imports from the terminal

```bash
repowiki testmap . --format json
repowiki testmap . --check
```

`testmap` uses the same deterministic Test Map analysis as the wiki, with no model calls. JSON lists each source file's importing tests and imported symbols, plus source files with no test imports and test files that reach no product code. Text mode prints the same relationships and counts. Test files and symbols are sorted for byte-stable output. In the web UI, the Test Map page calls `GET /api/project/{id}/testmap` for the same report, links every path into the file viewer, and lets you filter by file path, test path or symbol.

With `--check`, known gaps exit `1`; partial coverage with no known gaps exits `2`; a complete scan with no known gaps exits `0`. Viewing the report without `--check` succeeds even when gaps exist. “No test imports” describes only this static import map, not test execution or code coverage.

### Review unreferenced Python definitions

```bash
repowiki dead-code . --format json
repowiki dead-code . --check
```

`dead-code` parses Python files with the standard AST and reports top-level functions and classes whose name never appears outside their own definition in any parsed Python file. Calls, imports (including aliases), annotations, attribute access and names listed in `__all__` count as references. Decorated definitions count as used because decorators often register handlers at runtime, dunder definitions are skipped, and definitions under test paths are not candidates. JSON includes `root`, `unreferenced` entries with `path`, `name`, `kind`, `line` and `end_line`, plus `counts` and `parse_errors`. Text mode prints the same entries and caveat. In the web UI, the Dead Code page calls `GET /api/project/{id}/dead-code`, links each definition to its exact line range and filters by file, name or kind. With `--check`, any candidate exits `1`; partial coverage or an unparsed Python file with no candidates exits `2`. Dynamic lookups, framework conventions and plugin entry points are outside the static model, so the list is a shortlist to inspect, not proof that code is dead.

### Find Python modules nobody imports

```bash
repowiki dead-modules . --format json
repowiki dead-modules . --check
```

`dead-modules` builds the same resolved import graph as `graph` and reports regular Python files with no inbound edge. Package initializers, test code and scanner-known entry points (`main.py`, `__main__.py`, `scripts/`, `entrypoints/` and friends) are skipped and counted separately; importing a module only from tests still marks it as used. JSON contains `root`, a sorted `candidates` array and `counts` (`python_files`, `candidates`, `entrypoints_skipped`, `tests_skipped`, `initializers_skipped`), plus the static-model caveat. The same report is available from `GET /api/project/{id}/dead-modules`. With `--check`, any candidate exits `1`; partial coverage with no candidates exits `2`. Dynamic loading, packaging entry points and plugin registration are outside the static model, so review each candidate before deleting it.

### Review unused Python imports

```bash
repowiki unused-imports . --format json
repowiki unused-imports . --check
```

`unused-imports` parses Python modules with the standard AST and reports explicit imports whose local binding is never loaded anywhere in the same file. `import x.y` binds `x`, imports with `as` bind the alias, and names in string literals count conservatively because forward annotations can reference imports by name. Package `__init__.py` files, modules containing `from ... import *`, `__future__` imports and imports inside `try` blocks are skipped and counted in `skipped_files`; those patterns usually represent re-exports or optional dependencies. JSON lists `path`, `name`, `source`, `kind` and `line` for each candidate plus `counts` and `parse_errors`. The Unused Imports web page fetches `GET /api/project/{id}/unused-imports`, links each import to its source line and filters by file, binding, statement or kind. With `--check`, any candidate exits `1`; partial coverage or skipped/parse-error analysis with no candidates exits `2`. Shadowing and dynamic imports stay outside the static model, so inspect the shortlist before deleting an import.

### Review declared dependencies nobody imports

```bash
repowiki unused-deps . --format json
repowiki unused-deps . --include-dev --check
```

`unused-deps` reads dependency declarations without executing the project: `[project].dependencies` and `[project.optional-dependencies]` in `pyproject.toml`, every `requirements*.txt` (and `requirements/*.txt`), and `dependencies`, `devDependencies`, `peerDependencies` and `optionalDependencies` in `package.json`. Runtime groups are checked by default; `--include-dev` adds optional groups, devDependencies and requirements files whose names mention dev, test, lint, doc or ci. Python imports come from the AST (including imports inside `try` blocks) and JavaScript/TypeScript package specifiers come from static import, export-from, require and dynamic-import patterns; relative paths and Node built-ins are ignored. JSON contains `root`, `include_dev`, `unused` entries (`name`, `manifest`, `group`, `requirement`), `counts` (`manifests`, `declared`, `considered`, `unused`, `python_files`, `js_files`, `errors`) and `errors` tagged `manifest` or `source`. A small alias table maps common distribution names such as `python-dotenv` to `dotenv`, `pyyaml` to `yaml`, `pillow` to `PIL`, `beautifulsoup4` to `bs4` and `scikit-learn` to `sklearn`. `GET /api/project/{id}/unused-deps` serves the same report and accepts `include_dev=true`. The web Unused Dependencies page reads that endpoint, offers an include-dev toggle, links every row into the file viewer and filters locally by package, manifest, group or requirement. With `--check`, any candidate exits `1`; partial coverage or parse errors with no candidates exits `2`. Dynamic imports, plugin entry points, type packages and build-time configs stay outside the static model, so inspect each candidate before removing a dependency.

### Review environment-variable reads

```bash
repowiki env-vars . --format json
repowiki env-vars . --declared .env.example --check
```

`env-vars` collects literal environment-variable reads without running the project. Python AST covers `os.getenv`, `os.environ.get`, `os.environ.pop`, `os.environ.setdefault`, `os.environ[...]` and aliases imported from `os`; JS/TS patterns cover `process.env.NAME`, bracketed `process.env["NAME"]`, `import.meta.env.NAME` and its bracketed form. JSON groups each variable with its sorted files and per-line usages (`path`, `line`, `language`, `source`) and counts `python_files`, `js_files`, `variables`, `usages`, `dynamic_reads` and `parse_errors`. `--declared FILE` reads a dotenv-style file or one-name-per-line list and adds `declared` and `undeclared`; with `--check`, undeclared reads exit `1` and partial coverage or parse errors with nothing undeclared exit `2`. `GET /api/project/{id}/env-vars` serves the same report, and the web Env Vars page links each usage into the file viewer and filters locally by variable, file, language or source. Dynamic names, computed access and JS/TS comments or strings are not resolved, so treat matches as a review shortlist.

### See file owners from git history

```bash
repowiki owners . --format json
repowiki owners . --since 90d --limit 10 --per-file 3
```

`owners` runs one bounded `git log` pass over scanned files (at most 500 non-merge commits) and ranks files by commit count, with the top authors and their share per file plus overall author counts. Author names come from the mailmap-aware `%aN` field and are grouped by exact name. `--limit` caps files and authors, `--per-file` caps owners per file, and `--since` accepts `YYYY-MM-DD`, an ISO UTC timestamp or a day window such as `30d`, compared against committer time. The scanned directory must be the repository top level; nested directories and repositories without usable local history return `available: false`. Merge commits are skipped, and this is a shortlist of git commit authors for finding who to ask, not CODEOWNERS. The web File Owners page reads the same `GET /api/project/{id}/owners` report, filters by history window, shows top authors and per-file shares, and links each file into the viewer.

### Check Python `__all__` exports

```bash
repowiki check-exports . --format json
repowiki check-exports . --check
```

`check-exports` parses Python modules with the standard AST and checks literal `__all__` assignments written as lists, tuples, sets or string concatenations. A name counts as defined when the module binds it at module scope: functions, classes, assignments, annotated assignments, names assigned inside module-level `if`/`for`/`with`/`try` blocks, and imports (including re-exports). Non-literal `__all__` expressions are skipped and counted in `dynamic_all_skipped`. JSON contains `root`, `violations` entries with `path`, `name` and `line`, `counts` and `parse_errors`. With `--check`, any violation exits `1`; partial coverage or parse errors with no violations exits `2`. The same report is available from `GET /api/project/{id}/exports`. Runtime star imports and dynamic `getattr` stay outside the static model.

### See the class hierarchy

```bash
repowiki inheritance . --format json
```

`inheritance` parses Python files with the standard AST and lists every class with its base expressions. A base resolves to another scanned class when it names a class in the same file, comes from an explicit import that resolves inside the scanned tree, or uses a module-qualified name whose module resolves inside the tree. Third-party, dynamic and unimported bases stay in `unresolved_bases` and are counted, never guessed. JSON contains `root`, a `classes` array (`path`, `name`, `qualified_name`, `line`, `bases`, `resolved_bases`, `unresolved_bases`), `counts` (`python_files`, `classes`, `resolved_bases`, `unresolved_bases`, `parse_errors`) and `parse_errors`. The web Class Inheritance page serves the same report with a local filter and links to the class definitions.


### Measure module coupling

```bash
repowiki coupling .
repowiki coupling . --format json
```

`coupling` groups scanned files into the same modules the Mermaid module diagram uses: paths under `src`, `lib`, `pkg`, `internal` or `app` map to their child directory, other paths to their first directory, and top-level files to `root`. `afferent` (Ca) counts distinct other modules importing the module, `efferent` (Ce) counts distinct other modules it imports, and `instability` is Ce / (Ca + Ce), or 0 when the module has no cross-module edges. Many file-level imports between two modules still count as one dependency. JSON contains `root`, `counts` (`modules`, `files`, `inter_module_edges`) and `modules` entries with `module`, `files`, `afferent`, `efferent`, `instability`, and sorted `imports` / `imported_by` module lists, ordered most unstable first, then by afferent coupling and name. `GET /api/project/{id}/coupling` serves the same report. The web Module Coupling page reads that endpoint, lists each module's outgoing and incoming dependencies, and filters locally by module name or dependency with a minimum instability threshold. It reads the resolved static import graph only.


### Rank functions by decision points

```bash
repowiki complexity . --min-complexity 5 --limit 20 --format json
```

`complexity` parses Python files with the standard AST and reports top-level functions, class methods and nested functions. Scores start at one and add `if` and `elif` branches, loops, exception handlers, extra boolean operands, conditional expressions, comprehension filters and non-default or guarded match cases. Nested function bodies never count toward their parent. JSON contains exact line ranges, signatures, kind and async markers, sorted by descending complexity and then path and name. `--min-complexity` filters entries and `--limit` caps the report; counts distinguish all discovered functions from matching and reported rows. The web Function Complexity page reads `GET /api/project/{id}/complexity`, links each entry to its source and offers local text and threshold filters. Parse failures and partial scans stay visible. These decision-point counts are review guides, not maintainability scores or runtime coverage claims.

`duplicates` parses Python files with the standard AST and groups functions whose bodies serialize identically after docstrings are removed. Function names and signatures are reported but do not make otherwise identical bodies different; async functions stay separate from sync functions. A group is reported only when it occurs in at least two files, though it keeps every matching occurrence in those files. `--min-lines` counts the declaration plus code lines outside a leading docstring, and `--limit` caps groups after sorting by size. JSON includes a stable twelve-character fingerprint, paths, qualified names, signatures and line ranges; parse failures and partial scans remain visible. The web Duplicate Functions page reads `GET /api/project/{id}/duplicates`, links every occurrence into the file viewer and filters locally by fingerprint, path, name, signature and minimum lines. Formatting-only rewrites do not match, so the report is a focused review guide rather than semantic clone detection.


### Find tests affected by a change

```bash
repowiki affected-tests . src/repowiki/core/graph.py --format json
repowiki affected-tests . --diff main...HEAD
repowiki affected-tests . --diff main...HEAD --depth 2
repowiki affected-tests . --diff main...HEAD --explain --format json
```

`affected-tests` maps each changed file to the test files that reach it through the scanned import graph. Pass one or more repo-relative paths, or use `--diff REFSPEC` to read changed files from git. The two forms are mutually exclusive. `--depth` accepts a hop count of at least `1`. Intermediate helpers and modules are traversed, but only paths recognized as test files are reported; a changed test file includes itself at `0` hops. Paths absent from the current index, such as deleted files, are listed under `unindexed`.

JSON includes `root`, a `changed` array with `path`, `change`, optional `old_path` and hop-sorted test hits, a deduplicated sorted `tests` list, and `unindexed`. Add `--explain` to add a `witness` path from each test to the changed file (a changed test itself gets a one-file witness); default JSON stays unchanged. If the scan is partial, `partial_coverage` and a stderr warning carry the same notice as the other analysis commands. Text output prints the same relationships grouped by changed file, with the witness indented under each hit when `--explain` is given. In the web UI, the Affected Tests page sends the same changed-files, refspec, depth and explain options to `POST /api/project/{id}/affected-tests`, links each changed file and test to the file viewer, and shows witness paths when enabled. The command and page are a static selection report, not a coverage claim: dynamic imports, environment-dependent imports, fixture auto-loading and test-runner discovery are outside the graph. The CLI exits `0` unless arguments or the refspec are invalid.

### Follow imports across Python subprojects

For a Python monorepo, run `trace`, `impact`, or `diff` from the repository root rather than from one package. Source files in a subproject's `src/` directory can be linked to importers elsewhere in the repo when the scan also includes the subproject's `pyproject.toml`. For example, an import of `rules.scoring` can link to `packages/rules/src/rules/scoring.py` from `packages/runner/src/runner/dispatch.py`:

```bash
repowiki trace . packages/runner/src/runner/dispatch.py packages/rules/src/rules/scoring.py
```

The existing root and top-level `src/` matches take precedence. If several subprojects supply the same unresolved module, RepoWiki leaves the import unlinked rather than choosing one. This does not install packages or interpret build configuration; it only uses the files in the scan.
