"""API_PORT (start.sh, both vite.config.js): the port of the API in local development,
from the environment, else .env, else 8000. start.sh --print-api-port prints the port
it would use and starts nothing; here it runs on a copy of the script in a temporary
folder, so the project's own .env is never read. No database."""
import os
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).parents[1]
BASH = shutil.which("bash")

pytestmark = pytest.mark.skipif(BASH is None, reason="needs bash")


def api_port(tmp_path, env_file=None, environ=None):
    shutil.copy(ROOT / "start.sh", tmp_path / "start.sh")
    if env_file is not None:
        (tmp_path / ".env").write_text(env_file, encoding="utf-8", newline="\n")
    env = {k: v for k, v in os.environ.items() if k != "API_PORT"} | (environ or {})
    return subprocess.run([BASH, str(tmp_path / "start.sh"), "--print-api-port"],
                          capture_output=True, text=True, env=env, timeout=60)


@pytest.mark.parametrize("env_file, environ, expected", [
    (None, None, "8000"),  # nothing set: the old behaviour
    ("DATABASE_PORT=5435\n", None, "8000"),  # a .env without the line
    ("API_PORT=\n", None, "8000"),
    ("API_PORT=8123\n", None, "8123"),
    ('API_PORT="8124"\r\n', None, "8124"),
    ("export API_PORT=8125  # dev\n", None, "8125"),
    ("API_PORT=8123\nAPI_PORT=8126\n", None, "8126"),  # the last line wins, as in dotenv
    ("API_PORT=8123\n", {"API_PORT": "8200"}, "8200"),  # the environment wins
])
def test_start_sh_takes_the_port_from_the_environment_then_env_then_8000(
        tmp_path, env_file, environ, expected):
    result = api_port(tmp_path, env_file, environ)
    assert (result.returncode, result.stdout.strip()) == (0, expected), result.stderr


@pytest.mark.parametrize("value", ["abc", "0", "70000", "80 00"])
def test_start_sh_refuses_a_port_that_is_not_a_port(tmp_path, value):
    result = api_port(tmp_path, environ={"API_PORT": value})
    assert result.returncode == 1 and "API_PORT must be a port number" in result.stderr


def test_start_sh_starts_the_api_on_api_port():
    script = (ROOT / "start.sh").read_text(encoding="utf-8")
    assert '--port "$API_PORT"' in script and "export API_PORT" in script
    assert "--port 8000" not in script


@pytest.mark.parametrize("app", ["frontend/chat", "frontend/dashboard"])
def test_both_vite_configs_forward_to_api_port_with_8000_as_default(app):
    config = (ROOT / app / "vite.config.js").read_text(encoding="utf-8")
    assert 'process.env.API_PORT || "8000"' in config
    assert "127.0.0.1:8000" not in config


def test_compose_keeps_the_api_on_8000_in_its_container():
    assert '"127.0.0.1:8000:8000"' in (ROOT / "compose.yaml").read_text(encoding="utf-8")
    assert "--port 8000" in (ROOT / "Dockerfile").read_text(encoding="utf-8")


def test_env_example_documents_api_port():
    lines = (ROOT / ".env.example").read_text(encoding="utf-8").splitlines()
    assert "API_PORT=8000" in lines
