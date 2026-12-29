"""Self-contained HTML check report for an instance repository."""

from __future__ import annotations

import html
import re
from collections import defaultdict
from pathlib import Path

from .model import ExecutionError, Finding
from .report import RULE_ORDER, relative_path, rule_impact, rule_sort_key
from .rulemeta import RULES

REPORT_FILENAME = "envgene-linter-report.html"

_CSS = """
:root { color-scheme: light; }
html { box-sizing: border-box; }
*, *::before, *::after { box-sizing: inherit; }
body {
  font: 15px/1.45 system-ui, sans-serif;
  width: 100%;
  margin: 0;
  padding: 1.25rem 1.25rem 3rem;
  color: #1a1a1a;
}
h1 {
  font: 700 1.7rem/1.2 Georgia, "Times New Roman", serif;
  margin: 0 0 0.5rem;
}
.report-intro {
  margin: 0 0 1rem;
  color: #333;
}
details.rule-section {
  border: 1px solid #e2e2e2;
  border-radius: 6px;
  padding: 0.65rem 0.85rem 0.35rem;
  margin: 0 0 1rem;
}
details.rule-section + details.rule-section { margin-top: 0.85rem; }
summary.rule-id {
  font: 600 1.15rem/1.3 Georgia, "Times New Roman", serif;
  cursor: pointer;
  margin: 0 0 0.75rem;
}
.rule-counts {
  display: block;
  margin-top: 0.15rem;
  font: 400 0.85rem/1.3 system-ui, sans-serif;
  color: #444;
}
.rule-description,
.rule-impact {
  margin: 0 0 0.75rem;
  color: #333;
}
table.findings {
  width: 100%;
  border-collapse: collapse;
  table-layout: fixed;
  margin: 0 0 0.5rem;
  font-size: 0.95rem;
}
table.findings th,
table.findings td {
  overflow-wrap: anywhere;
  word-wrap: break-word;
  vertical-align: top;
  text-align: left;
  padding: 0.5rem 0.7rem;
  border-bottom: 1px solid #eee;
}
table.findings th {
  font-size: 0.7rem;
  font-weight: 400;
  color: #666;
  background: #f3f3f3;
}
col.col-file { width: 28%; }
col.col-issue { width: 34%; }
col.col-suggestion { width: 38%; }
tr.finding { background: #fafafa; }
.suggestion { white-space: pre-wrap; overflow-wrap: anywhere; font-family: ui-monospace, monospace; margin: 0; }
.source-locations { margin-top: 0.5rem; }
.source-locations summary { cursor: pointer; }
.file { font-family: ui-monospace, monospace; font-size: 0.88em; overflow-wrap: anywhere; }
td em { font-style: italic; font-weight: 400; }
@media (max-width: 48rem) {
  table.findings,
  table.findings thead,
  table.findings tbody,
  table.findings tr,
  table.findings th,
  table.findings td {
    display: block;
    width: 100%;
  }
  table.findings thead { display: none; }
  table.findings col { width: 100%; }
  table.findings td { border-bottom: 0; }
  table.findings td::before {
    content: attr(data-label);
    display: block;
    font-size: 0.7rem;
    color: #666;
    margin-bottom: 0.2rem;
  }
  tr.finding {
    margin: 0 0 0.85rem;
    border: 1px solid #e2e2e2;
    border-radius: 6px;
    overflow: hidden;
  }
}
.chip {
  display: inline-block;
  border-radius: 999px;
  padding: 0.12rem 0.6rem;
  font-size: 0.8rem;
  border: 1px solid #bbb;
  background: #eee;
}
.chip-ai { background: #e6f4ea; border-color: #8cc79b; }
.chip-approval { background: #fff4d6; border-color: #e0b84d; }
.fx { margin: 0.4rem 0 0; }
.fx + .suggestion { margin-top: 0.45rem; }
.execution-errors { border: 2px solid #9b1c1c; background: #fdecec; padding: 0.8rem; margin-bottom: 1rem; }
.execution-errors h2 { margin-top: 0; font-size: 1.15rem; }
.skipped-checks { border: 2px solid #b97800; background: #fff8e8; padding: 0.8rem; margin-bottom: 1rem; }
.skipped-checks h2 { margin-top: 0; font-size: 1.15rem; }
"""


def report_path(root: Path) -> Path:
    return root / REPORT_FILENAME


def ensure_report_ignored(root: Path, *additional_filenames: str) -> None:
    path = root / ".gitignore"
    text = path.read_text(encoding="utf-8") if path.exists() else ""
    existing = {line.strip() for line in text.splitlines()}
    missing = [
        name for name in (REPORT_FILENAME, *additional_filenames)
        if name not in existing and f"/{name}" not in existing
    ]
    if not missing:
        return
    if text and not text.endswith("\n"):
        text += "\n"
    path.write_text(text + "\n".join(missing) + "\n", encoding="utf-8")


def _finding_count(items: list[Finding]) -> str:
    count = len(items)
    if count == 1:
        return "1 finding"
    return f"{count} findings"


def _file_html(item: Finding, root: Path) -> str:
    if item.key == "missing-schema":
        files = dict.fromkeys(relative_path(loc.path, root) for loc in item.file_locations())
        return "<br>\n".join(f'<span class="file">{html.escape(path)}</span>' for path in files)
    if item.key in {"unaccepted", "absent-catalog"}:
        counts: dict[str, int] = {}
        for loc in item.file_locations():
            text = relative_path(loc.path, root)
            counts[text] = counts.get(text, 0) + 1
        return "<br>\n".join(
            f'<span class="file">{html.escape(path)} ({count})</span>' for path, count in counts.items()
        )
    lines = []
    for loc in item.file_locations():
        text = f"{relative_path(loc.path, root)}:{loc.line}:{loc.column}"
        lines.append(f'<span class="file">{html.escape(text)}</span>')
    positions = "<br>\n".join(lines)
    files = dict.fromkeys(relative_path(loc.path, root) for loc in item.file_locations())
    if item.rule == "PLACE-12" and len(lines) > len(files):
        visible = "<br>\n".join(f'<span class="file">{html.escape(path)}</span>' for path in files)
        return (visible + '<details class="source-locations">'
                + f'<summary>All {len(lines)} source positions</summary>' + positions + '</details>')
    return positions


def _prose(text: str) -> str:
    escaped = html.escape(text)
    if "**" not in text:
        if "\n" in text:
            return f'<pre class="suggestion">{escaped}</pre>'
        return escaped
    marked = re.sub(r"\*\*(.+?)\*\*", r"<em>\1</em>", escaped, flags=re.DOTALL)
    return marked.replace("\n", "<br>\n")


_APPROVAL_HINT = re.compile(
    r"\AUser Approval Required\n\nProposed action: (?P<action>.*)\n\nOutcome: (?P<outcome>.*)\Z",
    re.DOTALL,
)
_RECORD_HINT = re.compile(
    r"\ANo Approval Required\n\nAction: (?P<action>.*)\n\nOutcome: (?P<outcome>.*)\Z",
    re.DOTALL,
)
_INLINE = re.compile(r"(`[^`]*`|\*\*.+?\*\*)", re.DOTALL)
_FILE_NAME = re.compile(r"[\w.-]+\.ya?ml")


_PLACE12_BLOCKED = (
    "Template relocation proposal not generated.",
    "no keys can be merged or reused",
    "Stop here. Fix the template input, then run the check again.",
)
_PLACE12_EDIT = (
    "Create file:",
    "Merge into file:",
    "Whole ParameterSet transfer",
    "create ParameterSet",
    "delete the same",
)


def _suggestion(item: Finding) -> str:
    if item.rule == "PLACE-13":
        framed = _place13_suggestion(item.hint)
        if framed is not None:
            return framed
    if item.rule == "PLACE-12" and item.hint:
        return _place12_suggestion(item.hint)
    return _prose(item.hint)


def _place12_suggestion(hint: str) -> str:
    blocked = any(marker in hint for marker in _PLACE12_BLOCKED)
    proposes_edit = any(marker in hint for marker in _PLACE12_EDIT)
    if blocked and not proposes_edit:
        chip_class, chip_text, lead, outcome = (
            "chip-ai",
            "No Approval Required",
            "Action",
            "Recorded. No files changed.",
        )
        sentence = "No ParameterSet change is proposed. The notes below say why."
    else:
        chip_class, chip_text, lead, outcome = (
            "chip-approval",
            "User Approval Required",
            "Proposed action",
            "Awaiting approval. No file changed.",
        )
        sentence = "Follow this recipe only after someone confirms these values belong in the template."
    return (
        f'<span class="chip {chip_class}">{html.escape(chip_text)}</span>'
        f'<p class="fx"><strong>{html.escape(lead)}:</strong> {html.escape(sentence)}</p>'
        f"{_prose(hint)}"
        f'<p class="fx"><strong>Outcome:</strong> {html.escape(outcome)}</p>'
    )


def _place13_suggestion(hint: str) -> str | None:
    approval = _APPROVAL_HINT.match(hint)
    if approval:
        return _framed("chip-approval", "User Approval Required", "Proposed action", approval)
    recorded = _RECORD_HINT.match(hint)
    if recorded:
        return _framed("chip-ai", "No Approval Required", "Action", recorded)
    return None


def _framed(chip_class: str, chip_text: str, lead: str, match: re.Match[str]) -> str:
    return (
        f'<span class="chip {chip_class}">{html.escape(chip_text)}</span>'
        f'<p class="fx"><strong>{html.escape(lead)}:</strong> {_inline(match.group("action"))}</p>'
        f'<p class="fx"><strong>Outcome:</strong> {_inline(match.group("outcome"))}</p>'
    )


def _inline(text: str) -> str:
    pieces: list[str] = []
    cursor = 0
    for match in _INLINE.finditer(text):
        pieces.append(_plain_inline(text[cursor:match.start()]))
        token = match.group(0)
        if token.startswith("`"):
            pieces.append(f"<code>{html.escape(token[1:-1])}</code>")
        else:
            pieces.append(f"<em>{html.escape(token[2:-2])}</em>")
        cursor = match.end()
    pieces.append(_plain_inline(text[cursor:]))
    return "".join(pieces)


def _plain_inline(text: str) -> str:
    return _FILE_NAME.sub(r'<span class="file">\g<0></span>', html.escape(text))


_COLUMN_LABELS = ("FILE", "ISSUE", "FIX SUGGESTION")


def _finding_table_start() -> list[str]:
    headers = "".join(
        f'<th scope="col">{html.escape(label)}</th>' for label in _COLUMN_LABELS
    )
    return [
        '<table class="findings">',
        "<colgroup>",
        '<col class="col-file">',
        '<col class="col-issue">',
        '<col class="col-suggestion">',
        "</colgroup>",
        f'<thead><tr class="finding-header">{headers}</tr></thead>',
        "<tbody>",
    ]


def _card(item: Finding, root: Path) -> list[str]:
    cells = (
        _file_html(item, root),
        _prose(item.message),
        _suggestion(item),
    )
    parts = ['<tr class="finding">']
    for label, value in zip(_COLUMN_LABELS, cells):
        parts.append(f'<td data-label="{html.escape(label)}">{value}</td>')
    parts.append("</tr>")
    return parts


def _execution_section(errors: list[ExecutionError]) -> list[str]:
    rules = list(dict.fromkeys(error.rule for error in errors))
    heading = " and ".join(f"{html.escape(rule)} did not finish" for rule in rules)
    return [
        '<section class="execution-errors">',
        f"<h2>{heading}</h2>",
        "<p>This check stopped because of an error. The other rules in this report were still checked.</p>",
        "<ul>",
        *(f"<li>{html.escape(error.message)}</li>" for error in errors),
        "</ul></section>",
    ]


def render_html(
    findings: list[Finding], root: Path, *, disabled_rules: tuple[str, ...] = (),
    not_applicable_rules: tuple[str, ...] = (), skipped: list[str] | None = None,
    execution_errors: list[ExecutionError] | None = None,
) -> str:
    repository_root = root.resolve()
    repository_name = html.escape(repository_root.name or repository_root.anchor)
    by_rule: dict[str, list[Finding]] = defaultdict(list)
    for item in findings:
        if item.rule not in disabled_rules and item.rule not in not_applicable_rules:
            by_rule[item.rule].append(item)
    parts = [
        "<!DOCTYPE html>",
        '<html lang="en">',
        "<head>",
        '<meta charset="utf-8">',
        '<meta name="viewport" content="width=device-width, initial-scale=1">',
        f"<title>{repository_name} — Envgene Linter Report</title>",
        f"<style>{_CSS}</style>",
        "</head>",
        "<body>",
        "<h1>Envgene Linter Report</h1>",
        '<p class="report-intro">This report lists findings from a check of an '
        "EnvGene configuration repository. The rules are defined in the "
        '<a href="https://github.com/Netcracker/qubership-envgene/blob/main/docs/configuration-standard.md">'
        "EnvGene Configuration Standard</a>.</p>",
    ]
    if execution_errors:
        parts.extend(_execution_section(execution_errors))
    parts.append(f'<p class="repository">Repository: <strong>{repository_name}</strong></p>')
    skipped = [note for note in skipped or ()
               if not any(note.startswith(f'{rule}:') or note.endswith(f'; {rule} skipped')
                          for rule in disabled_rules)]
    if skipped:
        parts.extend([
            '<section class="skipped-checks">',
            '<h2>Incomplete checks</h2>',
            '<p>Some sources could not be checked. Review these skips before treating this report as complete.</p>',
            '<ul>',
            *(f'<li>{html.escape(note)}</li>' for note in skipped),
            '</ul></section>',
        ])
    visible_not_applicable = set(not_applicable_rules) - set(disabled_rules)
    if visible_not_applicable:
        labels = ", ".join(html.escape(rule) for rule in sorted(visible_not_applicable, key=rule_sort_key))
        parts.append(f'<p class="not-applicable-rules">Not applicable to this repository: {labels}</p>')
    if not by_rule:
        if set(RULE_ORDER).issubset(set(disabled_rules) | set(not_applicable_rules)):
            parts.append("<p>No applicable rules enabled</p>" if visible_not_applicable else "<p>No rules enabled</p>")
        else:
            if execution_errors:
                parts.append("<p>No findings in the checks that finished.</p>")
            else:
                parts.append("<p>No findings in the checked sources.</p>" if skipped else "<p>No findings</p>")
    else:
        for rule in sorted(by_rule, key=rule_sort_key):
            meta = RULES.get(rule)
            title = f"{rule}: {meta.description}" if meta is not None else rule
            parts.append('<details class="rule-section">')
            counts = html.escape(_finding_count(by_rule[rule]))
            parts.append(
                f'<summary class="rule-id">{html.escape(title)}'
                f'<span class="rule-counts">{counts}</span></summary>'
            )
            if meta is not None:
                parts.append(
                    f'<p class="rule-description">{html.escape(meta.explanation)}</p>'
                )
            parts.append(
                f'<p class="rule-impact">{html.escape(rule_impact(rule))}</p>'
            )
            parts.extend(_finding_table_start())
            for item in by_rule[rule]:
                parts.extend(_card(item, root))
            parts.extend(["</tbody>", "</table>"])
            parts.append("</details>")
    parts.extend(["</body>", "</html>", ""])
    return "\n".join(parts)
