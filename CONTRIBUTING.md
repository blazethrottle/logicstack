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

A rule that fires only through the engine's stages (an order or a review rule) is proven by a case in `tests/test_engine.py` instead.

## Add or change an engine command

List the command in the engine block of both `README.md` and `README.ko.md`, and mention it as `ENGINE <command>` in `skills/logic-gate/SKILL.md`. `tests/test_engine.py` fails when a command is missing there, or when a document names a command that does not exist.

## Add or change a task

A task is a folder under `specs/`: `spec.json` holds the inputs the work needs from the person, the question types, the response and the form; `guide.md` holds the prose.

1. Edit or add `specs/<task>/spec.json` and `specs/<task>/guide.md`. Keep each input id at 12 characters or fewer: it is shown as the header of a question card.
2. Run `python tools/gen_skills.py`. Do not edit a generated `SKILL.md` by hand.
3. Drive one example through the engine to a stamp and put it under `examples/<task>/`.

## Add a language

Extend the word lists in `tools/lt_check.py`: `VAGUE`, `CHANGE`, `SEQ`, `TAKEAWAY`, `NUM` (number words with their value) and `COUNT_NOUNS` (what a count counts), and for slide titles `TOPIC` and `VERB`. For a deck for people outside: `POLITE` (the Korean written polite endings of E4), and for E6 `STOP_EN`, `STOP_KO`, `KO_ENDINGS` and `KO_PARTICLES`, which decide what counts as a content word. `CHANGE`, `SEQ` and `VERB` are regular expressions. The D8 count pattern is built from `NUM` and `COUNT_NOUNS`, so a number word needs no other entry.

Add one mutation per list in that language to `DOC_MUTATIONS` in `tests/test_rules.py`. Match whole words, not parts of words: for every word that a longer correct word contains (in Korean, 개선 inside 개선안), add the correct sentence to `MUST_PASS`.

## Add or edit a skill

- One skill, one job. Delegate to another skill by name instead of restating it.
- Keep only text that changes what the agent does.
- Examples must be your own. Do not copy text, cases or exercises from books, courses or other repositories.
- Frontmatter needs `name` (same as the folder) and a `description` that says when to use the skill.
