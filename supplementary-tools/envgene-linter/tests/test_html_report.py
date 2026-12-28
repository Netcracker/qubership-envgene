from pathlib import Path

import pytest

from envgene_linter.html_report import REPORT_FILENAME, ensure_report_ignored, render_html, report_path
from envgene_linter.model import Action, Finding, IssueType, Location, Severity


def _finding(**overrides) -> Finding:
    data = dict(
        rule="PLACE-2",
        severity=Severity.WARNING,
        path=Path("environments/c/e/Inventory/parameters/p.yml"),
        line=4,
        column=3,
        key="K",
        scope="s",
        message="problem text",
        hint="fix it",
    )
    data.update(overrides)
    return Finding(**data)


def test_report_path_is_visible_file_in_repo_root(tmp_path):
    assert report_path(tmp_path) == tmp_path / "envgene-linter-report.html"
    assert REPORT_FILENAME == "envgene-linter-report.html"


def test_repository_name_in_header_and_tab_title():
    for findings in ([], [_finding()]):
        body = render_html(findings, Path("/workspace/my-instance-repo"))
        assert "<title>my-instance-repo — Envgene Linter Report</title>" in body
        assert '<p class="repository">Repository: <strong>my-instance-repo</strong></p>' in body
        assert "/workspace/" not in body


def test_header_explains_the_report_and_links_the_configuration_standard():
    body = render_html([], Path("/workspace/my-instance-repo"))
    heading = "<h1>Envgene Linter Report</h1>"
    intro = (
        '<p class="report-intro">This report lists findings from a check of an '
        "EnvGene configuration repository. The rules are defined in the "
        '<a href="https://github.com/Netcracker/qubership-envgene/blob/main/docs/configuration-standard.md">'
        "EnvGene Configuration Standard</a>.</p>"
    )
    repository = '<p class="repository">Repository: <strong>my-instance-repo</strong></p>'
    assert heading in body
    assert intro in body
    assert body.index(heading) < body.index(intro) < body.index(repository)


def test_repository_name_is_escaped():
    body = render_html([], Path('/workspace/demo<&"repo'))
    assert '<title>demo&lt;&amp;&quot;repo — Envgene Linter Report</title>' in body
    assert '<strong>demo&lt;&amp;&quot;repo</strong>' in body
    assert 'demo<&"repo' not in body


def test_repository_name_for_current_directory(tmp_path, monkeypatch):
    root = tmp_path / "instance-repo"
    root.mkdir()
    monkeypatch.chdir(root)
    body = render_html([], Path("."))
    assert '<strong>instance-repo</strong>' in body


def test_two_place1_findings_one_rule_heading():
    a = _finding(rule="PLACE-1", path=Path("environments/a.yml"), message="ma", hint="ha")
    b = _finding(rule="PLACE-1", path=Path("environments/b.yml"), line=8, column=5, message="mb", hint="hb")
    body = render_html([a, b], Path("/repo"))
    assert body.count("<details") == 1
    assert "<details open" not in body
    assert '<details class="rule-section">' in body
    assert "open=" not in body
    assert "<summary" in body
    assert "PLACE-1: Same value belongs on a higher layer" in body
    assert "2 findings" in body
    assert "Fix, " not in body
    assert "Warnings" not in body
    assert "PLACE-2" not in body
    assert body.count('class="finding"') == 2
    assert "FILE" in body and "ISSUE" in body
    assert '<div class="label">TYPE</div>' not in body
    assert "ACTION" not in body
    assert "FIX SUGGESTION" in body
    assert "chip-fix" not in body
    assert "environments/a.yml:4:3" in body
    assert "environments/b.yml:8:5" in body
    assert 'class="rule-section"' in body


def test_heading_counts_findings_once():
    warning = _finding(rule="SEC-1")
    review = _finding(rule="SEC-1", action=Action.REVIEW, issue_type=IssueType.INFORMATION, line=8)
    body = render_html([warning, review], Path("/repo"))
    assert "2 findings" in body
    assert "1 Fix, 1 Review" not in body
    assert "Warnings" not in body
    assert "chip-fix" not in body
    assert "chip-review" not in body


def test_file_lists_all_locations():
    finding = _finding(
        rule="PLACE-1",
        path=Path("environments/a.yml"),
        locations=(
            Location(Path("environments/a.yml"), 4, 3),
            Location(Path("environments/b.yml"), 8, 5),
        ),
    )
    body = render_html([finding], Path("/repo"))
    assert "environments/a.yml:4:3" in body
    assert "environments/b.yml:8:5" in body


def test_collapsed_summary_counts_findings_without_the_finding():
    findings = [
        _finding(rule="PLACE-4", action=Action.FIX),
        _finding(rule="PLACE-4", action=Action.FIX, line=8),
        _finding(
            rule="PLACE-8",
            action=Action.REVIEW,
            issue_type=IssueType.INFORMATION,
            severity=Severity.INFORMATION,
        ),
    ]
    body = render_html(findings, Path("/repo"))
    assert "<details open" not in body
    place4 = body[body.index("PLACE-4"):body.index("</summary>", body.index("PLACE-4"))]
    place8 = body[body.index("PLACE-8"):body.index("</summary>", body.index("PLACE-8"))]
    assert "2 findings" in place4
    assert "1 finding" in place8
    assert "Fix" not in place4
    assert "Review" not in place8
    assert "problem text" not in place4
    assert "problem text" not in place8
    assert body.index("PLACE-4") < body.index("PLACE-8")


def test_rule_order_place1_then_place3():
    a = _finding(rule="PLACE-3", path=Path("environments/z.yml"))
    b = _finding(rule="PLACE-1", path=Path("environments/a.yml"))
    body = render_html([a, b], Path("/repo"))
    assert body.index("PLACE-1") < body.index("PLACE-3")
    assert "PLACE-2" not in body


def test_unknown_rule_has_heading_without_catalog_blurb():
    body = render_html([_finding(rule="OTHER")], Path("/repo"))
    assert "<summary" in body
    assert "OTHER" in body
    assert "OTHER:" not in body
    assert "Same value belongs on a higher layer" not in body
    assert 'class="rule-description"' not in body


def test_zero_findings_says_no_findings():
    body = render_html([], Path("/repo"))
    assert "No findings" in body
    assert "<details" not in body
    assert "<h2" not in body


def test_angle_brackets_are_escaped():
    body = render_html([_finding(message="x < y & z")], Path("/repo"))
    assert "x &lt; y &amp; z" in body
    assert "x < y" not in body


def test_no_script_tags():
    body = render_html([_finding()], Path("/repo"))
    assert "<script" not in body
    assert "Do not commit this file" not in body
    assert "Envgene Linter Report" in body
    assert "chip-warning" not in body
    assert "chip-fix" not in body
    assert "chip-review" not in body


def test_review_finding_omits_action_chip():
    body = render_html(
        [_finding(issue_type=IssueType.INFORMATION, action=Action.REVIEW)],
        Path("/repo"),
    )
    assert ">Information</span>" not in body
    assert ">Review</span>" not in body
    assert "chip-information" not in body
    assert "chip-review" not in body
    assert "ACTION" not in body


def test_place8_uses_catalog_heading_without_action_chip():
    body = render_html(
        [
            _finding(
                rule="PLACE-8",
                severity=Severity.INFORMATION,
                issue_type=IssueType.INFORMATION,
                action=Action.REVIEW,
            )
        ],
        Path("/repo"),
    )
    assert "PLACE-8: Referenced or used entities are empty" in body
    assert "chip-information" not in body
    assert "chip-review" not in body
    assert "1 finding" in body


def test_place9_uses_catalog_heading_without_action_chip():
    body = render_html([_finding(rule="PLACE-9")], Path("/repo"))
    assert "PLACE-9: One Cloud Passport per cluster" in body
    assert "chip-warning" not in body
    assert "chip-fix" not in body
    assert "1 finding" in body


def test_ensure_report_ignored_creates_gitignore(tmp_path):
    ensure_report_ignored(tmp_path)
    assert (tmp_path / ".gitignore").read_text(encoding="utf-8") == "envgene-linter-report.html\n"


def test_ensure_report_ignored_appends(tmp_path):
    gitignore = tmp_path / ".gitignore"
    gitignore.write_text("*.pyc\n", encoding="utf-8")
    ensure_report_ignored(tmp_path)
    assert gitignore.read_text(encoding="utf-8") == "*.pyc\nenvgene-linter-report.html\n"


def test_ensure_report_ignored_skips_when_present(tmp_path):
    gitignore = tmp_path / ".gitignore"
    gitignore.write_text("/envgene-linter-report.html\n", encoding="utf-8")
    before = gitignore.read_bytes()
    ensure_report_ignored(tmp_path)
    assert gitignore.read_bytes() == before


def test_ensure_report_ignored_leaves_non_utf8_bytes(tmp_path):
    gitignore = tmp_path / ".gitignore"
    original = b"\xff\xfe*.pyc\n"
    gitignore.write_bytes(original)
    with pytest.raises(UnicodeDecodeError):
        ensure_report_ignored(tmp_path)
    assert gitignore.read_bytes() == original


def test_place13_approval_suggestion_is_a_chip_and_two_paragraphs():
    hint = (
        "User Approval Required\n"
        "\n"
        "Proposed action: Remove the 2 keys listed in this finding from env-specific-param.yml.\n"
        "\n"
        "Outcome: Awaiting approval. No file changed."
    )
    body = render_html([_finding(rule="PLACE-13", action=Action.REVIEW, hint=hint)], Path("/repo"))
    assert "chip-approval" in body
    assert ">User Approval Required</span>" in body
    assert "<strong>Proposed action:</strong>" in body
    assert '<span class="file">env-specific-param.yml</span>' in body
    assert "Awaiting approval. No file changed." in body
    assert "<pre" not in body


def test_place13_record_suggestion_escapes_code_and_marks_the_application():
    hint = (
        "No Approval Required\n"
        "\n"
        "Action: Remove `<tag>` (value `<b>`) is not used. Record `sample-notes` for **sample-gamma**.\n"
        "\n"
        "Outcome: Recorded. No files changed."
    )
    body = render_html([_finding(rule="PLACE-13", action=Action.REVIEW, hint=hint)], Path("/repo"))
    assert "chip-ai" in body
    assert ">No Approval Required</span>" in body
    assert "<code>&lt;tag&gt;</code>" in body
    assert "<code>&lt;b&gt;</code>" in body
    assert "<em>sample-gamma</em>" in body
    assert "<tag>" not in body
    assert "**" not in body


def test_place12_recipe_keeps_yaml_and_asks_for_approval():
    hint = 'REVIEW ONLY.\nParameterSet YAML:\nname: "example"\nparameters:\n  SETTING: "<script>example</script>"'
    body = render_html([_finding(rule="PLACE-12", action=Action.REVIEW, hint=hint)], Path("/repo"))
    assert "chip-approval" in body
    assert ">User Approval Required</span>" in body
    assert "Proposed action:" in body
    assert "Awaiting approval. No file changed." in body
    assert "<pre" in body
    assert "SETTING: &quot;&lt;script&gt;example&lt;/script&gt;&quot;" in body
    assert "<script>example</script>" not in body


def test_place12_blocked_recipe_needs_no_approval():
    hint = "Template relocation proposal not generated.\nReview: the descriptor is dynamic."
    body = render_html([_finding(rule="PLACE-12", action=Action.REVIEW, hint=hint)], Path("/repo"))
    assert "chip-ai" in body
    assert ">No Approval Required</span>" in body
    assert "Recorded. No files changed." in body
    assert ">User Approval Required</span>" not in body
    assert "Template relocation proposal not generated." in body


def test_multiline_guidance_preserves_yaml_indentation_and_escapes_content():
    hint = 'ParameterSet YAML:\nname: "example"\nparameters:\n  SETTING: "<script>example</script>"'
    body = render_html([_finding(hint=hint)], Path("/repo"))
    assert "<pre" in body
    assert (
        "parameters:\n  SETTING: &quot;&lt;script&gt;example&lt;/script&gt;&quot;"
        in body
    )
    assert "<script>example</script>" not in body
    assert "white-space: pre-wrap" in body


def test_place12_group_shows_unique_files_and_expandable_exact_positions():
    finding = _finding(rule="PLACE-12", locations=tuple(
        Location(Path("environments/" + file + ".yml"), line, 3)
        for file in ("a", "b") for line in (4, 8)
    ))
    body = render_html([finding], Path("/repo"))
    assert '<details class="source-locations">' in body
    assert '<summary>All 4 source positions</summary>' in body
    prefix = body.split('<details class="source-locations">', 1)[0]
    assert 'environments/a.yml</span>' in prefix and 'environments/b.yml</span>' in prefix
    for file in ("a", "b"):
        for line in (4, 8):
            assert f'environments/{file}.yml:{line}:3' in body


def test_place12_only_without_findings_does_not_claim_all_rules_are_disabled():
    from envgene_linter.rulemeta import RULES
    from envgene_linter.report import render

    disabled = tuple(rule for rule in RULES if rule != "PLACE-12")
    body = render_html([], Path("/repo"), disabled_rules=disabled)
    assert 'No findings' in body and 'No rules enabled' not in body
    assert render([], disabled_rules=disabled) == 'PLACE-12\nNo findings\n'


def test_place12_precedes_later_placement_rules_in_report_order():
    body = render_html([_finding(rule="SEC-1"), _finding(rule="PLACE-12"), _finding(rule="PLACE-10")], Path("/repo"))
    assert body.index('PLACE-12') < body.index('PLACE-10') < body.index('SEC-1')


def test_html_report_includes_viewport_meta():
    body = render_html([_finding()], Path("/repo"))
    assert '<meta name="viewport" content="width=device-width, initial-scale=1">' in body


def test_html_report_page_is_not_capped_at_56rem():
    body = render_html([_finding()], Path("/repo"))
    assert "max-width: 56rem" not in body


def test_html_report_css_uses_available_width():
    body = render_html([_finding()], Path("/repo"))
    assert "width: 100%" in body


def test_finding_layout_is_not_a_label_value_grid():
    body = render_html([_finding()], Path("/repo"))
    assert "grid-template-columns: 6.5rem 1fr" not in body


REVIEW_CARD = (
    "Changing these values affects Effective Set generation. "
    "Study the findings and decide yourself whether to change them."
)
FIX_CARD = (
    "These findings do not affect the Effective Set. "
    "The suggested values can be changed automatically."
)


def test_review_rule_card_explains_effective_set_impact():
    body = render_html(
        [_finding(rule="PLACE-13", action=Action.FIX, message="place13 issue")],
        Path("/repo"),
    )
    section = body[body.index("PLACE-13"):body.index("</details>")]
    assert "PLACE-13: A deploy parameter stays where every reached application accepts it" in section
    assert "1 finding" in section
    assert REVIEW_CARD in section
    assert FIX_CARD not in section
    assert section.index("1 finding") < section.index('class="rule-description"')
    assert section.index('class="rule-description"') < section.index(REVIEW_CARD)
    assert section.index(REVIEW_CARD) < section.index("<table")
    assert "ACTION" not in body
    assert section.count(REVIEW_CARD) == 1


def test_fix_rule_card_says_the_effective_set_is_unchanged():
    body = render_html(
        [
            _finding(rule="TPL-11", action=Action.REVIEW, message="first"),
            _finding(rule="TPL-11", action=Action.FIX, line=8, message="second"),
        ],
        Path("/repo"),
    )
    section = body[body.index("TPL-11"):body.index("</details>")]
    assert "TPL-11: No hardcoded derivable values" in section
    assert "2 findings" in section
    assert FIX_CARD in section
    assert REVIEW_CARD not in section
    assert section.index("2 findings") < section.index('class="rule-description"')
    assert section.index('class="rule-description"') < section.index(FIX_CARD)
    assert section.index(FIX_CARD) < section.index("<table")
    assert "ACTION" not in body
    assert section.count(FIX_CARD) == 1


def test_rule_section_shows_file_issue_and_suggestion_as_column_headers():
    body = render_html([_finding(rule="PLACE-2")], Path("/repo"))
    assert "<thead>" in body
    header = body[body.index("<thead>"):body.index("</thead>")]
    assert header.index("FILE") < header.index("ISSUE") < header.index("FIX SUGGESTION")
    assert "ACTION" not in header
    assert '<div class="label">FILE</div>' not in body
    assert '<div class="label">ISSUE</div>' not in body
    assert '<div class="label">ACTION</div>' not in body
    assert '<div class="label">FIX SUGGESTION</div>' not in body


def test_each_finding_is_one_row_of_three_columns():
    body = render_html(
        [_finding(message="short issue", hint="short fix")],
        Path("/repo"),
    )
    finding = body[body.index('class="finding"'):body.index("</tr>", body.index('class="finding"'))]
    assert finding.count("<td") == 3
    assert "environments/c/e/Inventory/parameters/p.yml:4:3" in finding
    assert "short issue" in finding
    assert ">Fix</span>" not in finding
    assert "short fix" in finding


def test_each_rule_section_has_its_own_column_header_row():
    body = render_html(
        [_finding(rule="PLACE-1"), _finding(rule="PLACE-2", line=8)],
        Path("/repo"),
    )
    assert body.count("<thead>") == 2
    assert body.count('class="finding"') == 2


def test_empty_report_keeps_viewport_without_a_finding_table():
    body = render_html([], Path("/repo"))
    assert '<meta name="viewport" content="width=device-width, initial-scale=1">' in body
    assert "<thead>" not in body
    assert "No findings" in body


def test_finding_columns_wrap_long_paths_and_suggestions():
    body = render_html(
        [_finding(
            path=Path("environments/sample-cluster/sample-env/Inventory/parameters/very-long-parameter-set-name.yml"),
            message="This issue text is long enough that it must wrap inside the ISSUE column.",
            hint="Replace the copied literal with the matching calculator macro and keep the rest of the value.",
        )],
        Path("/repo"),
    )
    assert "overflow-wrap: anywhere" in body
    assert "table-layout: fixed" in body
    assert "very-long-parameter-set-name.yml:4:3" in body


RULE_EXPLANATIONS = {
    "PLACE-1": (
        "Define a parameter at the highest layer where the same value holds for every consumer of that layer. "
        "When two or more environments or clusters author the same value on their own, move that value to the shared layer. "
        "Keep a lower-layer value only when it is a genuine difference."
    ),
    "PLACE-2": (
        "Override only the keys whose values differ from the layer below. "
        "A key that already matches the lower layer can be removed when every known consumer keeps the same result. "
        "A matching value alone does not prove that the removal is safe."
    ),
    "PLACE-3": (
        "A selected Cloud Passport belongs at the cluster layer. "
        "A passport stored on an environment, or at the repository layer, is misplaced. "
        "Keys that belong in the passport and appear in a ParameterSet are reported by PLACE-4."
    ),
    "PLACE-4": (
        "A key that belongs to the Cloud Passport contract is authored in the passport. "
        "The same key in a connected ParameterSet is misplaced. "
        "Move that key to the passport the environment uses."
    ),
    "PLACE-6": (
        "A pipeline ParameterSet binds to the Cloud only. "
        "The file may sit at the environment, cluster, or repository layer. "
        "A binding keyed by a namespace or another target is a finding."
    ),
    "PLACE-7": (
        "A connected ParameterSet reference belongs to one category in an environment. "
        "Listing the same set in deploy, pipeline, and runtime arrays copies its parameters into more than one context. "
        "Reusing the reference inside one category is allowed."
    ),
    "PLACE-8": (
        "A ParameterSet, Resource Profile Override, or credentials file that a binding or the generator uses should not be empty. "
        "An empty connected file ships nothing. "
        "Review whether the empty slot is intentional before you remove the file."
    ),
    "PLACE-9": (
        "A consuming cluster uses at most one default Cloud Passport and at most one infra passport. "
        "Keep the passport and its credentials file in the cluster cloud-passport directory. "
        "More than one resolvable passport on an environment path is ambiguous. "
        "EnvGene selects a passport by name and does not merge two passports."
    ),
    "PLACE-10": (
        "An authored entity lives in the directory its type defines. "
        "A ParameterSet belongs in parameters, a Resource Profile Override in resource_profiles, "
        "a Shared Template Variable in shared-template-variables, shared credentials in credentials, "
        "and the Cloud Passport in cloud-passport. "
        "A Shared Template Variable found in another lookup location needs a review before you move it."
    ),
    "PLACE-12": (
        "Equal ParameterSet values in at least two environments that use the same template may belong in the Template repository as a shared default. "
        "Those environments share the template name and the artifact name. "
        "A shared value is a candidate for review. "
        "Confirm that the value belongs to the template before you move it, and keep an instance value that intentionally differs."
    ),
    "PLACE-13": (
        "A deploy parameter must sit where every application that receives it accepts the key. "
        "A value bound to the Cloud or a Namespace reaches every application in that scope. "
        "When only some of them accept the key, set it under applications for those applications. "
        "Do not set the key when none of them accept it."
    ),
    "SEC-1": (
        "A secret does not appear as a literal parameter value. "
        "Store the secret in a Credential and reference that Credential from the parameter. "
        "This check flags a literal whose parameter name ends with a secret suffix such as password, token, or api_key. "
        "It does not inspect every value that might be a secret."
    ),
    "SEC-3": (
        "A runtime parameter must not hold a Credential reference. "
        "Runtime parameters are applied through Consul, which keeps them in plaintext. "
        "Keep the secret in a deployment parameter and reference the Credential there."
    ),
    "SEC-4": (
        "A recognized user and password pair should reference the same Credential ID when the consumer expects one credential. "
        "Different IDs stay for review, because the split can be intentional. "
        "Matching IDs do not prove that the Credential exists or has the required fields."
    ),
    "SEC-5": (
        "Connected secret values and Credential files should be protected. "
        "A literal username in a username-and-password Credential is a finding. "
        "Other literal secret candidates, unsupported encryption, and sources the check cannot establish stay for review. "
        "The check does not decrypt values or read a secret store."
    ),
    "INT-2": (
        "A Credential, ParameterSet, Resource Profile, or Cloud Passport reference must resolve to one object in its context. "
        "A missing or ambiguous target fails generation. "
        "A dynamic reference, or a target the check cannot see, stays for review."
    ),
    "INT-3": (
        "A used Credential file, Shared Template Variable, or Resource Profile Override name should be defined at one scope. "
        "The same name at the environment, cluster, and repository layers is shadowed, and one definition wins. "
        "Same-named ParameterSet fragments can merge, so they stay outside this check."
    ),
    "INT-4": (
        "An authored ParameterSet, Shared Template Variable, Resource Profile Override, or Credential entry with no local reference is unused. "
        "EnvGene ignores an unreferenced entity. "
        "A finding does not prove that removal is safe, because external templates and rendered references are not fully analyzed."
    ),
    "NAME-1": (
        "Different parameter names with the same non-empty string value may name one concept. "
        "Equal values are a review candidate, not proof that the keys mean the same thing. "
        "Collapse the names only after you confirm that every consumer reads the same concept."
    ),
    "NAME-2": (
        "The filename stem of a connected ParameterSet or artifact definition must equal its name field. "
        "EnvGene uses the filename as the reference key. "
        "A missing name stays for review."
    ),
    "NAME-3": (
        "Connected authored filenames, and cluster and environment directory names, use kebab-case. "
        "Generated Namespace directories stay outside this check. "
        "Do not rename a file when generation or another reference still depends on the current spelling."
    ),
    "NAME-4": (
        "Name a bound ParameterSet by subject and category, for example postgresql-deploy. "
        "Keep the cluster name, the environment name, a ticket, and a release marker out of the name. "
        "The file location already shows the scope."
    ),
    "NAME-8": (
        "Name the default Cloud Passport passport, and name its credentials file passport-creds. "
        "That name lets each environment in the cluster associate the passport without an explicit inventory field. "
        "The check runs when the cluster has one ordinary passport."
    ),
    "VAL-4": (
        "Author a map or a list as native YAML. "
        "A JSON string, or a YAML block scalar that encodes a collection, does not merge per key and is hard to compare in a diff. "
        "Change the value to native YAML only when the consumer accepts a structured value."
    ),
    "TPL-1": (
        "Jinja belongs in a .j2 file, including a .j2 file in an instance repository. "
        "A .yml or .yaml file stays free of Jinja. "
        "When a YAML file contains Jinja, rename it to .yml.j2 or .yaml.j2. "
        "An expression that may belong to Helm or another renderer stays for review."
    ),
    "TPL-4": (
        "A template reference that can be absent needs presence protection, such as a default filter or a presence test. "
        "Without that protection, a missing value can fail generation. "
        "The finding means the check did not recognize protection, not that generation always fails."
    ),
    "TPL-6": (
        "Keep template logic small. "
        "Use conditions and a loop only over a dynamic list. "
        "Do not use macro, include, import, extends, or block. "
        "A loop over a literal list, or another statement outside that small set, is a finding."
    ),
    "TPL-11": (
        "Do not write a literal for a value EnvGene already derives, such as an environment name, a cluster host, or a Cloud Passport service address. "
        "On a template, read that value from the generation context. "
        "On an instance, a copied deploy value points at the matching calculator macro. "
        "A ParameterSet shared by environments that do not share that value keeps the literal."
    ),
}


@pytest.mark.parametrize("rule", sorted(RULE_EXPLANATIONS))
def test_open_rule_card_explains_the_rule_under_its_name(rule):
    body = render_html([_finding(rule=rule)], Path("/repo"))
    section = body[body.index(f"{rule}:"):body.index("</details>")]
    explanation = RULE_EXPLANATIONS[rule]
    paragraph = f'<p class="rule-description">{explanation}</p>'
    assert paragraph in section
    assert section.index(paragraph) < section.index('class="rule-impact"')
    assert section.index('class="rule-impact"') < section.index("<table")
    assert "ACTION" not in section
