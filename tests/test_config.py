import pathlib

import pytest

from kodewiki import config as config_mod
from kodewiki.config import (
    DEFAULT_BASE_URL,
    DEFAULT_MODEL,
    LLMConfig,
    _env_lookup,
    _merge_llm,
    find_project_config,
    resolve_llm_config,
)


class TestMergeLlm:
    def test_override_wins_for_scalar(self):
        out = _merge_llm({"model": "a"}, {"model": "b"})
        assert out == {"model": "b"}

    def test_base_kept_when_no_override(self):
        out = _merge_llm({"model": "a", "base_url": "x"}, {"model": "b"})
        assert out == {"model": "b", "base_url": "x"}

    def test_nested_dicts_merge_shallowly(self):
        out = _merge_llm(
            {"chat": {"model": "a", "base_url": "x"}},
            {"chat": {"model": "b"}},
        )
        assert out == {"chat": {"model": "b", "base_url": "x"}}

    def test_scalar_replaces_dict_when_types_differ(self):
        out = _merge_llm({"chat": {"model": "a"}}, {"chat": "scalar"})
        assert out == {"chat": "scalar"}


class TestEnvLookup:
    def test_returns_none_when_unset(self, monkeypatch):
        monkeypatch.delenv("KODEWIKI_MODEL", raising=False)
        monkeypatch.delenv("KODEWIKI_CHAT_MODEL", raising=False)
        assert _env_lookup("chat", "MODEL") is None

    def test_global_var(self, monkeypatch):
        monkeypatch.setenv("KODEWIKI_MODEL", "g")
        monkeypatch.delenv("KODEWIKI_CHAT_MODEL", raising=False)
        assert _env_lookup("chat", "MODEL") == "g"
        assert _env_lookup(None, "MODEL") == "g"

    def test_profile_overrides_global(self, monkeypatch):
        monkeypatch.setenv("KODEWIKI_MODEL", "g")
        monkeypatch.setenv("KODEWIKI_CHAT_MODEL", "c")
        assert _env_lookup("chat", "MODEL") == "c"
        assert _env_lookup("mcp", "MODEL") == "g"


class TestFindProjectConfig:
    def test_returns_none_when_no_marker(self, tmp_path: pathlib.Path):
        assert find_project_config(tmp_path) is None

    def test_finds_in_same_dir(self, tmp_path: pathlib.Path):
        marker = tmp_path / ".kodewiki.toml"
        marker.write_text("[llm]\n")
        assert find_project_config(tmp_path) == marker

    def test_walks_up_parents(self, tmp_path: pathlib.Path):
        marker = tmp_path / ".kodewiki.toml"
        marker.write_text("[llm]\n")
        deep = tmp_path / "a" / "b" / "c"
        deep.mkdir(parents=True)
        assert find_project_config(deep) == marker


class TestResolveLlmConfig:
    def test_all_defaults(self, isolated_config):
        cfg = resolve_llm_config()
        assert cfg == LLMConfig(
            base_url=DEFAULT_BASE_URL, model=DEFAULT_MODEL, api_key=None
        )

    def test_cli_overrides_everything(self, isolated_config, monkeypatch):
        monkeypatch.setenv("KODEWIKI_MODEL", "env-model")
        isolated_config.parent.mkdir(parents=True, exist_ok=True)
        isolated_config.write_text(
            '[llm]\nmodel = "file-model"\nbase_url = "file-url"\napi_key = "file-key"\n'
        )
        cfg = resolve_llm_config(
            cli_model="cli-model",
            cli_base_url="cli-url",
            cli_api_key="cli-key",
        )
        assert cfg.model == "cli-model"
        assert cfg.base_url == "cli-url"
        assert cfg.api_key == "cli-key"

    def test_env_overrides_file(self, isolated_config, monkeypatch):
        isolated_config.parent.mkdir(parents=True, exist_ok=True)
        isolated_config.write_text('[llm]\nmodel = "file-model"\n')
        monkeypatch.setenv("KODEWIKI_MODEL", "env-model")
        cfg = resolve_llm_config()
        assert cfg.model == "env-model"

    def test_profile_overrides_global_in_file(self, isolated_config):
        isolated_config.parent.mkdir(parents=True, exist_ok=True)
        isolated_config.write_text(
            '[llm]\nmodel = "global"\n\n[llm.chat]\nmodel = "chat-model"\n'
        )
        chat_cfg = resolve_llm_config(profile="chat")
        mcp_cfg = resolve_llm_config(profile="mcp")
        assert chat_cfg.model == "chat-model"
        assert mcp_cfg.model == "global"

    def test_profile_env_overrides_global_env(self, isolated_config, monkeypatch):
        monkeypatch.setenv("KODEWIKI_MODEL", "global-env")
        monkeypatch.setenv("KODEWIKI_CHAT_MODEL", "chat-env")
        chat_cfg = resolve_llm_config(profile="chat")
        mcp_cfg = resolve_llm_config(profile="mcp")
        assert chat_cfg.model == "chat-env"
        assert mcp_cfg.model == "global-env"

    def test_missing_file_returns_defaults(self, isolated_config):
        assert not isolated_config.exists()
        cfg = resolve_llm_config()
        assert cfg.model == DEFAULT_MODEL
        assert cfg.base_url == DEFAULT_BASE_URL
        assert cfg.api_key is None
