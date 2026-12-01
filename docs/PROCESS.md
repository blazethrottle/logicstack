# The quality process

A deliverable is done when `logicstack.py verify` passes. Until then it is a draft and is called a draft.

`ENGINE` below means `python tools/logicstack.py`.

## 1. The path of one deliverable

Takeaway: a job moves one stage at a time, and only `ENGINE check` moves it.

| stage | the agent does | the gate passes when | if it fails |
|---|---|---|---|
| intake | `ENGINE start <task> <doc>`, then `ENGINE answer` for each input | every required input has a value and a source (S13) | fill it from the conversation or a document, or ask the person |
| skeleton | writes `<name>.logic.json` | no S rule fails, the question fits the task (T1), and the document is still empty (O1) | write no prose; settle the question, conclusion and criteria |
| draft | writes `<name>.md` from the skeleton | no D rule fails | fix the line named in the failure; a justified exception gets a waiver with a reason on that line |
| review | gets an independent review, runs `ENGINE review`, fixes or resolves, runs `ENGINE stamp` | one review is recorded, no finding is open, at most two rounds (F1, F3) | fix each finding, or mark it resolved with the reason it is wrong |
| stamped | reports the stamp line | `ENGINE verify` matches the current files (G1) | an edit after the stamp reopens the job at review |

The author never performs the review. The reviewer receives the document and the skeleton and nothing else: no chat, no notes, no explanation of intent.

The stamp says what it can prove:

- `reviewed: current` or `before-edit`: whether the text changed after the last review (F2).
- `skeleton_first: true` or `false`: whether the job was opened before the document existed.
- `assumed_inputs`: the inputs the agent guessed. Treat them as unverified.

## 2. Where it is enforced

Takeaway: the further down the table, the harder to skip.

| point | what enforces it | can it be skipped |
|---|---|---|
| deciding to open a job | the session-start note and the skill descriptions | yes, both are text |
| the order of the steps | the engine refuses a command the current stage does not accept | not through the engine; an agent that never opens a job is not in it |
| before a write | Claude Code `PreToolUse` hook refuses a `Write`, `Edit` or `MultiEdit` of a markdown file in a deliverables folder that has no job, whose job was dropped, or whose skeleton has not passed | yes: outside the folders named in `.logicstack.json`, and by any other tool (a shell command, a connector, an artifact), which the hook never sees |
| right after a write | Claude Code `PostToolUse` hook runs the document rules after a `Write`, `Edit` or `MultiEdit` of a document that has a skeleton | yes: by having no skeleton, or by writing with another tool |
| at the end of a turn | Claude Code `Stop` hook blocks once while a job has no stamp (unless it waits in intake with no text yet, or was dropped), a skeleton has no valid engine stamp, or a markdown file in a deliverables folder has none, whatever wrote it | it blocks once, then shows the list to the person and lets the turn end, so a session cannot be trapped; it does not block while a subagent runs in the background; a document outside the deliverables folders with no job and no skeleton is not seen, nor is a copy sent to a connector |
| on commit or merge | `ENGINE verify` in pre-commit or CI | not without changing the repository's settings |
| the rules themselves | CI: every rule has a proving test, `RULES.md` matches the code, the skills match the specs | no |

Harnesses without hooks rely on the first, second, sixth and seventh rows.

To require the gate in your own repository, add a CI step:

```text
for f in reports/*.md; do python path/to/logicstack/tools/logicstack.py verify "$f" || exit 1; done
```

## 3. Measuring

`ENGINE log <folder>` reads the event log the engine keeps in `<project>/.logicstack/log.jsonl` and prints, each with its denominator: jobs started, jobs stamped, jobs not stamped, intake answers by source, reviews, and gate failures by rule.

The log holds only jobs. A request that never opened a job is not in it. To know how often the agent opens a job when it should, count the requests from the conversation history and compare.

## 4. Changing a rule

1. A correction given twice for the same kind of mistake becomes a rule candidate. Once is a fix.
2. Try the highest level first: can the engine's stages or the skeleton make the mistake impossible? Can a lint rule find it in the text? Does it need the reviewer's understanding? Only if none of these work does it become a line in a guide.
3. Add the rule together with a test that reproduces the mistake: a mutation in `tests/test_rules.py`, or a case in `tests/test_engine.py` for a rule that fires through the stages. If the rule does not fire, it is not added.
4. Regenerate the table: `python tools/lt_check.py rules > RULES.md`.
5. A rule that blocks correct writing twice for the same cause gets fixed, not waived a third time. Both cases go into the tests as text that must pass.
6. A rule whose mistake can no longer occur is deleted with its test.

## 5. Changing or adding a task

A task is `specs/<task>/spec.json` (the inputs, the question types, the form) and `specs/<task>/guide.md` (the prose). Edit them, run `python tools/gen_skills.py`, and add one stamped example under `examples/<task>/`. CI fails when a generated skill differs from its spec.

## 6. What a report says about the gates

- The stamp line as the engine printed it: the task, `reviewed`, the review rounds, `skeleton_first`, the assumed inputs.
- How many waivers the document carries, and their reasons.
- Which findings were marked resolved without a change, and why.
- What is unverified.
