from __future__ import annotations

from pathlib import Path

from openpyxl import load_workbook

import compare_effective_sets as comparison

FIXTURES = Path(__file__).parent / "fixtures" / "effective-set-comparison"

def write_yaml(root: Path, relative_path: str, content: str) -> None:
    path = root / relative_path
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def test_compare_effective_sets_ranks_identity_substitutions(tmp_path: Path) -> None:
    first_root = FIXTURES / "first"
    second_root = FIXTURES / "second"

    first = comparison.create_target(first_root, "cluster-one/env-one")
    second = comparison.create_target(second_root, "cluster-two/env-two")
    pairs = comparison.replacement_pairs(first, second)

    applications = comparison.compare_applications(first, second, pairs)
    differences = comparison.compare_files(first, second, pairs)

    assert applications == [
        comparison.ApplicationRow("deployment", "b2c", "SampleApp", True, True)
    ]
    assert {(row.key_path, row.rank) for row in differences} == {
        ("endpoint", "env_specific"),
        ("flag", "mismatch"),
    }
    assert all(row.context != "cleanup" for row in differences)


def test_deployment_postfix_mapping_normalizes_configured_namespace_names(
    tmp_path: Path,
) -> None:
    first_root = tmp_path / "first"
    second_root = tmp_path / "second"
    for root, namespace in ((first_root, "b2b"), (first_root, "satellite")):
        write_yaml(root, f"deployment/{namespace}/App/parameters.yaml", "FLAG: shared\n")
    for root, namespace in ((second_root, "ent"), (second_root, "sat")):
        write_yaml(root, f"deployment/{namespace}/App/parameters.yaml", "FLAG: shared\n")
    mapping_path = tmp_path / "comparison-deployment-postfixes.yaml"
    mapping_path.write_text(
        "deploymentPostfixes:\n  b2b: ent\n  satellite: sat\n",
        encoding="utf-8",
    )

    first = comparison.create_target(first_root, "cluster-a/env-a")
    second = comparison.create_target(second_root, "cluster-b/env-b")
    postfixes = comparison.load_deployment_postfix_mapping(mapping_path)
    pairs = comparison.replacement_pairs(
        first, second, postfixes
    )
    namespace_pairs = comparison.namespace_replacement_pairs(first, second, postfixes)

    assert comparison.normalize("collision-credentials.yaml", pairs) == "collision-credentials.yaml"
    assert comparison.normalize("ent/sat", namespace_pairs) == "b2b/satellite"
    assert comparison.compare_applications(
        first, second, pairs, postfixes, namespace_pairs
    ) == [
        comparison.ApplicationRow("deployment", "ent", "App", True, True),
        comparison.ApplicationRow("deployment", "sat", "App", True, True),
    ]
    assert comparison.compare_files(
        first,
        second,
        pairs,
        target_postfixes=postfixes,
        namespace_pairs=namespace_pairs,
    ) == []


def test_compare_effective_sets_reports_missing_apps_and_writes_workbook(
    tmp_path: Path,
) -> None:
    first_root = tmp_path / "first"
    second_root = tmp_path / "second"
    write_yaml(
        first_root,
        "runtime/bss/Shared/parameters.yaml",
        "nested:\n  key: first\nitems:\n  - value\n",
    )
    write_yaml(
        second_root,
        "runtime/bss/Shared/parameters.yaml",
        "nested:\n  key: second\nitems:\n  - value\n",
    )
    write_yaml(
        first_root,
        "runtime/bss/FirstOnly/credentials.yaml",
        "token: first\n",
    )
    write_yaml(
        second_root,
        "runtime/bss/SecondOnly/credentials.yaml",
        "token: second\n",
    )

    first = comparison.create_target(first_root, "cluster-a/env-a")
    second = comparison.create_target(second_root, "cluster-b/env-b")
    pairs = comparison.replacement_pairs(first, second)
    applications = comparison.compare_applications(first, second, pairs)
    differences = comparison.compare_files(first, second, pairs)
    report = comparison.write_report(
        tmp_path / "report.xlsx", first, second, applications, differences
    )

    assert [row.application for row in applications if not row.first_present or not row.second_present] == [
        "FirstOnly",
        "SecondOnly",
    ]
    assert any(row.key_path == "nested.key" and row.rank == "mismatch" for row in differences)
    assert any(row.difference_kind == "missing_file" for row in differences)

    workbook = load_workbook(report)
    assert workbook.sheetnames == [
        "Summary",
        "Applications",
        "Parameter difference summary",
        "Parameter differences",
    ]
    assert workbook["Parameter difference summary"].max_row <= len(differences) + 1
    assert workbook["Parameter differences"].max_row == len(differences) + 1


def test_summarize_differences_groups_duplicate_values() -> None:
    differences = [
        comparison.DifferenceRow(
            "runtime", "bss", "AppOne", "parameters.yaml", "SERVICE_URL",
            "https://first.example", "https://second.example", "value_mismatch", "mismatch",
        ),
        comparison.DifferenceRow(
            "runtime", "bss", "AppTwo", "parameters.yaml", "SERVICE_URL",
            "https://first.example", "https://second.example", "value_mismatch", "mismatch",
        ),
    ]

    assert comparison.summarize_differences(differences) == [
        (
            "runtime",
            "bss",
            "SERVICE_URL",
            '"https://first.example"',
            '"https://second.example"',
            "value_mismatch",
            "mismatch",
            2,
            "runtime/bss/AppOne/parameters.yaml\nruntime/bss/AppTwo/parameters.yaml",
        )
    ]
    assert comparison.scope_for_context("deployment") == "deployment"
    assert comparison.scope_for_context("pipeline") == "pipeline"
    assert comparison.scope_for_context("runtime") == "runtime"
    assert comparison.scope_for_context("topology") == "topology"


def test_summarize_differences_splits_same_application_by_namespace() -> None:
    differences = [
        comparison.DifferenceRow(
            "deployment", "main", "Access-Control", "values/deployment-parameters.yaml",
            "FLAG", "first", "second", "value_mismatch", "mismatch",
        ),
        comparison.DifferenceRow(
            "deployment", "b2b", "Access-Control", "values/deployment-parameters.yaml",
            "FLAG", "first", "second", "value_mismatch", "mismatch",
        ),
    ]

    summary = comparison.summarize_differences(differences)

    assert [row[1] for row in summary] == ["b2b", "main"]
    assert all(row[2] == "FLAG" and row[7] == 1 for row in summary)


def test_rank_difference_marks_unsupported_deployment_parameter_not_needed() -> None:
    supported = {
        "App": frozenset({"SUPPORTED_PARAMETER"}),
        "OtherApp": frozenset(),
    }

    assert comparison.rank_difference(
        "deployment",
        "App",
        "values/deployment-parameters.yaml",
        "UNSUPPORTED_PARAMETER",
        "first",
        "second",
        (),
        supported,
    ) == "not_needed"
    assert comparison.rank_difference(
        "deployment",
        "App",
        "values/deployment-parameters.yaml",
        "SUPPORTED_PARAMETER",
        "first",
        "second",
        (),
        supported,
    ) == "mismatch"
    assert comparison.rank_difference(
        "runtime",
        "App",
        "parameters.yaml",
        "UNSUPPORTED_PARAMETER",
        "first",
        "second",
        (),
        supported,
    ) == "mismatch"
    assert comparison.rank_difference(
        "deployment",
        "OtherApp",
        "values/deployment-parameters.yaml",
        "UNSUPPORTED_PARAMETER",
        "first",
        "second",
        (),
        supported,
    ) == "not_needed"
    assert comparison.rank_difference(
        "deployment",
        "App",
        "values/per-service-parameters.yaml",
        "UNSUPPORTED_PARAMETER",
        "first",
        "second",
        (),
        supported,
    ) == "mismatch"


def test_type_verdict_reports_schema_correct_side() -> None:
    parameter_types = {"App": {"REPLICAS": frozenset({"integer"})}}

    def deployment_row(first_value: object, second_value: object, kind: str) -> comparison.DifferenceRow:
        return comparison.DifferenceRow(
            "deployment", "bss", "App", "values/deployment-parameters.yaml",
            "REPLICAS", first_value, second_value, kind, "mismatch",
        )

    assert comparison.type_verdict(
        deployment_row(3, "3", "type_mismatch"), parameter_types
    ) == (True, False)
    assert comparison.type_verdict(
        deployment_row("3", 3, "type_mismatch"), parameter_types
    ) == (False, True)
    assert comparison.type_verdict(
        deployment_row("3", "three", "value_mismatch"), parameter_types
    ) is None
    assert comparison.type_verdict(
        comparison.DifferenceRow(
            "deployment", "bss", "App", "values/deployment-parameters.yaml",
            "NOT_IN_SCHEMA", 3, "3", "type_mismatch", "mismatch",
        ),
        parameter_types,
    ) is None
    assert comparison.type_verdict(
        comparison.DifferenceRow(
            "runtime", "bss", "App", "parameters.yaml",
            "REPLICAS", 3, "3", "type_mismatch", "mismatch",
        ),
        parameter_types,
    ) is None


def test_json_schema_types_distinguishes_booleans_from_integers() -> None:
    assert comparison.json_schema_types(True) == frozenset({"boolean"})
    assert comparison.json_schema_types(1) == frozenset({"integer", "number"})
    assert comparison.json_schema_types(1.5) == frozenset({"number"})
    assert comparison.json_schema_types("1") == frozenset({"string"})
    assert comparison.json_schema_types(None) == frozenset({"null"})
    assert comparison.matches_schema_type(1, frozenset({"number"})) is True
    assert comparison.matches_schema_type(True, frozenset({"integer"})) is False


def test_catalog_parameter_types_unions_service_declarations() -> None:
    catalog = {
        "services": [
            {"parameters": [{"key": "PORT", "type": "integer"}, {"key": "NAME"}]},
            {"parameters": [{"key": "PORT", "type": ["string", "integer"]}]},
        ]
    }

    assert comparison.catalog_parameter_types(catalog) == {
        "PORT": frozenset({"integer", "string"})
    }


def test_write_report_highlights_type_correct_value(tmp_path: Path) -> None:
    first_root = tmp_path / "first"
    second_root = tmp_path / "second"
    for root, value in ((first_root, "3"), (second_root, "'3'")):
        write_yaml(
            root,
            "deployment/bss/App/values/deployment-parameters.yaml",
            f"REPLICAS: {value}\n",
        )

    first = comparison.create_target(first_root, "cluster-a/env-a")
    second = comparison.create_target(second_root, "cluster-a/env-a")
    differences = comparison.compare_files(first, second, ())
    report = comparison.write_report(
        tmp_path / "report.xlsx",
        first,
        second,
        [],
        differences,
        {"App": {"REPLICAS": frozenset({"integer"})}},
    )

    sheet = load_workbook(report)["Parameter differences"]
    assert sheet.cell(2, 9).value == "type_mismatch"
    assert sheet.cell(2, 7).fill.fgColor.rgb.endswith(comparison.TYPE_MATCH_COLOR)
    assert sheet.cell(2, 8).fill.fgColor.rgb != sheet.cell(2, 7).fill.fgColor.rgb


def test_write_report_preserves_saved_widths_without_freezing_or_wrapping(
    tmp_path: Path,
) -> None:
    first = comparison.create_target(FIXTURES / "first", "cluster-one/env-one")
    second = comparison.create_target(FIXTURES / "second", "cluster-two/env-two")
    report = comparison.write_report(tmp_path / "report.xlsx", first, second, [], [])
    saved = load_workbook(report)
    saved["Summary"].column_dimensions["A"].width = 31
    saved["Summary"].freeze_panes = "A2"
    saved.save(report)

    comparison.write_report(report, first, second, [], [])

    regenerated = load_workbook(report)
    assert regenerated["Summary"].column_dimensions["A"].width == 31
    assert all(sheet.freeze_panes is None for sheet in regenerated.worksheets)
    assert all(
        cell.alignment.wrap_text is not True
        for sheet in regenerated.worksheets
        for row in sheet.iter_rows()
        for cell in row
    )


def test_write_report_sorts_key_path_ascending(tmp_path: Path) -> None:
    first = comparison.create_target(FIXTURES / "first", "cluster-one/env-one")
    second = comparison.create_target(FIXTURES / "second", "cluster-two/env-two")
    report = comparison.write_report(
        tmp_path / "report.xlsx",
        first,
        second,
        [],
        [
            comparison.DifferenceRow(
                "runtime", "main", "App", "parameters.yaml", "ZEBRA",
                "first", "second", "value_mismatch", "mismatch",
            ),
            comparison.DifferenceRow(
                "runtime", "main", "App", "parameters.yaml", "ALPHA",
                "first", "second", "value_mismatch", "mismatch",
            ),
        ],
    )

    workbook = load_workbook(report)
    summary = workbook["Parameter difference summary"]
    differences = workbook["Parameter differences"]
    assert [summary.cell(row, 3).value for row in range(2, 4)] == ["ALPHA", "ZEBRA"]
    assert [differences.cell(row, 6).value for row in range(2, 4)] == ["ALPHA", "ZEBRA"]
    assert summary.auto_filter.sortState.sortCondition[0].ref == "C2:C3"
    assert differences.auto_filter.sortState.sortCondition[0].ref == "F2:F3"


def test_flatten_yaml_skips_nested_copies_of_root_keys() -> None:
    flattened = comparison.flatten_yaml(
        {
            "CLOUD_ADMIN_PASSWORD": "secret",
            "UNIQUE_NESTED": "root",
            "global": {
                "CLOUD_ADMIN_PASSWORD": "secret",
                "service_only": "keep",
                "UNIQUE_NESTED": "different",
            },
            "access-control": {"CLOUD_ADMIN_PASSWORD": "secret"},
        }
    )

    assert flattened == {
        "CLOUD_ADMIN_PASSWORD": "secret",
        "UNIQUE_NESTED": "root",
        "global.service_only": "keep",
        "global.UNIQUE_NESTED": "different",
    }


def test_compare_files_keeps_same_app_in_separate_namespaces(tmp_path: Path) -> None:
    first_root = tmp_path / "first"
    second_root = tmp_path / "second"
    for root in (first_root, second_root):
        write_yaml(root, "deployment/main/Access-Control/values/credentials.yaml", "token: shared\n")
        write_yaml(root, "deployment/b2b/Access-Control/values/credentials.yaml", "token: shared\n")
    write_yaml(
        first_root,
        "deployment/b2b/Access-Control/values/deployment-parameters.yaml",
        "FLAG: first\n",
    )
    write_yaml(
        second_root,
        "deployment/b2b/Access-Control/values/deployment-parameters.yaml",
        "FLAG: second\n",
    )

    first = comparison.create_target(first_root, "cluster-a/env-a")
    second = comparison.create_target(second_root, "cluster-a/env-a")
    differences = comparison.compare_files(first, second, ())

    assert {(row.namespace, row.key_path, row.rank) for row in differences} == {
        ("b2b", "FLAG", "mismatch"),
    }


def test_compare_files_merges_parameter_to_credential_relocation(tmp_path: Path) -> None:
    first_root = tmp_path / "first"
    second_root = tmp_path / "second"
    write_yaml(
        first_root,
        "deployment/main/App/values/deployment-parameters.yaml",
        "UNCHANGED: value\nMOVED_PASSWORD: parameter-value\n",
    )
    write_yaml(
        first_root, "deployment/main/App/values/credentials.yaml", "UNCHANGED: value\n"
    )
    write_yaml(
        second_root, "deployment/main/App/values/deployment-parameters.yaml", "UNCHANGED: value\n"
    )
    write_yaml(
        second_root,
        "deployment/main/App/values/credentials.yaml",
        "UNCHANGED: value\nMOVED_PASSWORD: credential-value\n",
    )

    differences = comparison.compare_files(
        comparison.create_target(first_root, "cluster-a/env-a"),
        comparison.create_target(second_root, "cluster-a/env-a"),
        (),
    )

    assert differences == [
        comparison.DifferenceRow(
            "deployment",
            "main",
            "App",
            "values/deployment-parameters.yaml -> values/credentials.yaml",
            "MOVED_PASSWORD",
            "parameter-value",
            "credential-value",
            "value_mismatch",
            "mismatch",
        )
    ]


def test_compare_files_ignores_equal_parameter_to_credential_relocation(
    tmp_path: Path,
) -> None:
    first_root = tmp_path / "first"
    second_root = tmp_path / "second"
    write_yaml(
        first_root,
        "deployment/main/App/values/deployment-parameters.yaml",
        "UNCHANGED: value\nMOVED_PASSWORD: client\n",
    )
    write_yaml(
        first_root, "deployment/main/App/values/credentials.yaml", "UNCHANGED: value\n"
    )
    write_yaml(
        second_root,
        "deployment/main/App/values/deployment-parameters.yaml",
        "UNCHANGED: value\n",
    )
    write_yaml(
        second_root,
        "deployment/main/App/values/credentials.yaml",
        "UNCHANGED: value\nMOVED_PASSWORD: client\n",
    )

    assert comparison.compare_files(
        comparison.create_target(first_root, "cluster-a/env-a"),
        comparison.create_target(second_root, "cluster-a/env-a"),
        (),
    ) == []


def test_compare_files_does_not_merge_relocations_across_applications(tmp_path: Path) -> None:
    first_root = tmp_path / "first"
    second_root = tmp_path / "second"
    for root, app, parameters, credentials in (
        (first_root, "AppOne", "UNCHANGED: value\nMOVED_PASSWORD: first\n", "UNCHANGED: value\n"),
        (second_root, "AppOne", "UNCHANGED: value\n", "UNCHANGED: value\n"),
        (first_root, "AppTwo", "UNCHANGED: value\n", "UNCHANGED: value\n"),
        (second_root, "AppTwo", "UNCHANGED: value\n", "UNCHANGED: value\nMOVED_PASSWORD: second\n"),
    ):
        write_yaml(root, f"deployment/main/{app}/values/deployment-parameters.yaml", parameters)
        write_yaml(root, f"deployment/main/{app}/values/credentials.yaml", credentials)

    differences = comparison.compare_files(
        comparison.create_target(first_root, "cluster-a/env-a"),
        comparison.create_target(second_root, "cluster-a/env-a"),
        (),
    )

    assert [(row.application, row.difference_kind) for row in differences] == [
        ("AppOne", "missing_key"),
        ("AppTwo", "extra_key"),
    ]


def test_compare_files_ignores_deployment_session_id_value_differences(tmp_path: Path) -> None:
    first_root = tmp_path / "first"
    second_root = tmp_path / "second"
    write_yaml(
        first_root,
        "deployment/main/App/values/deployment-parameters.yaml",
        "DEPLOYMENT_SESSION_ID: aaa\nFLAG: keep\ncli:\n  DEPLOYMENT_SESSION_ID: nested-a\n",
    )
    write_yaml(
        second_root,
        "deployment/main/App/values/deployment-parameters.yaml",
        "DEPLOYMENT_SESSION_ID: bbb\nFLAG: keep\ncli:\n  DEPLOYMENT_SESSION_ID: nested-b\nONLY_SECOND: yes\n",
    )

    first = comparison.create_target(first_root, "cluster-a/env-a")
    second = comparison.create_target(second_root, "cluster-a/env-a")
    differences = comparison.compare_files(first, second, ())

    assert [row.key_path for row in differences] == ["ONLY_SECOND"]
    assert differences[0].difference_kind == "extra_key"


def test_exclusions_apply_to_all_scopes_and_add_report_reasons(tmp_path: Path) -> None:
    exclusions_path = tmp_path / "comparison-exclusions.yaml"
    exclusions_path.write_text(
        """
deployParameters:
  - namespaces: [main]
    name: DEPLOY_FLAG
    reason: Product default
runtimeParameters:
  - namespaces: [main]
    name: runtime.flag
    reason: Removed runtime setting
pipelineParameters:
  - namespaces: []
    name: PIPELINE_FLAG
    reason: Handled by CI
topologyParameters:
  - namespaces: []
    name: TOPOLOGY_FLAG
    reason: Topology default
""".lstrip(),
        encoding="utf-8",
    )
    exclusions = comparison.load_exclusions(exclusions_path)
    differences = [
        comparison.DifferenceRow(
            "deployment", "main", "App", "parameters.yaml", "DEPLOY_FLAG",
            "first", "second", "value_mismatch", "mismatch",
        ),
        comparison.DifferenceRow(
            "runtime", "main", "App", "parameters.yaml", "runtime.flag",
            "first", "second", "value_mismatch", "mismatch",
        ),
        comparison.DifferenceRow(
            "pipeline", "", "", "parameters.yaml", "PIPELINE_FLAG",
            "first", "second", "value_mismatch", "mismatch",
        ),
        comparison.DifferenceRow(
            "topology", "", "", "parameters.yaml", "TOPOLOGY_FLAG",
            "first", "second", "value_mismatch", "mismatch",
        ),
    ]
    updated = comparison.apply_exclusions(differences, exclusions)

    assert [row.rank for row in updated] == ["excluded"] * 4
    first = comparison.create_target(FIXTURES / "first", "cluster-one/env-one")
    second = comparison.create_target(FIXTURES / "second", "cluster-two/env-two")
    report = comparison.write_report(
        tmp_path / "report.xlsx", first, second, [], updated, exclusions=exclusions
    )
    sheet = load_workbook(report)["Parameter difference summary"]
    assert [sheet.cell(row, 8).value for row in range(2, 6)] == [
        "Product default",
        "Handled by CI",
        "Topology default",
        "Removed runtime setting",
    ]


def test_discuss_rank_is_persisted_and_reapplied(tmp_path: Path) -> None:
    exclusions_path = tmp_path / "comparison-exclusions.yaml"
    exclusions_path.write_text(
        """
deployParameters:
  - namespaces: [main]
    name: REVIEW_ME
    reason: Needs owner decision
    rank: discuss
""".lstrip(),
        encoding="utf-8",
    )
    exclusions = comparison.load_exclusions(exclusions_path)
    differences = comparison.apply_exclusions(
        [
            comparison.DifferenceRow(
                "deployment", "main", "App", "parameters.yaml", "REVIEW_ME",
                "first", "second", "value_mismatch", "mismatch",
            )
        ],
        exclusions,
    )

    assert differences[0].rank == "discuss"
    assert exclusions[0].rank == "discuss"


def test_reviewed_workbook_exclusions_merge_and_write_yaml(tmp_path: Path) -> None:
    report = tmp_path / "report.xlsx"
    workbook = load_workbook(
        comparison.write_report(
            report,
            comparison.create_target(FIXTURES / "first", "cluster-one/env-one"),
            comparison.create_target(FIXTURES / "second", "cluster-two/env-two"),
            [],
            [
                comparison.DifferenceRow(
                    "deployment", "main", "App", "parameters.yaml", "FLAG",
                    "first", "second", "value_mismatch", "excluded",
                )
            ],
        )
    )
    sheet = workbook["Parameter difference summary"]
    sheet.cell(2, 7).value = "discuss"
    sheet.cell(2, 8).value = "Reviewed in Excel"
    workbook.save(report)

    merged = comparison.merge_exclusions(
        [comparison.Exclusion("deployment", frozenset({"b2b"}), "FLAG", "Existing")],
        comparison.read_workbook_exclusions(report),
    )
    exclusions_path = tmp_path / "comparison-exclusions.yaml"
    comparison.write_exclusions(exclusions_path, merged)

    assert comparison.load_yaml(exclusions_path) == {
        "deployParameters": [
            {
                "namespaces": ["main"],
                "name": "FLAG",
                "reason": "Reviewed in Excel",
                "rank": "discuss",
            },
            {"namespaces": ["b2b"], "name": "FLAG", "reason": "Existing"},
        ]
    }


def test_read_workbook_exclusions_keeps_blank_pipeline_namespace(tmp_path: Path) -> None:
    report = comparison.write_report(
        tmp_path / "report.xlsx",
        comparison.create_target(FIXTURES / "first", "cluster-one/env-one"),
        comparison.create_target(FIXTURES / "second", "cluster-two/env-two"),
        [],
        [
            comparison.DifferenceRow(
                "pipeline",
                "",
                "",
                "parameters.yaml",
                "DCL_CONFIGURATION_FILE_VERSION",
                None,
                "v2.2",
                "extra_key",
                "excluded",
            )
        ],
    )

    assert comparison.read_workbook_exclusions(report) == [
        comparison.Exclusion(
            "pipeline",
            frozenset({""}),
            "DCL_CONFIGURATION_FILE_VERSION",
            None,
            "excluded",
        )
    ]


def test_main_persists_prior_excel_exclusions_before_regenerating_report(tmp_path: Path) -> None:
    report = tmp_path / "report.xlsx"
    first = comparison.create_target(FIXTURES / "first", "cluster-one/env-one")
    second = comparison.create_target(FIXTURES / "second", "cluster-two/env-two")
    comparison.write_report(
        report,
        first,
        second,
        [],
        [
            comparison.DifferenceRow(
                "deployment", "b2c", "SampleApp", "parameters.yaml", "flag",
                "first", "second", "value_mismatch", "excluded",
            )
        ],
    )
    workbook = load_workbook(report)
    workbook["Parameter difference summary"].cell(2, 8).value = "Reviewed in Excel"
    workbook.save(report)
    exclusions_path = tmp_path / "comparison-exclusions.yaml"

    assert comparison.main(
        [
            str(FIXTURES / "first"),
            str(FIXTURES / "second"),
            "--first-env", "cluster-one/env-one",
            "--second-env", "cluster-two/env-two",
            "--output", str(report),
            "--exclusions-file", str(exclusions_path),
        ]
    ) == 0

    assert comparison.load_yaml(exclusions_path) == {
        "deployParameters": [
            {"namespaces": ["b2c"], "name": "flag", "reason": "Reviewed in Excel"}
        ]
    }
    summary = load_workbook(report)["Parameter difference summary"]
    row = next(row for row in summary.iter_rows(min_row=2) if row[2].value == "flag")
    assert row[6].value == "excluded"
    assert row[7].value == "Reviewed in Excel"


def test_load_exclusions_rejects_invalid_schema(tmp_path: Path) -> None:
    exclusions_path = tmp_path / "comparison-exclusions.yaml"
    exclusions_path.write_text("deployParameters: invalid\n", encoding="utf-8")

    try:
        comparison.load_exclusions(exclusions_path)
    except comparison.CompareError as exc:
        assert "deployParameters must be a list" in str(exc)
    else:
        raise AssertionError("Expected malformed exclusions YAML to fail")
