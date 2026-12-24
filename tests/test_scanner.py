from repowiki.core.scanner import scan_directory


def test_scan_skips_minified_suffixes(tmp_path):
    (tmp_path / "app.min.js").write_text("console.log('packed');", encoding="utf-8")
    (tmp_path / "app.js").write_text("console.log('source');\n", encoding="utf-8")

    files = scan_directory(tmp_path)
    paths = {f.path for f in files}

    assert "app.js" in paths
    assert "app.min.js" not in paths


def test_scan_skips_generated_bundle_lines(tmp_path):
    assets = tmp_path / "src" / "server" / "static" / "assets"
    assets.mkdir(parents=True)
    (assets / "chunk-ABC123.js").write_text("const bundle='" + ("x" * 5000) + "';", encoding="utf-8")
    source = tmp_path / "src" / "main.js"
    source.write_text("export function main() {\n  return 42;\n}\n", encoding="utf-8")

    files = scan_directory(tmp_path)
    paths = {f.path.replace("\\", "/") for f in files}

    assert "src/main.js" in paths
    assert "src/server/static/assets/chunk-ABC123.js" not in paths


def test_scan_respects_gitignore_and_repowikiignore(tmp_path):
    (tmp_path / ".gitignore").write_text("dist/\n*.log\n", encoding="utf-8")
    (tmp_path / ".repowikiignore").write_text("private.md\n", encoding="utf-8")
    (tmp_path / "dist").mkdir()
    (tmp_path / "dist" / "bundle.js").write_text("console.log('built');\n", encoding="utf-8")
    (tmp_path / "debug.log").write_text("noise\n", encoding="utf-8")
    (tmp_path / "private.md").write_text("local notes\n", encoding="utf-8")
    (tmp_path / "src.py").write_text("print('source')\n", encoding="utf-8")

    paths = {f.path.replace("\\", "/") for f in scan_directory(tmp_path)}

    assert "src.py" in paths
    assert "dist/bundle.js" not in paths
    assert "debug.log" not in paths
    assert "private.md" not in paths


def test_scan_matches_gitignore_patterns_like_git(tmp_path):
    (tmp_path / ".gitignore").write_text(
        "/data\ngenerated/\ndocs/*.md\n**/fixtures\n*.tmp.py\n!keep.tmp.py\n",
        encoding="utf-8",
    )
    kept = {
        "src/data/loader.py",  # /data is tied to the root
        "docs/guide/intro.md",  # * does not cross a slash
        "src/generated.py",
        "src/keep.tmp.py",
    }
    ignored = {
        "data/dump.py",
        "generated/a.py",
        "src/api/generated/client.py",  # generated/ applies at every depth
        "docs/index.md",
        "fixtures/a.py",
        "src/fixtures/b.py",
        "src/old.tmp.py",
    }
    for rel in kept | ignored:
        path = tmp_path / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("x = 1\n", encoding="utf-8")

    paths = {f.path for f in scan_directory(tmp_path)}

    assert paths - {".gitignore"} == kept


def test_scan_skips_real_env_files_but_keeps_example(tmp_path):
    (tmp_path / ".env").write_text("OPENAI_API_KEY=real-secret\n", encoding="utf-8")
    (tmp_path / ".env.local").write_text("TOKEN=secret\n", encoding="utf-8")
    (tmp_path / ".env.example").write_text("OPENAI_API_KEY=\n", encoding="utf-8")

    paths = {f.path for f in scan_directory(tmp_path)}

    assert ".env" not in paths
    assert ".env.local" not in paths
    assert ".env.example" in paths


def test_scan_cap_prefers_code_over_docs(tmp_path):
    # a docs-heavy repo (docs/ walks before src/ alphabetically) must not
    # spend the whole file budget on markdown before any source is seen
    docs = tmp_path / "docs"
    docs.mkdir()
    for i in range(12):
        (docs / f"page{i:02d}.md").write_text(f"# page {i}\n", encoding="utf-8")
    src = tmp_path / "src"
    src.mkdir()
    for name in ("app.py", "lib.py", "util.py"):
        (src / name).write_text(f"# {name}\nx = 1\n", encoding="utf-8")

    files = scan_directory(tmp_path, max_files=6)
    paths = {f.path.replace("\\", "/") for f in files}

    assert len(files) == 6
    assert {"src/app.py", "src/lib.py", "src/util.py"} <= paths


def test_scan_under_cap_keeps_docs(tmp_path):
    (tmp_path / "readme.md").write_text("# hi\n", encoding="utf-8")
    (tmp_path / "app.py").write_text("x = 1\n", encoding="utf-8")

    files = scan_directory(tmp_path, max_files=10)
    paths = {f.path for f in files}

    assert {"readme.md", "app.py"} == paths
