import pytest
from envgene.instance.sd import get_sd_dir, remove_unrendered_applications
from envgene.yaml.io import openYaml, write_yaml_file


@pytest.fixture
def sd_path(tmp_path, monkeypatch):
    monkeypatch.setenv("CI_PROJECT_DIR", str(tmp_path))
    monkeypatch.setenv("FULL_ENV_NAME", "cluster-01/env-01")
    path = get_sd_dir() / "sd.yaml"
    write_yaml_file(path, {"version": "2.1", "applications": [
        {"version": "billing:1.0", "deployPostfix": "billing"}, {"version": "core-app:1.0", "deployPostfix": "core"},
        {"version": "bss-app:1.0", "deployPostfix": "bss"}]})
    return path


def _versions(path):
    return [app["version"] for app in openYaml(path)["applications"]]


@pytest.mark.unit
def test_removes_only_unrendered_applications(sd_path, warning_count):
    remove_unrendered_applications({"core": "env-core"}, kept_postfixes={"bss"})

    assert _versions(sd_path) == ["core-app:1.0", "bss-app:1.0"]
    assert openYaml(sd_path)["version"] == "2.1"
    assert warning_count() == 1


@pytest.mark.unit
@pytest.mark.parametrize("namespace_map", [{}, {"billing": "b", "core": "c", "bss": "s"}], ids=["empty", "all-rendered"])
def test_file_is_untouched_when_nothing_can_be_removed(sd_path, namespace_map, warning_count):
    before = sd_path.read_bytes()

    remove_unrendered_applications(namespace_map, kept_postfixes=set())

    assert sd_path.read_bytes() == before
    assert warning_count() == 0


@pytest.mark.unit
def test_missing_file_is_not_created(sd_path):
    sd_path.unlink()

    remove_unrendered_applications({"core": "env-core"}, kept_postfixes=set())

    assert not sd_path.exists()
