"""The .env file is read by every entry point (app/__init__.py) and never wins over the
environment. No database needed."""
import os
import subprocess
import sys
from pathlib import Path

from app import load_env
from app.core.db import conninfo

ROOT = Path(__file__).parents[2]


def test_a_value_from_the_env_file_is_used_when_the_environment_has_none(tmp_path, monkeypatch):
    env_file = tmp_path / ".env"
    env_file.write_text("DATABASE_PORT=5999\nDATABASE_HOST=from-the-file\n", encoding="utf-8")
    monkeypatch.delenv("DATABASE_PORT", raising=False)
    monkeypatch.delenv("DATABASE_HOST", raising=False)

    assert load_env(env_file) is True

    assert "port=5999" in conninfo()
    assert "host=from-the-file" in conninfo()


def test_a_value_already_in_the_environment_wins_over_the_file(tmp_path, monkeypatch):
    env_file = tmp_path / ".env"
    env_file.write_text("DATABASE_PORT=5999\nDATABASE_HOST=from-the-file\n", encoding="utf-8")
    monkeypatch.setenv("DATABASE_PORT", "5433")
    monkeypatch.delenv("DATABASE_HOST", raising=False)

    load_env(env_file)

    assert "port=5433" in conninfo()  # the environment kept its value
    assert "host=from-the-file" in conninfo()  # the one it lacked came from the file


def test_a_missing_env_file_is_not_an_error(tmp_path):
    assert load_env(tmp_path / "no-such-file") is False


def test_importing_app_db_alone_reads_the_env_file(tmp_path):
    """What `python -m app.services.catalog` does: only app.core.db is imported. A copy of the package
    next to a .env of its own proves the import reads it (a fresh interpreter run
    from that folder, so nothing was loaded before)."""
    package = tmp_path / "app"
    (package / "core").mkdir(parents=True)
    for name in ("__init__.py", "core/__init__.py", "core/db.py"):
        (package / name).write_text((ROOT / "app" / name).read_text(encoding="utf-8"), encoding="utf-8")
    (tmp_path / ".env").write_text("DATABASE_PORT=5998\n", encoding="utf-8")
    code = "import os, app.core.db; print(os.getenv('DATABASE_PORT'))"
    env = {k: v for k, v in os.environ.items() if not k.startswith("DATABASE_")}

    out = subprocess.run(
        [sys.executable, "-c", code], cwd=tmp_path, env=env,
        capture_output=True, text=True, timeout=60,
    )

    assert out.stdout.strip() == "5998", out.stderr
