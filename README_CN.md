<div align="center">

<img src="docs/banner.png" alt="RepoWiki — 为任意代码库生成 wiki 文档" width="100%">

[![PyPI](https://img.shields.io/pypi/v/repowiki.svg)](https://pypi.org/project/repowiki/)
[![Python](https://img.shields.io/pypi/pyversions/repowiki.svg)](https://pypi.org/project/repowiki/)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
[![CI](https://github.com/he-yufeng/RepoWiki/actions/workflows/ci.yml/badge.svg)](https://github.com/he-yufeng/RepoWiki/actions/workflows/ci.yml)

[**在线演示**](https://he-yufeng.github.io/RepoWiki/) · [**快速开始**](#快速开始) · [**工作原理**](#工作原理) · [English](README.md)

</div>

**开源 DeepWiki 替代品** — 从终端或浏览器为任意代码仓库生成完整 wiki 文档。

在线演示是 RepoWiki 吃自家狗粮的产物：用 `repowiki scan . --site` 扫描本仓库生成，部署在 GitHub Pages。

## 为什么选 RepoWiki？

| | DeepWiki | deepwiki-open | **RepoWiki** |
|---|---------|--------------|-------------|
| 部署方式 | SaaS，不可自托管 | Docker Compose | **`pip install repowiki`** |
| 本地仓库 | 不支持 | 不支持 | **原生支持** |
| CLI | 无 | 无 | **有** |
| Web UI | 有 | 有 | **有** |
| 导出格式 | 仅网页 | 仅网页 | **Markdown / JSON / HTML** |
| 阅读指南 | 无 | 无 | **PageRank 排名 + 阅读路径** |
| 终端问答 | 无 | 无 | **`repowiki chat`** |
| 依赖 | N/A | Docker + PostgreSQL | **Python + SQLite** |

## 快速开始

```bash
pip install repowiki

# 设置 API Key（DeepSeek、OpenAI、Anthropic 等）
export DEEPSEEK_API_KEY=<your-api-key>
# 或者
repowiki config set api_key <your-api-key>

# 扫描本地项目
repowiki scan ./my-project

# 扫描 GitHub 仓库
repowiki scan https://github.com/pallets/flask

# 扫描私有 GitHub 仓库（token 不会落进日志或报错）
GITHUB_TOKEN=ghp_xxx repowiki scan https://github.com/acme/private-repo

# 生成自包含 HTML 并打开
repowiki scan ./my-project --format html --open

# 启动 Web 界面（PyPI 安装包自带构建好的前端）
pip install repowiki[web]
repowiki serve ./my-project   # 可选：启动时直接加载一个项目
```

扫描时会遵守 `.gitignore` 和 `.repowikiignore`，并默认跳过 `.env`、`.env.local`、`.npmrc`、`.pypirc`、SSH 私钥等本地敏感文件，避免把不该进入文档上下文的内容喂给后续分析。

## 核心功能

- **结构化 wiki**：项目概览、逐模块文档、架构图、PageRank 阅读路径、页面交叉链接和全局符号索引。
- **零 LLM 静态分析**：仓库地图、diff 评审顺序、热点文件、受影响测试、测试地图、导入图、循环导入、导入规则检查、相对导入、调用方/被调用方/调用链/调用环、类数据流、继承、耦合、复杂度、重复函数、死代码、无人导入模块、未使用导入、未使用依赖、环境变量、`__all__` 导出检查、docstring 覆盖率、类型标注覆盖率、TODO/FIXME 注释审计、异常处理审计、遗留调试入口审计、可变默认参数审计、危险调用审计、弱哈希审计、身份比较审计、异步阻塞调用审计和硬编码密钥模式审计。
- **类型标注覆盖率**：`repowiki annotations` 报告缺失的 Python 参数与返回值类型标注，支持 `--check --min-coverage PERCENT` 接入 CI。
- **TODO 审计**：`repowiki todos` 列出 Python 注释中的 TODO、FIXME、HACK、XXX 和 BUG 标记，提供 JSON 输出和 Web 页面。
- **异常处理审计**：`repowiki exceptions` 标出 Python 中裸 `except`、宽泛捕获和仅有 `pass` 的处理块，提供 JSON 输出和 Web 页面。
- **密钥审计**：`repowiki secrets` 扫描已纳入的文本文件，查找常见硬编码凭据格式和字面量密钥赋值，输出时隐藏匹配值，支持 `--check` 和 Web 页面。
- **调试入口审计**：`repowiki debuggers` 查找 Python 的 `breakpoint()` / pdb 类入口，以及 JavaScript/TypeScript 行首的 `debugger` 语句，提供 JSON 输出、`--check` 和 Web 页面。
- **可变默认参数审计**：`repowiki mutable-defaults` 标出 Python 参数默认值中的可变字面量、推导式和集合构造调用，提供 JSON 输出、`--check` 和 Web 页面。
- **危险调用审计**：`repowiki unsafe-calls` 标出 Python 中的直接 `eval`/`exec`、`os.system`/`os.popen`、带字面量真值 `shell` 关键字的 `subprocess` 调用和 `pickle`/`marshal` 加载调用，提供 JSON 输出、`--check` 和 Web 页面。
- **历史与归属**：从本地 git 历史统计文件作者和改动热点；浅克隆可限次调用 GitHub commits API，补齐热点排行与知识卡片热点。
- **CLI 与 Web 同一份报告**：每个静态报告都有终端命令、API 和侧栏页面，行项目可直达文件查看器。
- **问答与导出**：带行号和来源的终端/网页问答，支持 Markdown、JSON、自包含 HTML 与 GitHub Pages 导出，重扫有增量缓存。

完整命令、JSON 字段、退出码与 Web API 见 [功能与命令参考](docs/FEATURES_CN.md)。

## 语言与模型

识别 Python、JavaScript、TypeScript、Go、Rust、Java、Kotlin、C/C++、C#、Ruby、PHP、Swift 等 30+ 种语言。litellm 的 100+ 提供商都能用，用别名选一个，或直接传模型名：

```bash
repowiki config set model deepseek   # deepseek / claude / gpt / gemini / qwen / kimi / glm / mimo ...
repowiki scan . -m gpt               # 或直接传模型名
```

`mimo` 和 `mimo-pro` 别名自带小米端点，有 MiMo API key 就能直接用。其他 OpenAI 兼容端点可以用 `repowiki config set api_base https://your-gateway/v1` 接入。

## 配置

RepoWiki 按以下顺序查找配置：
1. 命令行参数（`-m`、`-l`、`-o`）
2. 环境变量（`REPOWIKI_MODEL`、`REPOWIKI_API_KEY`、`REPOWIKI_API_BASE`）
3. 配置文件（`~/.repowiki/config.json`）
4. 各提供商专用环境变量（`DEEPSEEK_API_KEY`、`OPENAI_API_KEY`、`ANTHROPIC_API_KEY`）

私有 GitHub 仓库用 `GITHUB_TOKEN`（或 `GH_TOKEN`）：clone 走认证连接，token 只出现在 git 调用内部，不落日志、不进报错。

## 项目结构

```
RepoWiki/
├── src/repowiki/
│   ├── cli.py              # Click CLI，含 scan/serve/chat/config 命令
│   ├── config.py           # 配置管理
│   ├── core/
│   │   ├── scanner.py      # 文件扫描 + 语言识别
│   │   ├── analyzer.py     # 多步 LLM 分析流水线
│   │   ├── graph.py        # 依赖图 + PageRank
│   │   ├── relative_imports.py # Python 相对导入检查
│   │   ├── deadcode.py     # 静态无引用 Python 顶层定义候选
│   │   ├── unuseddeps.py   # 声明了但源码从未导入的依赖
│   │   ├── symbols.py      # 离线 Python 符号搜索
│   │   ├── wiki_builder.py # Wiki 页面组装
│   │   ├── rag.py          # 面向问答的 TF-IDF 检索
│   │   ├── cache.py        # SQLite 缓存
│   │   ├── skeleton.py     # 大文件的符号级骨架提取
│   │   ├── diff.py         # git diff 的审阅顺序排序
│   │   ├── affected.py     # 改动文件到受影响测试的映射
│   │   ├── models.py       # pydantic 数据模型
│   │   └── state.py        # 增量重生成状态
│   ├── llm/
│   │   ├── client.py       # litellm 异步封装
│   │   └── prompts.py      # 结构化 prompt 模板
│   ├── ingest/
│   │   ├── local.py        # 本地目录导入
│   │   └── github.py       # 带缓存的 git clone
│   ├── export/
│   │   ├── markdown.py     # Markdown 目录导出
│   │   ├── json_export.py  # JSON 导出
│   │   ├── html.py         # 自包含 HTML 导出
│   │   └── site.py         # GitHub Pages 站点加载器
│   └── server/             # FastAPI web 后端
├── frontend/               # React + Vite + TailwindCSS
├── pyproject.toml
└── LICENSE
```

## 工作原理

![RepoWiki 流程](docs/architecture.png)

1. **扫描** — 遍历目录树，过滤二进制、生成式 bundle 和超大文件，检测语言和入口文件
2. **建图** — 解析 6 种语言的 import，正确处理 Python 包内相对导入和
   JavaScript / TypeScript 相对模块，再用 PageRank 计算文件重要性
3. **分析** — 4 步 LLM 分析（概览、模块、架构、阅读指南），并发执行
4. **缓存** — SQLite 按内容 hash 缓存，重新扫描时跳过未变更文件
5. **导出** — 组装 wiki 页面，注入 Mermaid 图和源码链接，按选定格式输出

## 开发

```bash
git clone https://github.com/he-yufeng/RepoWiki.git
cd RepoWiki

# 后端
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev,web]"

# 前端
cd frontend && npm install && npm run dev

# 启动后端
repowiki serve --port 8000

# 测试 + 检索评测
pytest tests/
python evals/run_eval.py
```

检索评测（`evals/`）把夹具仓库跑过真实的扫描与索引链路，检查已知答案所在的文件还能不能被检索回来，普通通道和模块卡片通道都查（卡片通道的夹具里专门有换说法和中文提问）。它在 pytest 里是硬门槛，在 CI 里是软门槛（标红但不阻塞）；有意改动检索行为后跑 `python evals/run_eval.py --update-baseline` 记录新基线。

## 后续规划

生成、Web 界面、图表这几块已经能用，页面之间互相链接，重跑只重新生成源码有变化的页面，`scan --site` 能一键导出可直接部署 GitHub Pages 的静态站点，仓库地图和 diff 评审顺序在 CLI 和 Web 界面里都能跑。架构页在模型写的图之外还带两张确定性 AST 视图：Python 调用图（谁调谁）和数据流图（项目里的每个类，谁创建它、谁接收它），`repowiki dataflow` 和 Web 的 Data Flow 页面提供同一份数据流视图，`repowiki cycles` 和 Import Cycles 页面给出循环导入分组及真实闭环，另有一张测试地图页索引哪些测试文件 import 了哪些源码文件，`repowiki testmap` 与 Web 的 Test Map 页面提供同一份报告并链接到文件查看器——都走 AST 而不是让模型猜，所以即使带模型的部分来自缓存，结构性信息也始终是对的。

## 相关项目

如果 RepoWiki 帮你摸清了一个代码库，下面几个我做的东西也许你会喜欢：

- [**CoreCoder**](https://github.com/he-yufeng/CoreCoder) — 想搞懂一个 coding agent 到底怎么运作？把整套约 1000 行引擎从头读到尾，而不是当黑箱。
- [**FindJobs-Agent**](https://github.com/he-yufeng/FindJobs-Agent) — 别再手动刷招聘网站：它按你的简历给岗位排序，还能跑模拟面试。
- [**ContractGuard**](https://github.com/he-yufeng/ContractGuard) — 签字前先把有风险的条款挑出来：它读合同、标出危险点。
- [**GitSense**](https://github.com/he-yufeng/GitSense) — 想给开源做贡献？它帮你找到值得做的 issue，还能估你的 PR 多大概率被合。
- [**CodeABC**](https://github.com/he-yufeng/CodeABC) — 不会写代码也能看懂一个项目，专给小白做的。

## 许可证

MIT
