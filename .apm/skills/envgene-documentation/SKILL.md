---
name: envgene-documentation
description: EnvGene override of the component-documentation slot. Updates docs/ in the same change - the feature docs, use cases, glossary terms - using documentation-updater to find the affected documents and the writing-docs and reviewing-docs skills to write and review them, and checks the result against the code with discrepancy-audit. Use when a change alters behaviour, configuration, parameters or terms.
---

# EnvGene documentation (override of component-documentation)

Replaces `component-documentation` in this repository. It keeps its gate: the docs are updated in the
same change, and the review of the docs passes before the change is merged.

## Steps

1. **Find what the change touches**: behaviour, configuration, parameters, terms, steps of the pipeline. Read
   `proposal.md`, the delta specs and the Contracts of `component-design.md`. Do not read the Approaches and the
   Decision of `component-design.md`: the docs describe the approved behaviour, not the implementer's choice.
   Then find the affected documents:
   - **Set the range.** `BASE=$(git merge-base origin/<base> HEAD)` and `HEAD=$(git rev-parse HEAD)`, with the base
     branch from the ledger. The range does not include uncommitted edits: if a file other than
     `ledger.md` has any, stop and ask.
   - **Run `documentation-updater`** (`.claude/skills/documentation-updater/`) on this range, in every docs stage and
     for every change class. The developer does not need to ask for it. It returns the coverage table and edits
     nothing.
   - **Compare both inputs.** Add a row for each document that the proposal or the specs affect and the table does
     not name. The table says which documents to check. The approved artifacts say what the text states. For
     behaviour in the diff that the approved artifacts do not cover, go to step 6 before you document it. An
     exact name or default that the code sets for approved behaviour is not such a case.
2. **Write** every `update`, `create`, and `remove or strike` row of the coverage table. Report each `not here` row
   to the person, without an edit. When there is no row to write, skip to step 4 and review the `already updated`
   documents. Write the docs with the `writing-docs` skill (`.claude/skills/writing-docs/`). Every `.md` file,
   doc, issue, CR and PR text follows it. Ground every named identifier in the code before it goes into the docs.
3. **Glossary.** `docs/glossary.md` is a link index, not a place for definitions. Define a new term in the doc
   that owns it, then add the term to the glossary as a link to that doc. A term with several meanings gets its list
   of senses, as described in the glossary's How to use section.
4. **Review** the docs with the `reviewing-docs` skill (`.claude/skills/reviewing-docs/`) for fitness for purpose.
5. **Audit (optional, after implement).** Run the `discrepancy-audit` skill when the diff changes a
   documented behaviour, configuration or schema: it reconciles the docs with the code and schema and reports
   a verdict per statement. Skip it when every row of the coverage table is `not here` or
   `no doc needed`, and say so in the ledger.
6. **Settle each contradiction with the person.** The audit only reports; it never edits a doc and never picks the
   side. For every statement it marks as contradicting the code or the schema, and for all behaviour from step 1 that
   the approved artifacts do not cover, stop and ask which side moves, and record the answer as a decision row:
   - the docs move: rewrite them here with `writing-docs`, then re-run the gate of this stage. This is not an option
     for behaviour that the approved artifacts do not cover: there, the code or the specs move;
   - the code moves: `envgene-implementation` fixes it, then `envgene-verification`, then this stage again - the docs
     stage reports a code defect, it does not fix code;
   - the specs or the proposal move: `envgene-propose`, back to the owner who approves the WHAT;
   - nobody has decided yet: this stage does not go on, and the ledger keeps the question open.
7. **Ledger rows.** Write the coverage row first, then the result row:
   - `| <time> | docs | - | - | documentation-updater: <n> rows (<n> to write, <n> already updated, <n> not here, <n> no doc needed), range <base-sha>..<head-sha> |`
   - `| <time> | docs | - | - | <n> files updated, coverage <n>/<n> rows closed; reviewing-docs: pass or findings; discrepancy-audit: <verdict> @ <sha> |`
8. **Gate.** All of `docs/` is public in this repository, so the docs gate holds for HEAD when:
   - the coverage row exists, its range includes every commit of the change except later commits that change only
     `docs/` or `ledger.md`, and every row of the table is closed: written, `already updated`,
     reported as `not here`, or `no doc needed` with a reason;
   - `reviewing-docs` has no open findings;
   - `discrepancy-audit` reports no statement that contradicts the code or schema, or the ledger says why it was
     skipped (every coverage row is `not here` or `no doc needed`), and every contradiction the audit did report or
     step 1 found is settled by a decision row and fixed on the side the person chose;
   - the lint row of `envgene-verification` at HEAD (super-linter: textlint, codespell, gitleaks on `docs/`) is exit 0.

   Then append the docs gate row (format: Gate rows of `envgene-orchestration/references/ledger.md`).

   A docs change after this row makes it stale; run the gate again. After any other commit, except one that changes
   only `ledger.md` and the archive commit, start again at step 1 with a new range.

## Rules

- The general rules of `envgene-orchestration` (section Rules) apply.
