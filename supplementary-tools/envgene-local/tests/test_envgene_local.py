from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import pytest

import envgene_local as el


def test_parse_env_pairs() -> None:
    assert el.parse_env_pairs(["ENV_NAMES=c/e", "SD_VERSION=1.2"]) == {"ENV_NAMES": "c/e", "SD_VERSION": "1.2"}


def test_parse_env_pairs_keeps_equals_in_value() -> None:
    value = el.parse_env_pairs(['EFFECTIVE_SET_CONFIG={"version":"v2.0"}'])["EFFECTIVE_SET_CONFIG"]
    assert value == '{"version":"v2.0"}'


def test_parse_env_pairs_rejects_missing_equals() -> None:
    with pytest.raises(el.RenderError, match="KEY=VAL"):
        el.parse_env_pairs(["ENV_NAMES"])


def test_load_env_file(tmp_path: Path) -> None:
    f = tmp_path / "run.env"
    f.write_text("# a comment\nENV_NAMES=c/e\n\nSD_VERSION=1.2\n", encoding="utf-8")
    assert el.load_env_file(f) == {"ENV_NAMES": "c/e", "SD_VERSION": "1.2"}


def test_load_env_file_missing(tmp_path: Path) -> None:
    with pytest.raises(el.RenderError, match="env file not found"):
        el.load_env_file(tmp_path / "nope.env")


def test_build_container_env_defaults_and_fixed_project_dir() -> None:
    env = el.build_container_env(None, ["ENV_NAMES=c/e"], host_env={})
    assert env["ENV_BUILDER"] == "true"
    assert env["GENERATE_EFFECTIVE_SET"] == "true"
    assert env["IS_LOCAL_DEV_TEST_ENVGENE"] == "true"
    assert env["CI_PROJECT_DIR"] == "/repo"
    assert env["ENV_NAMES"] == "c/e"


def test_build_container_env_forwards_host_secrets() -> None:
    env = el.build_container_env(None, ["ENV_NAMES=c/e"], host_env={"ENVGENE_AGE_PRIVATE_KEY": "AGE"})
    assert env["ENVGENE_AGE_PRIVATE_KEY"] == "AGE"


def test_build_container_env_pairs_override_file(tmp_path: Path) -> None:
    f = tmp_path / "run.env"
    f.write_text("ENV_NAMES=c/e1\nSD_VERSION=1.0\n", encoding="utf-8")
    env = el.build_container_env(f, ["ENV_NAMES=c/e2"], host_env={})
    assert env["ENV_NAMES"] == "c/e2"
    assert env["SD_VERSION"] == "1.0"


def test_build_container_env_project_dir_not_overridable() -> None:
    env = el.build_container_env(None, ["CI_PROJECT_DIR=/elsewhere", "ENV_NAMES=c/e"], host_env={})
    assert env["CI_PROJECT_DIR"] == "/repo"


def test_parsed_env_names_single_and_multi() -> None:
    assert el.parsed_env_names({"ENV_NAMES": "c/e"}) == [("c", "e")]
    assert el.parsed_env_names({"ENV_NAMES": "c/e1,c/e2"}) == [("c", "e1"), ("c", "e2")]


def test_parsed_env_names_missing() -> None:
    with pytest.raises(el.RenderError, match="ENV_NAMES is required"):
        el.parsed_env_names({})


def test_parsed_env_names_bad_format() -> None:
    with pytest.raises(el.RenderError, match="<cluster>/<env>"):
        el.parsed_env_names({"ENV_NAMES": "just-env"})


def test_effective_set_path() -> None:
    assert el.effective_set_path(Path("/i"), "c", "e") == Path("/i/environments/c/e/effective-set")


def test_build_render_command_single_sets_full_env_name() -> None:
    argv, env = el.build_render_command(Path("/i"), {"ENV_NAMES": "c/e", "CI_PROJECT_DIR": "/repo"}, "img")
    assert env["FULL_ENV_NAME"] == "c/e"
    assert "/i:/repo:rw" in argv
    assert argv[-4:] == ["img", "python", "-m", "pipeline.orchestrator"]


def test_build_render_command_adds_platform() -> None:
    argv, _ = el.build_render_command(Path("/i"), {"ENV_NAMES": "c/e"}, "img", docker_platform="linux/amd64")
    assert argv[:5] == ["docker", "run", "--rm", "--platform", "linux/amd64"]


def test_render_single_env_writes_main_tree(monkeypatch, tmp_path: Path) -> None:
    (tmp_path / "environments" / "c" / "e").mkdir(parents=True)
    calls: list[list[str]] = []

    def fake_run(argv, **kwargs):
        calls.append(argv)
        el.effective_set_path(tmp_path, "c", "e").mkdir(parents=True, exist_ok=True)
        return SimpleNamespace(returncode=0)

    monkeypatch.setattr(el.subprocess, "run", fake_run)
    output = el.render(tmp_path, env_pairs=["ENV_NAMES=c/e"], pull=False, image="img", host_env={})

    assert output == el.effective_set_path(tmp_path, "c", "e")
    assert len(calls) == 1 and calls[0][:2] == ["docker", "run"]


def test_render_rejects_multiple_env_names(tmp_path: Path) -> None:
    for c, e in [("c", "e1"), ("c", "e2")]:
        (tmp_path / "environments" / c / e).mkdir(parents=True)
    with pytest.raises(el.RenderError, match="one environment per run"):
        el.render(tmp_path, env_pairs=["ENV_NAMES=c/e1,c/e2"], pull=False, image="img", host_env={})


def test_render_pulls_by_default(monkeypatch, tmp_path: Path) -> None:
    (tmp_path / "environments" / "c" / "e").mkdir(parents=True)
    calls: list[list[str]] = []

    def fake_run(argv, **kwargs):
        calls.append(argv)
        el.effective_set_path(tmp_path, "c", "e").mkdir(parents=True, exist_ok=True)
        return SimpleNamespace(returncode=0)

    monkeypatch.setattr(el.subprocess, "run", fake_run)
    el.render(tmp_path, env_pairs=["ENV_NAMES=c/e"], pull=True, image="img", host_env={})

    assert calls[0][:2] == ["docker", "pull"]
    assert calls[1][:2] == ["docker", "run"]


def test_render_errors_on_missing_env_dir(tmp_path: Path) -> None:
    with pytest.raises(el.RenderError, match="environment directory missing"):
        el.render(tmp_path, env_pairs=["ENV_NAMES=c/missing"], pull=False, image="img", host_env={})


def test_render_errors_without_env_names(tmp_path: Path) -> None:
    with pytest.raises(el.RenderError, match="ENV_NAMES is required"):
        el.render(tmp_path, env_pairs=[], pull=False, image="img", host_env={})


def test_render_errors_when_output_missing(monkeypatch, tmp_path: Path) -> None:
    (tmp_path / "environments" / "c" / "e").mkdir(parents=True)
    monkeypatch.setattr(el.subprocess, "run", lambda argv, **kw: SimpleNamespace(returncode=0))
    with pytest.raises(el.RenderError, match="effective set was not produced"):
        el.render(tmp_path, env_pairs=["ENV_NAMES=c/e"], pull=False, image="img", host_env={})


def test_main_runs_render_and_returns_zero(monkeypatch, tmp_path: Path, capsys) -> None:
    (tmp_path / "environments" / "c" / "e").mkdir(parents=True)

    def fake_run(argv, **kwargs):
        el.effective_set_path(tmp_path, "c", "e").mkdir(parents=True, exist_ok=True)
        return SimpleNamespace(returncode=0)

    monkeypatch.setattr(el.subprocess, "run", fake_run)
    rc = el.main([str(tmp_path), "--env", "ENV_NAMES=c/e", "--no-pull", "--image", "img"])
    assert rc == 0
    assert "Effective set:" in capsys.readouterr().out


def test_main_returns_2_without_env_names(tmp_path: Path, capsys) -> None:
    rc = el.main([str(tmp_path), "--no-pull"])
    assert rc == 2
    assert "ERROR" in capsys.readouterr().err
