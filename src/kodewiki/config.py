import os
import tomllib
import pathlib
from dataclasses import dataclass

DEFAULT_BASE_URL = "https://ollama.com/v1"
DEFAULT_MODEL = "qwen3-coder-next"
_PLACEHOLDER_API_KEY = "your_api_key_here"

ENV_BASE_URL = "KODEWIKI_BASE_URL"
ENV_MODEL = "KODEWIKI_MODEL"
ENV_API_KEY = "KODEWIKI_API_KEY"

GLOBAL_CONFIG_PATH = pathlib.Path.home() / ".config" / "kodewiki" / "config.toml"
PROJECT_CONFIG_NAME = ".kodewiki.toml"

# Backwards-compat alias used by CLI helpers that target the writable file.
CONFIG_PATH = GLOBAL_CONFIG_PATH

PROFILES = ("chat", "mcp")


@dataclass
class LLMConfig:
    base_url: str
    model: str
    api_key: str | None


def find_project_config(start: pathlib.Path | None = None) -> pathlib.Path | None:
    """Walk up from start (or CWD) looking for .kodewiki.toml. Return None if not found."""
    cur = (start or pathlib.Path.cwd()).resolve()
    for parent in [cur, *cur.parents]:
        candidate = parent / PROJECT_CONFIG_NAME
        if candidate.is_file():
            return candidate
    return None


def _load_toml(path: pathlib.Path) -> dict:
    if not path.is_file():
        return {}
    with path.open("rb") as f:
        return tomllib.load(f)


def _merge_llm(base: dict, override: dict) -> dict:
    """Shallow merge of [llm] tables with nested profile tables merged too."""
    out: dict = {k: v for k, v in base.items()}
    for k, v in override.items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            merged = {**out[k], **v}
            out[k] = merged
        else:
            out[k] = v
    return out


def _load_file_config() -> dict:
    global_cfg = _load_toml(GLOBAL_CONFIG_PATH).get("llm", {})
    project_path = find_project_config()
    project_cfg = _load_toml(project_path).get("llm", {}) if project_path else {}
    return _merge_llm(global_cfg, project_cfg)


def _env_lookup(profile: str | None, suffix: str) -> str | None:
    if profile:
        scoped = os.environ.get(f"KODEWIKI_{profile.upper()}_{suffix}")
        if scoped:
            return scoped
    return os.environ.get(f"KODEWIKI_{suffix}")


def validate_api_key(config: "LLMConfig") -> None:
    """Raise ValueError if the API key is missing or still the placeholder value."""
    key = config.api_key or ""
    if not key or key == _PLACEHOLDER_API_KEY:
        raise ValueError(
            "API key not configured.\n"
            "  Run: kodewiki config set api_key <your-key>\n"
            "  Or set env var: KODEWIKI_API_KEY=<your-key>\n"
            "  (Local LLMs that don't require a key: set any non-empty value, e.g. 'none')"
        )


def resolve_llm_config(
    profile: str | None = None,
    cli_base_url: str | None = None,
    cli_model: str | None = None,
    cli_api_key: str | None = None,
) -> LLMConfig:
    base_cfg = _load_file_config()
    profile_cfg = base_cfg.get(profile, {}) if profile else {}
    if not isinstance(profile_cfg, dict):
        profile_cfg = {}

    def pick(key: str) -> str | None:
        v = profile_cfg.get(key)
        if v:
            return v
        v = base_cfg.get(key)
        if isinstance(v, dict):
            return None
        return v

    return LLMConfig(
        base_url=(
            cli_base_url
            or _env_lookup(profile, "BASE_URL")
            or pick("base_url")
            or DEFAULT_BASE_URL
        ),
        model=(
            cli_model
            or _env_lookup(profile, "MODEL")
            or pick("model")
            or DEFAULT_MODEL
        ),
        api_key=(
            cli_api_key
            or _env_lookup(profile, "API_KEY")
            or pick("api_key")
        ),
    )
