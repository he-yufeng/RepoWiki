"""Deterministic Python symbol discovery for terminal navigation."""

from __future__ import annotations

import ast
import os


def _function_signature(node: ast.FunctionDef | ast.AsyncFunctionDef) -> str:
    prefix = "async def" if isinstance(node, ast.AsyncFunctionDef) else "def"
    signature = f"{prefix} {node.name}({ast.unparse(node.args)})"
    if node.returns is not None:
        signature += f" -> {ast.unparse(node.returns)}"
    return signature


def _class_signature(node: ast.ClassDef) -> str:
    parts = [ast.unparse(base) for base in node.bases]
    parts.extend(
        f"{keyword.arg}={ast.unparse(keyword.value)}" for keyword in node.keywords if keyword.arg
    )
    return f"class {node.name}({', '.join(parts)})" if parts else f"class {node.name}"


def _record(node, *, path: str, kind: str, qualified_name: str, signature: str) -> dict:
    return {
        "path": path,
        "name": node.name,
        "qualified_name": qualified_name,
        "kind": kind,
        "signature": signature,
        "line": node.lineno,
        "end_line": node.end_lineno,
    }


def collect_symbols(files, *, query: str, kind: str | None = None) -> tuple[list[dict], list[dict]]:
    """Return matching top-level symbols and non-fatal Python parse errors."""
    folded = query.casefold()
    symbols = []
    errors = []
    for file in sorted(files, key=lambda item: item.path):
        if file.language != "python":
            continue
        path = file.path.replace(os.sep, "/")
        try:
            tree = ast.parse(file.content)
        except (SyntaxError, ValueError, MemoryError) as exc:
            errors.append({"path": path, "error": str(exc).splitlines()[0]})
            continue

        candidates = []
        for node in tree.body:
            if isinstance(node, ast.ClassDef):
                candidates.append((node, "class", node.name, _class_signature(node)))
                for child in node.body:
                    if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)):
                        candidates.append(
                            (
                                child,
                                "method",
                                f"{node.name}.{child.name}",
                                _function_signature(child),
                            )
                        )
            elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                candidates.append((node, "function", node.name, _function_signature(node)))

        for node, symbol_kind, qualified_name, signature in candidates:
            if kind is not None and symbol_kind != kind:
                continue
            if folded not in node.name.casefold() and folded not in qualified_name.casefold():
                continue
            symbols.append(
                _record(
                    node,
                    path=path,
                    kind=symbol_kind,
                    qualified_name=qualified_name,
                    signature=signature,
                )
            )

    symbols.sort(
        key=lambda row: (
            row["name"].casefold(),
            row["qualified_name"].casefold(),
            row["path"],
            row["line"],
        )
    )
    return symbols, errors
