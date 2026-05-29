import pathlib
import pytest


@pytest.fixture
def isolated_config(tmp_path, monkeypatch):
    """Redirect CONFIG_PATH and disable project-config discovery."""
    cfg_dir = tmp_path / "config" / "kodewiki"
    cfg_path = cfg_dir / "config.toml"

    from kodewiki import config as config_mod
    from kodewiki import cli as cli_mod

    monkeypatch.setattr(config_mod, "GLOBAL_CONFIG_PATH", cfg_path)
    monkeypatch.setattr(config_mod, "CONFIG_PATH", cfg_path)
    monkeypatch.setattr(cli_mod, "CONFIG_PATH", cfg_path)

    monkeypatch.setattr(
        config_mod, "find_project_config", lambda start=None: None
    )

    for var in (
        "KODEWIKI_MODEL",
        "KODEWIKI_BASE_URL",
        "KODEWIKI_API_KEY",
        "KODEWIKI_CHAT_MODEL",
        "KODEWIKI_CHAT_BASE_URL",
        "KODEWIKI_CHAT_API_KEY",
        "KODEWIKI_MCP_MODEL",
        "KODEWIKI_MCP_BASE_URL",
        "KODEWIKI_MCP_API_KEY",
    ):
        monkeypatch.delenv(var, raising=False)

    return cfg_path


@pytest.fixture
def sample_project(tmp_path: pathlib.Path) -> pathlib.Path:
    """A tiny project with .gitignore and a few files."""
    (tmp_path / ".gitignore").write_text("ignored.txt\nbuild/\n")
    (tmp_path / "main.py").write_text("print('hi')\n")
    (tmp_path / "README.md").write_text("# sample\n")
    (tmp_path / "ignored.txt").write_text("secret\n")
    (tmp_path / "build").mkdir()
    (tmp_path / "build" / "out.o").write_text("bin\n")
    sub = tmp_path / "pkg"
    sub.mkdir()
    (sub / "mod.py").write_text("x = 1\n")
    return tmp_path
