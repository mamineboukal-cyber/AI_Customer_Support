"""The dependency rule of the layers under app/ (docs/architecture.md): an upper layer may
import a lower one, never the reverse. Reads the imports with ast, the ones inside functions
too, and runs nothing: no database, no model."""
import ast
from pathlib import Path

APP = Path(__file__).resolve().parents[1] / "app"

# layer -> the layers its modules may import
ALLOWED = {
    "core": {"core"},
    "retrieval": {"core", "retrieval"},
    "ingestion": {"core", "retrieval", "ingestion"},
    "services": {"core", "retrieval", "services"},
    "agent": {"core", "retrieval", "services", "agent"},
    "api": {"core", "retrieval", "ingestion", "services", "agent", "api"},
    "cli": {"core", "retrieval", "ingestion", "services", "agent", "cli"},
}
# the two modules outside the layers: the package itself (loads .env) and the app's assembly
ROOT_MODULES = {"__init__.py": set(), "main.py": ALLOWED["api"]}


def imported_layers(source, package):
    """(line, layer) for every import of the app in `source`, a module of `package`
    (its dotted name, needed for relative imports)."""
    found = []
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            names = [alias.name for alias in node.names]
        elif isinstance(node, ast.ImportFrom):
            base = node.module or ""
            if node.level:
                parent = package.split(".")[:len(package.split(".")) - node.level + 1]
                base = ".".join([*parent, base]).rstrip(".")
            names = [f"{base}.{alias.name}" for alias in node.names]
        else:
            continue
        for name in names:
            parts = name.split(".")
            # `from app import load_env` names no layer: the package itself
            if parts[0] == "app" and len(parts) > 1 and (APP / parts[1]).exists():
                found.append((node.lineno, parts[1]))
            elif parts[:2] == ["app", "main"]:
                found.append((node.lineno, "main"))
    return found


def test_every_module_is_in_a_known_layer():
    unknown = [p.relative_to(APP).as_posix() for p in APP.rglob("*.py")
               if p.relative_to(APP).parts[0] not in ALLOWED | ROOT_MODULES]
    assert unknown == []


def test_no_layer_imports_an_upper_one():
    broken = []
    for path in sorted(APP.rglob("*.py")):
        parts = path.relative_to(APP).parts
        allowed = ROOT_MODULES[parts[0]] if len(parts) == 1 else ALLOWED[parts[0]]
        package = ".".join(("app", *parts[:-1]))
        for line, layer in imported_layers(path.read_text(encoding="utf-8"), package):
            if layer not in allowed:
                broken.append(f"app/{'/'.join(parts)}:{line} imports {layer}")
    assert broken == []


def test_the_check_sees_every_way_to_import():
    source = (
        "import app.core.db\n"
        "from app import services\n"
        "from app.agent.llm import model_name\n"
        "from ..retrieval import search\n"
        "def later():\n"
        "    from app.main import app\n"
        "import json\n"
        "from app import load_env\n"
    )
    assert sorted(imported_layers(source, "app.services")) == [
        (1, "core"), (2, "services"), (3, "agent"), (4, "retrieval"), (6, "main")]
