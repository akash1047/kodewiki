import tomllib

import pytest
from click.testing import CliRunner

from kodewiki.cli import (
    _censor,
    _human_size,
    _normalize_key,
    _split_profile_key,
    main,
)


class TestNormalizeKey:
    def test_lower_and_underscore(self):
        assert _normalize_key(" Base-URL ") == "base_url"

    def test_already_normal(self):
        assert _normalize_key("model") == "model"


class TestSplitProfileKey:
    def test_plain_key(self):
        assert _split_profile_key("model") == (None, "model")

    def test_chat_profile(self):
        assert _split_profile_key("chat.model") == ("chat", "model")

    def test_mcp_profile(self):
        assert _split_profile_key("mcp.api-key") == ("mcp", "api_key")

    def test_invalid_profile_raises(self):
        import click
        with pytest.raises(click.ClickException):
            _split_profile_key("bogus.model")


class TestCensor:
    def test_non_sensitive_unchanged(self):
        assert _censor("model", "gpt-4o") == "gpt-4o"

    def test_long_api_key_masked(self):
        out = _censor("api_key", "sk-1234567890abcdef")
        assert out.startswith("sk-1")
        assert out.endswith("cdef")
        assert "****" in out

    def test_short_api_key_all_masked(self):
        assert _censor("api_key", "tiny") == "****"

    def test_empty_value_passes_through(self):
        assert _censor("api_key", "") == ""


class TestHumanSize:
    def test_bytes(self):
        assert _human_size(512).endswith("B")

    def test_kilobytes(self):
        assert _human_size(2048).endswith("KB")

    def test_megabytes(self):
        assert _human_size(5 * 1024 * 1024).endswith("MB")


class TestConfigInitCommand:
    def test_creates_default_file(self, isolated_config):
        runner = CliRunner()
        result = runner.invoke(main, ["config", "init"])
        assert result.exit_code == 0
        assert isolated_config.exists()
        with isolated_config.open("rb") as f:
            doc = tomllib.load(f)
        assert "llm" in doc
        assert "model" in doc["llm"]
        assert "base_url" in doc["llm"]
        assert "api_key" in doc["llm"]

    def test_does_not_overwrite_existing(self, isolated_config):
        isolated_config.parent.mkdir(parents=True, exist_ok=True)
        isolated_config.write_text('[llm]\nmodel = "kept"\n')

        runner = CliRunner()
        result = runner.invoke(main, ["config", "init"])

        assert result.exit_code == 0
        with isolated_config.open("rb") as f:
            doc = tomllib.load(f)
        assert doc["llm"]["model"] == "kept"


class TestConfigSetCommand:
    def test_sets_global_key(self, isolated_config):
        runner = CliRunner()
        result = runner.invoke(main, ["config", "set", "model", "gpt-4o"])
        assert result.exit_code == 0, result.output

        with isolated_config.open("rb") as f:
            doc = tomllib.load(f)
        assert doc["llm"]["model"] == "gpt-4o"

    def test_sets_profile_key(self, isolated_config):
        runner = CliRunner()
        result = runner.invoke(main, ["config", "set", "chat.model", "gpt-4o"])
        assert result.exit_code == 0, result.output

        with isolated_config.open("rb") as f:
            doc = tomllib.load(f)
        assert doc["llm"]["chat"]["model"] == "gpt-4o"

    def test_rejects_unknown_key(self, isolated_config):
        runner = CliRunner()
        result = runner.invoke(main, ["config", "set", "bogus", "x"])
        assert result.exit_code != 0

    def test_rejects_unknown_profile(self, isolated_config):
        runner = CliRunner()
        result = runner.invoke(main, ["config", "set", "bogus.model", "x"])
        assert result.exit_code != 0

    def test_api_key_value_persists_unmasked_in_file(self, isolated_config):
        runner = CliRunner()
        result = runner.invoke(
            main, ["config", "set", "api_key", "sk-realkey12345678"]
        )
        assert result.exit_code == 0
        # File stores the real value; display is censored separately.
        with isolated_config.open("rb") as f:
            doc = tomllib.load(f)
        assert doc["llm"]["api_key"] == "sk-realkey12345678"
        # Output should mask the key.
        assert "sk-realkey12345678" not in result.output


class TestConfigShowCommand:
    def test_show_all_with_empty_config(self, isolated_config):
        runner = CliRunner()
        result = runner.invoke(main, ["config", "show"])
        assert result.exit_code == 0
        assert "model" in result.output

    def test_show_specific_key(self, isolated_config):
        isolated_config.parent.mkdir(parents=True, exist_ok=True)
        isolated_config.write_text('[llm]\nmodel = "abc"\n')

        runner = CliRunner()
        result = runner.invoke(main, ["config", "show", "model"])
        assert result.exit_code == 0
        assert "abc" in result.output

    def test_show_censors_api_key(self, isolated_config):
        isolated_config.parent.mkdir(parents=True, exist_ok=True)
        isolated_config.write_text('[llm]\napi_key = "sk-supersecret12345"\n')

        runner = CliRunner()
        result = runner.invoke(main, ["config", "show", "api_key"])
        assert result.exit_code == 0
        assert "sk-supersecret12345" not in result.output

    def test_rejects_unknown_key(self, isolated_config):
        runner = CliRunner()
        result = runner.invoke(main, ["config", "show", "bogus"])
        assert result.exit_code != 0
