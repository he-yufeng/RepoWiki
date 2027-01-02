# RepoWiki 功能与命令参考

## 核心功能

- **结构化 wiki** — 项目概览、逐模块文档、自动识别的架构（含 Mermaid 图），以及基于 PageRank 的"从这里开始读"路径。
- **页面交叉链接**：页面里反引号包住的符号名或文件路径，如果正好对应另一个 wiki 页面，就会自动变成指向那一页的链接（Markdown 里是相对 .md 链接，HTML 导出里是页内跳转）。围栏代码块原样保留；同一个名字被多个页面定义时，链到第一个页面。
- **全局符号索引**：索引页汇总分析记录的所有关键符号，先按类别（class、function 等）分组，组内再按模块归类，每个符号都链回所属模块页；没有记录符号的项目不生成该页。
- **测试地图**：一页列出每个源码文件被哪些测试文件 import、测试从它那里拿了哪些名字，同时点名没有任何测试 import 的源码文件、以及没有碰到任何产品代码的测试文件。`repowiki testmap` 在终端提供同样的文本或 JSON 分析，`--check` 可给 CI 返回明确退出码；Web 的 Test Map 页面通过 `GET /api/project/{id}/testmap` 读取同一份报告，每个文件都能点进查看器，并可在本地按文件、测试或符号筛选。和调用图、数据流图一样是确定性产出：这里的「无测试」只表示「没有测试 import 它」，是「去哪找测试」的路标，不是覆盖率结论。
- **死代码候选**：`repowiki dead-code` 列出扫描到的 Python 文件中，在自身定义之外没有任何静态引用的顶层函数和类。调用、导入、类型标注、属性访问和 `__all__` 导出都算引用；带装饰器的定义按已使用处理，测试路径里的定义不作为候选。`--format json` 给出路径和精确行区间；`--check` 发现候选退出 1，扫描不完整或有解析失败但没有候选时退出 2。Web 的 Dead Code 页面通过 `GET /api/project/{id}/dead-code` 读取同一份报告，每行都能点进文件查看器对应行区间，并可在本地按文件、名称或类别筛选。动态查找和插件入口不在静态模型内，这份清单是待人工检查的短名单，不是「已经确认无用」的证明。
- **无人导入模块候选**：`repowiki dead-modules` 列出扫描到的普通 Python 模块中，没有任何其他已扫描文件通过静态导入边引用它们的条目。包的 `__init__.py`、测试代码和扫描器已知的入口文件都会跳过；只在测试里被导入也算已使用。`--format json` 给出排序后的路径和各类跳过计数；`--check` 发现候选退出 1，扫描不完整但没有候选时退出 2；`GET /api/project/{id}/dead-modules` 返回同一份报告。Web 的 Dead Modules 页面通过该接口读取同一份报告，每个路径都能点进文件查看器，并可在本地按路径筛选。动态加载、打包入口和插件注册不在静态模型内，这份清单是待人工检查的短名单，不是文件可删的证明。
- **未使用导入候选**：`repowiki unused-imports` 找出普通 Python 模块里导入后在同一文件中从未作为名字被读取的绑定。别名和带点导入按实际本地名统计；字符串字面量保守地算作使用，因为前向标注可能只在字符串里引用导入名。包的 `__init__.py`、含 `from ... import *` 的模块、`__future__` 导入和 `try` 块内的导入都会跳过并计入 `skipped_files`，避免重导出和可选依赖刷屏。`--format json` 给出每项候选的路径、绑定名、原语句、类型和行号；`--check` 发现候选项退出 1，扫描不完整或跳过/解析失败但没有候选时退出 2。Web 的 Unused Imports 页面通过 `GET /api/project/{id}/unused-imports` 读取同一份报告，每行链接到源码行，并可在本地按文件、绑定、语句或类型筛选。导入遮蔽和动态导入不在静态模型内，删导入前请逐条检查。
- **导出检查**：`repowiki check-exports` 解析 Python 模块里的字面量 `__all__`（列表、元组、集合或字符串拼接），报告列出了却没有对应模块级绑定的名字。函数、类、赋值、类型标注赋值、模块级 `if`/`try` 块里的赋值以及导入（含重导出）都算已定义；动态 `__all__` 表达式会跳过并计数。`--format json` 给出每项违规的路径、名字和行号；`--check` 发现违规退出 1，扫描不完整但没有违规时退出 2，`GET /api/project/{id}/exports` 返回同一份报告。Web 的 Export Checks 页面通过该接口读取同一份报告，每行链接到源码行，并可在本地按路径或导出名筛选。运行期 star import 和动态 `getattr` 不在静态模型内。
- **未使用依赖候选**：`repowiki unused-deps` 读取 `pyproject.toml` 的 project 依赖、`requirements*.txt` 和 `package.json` 的运行时依赖，报告已声明但扫描到的 Python AST 导入与 JavaScript/TypeScript 导入语句都没提到的包。`--include-dev` 额外检查 optional-dependencies、devDependencies 和 requirements-dev 文件；`--format json` 给出名字、清单、分组和声明串；`--check` 发现候选退出 1，扫描不完整但没有候选时退出 2，`GET /api/project/{id}/unused-deps`（支持 `?include_dev=true`）返回同一份报告。Web 的 Unused Dependencies 页面读取该接口，提供是否包含开发/可选依赖的开关，每行链接到文件查看器，并可按包名、清单、分组或声明串本地筛选。`python-dotenv`、`pyyaml`、`pillow` 等常见 Python 分发名会映射到导入名。动态导入、插件入口、类型包和构建时配置不在静态模型内，请把结果当作待复核短名单。
- **环境变量读取**：`repowiki env-vars` 报告 Python AST 中字面量的 `os.getenv`、`os.environ.get`、`os.environ.pop`、`os.environ.setdefault`、`os.environ[...]` 以及 `from os import ...` 别名，也报告 JS/TS 中字面量的 `process.env` 与 `import.meta.env` 读取。`--format json` 按变量分组并给出文件和逐行读取位置；`--declared FILE` 与 dotenv 风格文件或名单对照并增加 `undeclared`，`--check` 发现未声明读取退出 1，扫描不完整且没有未声明项时退出 2。`GET /api/project/{id}/env-vars` 返回同一份分组报告，Web 的 Env Vars 页面把每条读取链接到源码行，并可在本地按变量、文件、语言或来源筛选。动态名称、计算属性以及 JS/TS 注释或字符串不在静态模型内。
- **文件作者**：`repowiki owners` 用一次有界的本地 `git log`（最多 500 个非合并提交）统计扫描文件与作者，要求扫描目录是仓库顶层。JSON 返回提交最多的文件、每个文件的作者提交数与占比，以及仓库级作者计数；`--limit`、`--per-file` 与按提交者时间过滤的 `--since 30d`/`YYYY-MM-DD` 控制范围，`GET /api/project/{id}/owners` 返回同一份数据。侧栏的 File Owners 页面读取同一份报告，可按历史窗口筛选，展示作者排行与每个文件的作者占比，并可点进文件查看器。这些是帮助找负责人询问的 git 提交作者，不是 CODEOWNERS；没有可用本地历史的目录返回 `available: false`。
- **受影响测试**：`repowiki affected-tests` 按静态导入图把改动文件映射到能到达它的测试文件。可以直接传仓库相对路径，或用 `--diff REFSPEC` 取 git 改动，`--depth` 限制跳数，支持文本和 JSON；加 `--explain` 会为每个受影响测试给出到改动文件的一条最短导入路径。中间 helper 只用于传递，结果只列测试文件；未索引的路径单独列出。Web UI 侧栏和 Diff Review 页面也能打开同样的报告。
- **静态调用方**：`repowiki callers` 回答哪些函数调用了某个 Python 符号，沿用调用图已有的同文件、`self.` 方法和显式 import 解析规则。加 `--transitive`（可配 `--depth N`）可继续追间接调用方，结果按最短跳数稳定排序，并为每个调用方给出一条最短 witness 路径。裸函数名有歧义时要求补全路径和类名；CLI 查询使用完整图，不受 Mermaid 展示节点的裁剪预算影响。
- **静态调用链**：`repowiki callpath` 沿同一张调用图从一个函数走到另一个函数，打印一条稳定最短路线。两端都已索引但无路时返回 `null` 而不是报错，把"没有路径"和"符号不存在"分开。它描述扫描器解析出的调用边，不代表运行时分派。
- **类数据流**：`repowiki dataflow` 列出每个项目类的 `producers`（构造函数调用或返回类型标注所在函数）和 `consumers`（接收该类参数标注的函数），与 wiki 架构页的数据流图使用同一份确定性 Python AST 视图。JSON 按类节点 id 排序，每个类给出已排序的 `producers` 和 `consumers` 列表；全程零 LLM 调用，CLI 和 Web 视图都不受 Mermaid 展示预算截断。侧栏的 Data Flow 页面展示同一份报告，节点可点进文件查看器，并能在本地按类名、生产者或消费者筛选。
- **循环导入视图**：`repowiki cycles` 报告每个强连通文件分组，并为每组给出一条真实闭合导入路径。侧栏的 Import Cycles 页面通过 `GET /api/project/{id}/cycles` 读取同一份报告，组内文件和 witness 路径都能点进文件查看器，并可在本地按路径筛选。它只读取已解析的静态导入图，不枚举所有可能的环，也不代表运行时导入。
- **静态调用环**：`repowiki call-cycles` 复用同一张确定性 Python 调用图，并把直接自递归纳入边，报告每个强连通函数分组及其中的一条闭合 witness 路径。`--format json` 给出函数列表、witness、函数与环计数、解析错误和覆盖提示；`--check` 发现调用环退出 1，扫描不完整但没有调用环时退出 2。Web 的 Call cycles 页面读取 `GET /api/project/{id}/call-cycles`，每个函数可点进调用关系页，并可在本地筛选分组。动态分派和未解析调用不在图内，这份报告是待复核清单，不是递归证明。
- **离线符号搜索**：`repowiki symbols` 按不区分大小写的名称子串查找 Python 类、函数和类方法，给出签名和精确源码行区间。可以按类型过滤、限制条数，JSON 同时给出命中总数和是否截断，全程不调用模型。
- **相对导入检查**：`repowiki relative-imports` 找出本地模块目标不存在的显式 Python 相对导入，给出源码行和 CI 退出码。空模块和命名空间包都能识别，不执行被检查的仓库。Web 的 Relative Imports 页面通过 `GET /api/project/{id}/relative-imports` 读取同一份报告，每行链接到源码行，并可在本地按文件、导入模块、目标、原因或行号筛选。
- **类继承关系**：`repowiki inheritance` 列出 Python 类及其继承的被扫描类；解析同文件基类、扫描树内的显式导入和模块限定基类，其余基类留作未解析。Web 的 Class Inheritance 页面提供同一张表并链接到每个类定义。
- **模块耦合**：`repowiki coupling` 基于已解析的 import 图报告每个模块的传入耦合（有多少个其他模块 import 它）、传出耦合（它 import 了多少个其他模块）、不稳定度 Ce / (Ca + Ce)，以及排序后的 `imports` / `imported_by` 依赖模块名单，模块划分与 Mermaid 模块图一致。`GET /api/project/{id}/coupling` 提供同一份报告；Web 的 Module Coupling 页面展示两个方向的依赖，支持本地筛选和点击模块名跳转。
- **函数复杂度**：`repowiki complexity` 按圈复杂度给 Python 函数和方法排序，从 1 开始，分支、循环、异常处理、布尔判断、推导式条件和非默认 match 分支都会计入。嵌套函数单独列出，不重复算进外层。`--min-complexity` 和 `--limit` 用来收窄终端报告；JSON 带函数签名和准确行号。Web 的 Function Complexity 页面通过 `GET /api/project/{id}/complexity` 读取同一份报告，每个函数都能点进源码，并可按名称、路径、签名和阈值筛选。它只是审查入口，不是可维护性评分。
- **重复函数**：`repowiki duplicates` 报告跨文件共享的相同 Python 函数体，比较时忽略 docstring 和声明名。`--min-lines` 设定行数下限，`--limit` 限制组数；JSON 给出稳定指纹、比较行数和准确源码区间。Web 的 Duplicate Functions 页面通过 `GET /api/project/{id}/duplicates` 读取同一份报告，并可按指纹、路径、函数名或阈值在本地筛选。它只匹配完全相同的 AST 结构，重构前仍需逐组复核。
- **文档字符串覆盖率**：`repowiki docstrings` 静态检查 Python 模块、公开顶层函数和类以及类内公开方法是否有非空 docstring。下划线开头的名字、嵌套函数、嵌套类和非 Python 文件不计入；解析失败的文件会被报告，不会算成缺失。JSON 列出每个缺失项的路径、种类、名字和行号，并带覆盖率统计；`--check` 在覆盖率低于 `--min-coverage PERCENT`（默认 100）时退出 1，阈值通过但扫描不完整或有解析错误时退出 2。Web 的 Docstring Coverage 页面通过 `GET /api/project/{id}/docstrings` 读取同一份报告，把每项链接到文件查看器，并可按关键字和种类筛选。
- **类型标注覆盖率**：`repowiki annotations` 静态检查 Python 函数和方法的参数与返回值类型标注，包含嵌套函数和私有名字；方法首个 `self` 或 `cls` 参数与 lambda 跳过，解析失败会报告而不算未标注。JSON 列出每个未补齐的函数、缺失参数名和 return 标志以及覆盖率统计；`--check` 在覆盖率低于 `--min-coverage PERCENT`（默认 100）时退出 1，阈值通过但扫描不完整或有解析错误时退出 2。Web 的 Type Coverage 页面读取 `GET /api/project/{id}/annotations`，逐行链接文件查看器，并支持关键字与种类筛选。
- **TODO/FIXME 注释审计**：`repowiki todos` 用 tokenize 检查已扫描的 Python 文件，只报告 COMMENT token 中区分大小写的完整单词 TODO、FIXME、HACK、XXX 和 BUG，给出路径、行号、列号和去掉标记后的注释文本。字符串、docstring 和其他语言不扫描，每条注释只报告第一个标记。JSON 带各标签计数和解析错误。Web 的 TODO Markers 页面读取 `GET /api/project/{id}/todos`，逐行链接源码并支持关键字和标签筛选。
- **异常处理审计**：`repowiki exceptions` 用标准 AST 检查已扫描的 Python 文件，标出裸 `except`、显式捕获 `Exception` 或 `BaseException`，以及处理块只有 `pass` 语句的 `except` / `except*`。JSON 给每个命中项的路径、行号、源码中的异常类型、类别，以及处理块总数和解析错误；不解析别名和控制流。Web 的 Exception Handlers 页面读取 `GET /api/project/{id}/exceptions`，逐行链接源码并支持关键字和类别筛选。
- **硬编码密钥模式审计**：`repowiki secrets` 逐行扫描已纳入的文本文件，查找常见凭据格式以及字面量 password、secret、token 或 API key 赋值。占位值会跳过，匹配到的原值不会出现在输出中，`.env` 等敏感文件仍由扫描器排除。JSON 报告路径、行号、列号、类型和可选变量名以及各类型计数；`--check` 在有命中时退出 1，无命中但扫描不完整时退出 2。Web 的 Secrets 页面读取 `GET /api/project/{id}/secrets`，把每个候选项链接到源码行，并可按关键字和类型筛选。这是静态审查清单，不是密钥泄露的证明。
- **调试入口审计**：`repowiki debuggers` 用标准 AST 检查已扫描的 Python 文件，标出 `breakpoint()` 以及对已导入 `pdb`、`ipdb`、`pudb`、`web_pdb`、`rpdb` 或 `pdbpp` 模块及其直接导入的 `set_trace`/`post_mortem` 调用。JavaScript 和 TypeScript 文件只匹配行首的 `debugger` 语句，字符串、行内表达式和多行注释不做完整解析。JSON 报告路径、行号、列号、类别、各类别计数、解析错误和覆盖提示；`--check` 在有命中时退出 1，无命中但扫描不完整时退出 2。Web 的 Debuggers 页面读取 `GET /api/project/{id}/debuggers`，逐行链接源码并支持关键字和类别筛选。这是静态审查清单，不是运行时证明。
- **可变默认参数审计**：`repowiki mutable-defaults` 用标准 AST 检查已扫描的 Python 文件，标出作为参数默认值的可变 list、dict、set 字面量和推导式，对 `list`、`dict`、`set`、`bytearray` 的调用，以及对直接或模块导入的 `collections.deque`、`defaultdict`、`OrderedDict`、`Counter` 的调用。JSON 报告路径、行号、列号、函数名、参数名、类别、各类别计数、解析错误和覆盖提示；`--check` 在有命中时退出 1，无命中但扫描不完整时退出 2。命中不代表函数真的修改了默认值；类属性和工厂式默认值不在范围内。Web 的 Mutable Defaults 页面读取 `GET /api/project/{id}/mutable-defaults`，逐行链接源码并支持关键字和类别筛选。
- **危险调用审计**：`repowiki unsafe-calls` 用标准 AST 检查已扫描的 Python 文件，标出直接 `eval`/`exec` 调用、`os.system`/`os.popen`、带字面量真值 `shell` 关键字的 `subprocess.run`/`Popen`/`call`/`check_call`/`check_output`，以及 `pickle`/`marshal` 的 `load`/`loads` 调用。解析常见的模块与符号导入别名；不建模局部覆盖、间接引用和计算得到的 shell 参数。JSON 报告路径、行号、列号、类别、函数名、各类别计数、解析错误和覆盖提示；`--check` 在有命中时退出 1，无命中但扫描不完整时退出 2。Web 的 Unsafe Calls 页面读取 `GET /api/project/{id}/unsafe-calls`，逐行链接源码并支持关键字和类别筛选。这是静态审查清单，不是运行时证明。
- **弱哈希审计**：`repowiki weak-hashes` 用标准 AST 检查已扫描的 Python 文件，标出直接调用 `hashlib.md5` / `hashlib.sha1`，以及用字面量 `md5` 或 `sha1` 名称调用 `hashlib.new` 的位置。解析常见的模块与符号导入别名；带 `usedforsecurity=False` 的调用会跳过，HMAC 摘要回调、局部覆盖和间接引用不在建模范围内。JSON 报告路径、行号、列号、算法和函数名，并附带算法计数、解析错误和覆盖提示；`--check` 在有命中时退出 1，无命中但扫描不完整时退出 2。Web 的 Weak Hashes 页面读取 `GET /api/project/{id}/weak-hashes`，逐行链接源码并支持关键字和算法筛选。这是静态审查清单，不是运行时证明。
- **身份比较审计**：`repowiki identity-comparisons` 用标准 AST 检查已扫描的 Python 文件，标出任一侧为 `None` 和布尔值以外字面量的 `is` / `is not` 比较，覆盖字符串、bytes、数字（含一元正负号）、容器和 f-string。链式比较逐对检查；不建模运行时别名和自定义身份语义。JSON 报告路径、行号、列号、运算符、类别，以及各类别计数、解析错误和覆盖提示；`--check` 在有命中时退出 1，无命中但扫描不完整时退出 2。Web 的 Identity Comparisons 页面读取 `GET /api/project/{id}/identity-comparisons`，逐行链接源码并支持关键字和运算符筛选。这是静态审查清单，不是运行时证明。
- **异步阻塞调用审计**：`repowiki blocking-calls` 用标准 AST 检查已扫描的 Python 文件，标出 `async def` 可执行函数体中已知的同步阻塞调用：`time.sleep`、`requests`/`httpx` 同步辅助函数、`urllib.request.urlopen`、`subprocess.run`/`call`/`check_call`/`check_output`、`os.system`/`os.popen`、`input()` 以及直接链式调用的 `Popen(...).wait()`/`communicate()`。嵌套普通函数、类、lambda、装饰器、类型标注和默认值不归到外层协程；解析常见导入别名，不建模局部覆盖、辅助封装和经变量保存的 wait 调用。JSON 报告路径、行号、列号、类别、异步函数名和 callee，并附带类别计数、解析错误和覆盖提示；`--check` 在有命中时退出 1，无命中但扫描不完整时退出 2。Web 的 Blocking Async Calls 页面读取 `GET /api/project/{id}/blocking-calls`，逐行链接源码并支持关键字和类别筛选。这是静态审查清单，不是运行时证明。
- **知识卡片**：卡片页把每个模块压成一张卡片：一句话用途、文件数、暴露的符号与关键概念、模块内链接、最先该打开的入口文件；仓库有可用 git 历史时，还会标出提交次数最多的改动热点文件。`GET /api/project/{id}/cards` 提供同一份结构化卡片；本地历史不足 10 个提交且检出的 origin 在 GitHub 时，带 `?github_history=true` 会最多查询 10 个已索引文件，每个文件一次有上限的 commits 请求，按模块轮流挑选、模块内优先直接引用者更多的文件，每张卡片保留前三名，任一请求失败则保持薄历史结果不变。响应的 `hotspots` 块给出 `source`（`local`、`github` 或 `null`）、`commits`、`min_commits`、`available`、`github_history_available`，使用 GitHub 计数时还有 `queried_files`；Web 的 Cards 页面展示热点来源，并用 `Use GitHub history` 按钮按需请求，不在页面加载时自动调用。在长文档之前先翻一遍卡片，是挑入口最快的方式。
- **增量重跑**：输出目录里的 `.repowiki-state.json` 记录每个页面由哪些输入生成，再次扫描只重新生成源码有变化的页面，并清理被删模块对应的页面；JSON 和 HTML 导出在内容没有变化时直接不写盘。加 `--full` 可强制全量重建。没变的页面连 LLM 调用都省掉：分析结果存在按内容寻址的 SQLite 缓存里（`~/.repowiki/cache.db`），小改之后重扫对没动的模块零 API 调用。想提交后自动刷新，在 `.git/hooks/post-commit` 里触发一次 `repowiki scan . --site -o docs/wiki &`，或在 CI 里 push 后跑一次——缓存保证了它足够便宜，不需要常驻监听进程。
- **diff 的评审顺序** — `repowiki diff . main...HEAD` 把一个变更涉及的文件按真实重要性排序（仓库全局 PageRank，外加每个文件的爆炸半径：有多少文件 import 它），评审从真正要紧的地方开始读。被删文件排在最后但不会消失；`--format json` 把同一份评审顺序交给 agent。
- **改动热点** — `repowiki hotspots .` 把「一直改」和「很多文件 import」两个维度乘在一起排序：分数 = 提交次数 ×（1 + 直接引用者数），只用本地 git 历史和扫描出的 import 图，零 LLM 调用。改得频繁的文件下一次改动最容易引爆回归，被广泛 import 的文件一旦改错波及最大；乘起来才能把噪音文档和稳定地基都挡在榜单外。历史少于 10 个提交时明确说明排不出稳定榜单；浅克隆可以加 `--github-history`，改问 origin 的 GitHub API 每个文件有多少提交：最多 10 个文件、每个一次请求，报告会注明这次用的是 GitHub 计数；`--limit` 限制条数，`--format json` 把排序交给 agent。加 `--since 30d` 或 `--since YYYY-MM-DD` 可把本地和 GitHub 两种计数限制在同一个 UTC 时间窗内，报告会写出归一后的时间戳，窗口内仍要求至少 10 个提交。
- **Web 改动热点**：侧栏的 Hotspots 按钮展示与 `repowiki hotspots` 相同的改动频率 × 爆炸半径排序，列出提交次数、直接引用者数、分数公式和可点击的文件链接。可以按最近 30/90/180/365 天筛选；本地历史太薄时，页面可以请求服务端用有上限的 GitHub 提交计数补齐，从 URL 扫进来的浅克隆仓库不必完整克隆也能用。
- **import 感知排名** — 先解析 Python 和 JS/TS 的 import 再排名，并跳过 minified/生成式 bundle，避免浪费 LLM 上下文。
- **超大文件的符号骨架** — 过去超出单文件上下文预算的 Python 模块只贡献前 4096 个字符。现在分析器看到的是 ast 提取的符号骨架：每个顶层类和函数的签名与 docstring，2000 行的模块按结构被读完，而不是按开头被截断。
- **覆盖率如实标注** — 扫不下整个仓库时绝不装成扫完了：概览页和 CLI 都会明确标出部分覆盖（实际纳入 vs 候选文件数、超大文件与被排除目录），wiki 不会悄悄自称完整。
- **LLM 失败也如实** — 限流、断连会自动退避重试；实在分析不出来的模块，跑完时点名警告哪些模块只拿到了占位文档，不会悄悄交付半空的 wiki。
- **三种导出格式** — 可直接提交的 Markdown 目录、结构化 JSON，或自包含、随手能分享的 HTML 单文件（含图表）。
- **静态站点发布**：`repowiki scan . --site` 会在 Markdown 导出目录里生成 docsify 加载页（`index.html` 和 `.nojekyll`），把目录推到 GitHub Pages 上就是一个能直接浏览的文档站。
- **Web 查看器 + 终端问答**：三栏浏览器界面，或 `repowiki chat .` 在终端里做基于源码的问答。问答支持多轮对话：之前的问答会带进每次请求，Web 界面和 CLI 里都能追问。每个回答的来源都精确到行：CLI 在回答下方打印 `文件:起始行-结束行` 的来源尾行，Web 界面里每条引用都能点进文件查看器、直达对应行区间（`/project/<id>/file/<路径>#L120-L140` 这样的链接刷新、转发都有效）。几个零 LLM 的分析也进了 Web 界面：侧栏的 Repo Map、Diff Review、Hotspots、Affected Tests、Data Flow、Import Cycles、Test Map、Dead Code、Unused Imports、Unused Deps、Env Vars、Dead Modules、Export Checks、Complexity、Duplicates、Coupling、Docstrings、Type Coverage、TODOs、Exceptions、Debuggers、Mutable Defaults、Unsafe Calls 和 Secrets 按钮给出的就是 CLI 打印的同一份排序地图、评审顺序、热点排行、受影响测试、类数据流、循环导入、测试导入、死代码、未使用导入、未使用依赖、环境变量、无人导入模块、导出检查、函数复杂度、重复函数、模块耦合、文档字符串覆盖率、类型标注覆盖率、TODO 标记、异常处理、调试入口、可变默认参数、危险调用和密钥模式报告，每一行都能点进文件查看器。从 URL 扫进来的仓库按浅克隆缓存，diff 只能引用浅历史里的提交；想 diff 任意区间就扫本地完整克隆。内置 TF-IDF 检索（无需 embedding 服务），索引按文件粒度落盘复用：对没动过的仓库第二次启动直接热启动，改几个文件也只重建这几个文件的分块，不再全量重扫。索引之上还有一层模块卡片通道：分析器写出的卡片带着原始代码没有的自然语言词汇，换种说法提问、和代码零词面重叠时也能借卡片摸到正确的文件；卡片只补漏，不会把直接命中的结果挤出列表。
- **CLI 优先** — 不需要 Docker、数据库或浏览器。

```bash
repowiki scan .                    # 生成 wiki
repowiki scan . --full             # 忽略增量状态，全量重建每个页面
repowiki scan . -f html --open     # 浏览器打开
repowiki scan . -l zh              # 中文输出
repowiki chat .                    # 多轮追问的代码问答，本次会话有记忆
repowiki map .                     # 按真实依赖排序的仓库地图，零 LLM 调用
repowiki map . --format json       # 给 agent 用的可入 prompt 排序清单
repowiki diff . main...HEAD        # diff 的评审顺序：重要性 + 爆炸半径
repowiki diff . main...HEAD --importers 5  # 每个改动文件最多列出五个直接引用它的文件
repowiki affected-tests . --diff main...HEAD  # 通过导入关系受改动影响的测试文件
repowiki hotspots .                # 一直改、且很多文件 import 的热点文件
repowiki hotspots . --format json  # 改动频率 × 爆炸半径，交给 agent
repowiki hotspots . --since 30d    # 只看最近 30 天内的改动热点
repowiki dataflow . --format json  # 哪些函数创建、哪些函数接收每个类
repowiki dead-code . --format json # 没有被静态引用的 Python 顶层定义
repowiki dead-code . --check       # 给 CI 返回死代码候选退出码
repowiki dead-modules . --format json # 没有任何导入边指向的 Python 模块
repowiki dead-modules . --check       # 给 CI 返回无人导入模块退出码
repowiki unused-imports . --format json # 导入后没有静态名字读取的绑定
repowiki unused-imports . --check       # 给 CI 返回未使用导入退出码
repowiki unused-deps . --format json    # 声明了但从未被导入的依赖
repowiki unused-deps . --include-dev --check # 连同开发/可选依赖一起检查
repowiki env-vars . --format json       # Python 与 JS/TS 读取的环境变量
repowiki env-vars . --declared .env.example --check # 给 CI 检查未声明读取
repowiki owners .                      # 按 git 提交作者排序的扫描文件
repowiki owners . --format json        # 每文件作者与占比，交给 agent
repowiki owners . --since 90d --limit 10 # 只看近期历史，取前十个文件
repowiki check-exports . --format json # 字面量 __all__ 里模块未定义的名字
repowiki check-exports . --check       # 给 CI 返回未定义导出退出码
repowiki inheritance . --format json   # Python 类及其被扫描的基类
repowiki coupling . --format json      # 模块传入/传出耦合与不稳定度
repowiki complexity . --min-complexity 5 --format json # 按决策点数量给 Python 函数排序
repowiki duplicates . --min-lines 4 --format json # 跨文件相同的 Python 函数体
repowiki docstrings . --format json    # 缺少公开 Python docstring 的位置
repowiki docstrings . --check --min-coverage 80 # CI 覆盖率阈值
repowiki annotations . --format json   # 缺少参数与返回值类型标注的 Python 函数
repowiki annotations . --check --min-coverage 80 # CI 类型标注覆盖率阈值
repowiki exceptions . --format json    # 裸 except、宽泛捕获和只有 pass 的处理块
repowiki todos . --format json         # Python 注释里的 TODO/FIXME/HACK/XXX/BUG 标记
repowiki debuggers . --format json     # 遗留的 breakpoint/pdb/debugger 入口
repowiki debuggers . --check           # CI 用的调试入口退出码
repowiki mutable-defaults . --format json # Python 可变默认参数
repowiki mutable-defaults . --check    # CI 用的可变默认参数退出码
repowiki unsafe-calls . --format json  # eval/exec、shell 与危险反序列化调用
repowiki unsafe-calls . --check        # CI 用的危险调用候选退出码
repowiki weak-hashes . --format json   # md5/sha1 哈希构造候选
repowiki weak-hashes . --check         # CI 用的弱哈希候选退出码
repowiki identity-comparisons . --format json # 对非单例字面量的 is/is not 比较
repowiki identity-comparisons . --check       # CI 用的身份比较候选退出码
repowiki blocking-calls . --format json # async Python 函数体内的阻塞调用
repowiki blocking-calls . --check       # CI 用的异步阻塞调用候选退出码
repowiki call-cycles . --format json   # Python 互相调用与直接自递归形成的静态调用环
repowiki call-cycles . --check         # CI 用的调用环退出码
repowiki secrets . --format json       # 硬编码密钥模式候选，匹配值已隐藏
repowiki secrets . --check             # CI 用的密钥候选退出码
repowiki scan . --site             # 在 Markdown 导出基础上生成 GitHub Pages 加载页
```

### 追踪文件间的导入链

在本地 RepoWiki 源码目录运行，也可以换成自己仓库里的文件：

```bash
repowiki trace . src/repowiki/core/graph.py src/repowiki/core/models.py --format json
```

`trace` 从起点沿着 import 指向的方向找一条到终点的最短链。两端都用相对仓库根目录的路径。它不调用模型，只看静态扫描能解析出来的导入关系。使用 `--format json` 时，两端都已索引但无链则返回 `path: null`、`hops: null`；任一端未被索引则报用法错误。扫描不完整的提示走 stderr，stdout 仍是合法 JSON。

### 查询静态调用方

```bash
repowiki callers . src/repowiki/core/graph.py:shortest_import_path --format json
```

`callers` 查的是 Python 函数调用图，不是文件级 import 图。裸函数名有重复时，用 `文件.py:函数` 或 `文件.py:类.方法` 补全。默认只列直接调用方：JSON 返回解析后的 `symbol` 和稳定排序的 `callers` 数组；已索引但无人调用的符号返回空列表，未知符号和歧义名称报用法错误。分析覆盖同文件调用、`self.` 方法、显式 `from x import f`（含别名）、通过 `类.方法` 调用的导入类方法，以及通过直接 `import m [as alias]` 绑定调用的模块函数；不猜实例属性、链式属性、动态分派或局部名字遮蔽。CLI 查询使用完整图，不受 Mermaid 展示裁剪预算影响。

加 `--transitive` 可以沿调用继续追到间接调用方：

```bash
repowiki callers . src/repowiki/core/callgraph.py:_collect_defs --transitive --depth 2 --format json
```

transitive 模式下 JSON 的 `callers` 变成 `{caller, hops, path}` 对象数组，先按最短 `hops`、再按调用方 id 排序。`path` 是从调用方到被查符号的一条最短调用链，等长分岔固定选字母序靠前的下一跳，所以环和更长的分支不会抢走 witness。文本模式逐项打印跳数、调用方和 witness 路径。`--depth N` 把结果限制在 N 跳内，且必须和 `--transitive` 一起用；不传则一直走到所有能到达的调用方。被查符号本身不会作为自己的调用方出现，已索引但没有可达调用方时返回空列表，默认直接模式的文本和 JSON 输出逐字不变。扫描不完整时提示仍走 stderr，stdout 的 JSON 不受污染。

### 追踪函数间的静态调用链

```bash
repowiki callpath . src/repowiki/core/callgraph.py:build_call_edges src/repowiki/core/callgraph.py:_collect_defs --format json
```

`callpath` 回答一个函数怎样通过调用到达另一个函数；`trace` 只看文件之间的 import。两端都用和 `callers` 相同的规则解析，只返回一条确定性的最短路线，不会因为遇到环或字典序更靠前的长分支而绕远。JSON 包含 `source`、`target`、`path` 和 `hops`；函数到自身是单节点路径、`0` 跳，两端都已索引但无路时这两个字段为 `null`。未知或歧义端点会报用法错误，并指出是哪一端需要修正。结果只表示静态扫描器找到的调用边，不代表运行时分派或执行可达性；扫描不完整时仍把提示写到 stderr，stdout 保持 JSON。

### 追踪类数据流

```bash
repowiki dataflow . --format json
```

`dataflow` 读取与 wiki 架构页渲染相同的确定性 Python AST 视图：对每个项目类给出创建它的函数（构造函数调用或返回类型标注）和接收它的函数（参数类型标注）。JSON 包含 `root` 和按类节点 id 排序的 `classes` 数组，每项带已排序的 `producers` 和 `consumers` 列表。只列出至少参与一条边的类；同一个函数既创建又接收同一类时视为 transform，不产生该类的边；CLI 使用完整图，不受 Mermaid 展示预算影响。有歧义的名字或动态构造不会被猜测，扫描不完整时仍只在 stderr 提示，stdout 保持 JSON。Web UI 的 Data Flow 页面通过 `GET /api/project/{id}/dataflow` 读取同一份 `{root, classes}` 报告，把类和函数节点链接到文件查看器，并在本地按类名、生产者、消费者筛选。

### 搜索 Python 符号

```bash
repowiki symbols . shortest_import --format json
repowiki symbols . Parser --kind class --limit 20
```

`symbols` 按不区分大小写的名称或限定名子串，查找顶层 Python 函数、类和类方法。每项结果包含文件、限定名、类型、签名和源码行区间，排序确定。`--kind` 可选 `class`、`function` 或 `method`，`--limit` 默认 50；JSON 里的 `total`、`count` 和 `truncated` 分别表示总命中数、本次返回数和是否截断。嵌套函数、动态属性和非 Python 符号不在这份静态视图内。无法解析的 Python 文件进入 `errors` 并写到 stderr，扫描不完整的提示在 JSON 模式下也不会污染 stdout。

### 查改动会牵涉哪些文件

```bash
repowiki impact . src/repowiki/core/models.py --depth 2 --format json
```

`impact` 沿导入关系反查依赖这个文件的文件。每个文件只列一次，先按最短导入距离、再按路径排序。`--depth 1` 只查直接导入者，不传则追到所有能到达的文件。JSON 的 `dependents` 逐项列出 `path` 和 `distance`，`direct`、`total` 统计指定深度内的直接和全部导入者。目标已索引但无人导入时返回空列表，没索引到则报用法错误。结果只覆盖本地静态扫描能解析的导入关系，不等同于运行时调用链。

### 找出循环导入

```bash
repowiki cycles .
repowiki cycles . --check --format json
```

`cycles` 把沿导入关系能互相到达的文件分组，并给每组一条真实闭环，方便顺着路径判断该拆哪条导入。JSON 的 `files` 是全组文件，`witness` 只是一条有实际导入边的闭合路径，不罗列所有环。Web UI 的 Import Cycles 页面通过 `GET /api/project/{id}/cycles` 读取同一份 `{root, cycles}` 报告，列出每个分组并链接到文件查看器，还可在本地按文件或 witness 路径筛选。

在 CI 里加 `--check`：发现环退出 `1`；没发现环但扫描不完整退出 `2`；完整扫描未发现环退出 `0`。只查看报告时不加 `--check`，有环也正常退出。它只检查本地扫描解析到的导入，不模拟 Python 运行时或动态导入。

### 在 CI 固定依赖方向

没有循环，也可能出现底层反过来依赖上层。比如在 RepoWiki 仓库里，可以检查核心模块有没有直接导入 Web 服务：

```bash
repowiki check-imports . --from src/repowiki/core --to src/repowiki/server --format json
```

两侧都用相对仓库根目录的文件或目录。报告按路径排序，指出哪个文件导入了哪个文件；反向导入不算违规，不加 `--transitive` 时经过第三方模块的间接依赖也不算。发现直接违规退出 `1`；扫描不全且尚未发现违规，或规则参数无效，退出 `2`。两侧都必须匹配到已索引文件，也不能重叠。退出 `0` 只说明这次完整扫描中没有发现违规，不涵盖动态导入、忽略文件或无法解析的模块别名。

边界要求任何距离都不能穿透时，加 `--transitive`：

```bash
repowiki check-imports . --from src/repowiki/core --to src/repowiki/server --transitive
```

此时 `--from` 里凡是顺着已解析导入能到达 `--to` 的文件都算违规，每个文件给出一条最短链作证据（JSON 里的 `path`，含两端和每个中间文件）；等长分岔固定选字母序靠前的下一跳，输出稳定。退出码与直接检查一致，可与 `--rules` 组合，默认只查直连的输出一字不变。transitive 通过同样只覆盖这次扫描到的静态图。

有多条架构边界时，把它们按顺序写进一个 JSON 数组，一次扫描全部检查：

```json
[
  {"from": "src/repowiki/core", "to": "src/repowiki/server"},
  {"from": "src/repowiki/ingest", "to": "src/repowiki/server"}
]
```

```bash
repowiki check-imports . --rules architecture-rules.json --format json
```

JSON 结果里的 `rules` 保持输入顺序，每项都有独立的 `from`、`to` 和 `violations`。空规则、重复规则或非法字段会在扫描前拒绝，`--rules` 不能与 `--from`、`--to` 混用。只要发现真实违规就退出 `1`，即使扫描不完整；没有其他违规但扫描不完整时退出 `2`。原来的双参数形式和输出保持不变。

### 找出断掉的相对导入

```bash
repowiki relative-imports . --check --format json
```

`relative-imports` 用标准 AST 解析 Python，覆盖函数内部和多行 import。对 `from .foo import bar`，检查的是 `foo` 模块目标；对 `from . import foo`，检查的是明确的 `foo` 子模块。已有的 Python 源码、类型存根、字节码、原生扩展文件、包初始化文件和可作为命名空间包的目录都算有效目标，空文件也算。目标路径只检查是否存在，不执行仓库代码。

JSON 包含 `root`、实际检查目标数 `checked` 和 `unresolved` 数组，每项给出 `path`、`line`、`module`、`target`、`reason`。超出仓库范围的目标标为 `outside_repository`。无法解析的 Python 进入 `errors` 并写到 stderr。这个命令不检查导入的符号名、动态重导出、绝对导入或第三方包。使用 `--check` 时，发现已知断链退出 `1`；没有已知断链但扫描或解析不完整退出 `2`；完整分析未发现断链退出 `0`。只查看报告时不加 `--check`，有发现也正常退出。同一份报告也通过 `GET /api/project/{id}/relative-imports` 提供；Web 的 Relative Imports 页面把每条断链链接到源码行，显示解析失败与覆盖不全说明，并支持在本地筛选。

### 导出完整导入图

```bash
repowiki graph . --format json
```

`graph` 导出所有已索引文件及其语言、行数，并把每条能解析的导入边写成 `{importer, dependency}`。文件和边都稳定排序，没有导入的文件也保留在节点里。JSON 还包含 `root`；扫描不完整时用 `partial_coverage` 说明原因。文本模式先显示文件和边数，再列出同样的边。这只是本地静态扫描的只读视图，不模拟运行时或动态导入，也不会因为扫描不完整就让查看命令失败。

### 在终端检查测试导入关系

```bash
repowiki testmap . --format json
repowiki testmap . --check
```

`testmap` 复用 wiki 的确定性 Test Map 分析，不调用模型。JSON 列出每个源码文件被哪些测试导入、测试引入了哪些符号，同时列出没有测试导入的源码文件和没有触及产品代码的测试文件。文本模式展示同一组关系和计数，测试文件与符号稳定排序。Web 的 Test Map 页面通过 `GET /api/project/{id}/testmap` 读取同一份报告，每个路径都能点进文件查看器，并可按文件路径、测试路径或符号筛选。

使用 `--check` 时，存在已知缺口退出 `1`；扫描不完整但没有已知缺口退出 `2`；完整扫描且没有已知缺口退出 `0`。只查看报告时不加 `--check`，存在缺口也正常退出。「没有测试导入」只描述这份静态导入图，不代表测试实际执行率或代码覆盖率。

### 检查没有静态引用的 Python 定义

```bash
repowiki dead-code . --format json
repowiki dead-code . --check
```

`dead-code` 用标准库 AST 解析 Python 文件，报告顶层函数和类中，名字在所有已解析 Python 文件的自身定义之外都没有再出现过的条目。调用、导入（含别名）、类型标注、属性访问和 `__all__` 里列出的名字都算引用。带装饰器的定义按已使用处理，因为装饰器常在导入时注册处理器；双下划线定义跳过，测试路径里的定义不作为候选。JSON 包含 `root`、每项带 `path`、`name`、`kind`、`line`、`end_line` 的 `unreferenced` 数组，以及 `counts` 和 `parse_errors`。文本模式打印同样的条目和限制说明。Web 的 Dead Code 页面通过 `GET /api/project/{id}/dead-code` 读取同一份报告，把每个定义链接到文件查看器的精确行区间，并可按文件、名称或类别筛选。加 `--check` 时，有候选项退出 `1`；扫描不完整或有 Python 文件解析失败但无候选项退出 `2`。动态查找、框架约定和插件入口不在静态模型内，所以这份列表只是待人工检查的短名单，不是代码已死的证明。

### 找出没有任何导入边指向的 Python 模块

```bash
repowiki dead-modules . --format json
repowiki dead-modules . --check
```

`dead-modules` 复用 `graph` 的同一张已解析导入图，报告没有入边的普通 Python 文件。包的 `__init__.py`、测试代码和扫描器已知的入口（`main.py`、`__main__.py`、`scripts/`、`entrypoints/` 等）会跳过并单独计数；只在测试里被导入也算已使用。JSON 包含 `root`、排序后的 `candidates` 数组和 `counts`（`python_files`、`candidates`、`entrypoints_skipped`、`tests_skipped`、`initializers_skipped`），并附静态模型限制说明。`GET /api/project/{id}/dead-modules` 返回同一份报告。加 `--check` 时，有候选退出 `1`；扫描不完整但没有候选退出 `2`。动态加载、打包入口和插件注册不在静态模型内，删除前请逐条复核。

### 检查未使用的 Python 导入

```bash
repowiki unused-imports . --format json
repowiki unused-imports . --check
```

`unused-imports` 用标准库 AST 解析 Python 模块，报告那些本地绑定在同一文件中从未被读取过的显式导入。`import x.y` 绑定 `x`，带 `as` 的导入绑定别名；字符串字面量里的词按保守规则算作使用，因为前向标注可能只在字符串里写出导入名。包的 `__init__.py`、含 `from ... import *` 的模块、`__future__` 导入以及 `try` 块里的导入会被跳过并计入 `skipped_files`，这些写法通常用于重导出或可选依赖。JSON 为每项候选给出 `path`、`name`、`source`、`kind`、`line`，另带 `counts` 和 `parse_errors`。Web 的 Unused Imports 页面调用 `GET /api/project/{id}/unused-imports`，把每条导入链接到源码行，并可按文件、绑定名、语句或类型筛选。`--check` 模式下有候选人选退出 `1`；扫描不完整或有跳过/解析失败但没有候选时退出 `2`。导入遮蔽和动态导入不在静态模型内，删除前请检查短名单。

### 找出声明了但没人导入的依赖

```bash
repowiki unused-deps . --format json
repowiki unused-deps . --include-dev --check
```

`unused-deps` 不执行项目，只读依赖声明：`pyproject.toml` 的 `[project].dependencies` 与 `[project.optional-dependencies]`、所有 `requirements*.txt`（以及 `requirements/*.txt`），以及 `package.json` 的 `dependencies`、`devDependencies`、`peerDependencies` 和 `optionalDependencies`。默认检查运行时分组；`--include-dev` 再加上可选依赖、devDependencies，以及文件名含 dev、test、lint、doc 或 ci 的 requirements 文件。Python 导入来自 AST（含 `try` 块内的导入），JavaScript/TypeScript 的包名来自静态 import、export-from、require 和动态 import 语句；相对路径和 Node 内置模块会忽略。JSON 包含 `root`、`include_dev`、`unused` 条目（`name`、`manifest`、`group`、`requirement`）、`counts`（`manifests`、`declared`、`considered`、`unused`、`python_files`、`js_files`、`errors`），以及标为 `manifest` 或 `source` 的 `errors`。内置小映射表把 `python-dotenv` 映射到 `dotenv`、`pyyaml` 到 `yaml`、`pillow` 到 `PIL`、`beautifulsoup4` 到 `bs4`、`scikit-learn` 到 `sklearn` 等常见分发名。`GET /api/project/{id}/unused-deps` 返回同一份报告并支持 `include_dev=true`。Web 的 Unused Dependencies 页面读取该接口，提供是否包含开发/可选依赖的开关，每行链接到文件查看器，并可按包名、清单、分组或声明串本地筛选。`--check` 下发现候选退出 `1`；扫描不完整或解析失败但没有候选时退出 `2`。动态导入、插件入口、类型包和构建时配置不在静态模型内，删除依赖前请逐条检查。

### 查看环境变量读取

```bash
repowiki env-vars . --format json
repowiki env-vars . --declared .env.example --check
```

`env-vars` 不运行项目，只收集静态的环境变量字面量读取。Python AST 覆盖 `os.getenv`、`os.environ.get`、`os.environ.pop`、`os.environ.setdefault`、`os.environ[...]` 及从 `os` 导入的别名；JS/TS 规则覆盖 `process.env.NAME`、方括号形式 `process.env["NAME"]`、`import.meta.env.NAME` 及其方括号形式。JSON 按变量分组，给出排序后的文件和逐行读取位置（`path`、`line`、`language`、`source`），计数包含 `python_files`、`js_files`、`variables`、`usages`、`dynamic_reads` 和 `parse_errors`。`--declared FILE` 读取 dotenv 风格文件或每行一个名字的名单，增加 `declared` 与 `undeclared`；配合 `--check` 时发现未声明读取退出 `1`，扫描不完整或解析失败但没有未声明项退出 `2`。`GET /api/project/{id}/env-vars` 返回同一份报告，Web 的 Env Vars 页面把每条读取链接到文件查看器，并可按变量、文件、语言或来源本地筛选。动态名称、计算属性和 JS/TS 注释或字符串不在静态模型内，命中项请当作待复核短名单。

### 从 git 历史查看文件作者

```bash
repowiki owners . --format json
repowiki owners . --since 90d --limit 10 --per-file 3
```

`owners` 对扫描文件跑一次有界的 `git log`（最多 500 个非合并提交），按提交次数排序文件，并给出每个文件的主要作者与占比，以及仓库级的作者计数。作者名取 `%aN`（遵循 mailmap），按完整名称分组。`--limit` 限制文件数与作者数，`--per-file` 限制每文件作者数，`--since` 接受 `YYYY-MM-DD`、ISO UTC 时间戳或 `30d` 这类天数窗口，按提交者时间过滤。扫描目录必须是仓库顶层；嵌套目录或没有可用本地历史的仓库返回 `available: false`。合并提交跳过；这份报告是帮助找负责人询问的 git 提交作者短名单，不是 CODEOWNERS。Web 的 File Owners 页面读取同一份 `GET /api/project/{id}/owners` 报告，可按历史窗口筛选，展示作者排行和每个文件的作者占比，并能点进文件查看器。

### 检查 Python 的 `__all__` 导出

```bash
repowiki check-exports . --format json
repowiki check-exports . --check
```

`check-exports` 用标准库 AST 解析 Python 模块，检查写成列表、元组、集合或字符串拼接的字面量 `__all__`。名字在模块级有绑定就算已定义：函数、类、普通赋值、类型标注赋值、模块级 `if`/`for`/`with`/`try` 块里的赋值，以及导入（包括重导出）。非字面量的 `__all__` 表达式会跳过并计入 `dynamic_all_skipped`。JSON 包含 `root`、带 `path`、`name`、`line` 的 `violations` 数组、`counts` 和 `parse_errors`。加 `--check` 时，有任何违规退出 `1`；扫描不完整或有解析失败但没有违规时退出 `2`。同一份报告也通过 `GET /api/project/{id}/exports` 提供。运行期 star import 和动态 `getattr` 不在静态模型内。

### 查看类继承关系

```bash
repowiki inheritance . --format json
```

`inheritance` 用标准库 AST 解析 Python 文件，列出每个类的基类表达式。基类在同文件里有同名类、来自扫描树内可解析的显式导入，或是扫描树内可解析的模块限定名时，解析成另一个被扫描的类；第三方、动态构造和未导入的基类留在 `unresolved_bases` 里并计数，不做猜测。JSON 包含 `root`、`classes` 数组（`path`、`name`、`qualified_name`、`line`、`bases`、`resolved_bases`、`unresolved_bases`）、`counts`（`python_files`、`classes`、`resolved_bases`、`unresolved_bases`、`parse_errors`）和 `parse_errors`。Web 的 Class Inheritance 页面展示同一份报告，支持本地筛选并链接到类定义。


### 测量模块耦合

```bash
repowiki coupling .
repowiki coupling . --format json
```

`coupling` 把扫描到的文件划成与 Mermaid 模块图相同的模块：`src`、`lib`、`pkg`、`internal`、`app` 下的路径取下一级目录，其他路径取第一级目录，顶层文件归入 `root`。`afferent`（Ca）统计有多少个不同的其他模块 import 本模块，`efferent`（Ce）统计本模块 import 了多少个不同的其他模块，`instability` 为 Ce / (Ca + Ce)，没有跨模块连边时为 0。两个模块之间即使有多条文件级 import 也只算一条依赖。JSON 包含 `root`、`counts`（`modules`、`files`、`inter_module_edges`）和 `modules` 数组，每项有 `module`、`files`、`afferent`、`efferent`、`instability` 以及排序后的 `imports` / `imported_by` 模块名单，按不稳定度从高到低排序，再按传入耦合和名称排序。`GET /api/project/{id}/coupling` 提供同一份报告。Web 的 Module Coupling 页面读取这个接口，列出每个模块的传出与传入依赖，支持按模块名或依赖名筛选和不稳定度下限过滤。只读取已解析的静态 import 图。


### 按决策点给函数排序

```bash
repowiki complexity . --min-complexity 5 --limit 20 --format json
```

`complexity` 用标准库 AST 解析 Python 文件，报告顶层函数、类方法和嵌套函数。分数从 1 开始，加入 `if` 和 `elif` 分支、循环、异常处理、额外的布尔操作数、条件表达式、推导式条件，以及非默认或带 guard 的 match 分支。嵌套函数体不会算进外层。JSON 带准确行号、签名、类型和 async 标记，先按复杂度降序，再按路径和名字排序。`--min-complexity` 过滤条目，`--limit` 限制输出数量；计数区分全部函数、符合条件的函数和实际输出的函数。Web 的 Function Complexity 页面通过 `GET /api/project/{id}/complexity` 读取同一份报告，每项链接到源码，支持本地文本和阈值筛选。解析失败和部分扫描会明确显示。这些决策点计数只是审查入口，不是可维护性评分或运行时覆盖结论。

`duplicates` 用标准库 AST 解析 Python 文件，把去掉 docstring 后函数体序列完全一致的函数归为一组。函数名和签名会报告出来，但不影响相同函数体的匹配；async 与同步函数分开统计。只有跨至少两个文件出现的组才报告，组内仍保留这些文件里的全部匹配项。`--min-lines` 按声明行加上首段 docstring 之外的代码行计数，`--limit` 在按规模排序后限制组数。JSON 包含稳定的十二字符指纹、路径、限定名、签名和行区间；解析失败和部分扫描会明确显示。Web 的 Duplicate Functions 页面通过 `GET /api/project/{id}/duplicates` 读取同一份报告，每个匹配项都能点进文件查看器，并可按指纹、路径、函数名、签名和最小行数本地筛选。仅格式不同的改写不会匹配，因此这是聚焦的审查入口，不是语义级克隆检测。


### 找出改动影响的测试

```bash
repowiki affected-tests . src/repowiki/core/graph.py --format json
repowiki affected-tests . --diff main...HEAD
repowiki affected-tests . --diff main...HEAD --depth 2
repowiki affected-tests . --diff main...HEAD --explain --format json
```

`affected-tests` 把每个改动文件映射到扫描导入图中能到达它的测试文件。可以传一个或多个仓库相对路径，也可以用 `--diff REFSPEC` 从 git 读取改动文件；两种选择互斥。`--depth` 只接受不小于 `1` 的跳数。加 `--explain` 会在每个测试命中下附一条从测试指向改动文件的最短导入路径 `witness`（改动文件本身是测试文件时只在单节点路径中列出自己）；不加时默认 JSON 不变。中间 helper 和模块会被继续遍历，但结果只列识别为测试文件的路径；改动文件本身是测试文件时以 `0` 跳包含自己。当前索引里不存在的路径（例如被删除的文件）列在 `unindexed`。

JSON 包含 `root`、`changed` 数组（每项有 `path`、`change`、可选的 `old_path` 和按跳数排序的测试命中）、去重并排序的 `tests` 列表和 `unindexed`。扫描不完整时会和别的分析命令一样带上 `partial_coverage`，并在 stderr 提醒。文本输出按改动文件分组展示同样的关系。Web UI 的 Affected Tests 页面把同样的改动文件、refspec、depth 和 explain 选项提交到 `POST /api/project/{id}/affected-tests`，把改动文件和测试链接到文件查看器，并在启用时显示 witness 路径。命令和页面都只给出静态筛选报告，不代表覆盖率：动态导入、依赖运行环境的导入、fixture 自动加载和测试框架的自动发现都不在图中。CLI 除参数或 refspec 无效外以 `0` 退出。

### 在 Python 多包仓库里跨包追踪

如果一个仓库放了多个用 `src/` 布局的 Python 项目，直接从仓库根目录跑 `trace`、`impact` 或 `diff`，不用切到每个子项目单独扫。只要子项目的 `pyproject.toml` 和目标文件都收进扫描，`packages/runner/src/runner/dispatch.py` 里的 `import rules.scoring` 就能连到 `packages/rules/src/rules/scoring.py`：

```bash
repowiki trace . packages/runner/src/runner/dispatch.py packages/rules/src/rules/scoring.py
```

仓库根和根级 `src/` 还是按原顺序优先匹配。剩下的模块如果有多个子项目同名，RepoWiki 不猜其中一个。整个过程只看这次扫到的文件，不装包，也不解析构建配置。
