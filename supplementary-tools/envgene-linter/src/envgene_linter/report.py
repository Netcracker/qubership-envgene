from __future__ import annotations

import json
from pathlib import Path

from .model import Action, ExecutionError, Finding, SkippedCheck
from .rulemeta import RULES

JSON_REPORT_FILENAME = "envgene-linter-report.json"

RULE_ORDER = (
    "PLACE-4", "PLACE-13", "PLACE-12", "PLACE-6", "PLACE-8", "PLACE-10",
    "PLACE-1", "PLACE-2", "PLACE-3", "PLACE-7", "PLACE-9",
    "SEC-1", "SEC-3", "SEC-4", "SEC-5", "INT-2", "INT-3", "INT-4",
    "NAME-1", "NAME-2", "NAME-3", "NAME-4", "NAME-8", "VAL-4", "TPL-1",
    "TPL-4", "TPL-6", "TPL-11",
)

REVIEW_RULES = frozenset({
    "PLACE-6", "PLACE-10", "PLACE-11", "PLACE-13", "SEC-3", "INT-5",
    "VAL-1", "VAL-3", "VAL-4", "VAL-5", "VAL-6", "VAL-7", "VAL-8",
    "VAL-9", "VAL-10", "TPL-1", "TPL-8", "TPL-9", "TPL-16",
})

REVIEW_IMPACT = (
    "Changing these values affects Effective Set generation. "
    "Study the findings and decide yourself whether to change them."
)
FIX_IMPACT = (
    "These findings do not affect the Effective Set. "
    "The suggested values can be changed automatically."
)


def relative_path(path: Path, root: Path) -> str:
    try:
        return path.relative_to(root).as_posix()
    except ValueError:
        try:
            return path.resolve().relative_to(root.resolve()).as_posix()
        except ValueError:
            return path.as_posix()


def rule_sort_key(rule: str) -> tuple[int, int | str]:
    if rule in RULE_ORDER:
        return (0, RULE_ORDER.index(rule))
    return (1, rule)


def json_action(finding: Finding) -> str:
    if finding.key == "skipped":
        return Action.REVIEW.value
    if finding.rule in REVIEW_RULES:
        return Action.REVIEW.value
    return Action.FIX.value


def rule_impact(rule: str) -> str:
    if rule in REVIEW_RULES:
        return REVIEW_IMPACT
    return FIX_IMPACT


def _execution_items(errors: list[ExecutionError]) -> list[dict[str, object]]:
    return [
        {
            "rule_id": error.rule,
            "rule_title": f"{error.rule} did not finish",
            "files": [],
            "issue": error.message,
            "action": "Review",
            "fix_suggestion": (
                "Correct this error and run the check again. "
                "The other rules were still checked."
            ),
        }
        for error in errors
    ]


def render_json(
    findings: list[Finding], root: Path, *, disabled_rules: tuple[str, ...] = (),
    not_applicable_rules: tuple[str, ...] = (),
    skipped_checks: list[SkippedCheck] | None = None,
    execution_errors: list[ExecutionError] | None = None,
) -> str:
    excluded = set(disabled_rules) | set(not_applicable_rules)
    items = _execution_items(execution_errors or [])
    entries = [*findings, *(check.as_finding() for check in skipped_checks or ())]
    for finding in sorted(entries, key=lambda item: rule_sort_key(item.rule)):
        if finding.rule in excluded:
            continue
        meta = RULES.get(finding.rule)
        items.append({
            "rule_id": finding.rule,
            "rule_title": meta.description if meta is not None else finding.rule,
            "files": [
                f"{relative_path(loc.path, root)}:{loc.line}:{loc.column}"
                for loc in finding.file_locations()
            ],
            "issue": finding.message,
            "action": json_action(finding),
            "fix_suggestion": finding.hint,
        })
    return json.dumps(items, ensure_ascii=False, indent=2) + "\n"


def _location_lines(finding: Finding) -> str:
    return "\n".join(
        f"{item.path}:{item.line}:{item.column}" for item in finding.file_locations()
    )


def _block(rule: str, findings: list[Finding]) -> str:
    if not findings:
        return f"{rule}\nNo findings"
    chunks = [
        f"{_location_lines(finding)}\n{finding.severity.value}\n{finding.message}\n{finding.hint}"
        for finding in findings
    ]
    return f"{rule}\n" + "\n\n".join(chunks)


def _execution_header(errors: list[ExecutionError]) -> str:
    if not errors:
        return ""
    lines = [f"{error.rule} did not finish\n{error.message}" for error in errors]
    return "\n\n".join(lines) + "\n\n"


def render(findings: list[Finding], *, disabled_rules: tuple[str, ...] = (),
           not_applicable_rules: tuple[str, ...] = (),
           execution_errors: list[ExecutionError] | None = None) -> str:
    errors = execution_errors or []
    failed = {error.rule for error in errors}
    by_rule: dict[str, list[Finding]] = {rule: [] for rule in RULE_ORDER if rule not in disabled_rules}
    for item in findings:
        if item.rule not in disabled_rules and item.rule not in not_applicable_rules:
            by_rule.setdefault(item.rule, []).append(item)
    if not by_rule:
        return _execution_header(errors) + "No rules enabled\n"

    def block(rule: str, items: list[Finding]) -> str:
        if rule in not_applicable_rules:
            return f"{rule}\nNot applicable"
        if rule in failed and not items:
            return f"{rule}\nDid not finish"
        return _block(rule, items)

    return _execution_header(errors) + "\n\n".join(
        block(rule, items) for rule, items in by_rule.items()
    ) + "\n"
