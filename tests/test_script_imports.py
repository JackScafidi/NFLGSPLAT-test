"""A script that puts the repo on sys.path must do it before it imports the package: smplx312 has no
install of nfl_gsplat (CLAUDE.md), so the other order only works where PYTHONPATH is already set."""
import ast
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"


def test_no_script_imports_the_package_before_putting_it_on_the_path():
    early = []
    for path in sorted(SCRIPTS.glob("*.py")):
        seen_import = None
        for node in ast.parse(path.read_text(encoding="utf-8")).body:
            names = [a.name for a in node.names] if isinstance(node, ast.Import) else \
                [node.module or ""] if isinstance(node, ast.ImportFrom) else []
            if any(n.split(".")[0] == "nfl_gsplat" for n in names):
                seen_import = seen_import or node.lineno
            if seen_import and ast.unparse(node).startswith("sys.path.insert("):
                early.append(f"{path.name}:{seen_import}")
                break
    assert not early, early
