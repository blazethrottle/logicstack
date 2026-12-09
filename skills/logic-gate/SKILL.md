---
name: logic-gate
description: "Reference for the logicstack engine and its gates: the stages of a job, the skeleton file format, the review, the stamp and the waivers. Use when you need the exact file format or a command, or to bring an existing document under the gate."
disable-model-invocation: true
---

# logic-gate

`<plugin>` is the folder two levels above this file. `ENGINE` means `python <plugin>/tools/logicstack.py`. The rules are in `<plugin>/RULES.md`.

A deliverable is done when `ENGINE verify <doc>` passes. Not before.

## The purpose comes first

Every job is driven by its purpose, in four parts: `why` (why this work is being done), `for` (whom or what it serves), `achieve` (what the person wants to achieve through it) and `state` (the end state, observable: someone could look and say yes or no). Draft them from the conversation and register them: `ENGINE purpose <doc> --why="..." --for="..." --achieve="..." --state="..."`. Each part needs real text, and `state` may not use a vague term. A proposal is not a confirmation.

`ENGINE next <doc>` then prints the card. Ask it with AskUserQuestion or AskQuestion, as it is: the header `purpose`, the four parts word for word, and the two labels (`맞다` / `다르다` for a Korean proposal, `Correct` / `Not quite` otherwise). Only a person channel confirms the purpose: the card-answer hook, the prompt hook, when the person's next chat message says the confirm label (their own words count: `맞아`, `맞습니다`, `yes`; a yes that changes something is a correction), the person running `ENGINE confirm-purpose <doc>` in an interactive terminal, or an unattended `ENGINE adopt-purpose <doc> --from <work.json> --unattended` when the work definition already holds that purpose. A non-interactive agent command cannot confirm. Any other answer is kept as a correction: register a new proposal that takes it in, and ask again. A card that does not show the registered parts confirms nothing, and with two jobs waiting for a confirmation nothing is recorded: ask about one job at a time.

Until the purpose is confirmed, `ENGINE answer` is refused and nothing is written. Registering a new proposal later clears the confirmation and moves the job back to intake. The gates check whether the document serves the purpose; passing them is not the goal.

## Stages

Takeaway: each stage has one gate, and `ENGINE check <doc>` moves the job forward only when the gate passes.

| stage | you do | the gate |
|---|---|---|
| intake | register the purpose and ask its card; then `ENGINE answer <doc> <id> --source user\|document\|assumed --value="..."` for each input of the task, except a deck's `exposure` and `hidden`, which only the person answers on a card | the person confirmed the purpose (O2); every required input is answered and has a source |
| skeleton | write `<name>.logic.json` with the confirmed purpose; write no prose | the S rules, the purpose word for word (S15), the task's fit, and the document is still empty |
| draft | write `<name>.fragments.json` and run `ENGINE assemble <doc>`, or write `<name>.md` from the skeleton by hand | the D rules |
| review | get an independent review, `ENGINE review <doc>`, fix or resolve, `ENGINE stamp <doc>` | a review recorded in this job, no open finding, at most two rounds (three for a deck for people outside) for the document across all its jobs |
| stamped | report against the purpose: what the document now makes possible, what still has to happen for the end state; then the stamp line | any edit to the document, the skeleton or the stamp voids it; `ENGINE check <doc>` reopens the job |

`ENGINE next <doc>` prints what the current stage needs, with a skeleton template shaped for the task. `ENGINE tasks` lists the tasks. `ENGINE status` lists the jobs under a folder. `ENGINE log` counts what they did. `ENGINE confirm-purpose <doc>` lets the person confirm in an interactive terminal. `ENGINE adopt-purpose <doc> --from <work.json> --unattended` adopts a matching approved work definition (unattended only). `ENGINE drop <doc>` abandons a job and removes its stamp: the files stay, the hooks stop asking for a stamp, the review rounds it used still count, and writing the document again inside a deliverables folder needs a new job. `ENGINE migrate <doc>` rewrites, once, a stamp from an earlier engine version that `ENGINE verify` refuses as old. `ENGINE shown <doc>` prints only the words the audience of a deck for people outside will see: the reviewer reads it first. `ENGINE assemble <doc>` writes the document of a markdown task from its skeleton and `<name>.fragments.json` (a title, the ask, one takeaway sentence per group, and where the evaluation and the steps go) in one fixed layout, then runs check. It refuses to overwrite text it did not write, and the stamp records `assembled: true` only when assembling again gives the stamped text. `ENGINE build <doc> <file.pptx> [--pictures <folder>]` assembles the slide file of a stamped deck from its stamp in one fixed layout, with a picture n.png or n.jpg from the folder on slide n, then runs the deck check on it. `ENGINE deck <doc> <file.pptx>` checks the slide file of a stamped deck: for a deck for people outside it fails unless the file shows only the stamped shown layer and has no speaker notes. `ENGINE pages <file.pptx>` prints the text of a .pptx page by page, or says why it cannot: the reviewer reads a .pptx source deck with it.

## The files beside the document

Takeaway: the engine writes the job file; you write the other two.

| file | holds | written by |
|---|---|---|
| `report.job.json` | task, stage, the purpose (proposal, confirmation, corrections), intake answers, each review round with the findings it kept, and the text the review was handed out for | the engine and, for the purpose confirmation, the card-answer hook |
| `report.logic.json` | the reasoning skeleton, and the stamp | you; the engine adds the stamp |
| `report.findings.json` | the reviewer's JSON array, and your `resolved` reasons | you, from the reviewer's output |

## The skeleton file

```json
{
  "purpose": {"why": "…", "for": "…", "achieve": "…", "state": "…"},
  "questions": [{"text": "…?", "type": "status|whether|which|how|what"}],
  "expected_response": "understand|feedback|decide|act",
  "form": "parallel|explain",
  "conclusion": {"text": "one sentence", "stance": "yes|no", "choice": "option id", "because": ["criterion id"]},
  "options":  [{"id": "a", "name": "…"}],
  "criteria": [{"id": "c1", "name": "…", "why": "…"}],
  "matrix":   {"a": {"c1": "…"}},
  "groups": [{"title": "…", "basis": "what this split is based on",
              "items": [{"text": "…", "kind": "fact", "source": "…"},
                        {"text": "…", "kind": "judgment", "criterion": "…"},
                        {"text": "…", "kind": "unknown", "find": "how it could be found out"}]}],
  "method": [{"who": "…", "what": "…", "by": "…"}],
  "slides": [{"title": "…", "proves": "a group title", "evidence": "…", "source": "…"}],
  "risks": ["…"], "if_not": "what happens if nothing is done",
  "unverified": ["…"],
  "shared_context": ["conventions the reader already knows"]
}
```

A deck that people outside will see (the person picked External or 외부 on the exposure card) uses another slide shape and adds keys: `"exposure": "external"`, `"hidden": ["<the person's hidden answer and the goal, word for word>", {"literal": "…"}]`, `"names": ["…"]`, `"slides": [{"point": "the claim, hidden", "proves": "…", "evidence": "…", "source": "…", "from": [3], "shown": {"headline": "…", "body": ["…"]}}]`, `"source_slides": 5 or null`, `"source_file": "…"`, `"footer": "…"`. `from` is `"new"` for content the source deck lacks; such a slide goes in only when the person approves it on the added card `ENGINE next` prints. `shown` is every word the audience sees; rules E2 to E8 check the two layers and the storyline, and `ENGINE deck` checks the slide file (E9). See the slides task guide.

`purpose` is the purpose the person confirmed, word for word: the template `ENGINE next <doc>` prints has it filled in. `stance` is for a whether-question. `choice`, `options`, `criteria`, `matrix` and `because` are for the explain form. `method` is for a how-question. `slides` is for the `slides` task. A complete example for each task is in `<plugin>/examples/`.

## The review

Spawn the `logic-adversary` agent. Give it the document path and the skeleton path, and, for a deck for people outside, the commands and the source deck the review task `ENGINE next` prints; nothing from the conversation. Save its JSON array as `<name>.findings.json` and run `ENGINE review <doc>`. Findings without an exact quote from the document are dropped, and so is a `missing` finding whose `purpose_part` does not quote words of the confirmed purpose's `achieve` or `state` part that cannot be reached without what it asks to add (F4). For a deck for people outside, also give the reviewer `ENGINE shown <doc>`: it reads the shown copy first and opens its array with `{"rule": "inferred", "wants": "…", "plans": "…"}`, or `ENGINE review` refuses it (F5). The review counts for the text the engine handed it out for: if you edit the document or the skeleton before `ENGINE review`, the engine refuses the findings, and you get a fresh review of the current text or run `ENGINE next` again.

The job keeps every finding a review kept. For each one: fix the document so the quoted words are gone, or add `"resolved": "<what you changed, or why it is wrong>"` to it in the findings file. The reason needs at least two words or 10 letters: `true`, an empty string, `"x"`, `"ok"` or `"n/a"` is not a reason. Deleting a finding or the file closes nothing, and neither does editing the job file: `ENGINE stamp` and `ENGINE verify` check the job's review records against the reviews the event log recorded. On a deck for people outside, an `exposed` finding whose quote is still on a shown line is the exception: a `resolved` reason does not close it (F7). Change the line, or ask the person the exposed card `ENGINE next` prints; only the keep label, recorded by the card-answer hook, keeps the line, and the stamp (`exposed_kept`), `ENGINE verify` and `ENGINE next` name each kept line for your report.

The stamp records which text the review read:

- `reviewed: current` means neither the document nor the skeleton changed after the last review.
- `reviewed: before-edit` means one of them changed after the last review. This is the normal case after fixing findings. Say so in your report. For a deck for people outside it covers hidden-layer and storyline edits and deleted shown lines only: shown copy no review read is refused (F6), and `ENGINE next` hands out a later review round that reads `ENGINE shown <doc>` and `ENGINE shown <doc> --hidden`; for the slides whose shown copy changed since the last review it also gets the source deck (with `ENGINE pages` for a .pptx) and the confirmed purpose, and reports `unsourced` and `off-stage` on them.

A document takes at most two review rounds (three for a deck for people outside), counted across all its jobs in the project's event log: dropping or restarting a job does not reset them while that log is kept. A review of a text that keeps changing does not converge, so the engine refuses a round beyond the limit: a third, or a fourth for a deck for people outside. A job with no review of its own cannot be stamped, so a document whose two rounds an earlier job used stays a draft. When the person confirms a new purpose, the reviews made before it no longer count toward the stamp or the limit of this job, so the new purpose gets its own review.

## An existing document

`ENGINE start <task> <doc> --adopt` opens a job for a document that already has text; without text, `--adopt` is refused. The stamp then records `skeleton_first: false`. It records the same when text appeared before the skeleton passed, or when an earlier job for the document had text.

A stamp written by `lt_check.py stamp` is not an engine stamp: no job, intake or review is behind it, and `ENGINE verify` refuses it. Bring the document under the engine with `--adopt`.

## Waivers

An exception goes on the offending line with its reason: `<!-- lt-allow: D4 quoting the customer's wording -->`. A waiver without a reason fails. If you waive the same rule for the same cause a second time, stop and use `encode-the-lesson` on the rule.

## Without hooks

In Claude Code the plugin's hooks tell the agent about the engine when a session starts, record the person's answer to the purpose card, refuse a write into a deliverables folder that has no job, whose job was dropped or whose purpose is not confirmed, run the document rules after every write, and block the end of the turn once while a job, a skeleton or a markdown file in a deliverables folder has no engine stamp (a job that waits for the person's purpose confirmation or answers before its document has text, or was dropped, does not block). A project names its deliverables folders in `.logicstack.json`: `{"deliverables": ["reports"]}`. The write hooks see only Write, Edit and MultiEdit: write the deliverable as the local file with those tools, and send a connector or an artifact only text the engine has stamped.

Wire other harnesses with `python <plugin>/tools/install_harness.py` so a person channel can confirm the purpose (card, prompt, tty or work-definition). Without a person channel no job passes intake. `python <plugin>/tools/lt_check.py` still checks a skeleton and a document.
