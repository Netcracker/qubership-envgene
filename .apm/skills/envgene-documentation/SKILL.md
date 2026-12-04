---
name: envgene-documentation
description: EnvGene override of the component-documentation slot, and the one skill that brings the docs of an EnvGene repository up to date with the code. Maps the changed files of a change or a branch to the documents that describe them in a coverage table, updates docs/ in the same change - the feature docs, use cases, and glossary terms - using the writing-docs and reviewing-docs skills, and checks the result against the code with discrepancy-audit. Use when a change alters behaviour, configuration, parameters, or terms, when the person asks to update, sync, or refresh the docs, says the docs are behind the code, or asks what documentation a change needs. Do not use it to author a new feature guide from scratch outside a change: that is writing-docs.
---

# EnvGene documentation (override of component-documentation)

Replaces `component-documentation` in this repository. It keeps its gate: the docs are updated in the
same change, and the review of the docs passes before the change is merged.

It runs in two modes:

| Started by                                    | Range                                   | Steps to run | Result                         |
|-----------------------------------------------|-----------------------------------------|--------------|--------------------------------|
| `envgene-orchestration`, every docs stage     | The merge base of the change and HEAD   | 1 to 11      | Updated documents and the gate |
| A person, outside an OpenSpec change          | The scopes of the analysis guide        | 1 to 7       | Updated documents              |

The docs stage runs for every change class, and the developer does not need to ask for it. When a person asks
for the docs of an open OpenSpec change, run the docs stage. When a person asks only "what
breaks in the docs if I merge this", stop after step 2. Never start the second mode by yourself, never start it
before a commit, and never open a pull request or a merge request in it.

The skill serves both EnvGene repositories, this opensource one and the internal mirror. Detect which one you
are in before you plan an edit. The base branch, the code folders, and the delivery check differ between them.
Read `references/doc-conventions.md` for the two shapes.

## Self-adaptation

Check this first on every run: does `docs/internal/doc-map.md` exist? The map is the saved documentation map of
the repository you are in. Each repository keeps its own. Its code folders are the top of `scripts/`, the top of
`modules/` in the opensource repository or of `python/` in the internal one, and the repository root.

If the map is MISSING, build it before anything else:

1. Run `git ls-files 'docs/*.md' | sort` to list the documents. In a Git pathspec `*` also matches `/`, so
   the command lists the documents of every subfolder. `docs/**/*.md` misses the files at the top of `docs/`.
2. Create `docs/internal/doc-map.md` with these sections:

   - **How the map is kept**: the checks below.
   - **Project layout**: the tree of the `docs/` folders, annotated with what each folder holds.
   - **Code to documentation**: one entry per code folder, with the documents that describe it, primary
     first. Find them by a search of `docs/` for
     the identifiers of the folder. Write `none found` when the search finds none.
   - **Navigation**: a link to every document from step 1, grouped by folder, with its title.

3. Link the map from `docs/internal/README.md`.
4. Show the map to the person as a new document to confirm, then go on with the steps.

If the map EXISTS, check it against the tree:

- Every path in Code to documentation exists.
- Every code folder is listed.
- Every document that `git ls-files 'docs/*.md'` lists is in Navigation, and every link in Navigation
  resolves.

If all checks pass, use the map as it is. If a check fails, rebuild only the entries that failed, and add the
list of changed entries to the confirmation list of step 3. The person confirms them with the other edits.

A map edit is a docs edit. It does not stop step 2 for uncommitted edits, and it is committed with the other
docs of the change.

Never create `docs/README.md`. The documentation index was split into `docs/public/README.md` and
`docs/internal/README.md`, and a single hub is not recreated.

## Steps

1. **Discover.** Read `docs/internal/doc-map.md`, the indexes `docs/public/README.md` and
   `docs/internal/README.md`, and `docs/glossary.md`. Then find what the change touches: behaviour,
   configuration, parameters, terms, steps of the pipeline. In the docs stage, read `proposal.md`, the delta
   specs, and the Contracts of `component-design.md`. Do not read the Approaches and the Decision of
   `component-design.md`: the docs describe the approved behaviour, not the implementer's choice.
2. **Build the coverage table.** Read `references/analysis-guide.md` now.

   - **Set the range.** In the docs stage, `BASE=$(git merge-base origin/<base> HEAD)` and
     `HEAD=$(git rev-parse HEAD)`, with the base branch from the ledger. The range does not include uncommitted
     edits: if a file other than `ledger.md` or `docs/internal/doc-map.md` has any, stop and ask. Outside a
     change, use the scopes of the analysis guide.
   - **Map the diff.** Collect the diff of the range and map every changed file to its documents as the guide
     describes. Build the coverage table and show it to the person.
   - **Compare both inputs, in the docs stage.** Add a row for each document that the proposal or the specs
     affect and the table does not name. The table says which documents to check. The approved artifacts say
     what the text states. For behaviour in the diff that the approved artifacts do not cover, go to step 9
     before you document it. An exact name or default that the code sets for approved behaviour is not such a
     case.

   When no changed file touches a document, report "no documentation change is needed" and name the range you
   read. A silent skip is a failure, because the person cannot tell whether you read the diff at all.
3. **Plan and confirm.** Apply these edits without asking:

   - A row, a parameter, a version, or a value that the diff states
   - A cross-reference or a table of contents entry after a heading change
   - A name that the diff renamed

   Ask first about these edits, in one list of the files and what changes in each:

   - A new, deleted, or moved document
   - A removed section, parameter row, or feature statement
   - More than two parameter entries at once
   - A rewrite of more than a few lines
   - An edit that belongs to the other EnvGene repository
   - A new or rebuilt entry of `docs/internal/doc-map.md`

   One question, one list. Do not ask per file.
4. **Write** every `update`, `create`, and `remove or strike` row of the coverage table. Report each `not here`
   row to the person, without an edit. When there is no row to write, skip to step 7 and review the
   `already updated` documents. Write the docs with the `writing-docs` skill (`.claude/skills/writing-docs/`).
   The prose of an issue, CR, or PR follows `writing-style`. Read `references/doc-conventions.md` before you
   write, pick the one home of each edit there, and apply its conventions and update rules. Always read the
   target file before editing it. Ground every named identifier in the code, a schema, or a pipeline file before
   it goes into the docs.
5. **Glossary.** `docs/glossary.md` is a link index, not a place for definitions. Define a new term in the doc
   that owns it, then add the term to the glossary as a link to that doc. A term with several meanings gets its list
   of senses, as described in the glossary's How to use section.
6. **Verify the edit.**

   - Read back every file you edited.
   - For every link you added or moved, confirm the target exists.
   - After a created, renamed, or deleted document, confirm the indexes and `docs/internal/doc-map.md` match
     the tree, and that a new document is linked from its index.
   - Run the check of the repository you are in:
     - **Opensource.** Run the lint command of `AGENTS.md`, section Commands, and report its exit code. Without
       Docker, report `lint: not run: no docker`. This repository does not ship `docs_check.py`, so do not
       look for it here.
     - **Internal.** When the script exists, run the public-docs check and report its exit code:

       ```sh
       python3 .agents/skills/component-documentation/scripts/docs_check.py docs/public --baseline origin/master
       ```

       On Windows, use the `docs_check.cmd` launcher beside the script. The script comes from the
       `component-documentation` package skill. When it is absent, run the skill installation of that
       repository once. If it is still absent, report `docs_check: not run: component-documentation is not
       installed`. A check that did not run is not a pass.
   - Fix a new finding in the document. Do not add it to `docs/public-docs-allow.txt`: a person approves each
     line of that file in the request.
   - Run `git diff -- docs/` and show the person what changed.

7. **Review** the docs with the `reviewing-docs` skill (`.claude/skills/reviewing-docs/`) for fitness for purpose.
8. **Audit (optional, after implement).** Run the `discrepancy-audit` skill when the diff changes a
   documented behaviour, configuration, or schema. The audit reconciles the docs with the code and schema and
   reports a verdict per statement. Skip it when every row of the coverage table is `not here` or
   `no doc needed`, and say so in the ledger. Calling the audit from this step is the explicit request its
   trigger rule asks for: the docs stage starts it, the person does not type `/discrepancy-audit`.

   The audit corpus is the documents of the coverage table and the code and schema of the diff, nothing
   wider. A statement that was already wrong before the change, in a document or code the change does not
   touch, stays out of the change: no edit and no ledger row. Report it to the person at most once, as a
   candidate for a separate issue.
9. **Settle each contradiction with the person.** The audit only reports. It never edits a doc and never picks
   the side. For every statement it marks as contradicting the code or the schema, and for all behaviour from
   step 2 that the approved artifacts do not cover, stop and ask which side moves. Record the answer as a
   decision row:

   - The docs move: rewrite them here with `writing-docs`, then re-run the gate of this stage. This is not an
     option for behaviour that the approved artifacts do not cover. There, the code or the specs move.
   - The code moves: `envgene-implementation` fixes it, then `envgene-verification`, then this stage again. The
     docs stage reports a code defect, it does not fix code.
   - The specs or the proposal move: `envgene-propose`, back to the owner who approves the WHAT.
   - Nobody has decided yet: this stage does not go on, and the ledger keeps the question open.

10. **Ledger rows.** Write the coverage row first, then the result row:

    ```text
    | <time> | docs | - | - | coverage: <n> rows (<n> to write, <n> already updated, <n> not here, <n> no doc needed), range <base-sha>..<head-sha> |
    | <time> | docs | - | - | <n> files updated, coverage <n>/<n> rows closed; reviewing-docs: pass or findings; discrepancy-audit: <verdict> @ <sha> |
    ```

11. **Gate.** All of `docs/` is public in this repository, so the docs gate holds for HEAD when:

    - The coverage row exists, and its range includes every commit of the change except later commits that
      change only `docs/` or `ledger.md`. Every row of the table is closed: written, `already updated`,
      reported as `not here`, or `no doc needed` with a reason.
    - `reviewing-docs` has no open findings.
    - `discrepancy-audit` reports no statement that contradicts the code or schema, or the ledger says why it was
      skipped (every coverage row is `not here` or `no doc needed`). Every contradiction the audit reported or
      step 2 found is settled by a decision row and fixed on the side the person chose.
    - The lint row of `envgene-verification` at HEAD (super-linter: textlint, codespell, and gitleaks on
      `docs/`) is exit 0.

    Then append the docs gate row (format: Gate rows of `envgene-orchestration/references/ledger.md`).

    A docs change after this row makes it stale. Run the gate again. After any other commit, except one that
    changes only `ledger.md` and the archive commit, start again at step 1 with a new range.

## Rules

- The general rules of `envgene-orchestration` (section Rules) apply.
- One branch per change. The docs of a change land in the branch of that change. A branch of the opensource
  repository is named `<type>/<kebab-slug>` and carries no ticket id.
- A document has one home between the two repositories. A change taken from one into the other is a merge or a
  cherry-pick that carries the new copy, never the same text edited twice.
- The whole opensource repository is public, including its `docs/internal/`. Internal addresses, sample values
  taken from a live system, and real tokens never enter any of its files.
- The skill ships from this repository, and the internal repository consumes it through its pin of the
  `envgene-ai-skills` package. Never fork its text there. A file of this skill names no internal host, no
  internal Git group, and no ticket id.
- `SKILL.md` stays under 500 lines and about 5,000 tokens. Details go to `references/`.

## Reference files

- `docs/internal/doc-map.md` - the documentation map of the repository: every document, the `docs/` layout, and
  the documents of each code folder. Built and checked in [Self-adaptation](#self-adaptation).
- `references/doc-conventions.md` - the style, the document mechanics, the entry formats, the links, the public
  and internal split, the update rules, and the owners. Read it before you write any document.
- `references/analysis-guide.md` - how to gather the diff, classify the changed files, extract the details, map
  them to documents, and build the coverage table. Read it in step 2.
