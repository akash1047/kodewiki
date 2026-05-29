import pathlib

import pathspec
from rich.console import Console

from kodewiki.agent import Deps, _load_gitignore, build_agent
from kodewiki.config import LLMConfig


class TestLoadGitignore:
    def test_returns_pathspec(self, tmp_path: pathlib.Path):
        spec = _load_gitignore(str(tmp_path))
        assert isinstance(spec, pathspec.PathSpec)

    def test_missing_gitignore_yields_empty_spec(self, tmp_path: pathlib.Path):
        spec = _load_gitignore(str(tmp_path))
        assert not spec.match_file("anything.txt")
        assert not spec.match_file("build/foo.o")

    def test_existing_gitignore_matches(self, sample_project: pathlib.Path):
        spec = _load_gitignore(str(sample_project))
        assert spec.match_file("ignored.txt")
        assert spec.match_file("build/")
        assert not spec.match_file("main.py")


class TestDeps:
    def test_carries_project_path(self):
        d = Deps(project_path="/tmp/x")
        assert d.project_path == "/tmp/x"


class TestBuildAgent:
    def test_returns_agent_with_two_tools(self):
        cfg = LLMConfig(
            base_url="http://localhost:1/v1",
            model="dummy",
            api_key="dummy",
        )
        agent = build_agent(cfg, Console(quiet=True))

        tool_names: set[str] = set()
        for ts in agent.toolsets:
            tool_names.update(ts.tools.keys())

        assert "get_project_structure" in tool_names
        assert "read_file" in tool_names

    def test_agent_uses_configured_model(self):
        cfg = LLMConfig(
            base_url="http://localhost:1/v1",
            model="my-custom-model",
            api_key="k",
        )
        agent = build_agent(cfg, Console(quiet=True))
        # OpenAIModel stores its model name on `.model_name`.
        assert agent.model.model_name == "my-custom-model"

    def test_works_with_no_api_key(self):
        cfg = LLMConfig(
            base_url="http://localhost:1/v1",
            model="dummy",
            api_key=None,
        )
        agent = build_agent(cfg, Console(quiet=True))
        assert agent is not None
