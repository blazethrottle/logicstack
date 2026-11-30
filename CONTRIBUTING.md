# Contributing

## Report a rule that is wrong

Open an issue with:

- the rule id (for example `D4`)
- the line it blocked, or the mistake it missed
- why the line is correct, or why the miss matters

Two reports of the same cause change the rule. See [docs/PROCESS.md](docs/PROCESS.md), "Changing a rule".

## Add or change a rule

1. Name the class of mistake and show two real cases.
2. Put it at the highest level that can hold it: skeleton field, lint rule, reviewer row, skill text.
3. Add the rule to `RULES` in `tools/lt_check.py` and a mutation that proves it in `tests/test_rules.py`.
4. Run:

```text
python tests/test_rules.py
python tests/test_skills.py
python tools/lt_check.py rules > RULES.md
```

A pull request with a rule and no proving mutation fails CI.

## Add a language

Extend `VAGUE`, `CHANGE`, `SEQ`, `TAKEAWAY` and `COUNT` in `tools/lt_check.py`, and add one mutation per list in that language to `DOC_MUTATIONS`.

## Add or edit a skill

- One skill, one job. Delegate to another skill by name instead of restating it.
- Keep only text that changes what the agent does.
- Examples must be your own. Do not copy text, cases or exercises from books, courses or other repositories.
- Frontmatter needs `name` (same as the folder) and a `description` that says when to use the skill.
