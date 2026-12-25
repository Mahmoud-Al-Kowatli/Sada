"""Structural regression checks independent of the database."""

import ast
import json
from pathlib import Path

from app.main import app


def test_phase_two_routes_still_exist():
    baseline = json.loads(Path(__file__).with_name("phase2_routes.json").read_text())
    paths = app.openapi()["paths"]
    for label, codes in baseline.items():
        method, path = label.split()
        assert set(codes) <= paths[path][method.lower()]["responses"].keys(), label


def test_module_dependencies_and_transactions():
    root = Path(__file__).resolve().parents[2] / "app" / "modules"
    for file in root.rglob("*.py"):
        parts = file.relative_to(root).parts
        domain = "domain" in parts
        for node in ast.walk(ast.parse(file.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
                assert node.func.attr not in {"commit", "rollback"}, file
                if file.name == "queries.py":
                    assert node.func.attr not in {"add", "delete", "flush", "update"}, file
            if isinstance(node, ast.ImportFrom):
                names = [node.module or ""]
            elif isinstance(node, ast.Import):
                names = [alias.name for alias in node.names]
            else:
                continue
            for name in names:
                assert not name.startswith(("fastapi", "app.api", "starlette")), file
                if domain:
                    assert not name.startswith(
                        (
                            "sqlalchemy",
                            "app.core",
                            "app.models",
                            "app.services",
                            "httpx",
                            "redis",
                            "app.schemas",
                        )
                    ), file
                    if name.startswith("app."):
                        assert "domain" in name.split("."), file
