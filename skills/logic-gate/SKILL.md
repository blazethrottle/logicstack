---
name: logic-gate
description: "Reference for the logicstack engine and its gates: the stages of a job, the skeleton file format, the review, the stamp and the waivers. Use when you need the exact file format or a command, or to bring an existing document under the gate."
disable-model-invocation: true
---

# logic-gate

`<plugin>` is the folder two levels above this file. `ENGINE` means `python <plugin>/tools/logicstack.py`. The rules are in `<plugin>/RULES.md`.

A deliverable is done when `ENGINE verify <doc>` passes. Not before.

## Stages

Takeaway: each stage has one gate, and `ENGINE check <doc>` moves the job forward only when the gate passes.

| stage | you do | the gate |
|---|---|---|
| intake | `ENGINE answer <doc> <id> --source user\|document\|assumed --value "..."` for each input of the task | every required input is answered and has a source |
| skeleton | write `<name>.logic.json`; write no prose | the S rules, the task's fit, and the document is still empty |
| draft | write `<name>.md` from the skeleton | the D rules |
| review | get an independent review, `ENGINE review <doc>`, fix or resolve, `ENGINE stamp <doc>` | at least one review, no open finding, at most two rounds |
| stamped | report the stamp line | any edit voids the stamp; `ENGINE check <doc>` reopens the job |

`ENGINE next <doc>` prints what the current stage needs, with a skeleton template shaped for the task. `ENGINE status` lists the jobs under a folder. `ENGINE log` counts what they did. `ENGINE drop <doc>` abandons a job and removes its stamp: the files stay, the hooks stop asking for a stamp, and writing the document again inside a deliverables folder needs a new job.

## The files beside the document

Takeaway: the engine writes the job file; you write the other two.

| file | holds | written by |
|---|---|---|
| `report.job.json` | task, stage, intake answers, review rounds | the engine |
| `report.logic.json` | the reasoning skeleton, and the stamp | you; the engine adds the stamp |
| `report.findings.json` | the reviewer's JSON array | you, from the reviewer's output |

## The skeleton file

```json
{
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

`stance` is for a whether-question. `choice`, `options`, `criteria`, `matrix` and `because` are for the explain form. `method` is for a how-question. `slides` is for the `slides` task. A complete example for each task is in `<plugin>/examples/`.

## The review

Spawn the `logic-adversary` agent. Give it the document path and the skeleton path, and nothing else. Save its JSON array as `<name>.findings.json` and run `ENGINE review <doc>`. Findings without an exact quote from the document are dropped. For each finding that is kept: fix the document, or add `"resolved": "<reason>"` to the finding when you can show it is wrong. Never delete a finding.

The stamp records which text the review read:

- `reviewed: current` means nothing was edited after the last review.
- `reviewed: before-edit` means the document was edited after the last review. This is the normal case after fixing findings. Say so in your report.

A job takes at most two review rounds. A review of a text that keeps changing does not converge, so the engine refuses a third.

## An existing document

`ENGINE start <task> <doc> --adopt` opens a job for a document that already has text. The stamp then records `skeleton_first: false`.

## Waivers

An exception goes on the offending line with its reason: `<!-- lt-allow: D4 quoting the customer's wording -->`. A waiver without a reason fails. If you waive the same rule for the same cause a second time, stop and use `encode-the-lesson` on the rule.

## Without hooks

In Claude Code the plugin's hooks tell the agent about the engine when a session starts, refuse a write into a deliverables folder that has no job or whose job was dropped, run the document rules after every write, and block the end of the turn once while a job, a skeleton or a markdown file in a deliverables folder has no engine stamp (a job that waits for the person's answers before its document has text, or was dropped, does not block). A project names its deliverables folders in `.logicstack.json`: `{"deliverables": ["reports"]}`. The write hooks see only Write, Edit and MultiEdit: write the deliverable as the local file with those tools, and send a connector or an artifact only text the engine has stamped. In a harness without hooks nothing runs by itself: the engine still refuses out-of-order steps, and you run `ENGINE verify <doc>` as the last step and paste its output into your reply.
