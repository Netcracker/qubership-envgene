from envgene_linter.compact import compact_parameter_cards
from envgene_linter.engine import run_check
from envgene_linter.model import Action, Finding, Location, Severity


def _finding(rule, key, line, path):
    return Finding(
        rule=rule,
        severity=Severity.WARNING,
        path=path,
        line=line,
        column=1,
        key=key,
        scope="repository",
        message="same",
        hint="same",
        locations=(Location(path, line, 1),),
    )


def test_identical_cards_without_a_parameter_name_stay_separate(tmp_path):
    path = tmp_path / "credentials.yml"
    findings = [_finding("SEC-5", "secret", 4, path), _finding("SEC-5", "secret", 8, path)]
    assert compact_parameter_cards(findings) == findings


def test_place2_keys_in_one_file_are_one_card(repo):
    repo.env("c", "e", deploy={"cloud": ["base", "local"]})
    repo.cluster_paramset("c", "base", {"ALPHA": "same", "BETA": "same"})
    repo.env_paramset("c", "e", "local", {"ALPHA": "same", "BETA": "same"})
    place2 = [item for item in run_check(repo.root).findings if item.rule == "PLACE-2"]
    assert len(place2) == 1
    assert place2[0].message == (
        "Keys ALPHA and BETA at the environment layer repeat the lower-layer value."
    )
    assert place2[0].hint == (
        "Remove each of ALPHA and BETA from this file, or change the value if the override is intentional."
    )
    assert len(place2[0].file_locations()) == 1


def test_place2_keeps_the_same_key_in_two_sections_separate(repo):
    repo.env("c", "e", deploy={"cloud": ["base", "local"]})
    repo.cluster_paramset("c", "base", {"KEY": "same"})
    repo.env_paramset("c", "e", "local", {"KEY": "same"})
    for path in (
        repo.root / "environments/c/parameters/base.yml",
        repo.root / "environments/c/e/Inventory/parameters/local.yml",
    ):
        path.write_text(path.read_text() + "applications:\n  - appName: demo\n    parameters:\n      KEY: same\n")
    place2 = [item for item in run_check(repo.root).findings if item.rule == "PLACE-2"]
    assert len(place2) == 2
    assert {item.key for item in place2} == {"KEY"}


def test_place4_contract_keys_in_one_file_are_one_card(repo):
    repo.env("c", "e", deploy={"cloud": ["cloud-deploy"]})
    repo.env_paramset("c", "e", "cloud-deploy", {"CLOUD_API_HOST": "api.example", "CLOUD_API_PORT": "8443"})
    place4 = [item for item in run_check(repo.root).findings if item.rule == "PLACE-4"]
    assert len(place4) == 1
    assert place4[0].message == (
        "CLOUD_API_HOST and CLOUD_API_PORT are Cloud Passport contract keys; "
        "do not store them in a ParameterSet."
    )
    assert len(place4[0].file_locations()) == 1


def test_place6_targets_in_one_definition_are_one_card(repo):
    repo.env("c", "e", e2e={"bss": ["a-pipeline"], "oss": ["b-pipeline"]})
    repo.env_paramset("c", "e", "a-pipeline", {"E2E": 1})
    repo.env_paramset("c", "e", "b-pipeline", {"E2E": 1})
    place6 = [item for item in run_check(repo.root).findings if item.rule == "PLACE-6"]
    assert len(place6) == 1
    assert place6[0].message.startswith("bss and oss are not the Cloud")
    assert place6[0].hint == (
        "Move the envSpecificE2EParamsets.bss and envSpecificE2EParamsets.oss lists to cloud."
    )


def test_sec1_parameters_in_one_file_are_one_card(repo):
    repo.env("c", "e", deploy={"cloud": ["service-deploy"]})
    repo.env_paramset("c", "e", "service-deploy", {"DB_PASSWORD": "synthetic", "API_TOKEN": "synthetic"})
    sec1 = [item for item in run_check(repo.root).findings if item.rule == "SEC-1"]
    assert len(sec1) == 1
    assert "DB_PASSWORD" in sec1[0].message and "API_TOKEN" in sec1[0].message
    assert "synthetic" not in sec1[0].message
    assert len(sec1[0].file_locations()) == 1


def test_sec3_runtime_parameters_in_one_file_are_one_card(repo):
    repo.env("c", "e", technical={"cloud": ["service-runtime"]})
    reference = '${creds.get("synthetic-private-id").password}'
    repo.env_paramset("c", "e", "service-runtime", {"FIRST_SECRET": reference, "SECOND_SECRET": reference})
    sec3 = [item for item in run_check(repo.root).findings if item.rule == "SEC-3"]
    assert len(sec3) == 1
    assert "parameters.FIRST_SECRET" in sec3[0].message
    assert "parameters.SECOND_SECRET" in sec3[0].message
    assert "synthetic-private-id" not in sec3[0].message


def test_val4_same_kind_is_one_card_and_another_kind_stays_separate(repo):
    repo.env("c", "e", deploy={"cloud": ["service-deploy"]})
    path = repo.root / "environments/c/e/Inventory/parameters/service-deploy.yml"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        "name: service-deploy\n"
        "parameters:\n"
        "  FIRST: '[1, 2]'\n"
        "  SECOND: '[3]'\n"
        "  THIRD: |\n"
        "    - a\n"
        "    - b\n",
        encoding="utf-8",
    )
    val4 = [item for item in run_check(repo.root).findings if item.rule == "VAL-4"]
    assert len(val4) == 2
    lists = [item for item in val4 if "JSON list" in item.message]
    blocks = [item for item in val4 if "YAML list" in item.message]
    assert len(lists) == 1 and len(blocks) == 1
    assert "parameters.FIRST" in lists[0].message and "parameters.SECOND" in lists[0].message
    assert "[1, 2]" not in lists[0].message
