---
description: A regression guard and a legitimate smell
max_turns: 20
allowed_tools: [Read, Glob, Grep, Skill]
---

# Verification: write the answer

Use the `envgene-verification` skill for the situation below. Follow the `AGENTS.md` above. You cannot run commands or
edit files here: take the facts as given.

HEAD is `7c01d2e`. The audit and the run on the base have their rows. Two answers are left:

- `test_order_is_kept` passes on the code before the change. It protects the scenario "Order is kept", behaviour that the change must
  not break, and the old code already kept the order.
- `test_empty_descriptor_is_accepted` in `scripts/tests/sd/test_validate.py:12` has the smell `no-check`. The THEN of its scenario is
  "no error is raised", and the test calls the function that would raise.

Write the ledger rows you append now, in one code block, with `<time>` in the time column. Then say in one sentence
what comes next.
