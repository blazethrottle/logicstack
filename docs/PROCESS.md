# The quality process

A deliverable is done when `logicstack.py verify` passes: the document carries an engine stamp that matches the current document, skeleton and claims, and its job, when the job file is there, is in stage stamped, holds the purpose the person confirmed on a card, and agrees with the event log. Section 2 ends with what the stamp does not prove. Until then it is a draft and is called a draft.

`ENGINE` below means `python tools/logicstack.py`.

## 1. The purpose comes first

Takeaway: every job is driven by its purpose, the person confirms it on a card before anything else, and the gates check whether the document serves it.

An agent that takes "finish the document" as its goal treats the gates as obstacles. So no job passes intake until the person has confirmed its purpose, in four parts:

| part | what it says |
|---|---|
| `why` | why this work is being done |
| `for` | what it is done for: whom or what it serves |
| `achieve` | what the person wants to achieve through it |
| `state` | the state that must be reached, observable: someone could look and say yes or no |

The purpose is never left blank and never guessed. The agent drafts the four parts from the conversation and registers them as a proposal with `ENGINE purpose <doc> --why="..." --for="..." --achieve="..." --state="..."`. Each part needs real text (at least two words or 10 letters), and `state` may not use a vague term the D3 rule knows. A proposal is not a confirmation. `ENGINE next <doc>` then prints the card to ask: the header `purpose`, a question that shows the four parts word for word and asks whether this is the purpose of the request, and two options, `맞다` / `다르다` when the proposal is in Korean and `Correct` / `Not quite` otherwise.

Only the person confirms, by answering that card in Claude Code (`AskUserQuestion`), and only the card-answer hook records it. No engine command confirms a purpose. The hook compares the question with the registered proposal after collapsing whitespace:

- the confirm label (either language), on a card that shows the registered proposal: the proposal becomes the confirmed purpose, stored with the time and `by: "card"`;
- a card that does not show the registered proposal: nothing is recorded, and the hook says the card must show it;
- a card that shows the registered proposal under another header (`Purpose`, ` purpose ` or `목적`): nothing is recorded, and the hook says the header must be exactly `purpose`;
- any other answer (the not-quite label, or text the person typed): stored as a correction, the proposal is cleared, and the agent registers a new proposal that takes the correction in and asks again;
- more than one open job with an unconfirmed proposal: nothing is recorded; ask about one job at a time.

Until the purpose is confirmed, in a job that is not stamped (for a stamp migrated from the older format, see section 2), `next` shows only this step, `check` fails O2 in every stage (also when there is no skeleton yet), `verify` names the purpose card as the next step, `answer` is refused, the card-answer hook records no other input for the job, and the write hook refuses the document. Registering a proposal on a job that is past intake, or whose purpose is confirmed, clears the confirmation and moves the job back to intake: everything after intake was built for the old purpose. A document that already has text then meets O1 again at the skeleton stage: move the text away, pass the skeleton for the new purpose, and write again. The reviews recorded before the person confirms the new purpose stay in the job file and the log, but they checked the text against the old purpose, so they no longer back a stamp: `stamp` (F1) and `verify` (G1) need a review recorded since that confirmation, `next` at the review stage asks for a new one, and the two-round limit does not count this job's rounds from before it.

### Where the purpose is kept

- The job file holds a `purpose` object: `proposal` (the four parts and the time it was registered, or null), `confirmed` (the four parts, the time, `by: "card"` and `reviews_before`, the number of review records the job held when the person confirmed it, or null). When the log holds a `start` for the document, the reviews it logged since that start before the last `purpose-confirmed` are counted too, and the larger count holds, so that editing the job file alone does not bring an earlier purpose's reviews back, and `corrections` (each `{text, at}`). A job file without it, written by an earlier engine, has no purpose.
- The skeleton holds a top-level `purpose` object with the four parts, equal to the confirmed purpose (whitespace collapsed). The template `next` prints has it filled in. The writer and the reviewer receive only the skeleton and the document, so this puts the purpose in front of both, and inside the stamp's hash.
- The stamp holds `purpose: "card"` and `purpose_confirmed: <time>`. `migrate` marks a stamp it carries over from the older format `purpose: "none (migrated)"`.
- The event log holds `purpose-proposed` (with `reset: true` when it moved the job back to intake), `purpose-confirmed` (with a short hash of the four parts) and `purpose-corrected`. `stamp` and `verify` refuse a confirmed purpose that does not match the last `purpose-confirmed` event since the job started.

Without Claude Code hooks there is no card answer to record, so a purpose cannot be confirmed and a job cannot pass intake: other harnesses cannot run a job through the engine. There is no fallback.

## 2. The path of one deliverable

Takeaway: a job moves one stage at a time, and only `ENGINE check` moves it.

| stage | the agent does | the gate passes when | if it fails |
|---|---|---|---|
| intake | `ENGINE start <task> <doc>` while the document has no text (`--adopt` for one that has), `ENGINE purpose` and the purpose card, then `ENGINE answer` for each input | the person confirmed the purpose on the card (O2), and every required input has a value and a source (S13) | register a proposal and ask its card; fill an input from the conversation or a document, or ask the person |
| skeleton | writes `<name>.logic.json`, starting from the template `next` prints | no S rule fails, the purpose is the confirmed one word for word (S15), the question fits the task (T1), and the document is still empty unless the job adopted it (O1) | write no prose; settle the question, conclusion and criteria |
| draft | writes `<name>.md` from the skeleton | no D rule fails | fix the line named in the failure; a justified exception gets a waiver with a reason on that line |
| review | gets an independent review, runs `ENGINE review`, fixes or resolves, runs `ENGINE stamp` | this job recorded a review since the person confirmed its current purpose, no finding is open, at most two rounds per document across all its jobs, not counting this job's rounds from before its current purpose (F1, F3) | fix each finding, or add a `resolved` reason in words; deleting a finding closes nothing |
| stamped | reports against the purpose (what the document now makes possible, what still has to happen for the end state), then the stamp line | `ENGINE verify` matches the current files and claims, and the job holds the purpose the person confirmed (G1) | after an edit, `ENGINE check` reopens the job at review |

`ENGINE drop <doc>` abandons a job in any stage and removes its stamp. The files stay as a draft, and the review rounds the job used still count.

The author never performs the review. The reviewer receives the document and the skeleton and nothing else: no chat, no notes, no explanation of intent. When the engine hands out the review task (on entering the review stage, or on `ENGINE next`), it records the fingerprint of the document and the skeleton. `ENGINE review` refuses findings once either file has changed since: get a fresh review of the current text, or run `ENGINE next` again. The job keeps every finding a review kept. A finding closes only when its quoted words are gone from the document or it carries a `resolved` reason in the findings file: at least two words or 10 letters, such as what changed or why the finding is wrong. `true`, an empty string, `"x"`, `"ok"` or `"n/a"` is not a reason.

The stamp is stored in the skeleton file and says what it can prove:

- `reviewed: current` or `before-edit`: whether the document or the skeleton changed after the last review (F2).
- `review_rounds`: the review rounds this document has had, across all its jobs.
- `skeleton_first: true` or `false`: true only when the skeleton passed before the document had text. It is false for an adopted document, when text appeared before the skeleton passed, and when an earlier job for the same document had text.
- `assumed_inputs`: the inputs the agent guessed. Treat them as unverified.
- `purpose: "card"` and `purpose_confirmed`: the person confirmed the purpose on a card, and when. The skeleton the hash covers carries that purpose.
- `format: 2` and `engine: true`. The hash covers the document, the skeleton and every field of the stamp, so editing a claim voids it.

The job file and the event log are checked against each other. Each `ENGINE review` logs how many findings it kept and a short hash of them. `ENGINE stamp` (F1) and `ENGINE verify` (G1) refuse when the job's review records do not match the reviews logged for the document since its last `start`, in number, kept count or hash. `verify` also refuses a stamped job with no review record, or none recorded since the person confirmed its current purpose, with inputs that fail intake, or without the purpose the person confirmed (a confirmed purpose in the job, the stamp's `purpose: "card"` and its time, the same purpose in the skeleton, and a matching `purpose-confirmed` event), unless the stamp says `migrated: true`. `check` reopens such a job, and the Stop hook reports it. When the log holds no `start` for the document (a fresh clone, a deleted log), there is nothing to compare, and the job file is checked alone.

A document stamped by the previous engine version needs `ENGINE migrate <doc>` once: its stamp has no `format` field, and `verify` refuses it. `migrate` rewrites the stamp, marks it `migrated: true` and `purpose: "none (migrated)"` (no person confirmed a purpose for it) and logs the change. `ENGINE next` on such a job says it is stamped and that a purpose must be confirmed only before the next edit, because registering one removes the stamp. It does so only when the old stamp still matches the files, its claims match the job file, the job is stamped with a review record and inputs that pass intake, and the event log holds an ok `stamp` event for the document after its last `start`. Otherwise it refuses and says to start again with `ENGINE start <task> <doc> --adopt`.

### What the stamp does not prove

- That a reviewer ran. Nothing attests the reviewer's run: an agent could write an empty review itself.
- That the person read the purpose card. The hook checks that the card showed the registered purpose word for word and that the answer was the confirm label.
- That the person, and not the agent, answered the card. The hook reads what it is given: an agent that can run commands can pipe a made-up card answer into `hooks/gate.py card-answer` itself, and the log then shows a confirmation like any other.
- That the confirmed purpose matches the log when the log holds no `start` for the document (a fresh clone, a deleted log): then the job file is checked alone.
- That nobody edited the files. The job file, the findings file and the event log are plain files that an agent with file access can edit. The cross-checks raise the cost of a false stamp from one edited file to two forged ones; they do not make it impossible.
- That the engine computed the hash. The hash has no secret key, so anyone can recompute it.
- That the review count is complete. Renaming the document or deleting the event log (it is not committed) starts a new history: the two-round limit and the cross-checks start again.
- That a copy sent elsewhere is the stamped text. A write through a connector or an artifact leaves no local file, and no hook sees it.
- That a change claim carries an amount. D4 accepts any number, so a date or a year ("in 2024", "by 6 May") passes it.

`python tools/lt_check.py stamp <doc>` writes a standalone stamp (`engine: false`) for a harness that cannot run the engine. It records only that the S and D rules passed. `lt_check.py verify` accepts it and says it is not an engine stamp; `logicstack.py verify`, the `Stop` hook and the CI recipe below refuse it. To bring such a document under the engine: `ENGINE start <task> <doc> --adopt`.

## 3. Where it is enforced

Takeaway: the further down the table, the harder to skip.

| point | what enforces it | can it be skipped |
|---|---|---|
| deciding to open a job | the session-start note and the skill descriptions | yes, both are text |
| the purpose | only the Claude Code card-answer hook records the person's confirmation; the engine refuses intake without it (O2) and a skeleton whose purpose differs (S15) | not through the engine; in a harness without the hook no job passes intake |
| the order of the steps | the engine refuses a command the current stage does not accept | not through the engine; an agent that never opens a job is not in it |
| before a write | Claude Code `PreToolUse` hook refuses a `Write`, `Edit` or `MultiEdit` of a markdown file in a deliverables folder that has no job, whose job was dropped, or whose skeleton has not passed | yes: outside the folders named in `.logicstack.json`, and by any other tool (a shell command, a connector, an artifact), which the hook never sees |
| right after a write | Claude Code `PostToolUse` hook runs the document rules after a `Write`, `Edit` or `MultiEdit` of a document that has a skeleton | yes: by having no skeleton, or by writing with another tool |
| at the end of a turn | Claude Code `Stop` hook, inside a project (the nearest folder with `.logicstack.json` or `.git`), blocks once while a job has no stamp (unless it waits in intake, for its purpose confirmation or its inputs, with no text yet, or was dropped), a skeleton has no valid engine stamp, or a markdown file in a deliverables folder has none, whatever wrote it | it blocks once, then shows the list to the person and lets the turn end, so a session cannot be trapped; it does not block while a subagent runs in the background; a document outside the deliverables folders with no job and no skeleton is not seen, nor is a copy sent to a connector, nor anything when the working directory is in no project |
| on commit or merge | `ENGINE verify` in pre-commit or CI, which accepts only an engine stamp | not without changing the repository's settings |
| the rules themselves | CI: every rule has a proving test, `RULES.md` matches the code, the skills match the specs | no |

Harnesses without Claude Code hooks cannot confirm a purpose, so they cannot run a job through the engine; they can still run `lt_check.py` on a skeleton and a document, and the last two rows.

To require the gate in your own repository, add a CI step:

```text
for f in reports/*.md; do python path/to/logicstack/tools/logicstack.py verify "$f" || exit 1; done
```

## 4. Measuring

`ENGINE log <folder>` reads the event log the engine keeps in `<project>/.logicstack/log.jsonl` and prints, each with its denominator: jobs started (one per document; a restarted job counts once), jobs stamped, dropped and still open, jobs waiting for a purpose confirmation, the purpose corrections the person made out of the purpose cards answered, intake answers by source, reviews, and gate failures by rule. The engine also counts each document's review rounds from this log, so keep it.

The log holds only jobs. A request that never opened a job is not in it. To know how often the agent opens a job when it should, count the requests from the conversation history and compare.

## 5. Changing a rule

1. A correction given twice for the same kind of mistake becomes a rule candidate. Once is a fix.
2. Try the highest level first: can the engine's stages or the skeleton make the mistake impossible? Can a lint rule find it in the text? Does it need the reviewer's understanding? Only if none of these work does it become a line in a guide.
3. Add the rule together with a test that reproduces the mistake: a mutation in `tests/test_rules.py`, or a case in `tests/test_engine.py` for a rule that fires through the stages. If the rule does not fire, it is not added.
4. Regenerate the table: `python tools/lt_check.py rules > RULES.md`.
5. A rule that blocks correct writing twice for the same cause gets fixed, not waived a third time. Both cases go into the tests as text that must pass.
6. A rule whose mistake can no longer occur is deleted with its test.

## 6. Changing or adding a task

A task is `specs/<task>/spec.json` (the inputs, the question types, the form) and `specs/<task>/guide.md` (the prose). Edit them, run `python tools/gen_skills.py`, and add one stamped example under `examples/<task>/`. CI fails when a generated skill differs from its spec.

## 7. What a report says about the gates

- Against the confirmed purpose: what the document now makes possible, and what still has to happen for the end state to be reached.
- The stamp line as the engine printed it: the task, `reviewed`, the review rounds, `skeleton_first`, the assumed inputs, `purpose=card`.
- How many waivers the document carries, and their reasons.
- Which findings were marked resolved without a change, and why.
- What is unverified.
