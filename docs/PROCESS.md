# The quality process

A deliverable is done when `lt_check verify` passes. Until then it is a draft and is called a draft.

## 1. The path of one deliverable

Takeaway: each gate has one command and one way to pass.

| step | gate | command | passes when | if it fails |
|---|---|---|---|---|
| 1 | skeleton | `lt_check skeleton <name>.logic.json` | no S rule fails | write no prose; settle the question, conclusion and criteria |
| 2 | document | `lt_check doc <name>.md` | no S or D rule fails | fix the line named in the failure; a justified exception gets a waiver with a reason on that line |
| 3 | independent review | `logic-adversary`, then `lt_check findings` | only findings with an exact quote remain | fix each one, or mark it resolved with the reason it is wrong |
| 4 | stamp | `lt_check stamp <name>.md --findings ...` | steps 1 to 3 pass and no finding is open | tell the reader which gate did not pass; do not say done |
| 5 | verify | `lt_check verify <name>.md` | the stamp hash matches the current files | an edit after the stamp means going back to step 2 |

The author never performs step 3. The reviewer receives the document and the skeleton and nothing else: no chat, no notes, no explanation of intent.

## 2. Where it is enforced

Takeaway: the further down the table, the harder to skip.

| point | what enforces it | can it be skipped |
|---|---|---|
| while writing | the skills | yes, a skill is text |
| right after a write | Claude Code `PostToolUse` hook runs step 2 on any document that has a skeleton and returns failures to the agent | only by having no skeleton |
| at the end of a turn | Claude Code `Stop` hook blocks once while a deliverable has no valid stamp | it blocks once, then prints the failure and lets the turn end, so a session cannot be trapped |
| on commit or merge | `lt_check verify` in pre-commit or CI | not without changing the repository's settings |
| the rules themselves | CI: every rule has a proving test, and `RULES.md` matches the code | no |

Harnesses without hooks rely on the first, fourth and fifth rows.

To require the gate in your own repository, add a CI step:

```text
for f in docs/deliverables/*.md; do python path/to/logicstack/tools/lt_check.py verify "$f"; done
```

## 3. Changing a rule

1. A correction given twice for the same kind of mistake becomes a rule candidate. Once is a fix.
2. Try the highest level first: can the skeleton make the mistake impossible to write? Can a lint rule find it in the text? Does it need the reviewer's understanding? Only if none of these work does it become a line in a skill.
3. Add the rule together with a mutation in `tests/test_rules.py` that reproduces the mistake. If the rule does not fire on the mutation, it is not added.
4. Regenerate the table: `python tools/lt_check.py rules > RULES.md`.
5. A rule that blocks correct writing twice for the same cause gets fixed, not waived a third time. Both cases go into the tests as text that must pass.
6. A rule whose mistake can no longer occur is deleted with its test.

## 4. What a report says about the gates

- Which gates ran and which were skipped. A stamp with `reviewed: false` had no independent review.
- How many waivers the document carries, and their reasons.
- Which findings were marked resolved without a change, and why.
- What is unverified.
