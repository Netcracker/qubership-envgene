import json
from dataclasses import replace
from pathlib import Path

import pytest
from click.testing import CliRunner

from envgene_linter import report, rule_config
from envgene_linter.cli import main
from envgene_linter.model import Action, Finding, IssueType, Location, Severity


def _finding(**overrides):
    finding = Finding(
        rule="PLACE-1", severity=Severity.WARNING,
        path=Path("environments/cluster-a/env-a/Inventory/parameters/service-deploy.yml"),
        line=3, column=3, key="LOG_LEVEL", scope="cloud/deploy",
        message="The same value occurs in two environments.",
        hint="Move LOG_LEVEL to the cluster layer.",
    )
    return replace(finding, **overrides)


def test_json_contract_keeps_all_locations_in_one_finding(tmp_path):
    finding = _finding(locations=(
        Location(tmp_path / "environments/a.yml", 60, 5),
        Location(tmp_path / "environments/b.yml", 54, 5),
        Location(tmp_path / "environments/c.yml", 58, 5),
    ))

    data = json.loads(report.render_json([finding], tmp_path))

    assert data == [{
        "rule_id": "PLACE-1",
        "rule_title": "Same value belongs on a higher layer",
        "files": ["environments/a.yml:60:5", "environments/b.yml:54:5", "environments/c.yml:58:5"],
        "issue": "The same value occurs in two environments.",
        "action": "Fix",
        "fix_suggestion": "Move LOG_LEVEL to the cluster layer.",
    }]


@pytest.mark.parametrize("issue_type", list(IssueType))
def test_json_omits_type_and_uses_the_rule_action(tmp_path, issue_type):
    finding = _finding(issue_type=issue_type, action=Action.REVIEW)
    data = json.loads(report.render_json([finding], tmp_path))
    assert "type" not in data[0]
    assert data[0]["action"] == "Fix"
    assert data[0]["files"] == ["environments/cluster-a/env-a/Inventory/parameters/service-deploy.yml:3:3"]


@pytest.mark.parametrize(("rule", "finding_action", "json_action"), [
    ("PLACE-6", Action.FIX, "Review"),
    ("PLACE-10", Action.FIX, "Review"),
    ("PLACE-13", Action.FIX, "Review"),
    ("SEC-3", Action.FIX, "Review"),
    ("VAL-4", Action.REVIEW, "Review"),
    ("TPL-1", Action.FIX, "Review"),
    ("PLACE-11", Action.FIX, "Review"),
    ("INT-5", Action.FIX, "Review"),
    ("VAL-1", Action.FIX, "Review"),
    ("VAL-10", Action.FIX, "Review"),
    ("TPL-8", Action.FIX, "Review"),
    ("TPL-16", Action.FIX, "Review"),
    ("PLACE-1", Action.REVIEW, "Fix"),
    ("PLACE-2", Action.REVIEW, "Fix"),
    ("PLACE-8", Action.REVIEW, "Fix"),
    ("PLACE-12", Action.REVIEW, "Fix"),
    ("INT-4", Action.REVIEW, "Fix"),
    ("NAME-1", Action.REVIEW, "Fix"),
    ("TPL-4", Action.REVIEW, "Fix"),
    ("TPL-6", Action.REVIEW, "Fix"),
    ("TPL-11", Action.FIX, "Fix"),
])
def test_json_action_follows_the_rule_list(tmp_path, rule, finding_action, json_action):
    finding = _finding(rule=rule, action=finding_action)
    data = json.loads(report.render_json([finding], tmp_path))
    assert data[0]["rule_id"] == rule
    assert data[0]["action"] == json_action


def test_json_keeps_skipped_checks_as_review_for_a_fix_rule(tmp_path):
    from envgene_linter.model import SkippedCheck

    skipped = SkippedCheck(
        rule="TPL-6",
        path=tmp_path / "templates/example.yml.j2",
        line=1,
        column=1,
        reason="cannot parse Jinja",
    )
    data = json.loads(report.render_json([], tmp_path, skipped_checks=[skipped]))
    assert data[0]["rule_id"] == "TPL-6"
    assert data[0]["issue"].startswith("Check skipped:")
    assert data[0]["action"] == "Review"


def test_json_preserves_text_without_html_escaping(tmp_path):
    text = 'Review "\u0437\u043d\u0430\u0447\u0435\u043d\u0438\u0435" <tag> & \\path\nnext line'
    output = report.render_json([_finding(message=text, hint=text)], tmp_path)
    data = json.loads(output)
    assert data[0]["issue"] == text
    assert data[0]["fix_suggestion"] == text
    assert "\u0437\u043d\u0430\u0447\u0435\u043d\u0438\u0435" in output


def test_json_filters_disabled_and_inapplicable_rules(tmp_path):
    findings = [_finding(rule=rule) for rule in ("PLACE-1", "TPL-4", "TPL-6")]
    data = json.loads(report.render_json(
        findings, tmp_path, disabled_rules=("TPL-4",), not_applicable_rules=("PLACE-1",),
    ))
    assert [item["rule_id"] for item in data] == ["TPL-6"]
    assert json.loads(report.render_json([], tmp_path)) == []
    assert json.loads(report.render_json(findings, tmp_path, disabled_rules=("PLACE-1", "TPL-4", "TPL-6"))) == []


def test_json_rule_order_preserves_each_finding_and_handles_unknown_rules(tmp_path):
    findings = [_finding(rule=rule, message=str(index)) for index, rule in enumerate(
        ("FUTURE-2", "TPL-4", "PLACE-1", "PLACE-1", "FUTURE-1")
    )]
    data = json.loads(report.render_json(findings, tmp_path))
    assert [item["issue"] for item in data] == ["2", "3", "1", "4", "0"]
    assert data[-1]["rule_title"] == "FUTURE-2"


def test_json_relative_root_and_absolute_location(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    data = json.loads(report.render_json([_finding(path=tmp_path / "environments/a.yml")], Path(".")))
    assert data[0]["files"] == ["environments/a.yml:3:3"]


@pytest.mark.parametrize("console", [False, True])
def test_cli_creates_both_reports_with_grouped_findings(repo, console, all_rules_enabled):
    repo.env("cluster-a", "env-a", deploy={"cloud": ["service-deploy"]})
    repo.env("cluster-a", "env-b", deploy={"cloud": ["service-deploy"]})
    for env in ("env-a", "env-b"):
        repo.env_paramset("cluster-a", env, "service-deploy", {"LOG_LEVEL": "info"})
    args = ["check", str(repo.root)] + (["--console"] if console else [])

    result = CliRunner().invoke(main, args)

    assert result.exit_code == 0, result.output
    path = repo.root / "envgene-linter-report.json"
    assert path.is_file()
    data = json.loads(path.read_text(encoding="utf-8"))
    place1 = [item for item in data if item["rule_id"] == "PLACE-1"]
    assert len(place1) == 1
    assert place1[0]["files"] == [
        "environments/cluster-a/env-a/Inventory/parameters/service-deploy.yml:3:3",
        "environments/cluster-a/env-b/Inventory/parameters/service-deploy.yml:3:3",
    ]
    html = (repo.root / "envgene-linter-report.html").read_text(encoding="utf-8")
    assert html.count('class="finding"') == len(data)
    assert f"HTML report saved here: {repo.root / 'envgene-linter-report.html'}" in result.stderr
    assert f"JSON report saved here: {path}" in result.stderr
    assert all("type" not in item for item in data)
    assert ("PLACE-1" in result.stdout) == console


@pytest.mark.parametrize(('references', 'uncertain'), [
    (['base', 'local'], False),
    (['base', 'local', 'missing'], True),
])
def test_cli_preserves_place2_removal_outcome_in_all_reports(repo, references, uncertain):
    repo.env('c', 'e', deploy={'cloud': references})
    repo.cluster_paramset('c', 'base', {'KEY': 'same'})
    repo.env_paramset('c', 'e', 'local', {'KEY': 'same'})

    result = CliRunner().invoke(main, ['check', str(repo.root), '--console'])

    assert result.exit_code == 0, result.output
    data = json.loads((repo.root / report.JSON_REPORT_FILENAME).read_text(encoding='utf-8'))
    entries = [item for item in data if item['rule_id'] == 'PLACE-2']
    assert len(entries) == 1
    assert entries[0]['action'] == 'Fix'
    assert entries[0]['files'] == ['environments/c/e/Inventory/parameters/local.yml:3:3']
    assert 'type' not in entries[0]
    html = (repo.root / 'envgene-linter-report.html').read_text(encoding='utf-8')
    assert entries[0]['issue'] in html
    assert 'chip-fix' not in html
    assert 'chip-review' not in html
    assert 'ACTION' not in html
    console_section = result.output.split('PLACE-2\n', 1)[1].split('\n\nPLACE-3', 1)[0]
    assert entries[0]['issue'] in console_section
    if uncertain:
        assert 'Remove' not in entries[0]['fix_suggestion']
        assert '\ninformation\n' in console_section


@pytest.mark.parametrize("existing", ["*.pyc", "/envgene-linter-report.html\n", "/envgene-linter-report.json\n"])
def test_cli_adds_both_ignore_entries_once_and_preserves_existing(repo, existing):
    (repo.root / "templates").mkdir()
    gitignore = repo.root / ".gitignore"
    gitignore.write_text(existing, encoding="utf-8")
    runner = CliRunner()
    for _ in range(2):
        result = runner.invoke(main, ["check", str(repo.root)])
        assert result.exit_code == 0, result.output
    text = gitignore.read_text(encoding="utf-8")
    assert text.startswith(existing)
    names = [line.lstrip("/") for line in text.splitlines()]
    assert names.count("envgene-linter-report.html") == 1
    assert names.count("envgene-linter-report.json") == 1


def test_cli_replaces_json_with_empty_array_when_rules_disabled(repo, monkeypatch):
    (repo.root / "templates").mkdir()
    monkeypatch.setattr(rule_config, "RULE_ENABLED", dict.fromkeys(rule_config.RULE_ENABLED, False))
    path = repo.root / "envgene-linter-report.json"
    path.write_text('[{"old": true}]', encoding="utf-8")
    monkeypatch.chdir(repo.root)
    result = CliRunner().invoke(main, ["check"])
    assert result.exit_code == 0, result.output
    assert json.loads(path.read_text(encoding="utf-8")) == []


@pytest.mark.parametrize("args", [[], ["--console"]])
def test_cli_json_write_failure_exits_two_without_success_notice(repo, args):
    (repo.root / "templates").mkdir()
    (repo.root / "envgene-linter-report.json").mkdir()
    result = CliRunner().invoke(main, ["check", str(repo.root), *args])
    assert result.exit_code == 2
    assert "cannot write JSON report" in result.stderr
    assert "report saved here:" not in result.stderr
    assert "Traceback" not in result.stderr


def test_cli_json_keeps_sec5_redaction(repo):
    repo.env("cluster-a", "env-a")
    definition = repo.root / 'environments/cluster-a/env-a/Inventory/env_definition.yml'
    definition.write_text(definition.read_text() + '  sharedMasterCredentialFiles: [shared]\n')
    path = repo.root / "environments/cluster-a/env-a/Inventory/credentials/shared.yml"
    path.parent.mkdir(parents=True)
    path.write_text("private-identifier:\n  type: secret\n  data:\n    secret: synthetic-private-secret\n")
    result = CliRunner().invoke(main, ["check", str(repo.root)])
    assert result.exit_code == 0, result.output
    output = (repo.root / "envgene-linter-report.json").read_text(encoding="utf-8")
    assert any(item["rule_id"] == "SEC-5" for item in json.loads(output))
    assert "private-identifier" not in output
    assert "synthetic-private-secret" not in output
