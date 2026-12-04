import tempfile
from pathlib import Path

from click.testing import CliRunner

from envgene_linter.cli import main
from envgene_linter.engine import CheckResult, run_check
from envgene_linter.helm_catalog import CATALOG_REPORT_DIRNAME, publish_catalog


def _write_catalog(directory: Path) -> None:
    directory.mkdir(parents=True, exist_ok=True)
    (directory / "index.yaml").write_text("schemaVersion: 1\n", encoding="utf-8")
    (directory / "sample.yaml").write_text("application:\n  name: sample\n", encoding="utf-8")
    (directory / "notes.txt").write_text("skip\n", encoding="utf-8")
    nested = directory / "sample" / "default-values"
    nested.mkdir(parents=True)
    (nested / "values.yaml").write_text("keep-out\n", encoding="utf-8")


def test_publish_catalog_copies_only_top_level_yaml(tmp_path):
    source = tmp_path / "source"
    _write_catalog(source)
    saved = publish_catalog(source, tmp_path / "instance")
    assert saved == (tmp_path / "instance" / CATALOG_REPORT_DIRNAME).resolve()
    assert (saved / "index.yaml").read_text(encoding="utf-8") == "schemaVersion: 1\n"
    assert (saved / "sample.yaml").is_file()
    assert not (saved / "notes.txt").exists()
    assert not (saved / "sample").exists()


def test_publish_catalog_replaces_a_stale_directory(tmp_path):
    root = tmp_path / "instance"
    stale = root / CATALOG_REPORT_DIRNAME
    stale.mkdir(parents=True)
    (stale / "old.yaml").write_text("old: true\n", encoding="utf-8")
    source = tmp_path / "source"
    _write_catalog(source)

    saved = publish_catalog(source, root)

    assert not (saved / "old.yaml").exists()
    assert (saved / "index.yaml").is_file()


def test_publish_catalog_removes_the_saved_directory_when_this_run_has_none(tmp_path):
    root = tmp_path / "instance"
    stale = root / CATALOG_REPORT_DIRNAME
    stale.mkdir(parents=True)
    (stale / "index.yaml").write_text("old: true\n", encoding="utf-8")

    assert publish_catalog(None, root) is None
    assert not stale.exists()


def test_publish_catalog_keeps_a_directory_that_is_already_the_saved_copy(tmp_path):
    root = tmp_path / "instance"
    saved = root / CATALOG_REPORT_DIRNAME
    _write_catalog(saved)

    assert publish_catalog(saved, root) == saved.resolve()
    assert (saved / "index.yaml").is_file()
    assert (saved / "sample" / "default-values" / "values.yaml").is_file()


def test_check_saves_a_generated_catalog_next_to_the_reports(tmp_path, monkeypatch):
    repo = tmp_path / "instance"
    repo.mkdir()
    source = Path(tempfile.mkdtemp(prefix="envgene-linter-catalog-"))
    _write_catalog(source)
    result = CheckResult(
        findings=[],
        skipped=[],
        helm_parameter_catalog=source,
        discard_helm_parameter_catalog=True,
    )
    monkeypatch.setattr("envgene_linter.cli.run_check", lambda *args, **kwargs: result)

    invoked = CliRunner(mix_stderr=False).invoke(main, ["check", str(repo)])

    saved = repo / CATALOG_REPORT_DIRNAME
    assert invoked.exit_code == 0, invoked.output
    assert (saved / "index.yaml").is_file()
    assert (saved / "sample.yaml").is_file()
    assert not (saved / "notes.txt").exists()
    assert not source.exists()
    assert f"Helm parameter catalog saved here: {saved.resolve()}" in invoked.stderr
    assert CATALOG_REPORT_DIRNAME in (repo / ".gitignore").read_text(encoding="utf-8")


def test_check_removes_a_stale_catalog_when_place13_has_no_descriptor(repo):
    repo.env("cluster-01", "env-01")
    stale = repo.root / CATALOG_REPORT_DIRNAME
    stale.mkdir()
    (stale / "index.yaml").write_text("old: true\n", encoding="utf-8")

    result = CliRunner(mix_stderr=False).invoke(main, ["check", str(repo.root)])

    assert result.exit_code == 0, result.output
    assert not stale.exists()
    assert "Helm parameter catalog saved here" not in result.stderr


def test_run_check_returns_the_generated_catalog_path(repo, monkeypatch, tmp_path):
    repo.env("cluster-01", "env-01")
    catalog = tmp_path / "catalog"
    _write_catalog(catalog)
    monkeypatch.setattr("envgene_linter.engine.catalog_from_instance", lambda index: catalog)

    result = run_check(repo.root)

    assert result.helm_parameter_catalog == catalog
    assert result.discard_helm_parameter_catalog is True
