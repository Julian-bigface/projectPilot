"""发现领域分层守护：薄路由不碰 SQL，外部只走门面。"""

from __future__ import annotations

import ast
from pathlib import Path

APP_DIR = Path(__file__).resolve().parents[1] / "app"
DISCOVERY_DIR = APP_DIR / "domains" / "discovery"
DISCOVERY_API_DIR = DISCOVERY_DIR / "api"
LIBRARY_DIR = APP_DIR / "domains" / "library"

# 聚合导出与应用挂载允许引用内部模块；其他业务代码只能导入门面。
_FACADE_EXCEPTIONS = {
    APP_DIR / "models" / "__init__.py",
    APP_DIR / "schemas" / "__init__.py",
    APP_DIR / "main.py",
}


def _iter_imports(tree: ast.AST) -> list[tuple[str, ast.AST]]:
    found: list[tuple[str, ast.AST]] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                found.append((alias.name, node))
        elif isinstance(node, ast.ImportFrom) and node.module:
            found.append((node.module, node))
    return found


def test_discovery_api_does_not_import_sqlalchemy_or_select() -> None:
    violations: list[str] = []
    for path in sorted(DISCOVERY_API_DIR.glob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for module, _node in _iter_imports(tree):
            if module == "sqlalchemy" or module.startswith("sqlalchemy."):
                violations.append(f"{path.name}: import {module}")
            if module.startswith("app.domains.discovery.queries"):
                violations.append(f"{path.name}: import {module}")
        source = path.read_text(encoding="utf-8")
        if "text(" in source:
            violations.append(f"{path.name}: text(")
        for node in ast.walk(tree):
            if isinstance(node, ast.Call):
                func = node.func
                name = func.id if isinstance(func, ast.Name) else getattr(func, "attr", None)
                if name == "select":
                    violations.append(f"{path.name}:{node.lineno}: select(")
    assert violations == []


def test_discovery_rules_stay_pure() -> None:
    path = DISCOVERY_DIR / "rules.py"
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    violations: list[str] = []
    for module, node in _iter_imports(tree):
        if module == "sqlalchemy" or module.startswith("sqlalchemy."):
            violations.append(f"rules.py:{getattr(node, 'lineno', '?')}: {module}")
        if module in {"httpx", "fastapi"} or module.startswith(("httpx.", "fastapi.")):
            violations.append(f"rules.py:{getattr(node, 'lineno', '?')}: {module}")
        if module.startswith("app.domains.discovery.api") or module.startswith(
            "app.domains.discovery.queries"
        ) or module.startswith("app.domains.discovery.services"):
            violations.append(f"rules.py:{getattr(node, 'lineno', '?')}: {module}")
    assert violations == []


def test_other_modules_import_discovery_only_via_facade() -> None:
    violations: list[str] = []
    for path in sorted(APP_DIR.rglob("*.py")):
        if DISCOVERY_DIR in path.parents or path == DISCOVERY_DIR:
            continue
        if path in _FACADE_EXCEPTIONS:
            continue
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for module, node in _iter_imports(tree):
            if module.startswith("app.domains.discovery."):
                rel = path.relative_to(APP_DIR).as_posix()
                violations.append(f"{rel}:{getattr(node, 'lineno', '?')}: {module}")
    assert violations == []


def test_discovery_imports_library_only_via_facade() -> None:
    violations: list[str] = []
    for path in sorted(DISCOVERY_DIR.rglob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for module, node in _iter_imports(tree):
            if module.startswith("app.domains.library."):
                rel = path.relative_to(APP_DIR).as_posix()
                violations.append(f"{rel}:{getattr(node, 'lineno', '?')}: {module}")
        if LIBRARY_DIR.exists():
            source = path.read_text(encoding="utf-8")
            if "TagCategory" in source or "ProjectTag" in source:
                rel = path.relative_to(APP_DIR).as_posix()
                violations.append(f"{rel}: library ORM name")
    assert violations == []
