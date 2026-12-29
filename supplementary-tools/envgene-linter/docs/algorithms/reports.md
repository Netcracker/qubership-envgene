# Reports and incomplete checks

- [Inputs and rendering](#inputs-and-rendering)
- [Skipped checks](#skipped-checks)
- [Output contract](#output-contract)

## Inputs and rendering

The CLI selects the checked root from `-i` / `--instance-repo`, the optional positional `REPO`, or the current directory.
Supplying both explicit forms fails with exit code `2` before writing either report or updating `.gitignore`.
Every supplied path must identify an existing directory.
Optional `-t` / `--template-repo` supplies PLACE-12 source context and the template files TPL-11 reads.
TPL-11 still checks instance macros when `-t` is omitted.
Use `-i`, the positional path, or the current directory when that directory is the instance repository.
It does not trigger a separate template check.
It accepts a template repository root or its `templates/` directory.
The [repository options design](/supplementary-tools/envgene-linter/docs/superpowers/specs/2026-11-11-cli-repository-options-design.md)
defines the command contract.

The engine returns findings, enabled and inapplicable rules, skip notes, and structured source skip records.
The CLI always writes `envgene-linter-report.html` and `envgene-linter-report.json` after a successful check.
Report rendering uses these records without rereading configuration files.

HTML groups ordinary findings by rule and shows the repository folder name in the header.
Below the heading, the page says that the report lists findings from a check of an EnvGene
configuration repository and links to the EnvGene Configuration Standard
<https://github.com/Netcracker/qubership-envgene/blob/main/docs/configuration-standard.md>.
Each rule section stays collapsed. Its heading shows how many findings it holds.
An open section then explains the rule in one to five sentences, under the rule name.
The section then states the Effective Set effect of changing those findings.
PLACE-6, PLACE-10, PLACE-13, SEC-3, VAL-4, and TPL-1 say that changing the values
affects Effective Set generation, and that the reader should study the findings and decide.
Every other implemented rule says the findings do not affect the Effective Set
and that the suggested values can be changed automatically.
The same Review sentence applies to PLACE-11, INT-5, VAL-1, VAL-3, VAL-5, VAL-6,
VAL-7, VAL-8, VAL-9, VAL-10, TPL-8, TPL-9, and TPL-16 when those rules emit findings.
An open section then starts with a header row for the FILE, ISSUE, and FIX SUGGESTION columns.
Each finding is one row of those three columns. The page and the finding table use the viewport width.
The HTML report does not show ACTION.
JSON writes `action` as `Review` for the Review-list rules and `Fix` for every other rule.
A skipped check and a rule that did not finish stay `Review`.
Long paths, issues, and suggestions wrap inside their column. On a narrow screen the same fields stack for reading.
Checks run and reports list rules in this order: PLACE-4, PLACE-13, PLACE-12, PLACE-6, PLACE-8, PLACE-10, then the remaining rules in their previous catalog order.
JSON serializes each finding with its related locations, preserving the shared rule order.
HTML preserves multiline recommendations in escaped, wrapping preformatted blocks.
A PLACE-13 Review suggestion is a chip, an action, and an outcome, not a preformatted block.
PLACE-12 groups compatible shared values into one recommendation.
Its HTML suggestion keeps that recipe in a preformatted block and adds the same approval chip and outcome.
JSON keeps the recipe text.
Both modes show actual values in ParameterSet YAML.
Without template context, the recommendation identifies a logical association and append-only reference item,
using a name substitution slot without inventing destination files.
Explicit local template context adds source-backed destinations and descriptor edits.
HTML shows unique files with expandable exact positions. JSON preserves every contributing position
and stores the same recommendation in `fix_suggestion`. Optional local template context supplies source evidence.
With that context, each PLACE-12 recommendation names both absolute repository roots.
`environments/` paths belong to the instance root, and `templates/` paths belong to the template root.
Resolved recipes name absolute template files to create or edit and include copyable YAML.
Descriptor edits identify the selected entry's original line, column, and YAML path with zero-based Namespace indices.
The same instructions and coordinates appear in HTML, JSON, and console output.
Issue messages and provenance for PLACE-12 remain value-free.
PLACE-12 recipes include grouped instance cleanup.
Exact positions remain in the finding locations. The suggestion names each file once and lists YAML paths.
Existing same-name template ParameterSets receive added-field merge fragments or reuse instructions.
JSON destinations receive JSON fragments. Conflicts keep the instance entries.
Destination claims are coordinated before rendering so contradictory recommendations cannot authorize cleanup.
The [JSON field reference](/supplementary-tools/envgene-linter/README.md#json-reports) defines the six fields.

Generated files are outside finding and incomplete-check locations under the [authored configuration scope](/supplementary-tools/envgene-linter/docs/algorithms/source-scope.md).
Context-dependent reference uncertainty remains at the authored consumer.

## Skipped checks

1. When a source reader cannot read or parse YAML, JSON, or Jinja, record a generic note and one structured record
   for each affected enabled rule. Associate discovery failures with selected inputs and actual rule reads.
   A TPL-4 analysis recursion failure records only that rule.
2. Retain file, line, and column without copying source expressions or exception text. Parser errors use their
   original line. Descriptor errors use the selected scalar opening line. Read errors use `1:1`.
3. Deduplicate identical records while preserving distinct invalid scalar locations in one file.
4. Pass ordinary skip notes to HTML and stderr. Discovery errors omit raw YAML exception text.
   HTML hides explicitly disabled-rule notes, escapes visible notes, and displays `Incomplete checks`.
5. Convert structured records to JSON `Review` entries with an issue beginning `Check skipped:`.
   Use the same field names and rule filter as ordinary findings. Keep diagnostics out of engine finding counts.

Some existing skip notes have no structured JSON representation. Unsupported sources do not automatically create
skip entries. A JSON consumer must treat `Check skipped:` as an incomplete check rather than a confirmed violation.

## Output contract

A skip-only HTML report says `No findings in the checked sources` and retains the incomplete-check section.
A run with structured skips produces a nonempty JSON array. When there are no findings or structured skips, JSON is `[]`.
Disabled and inapplicable rules have no JSON entries. Neither report includes a finding `type` field.

The CLI keeps separate `HTML report saved here:` and `JSON report saved here:` notices and its current exit codes.
When PLACE-13 uses a Helm parameter catalog, the same check writes
`envgene-linter-helm-parameter-catalog` beside those reports.
That directory holds `index.yaml` and one YAML file per application version.
A supplied catalog is copied there unless the supplied path is already that directory.
A later check with no catalog removes the directory.
The CLI then prints `Helm parameter catalog saved here:`.
Skip diagnostics remain nonfatal.
The report filenames, and the catalog directory name when it is written,
are added to `.gitignore` without changing existing entries.
Recoverable input failures still replace both reports and retain independent findings.
The [input error algorithm](/supplementary-tools/envgene-linter/docs/algorithms/input-errors.md) defines parser boundaries,
rule association, and merge uncertainty.

See the [design](/supplementary-tools/envgene-linter/docs/superpowers/specs/2026-10-12-skipped-checks-design.md) and
[tests](/supplementary-tools/envgene-linter/tests/test_skipped_reports.py).
