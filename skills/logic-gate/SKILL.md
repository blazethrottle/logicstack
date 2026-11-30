---
name: logic-gate
description: "Pass a document through the logicstack gates before a person reads it: skeleton check, document check, independent adversarial review, stamp. Use before handing over any report, plan, analysis or decision request. A deliverable without a valid stamp is a draft."
---

# logic-gate

`<plugin>` is the folder two levels above this file. `CHECK` below means `python <plugin>/tools/lt_check.py`.

A deliverable is done when `CHECK verify <doc>` passes. Not before.

## The skeleton file

Beside `report.md` lives `report.logic.json`. It is the reasoning, without the prose.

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
                        {"text": "…", "kind": "judgment", "criterion": "…"}]}],
  "risks": ["…"], "if_not": "what happens if nothing is done",
  "unverified": ["…"],
  "shared_context": ["conventions the reader already knows"]
}
```

`stance` is for a whether-question, `choice` / `options` / `criteria` / `matrix` / `because` for the explain form. A complete example is in `<plugin>/examples/`.

## Gates

1. **Skeleton.** Write the skeleton. Run `CHECK skeleton <name>.logic.json`. Fix until it passes. Write no prose yet.
2. **Document.** Write from the skeleton: the conclusion sentence in the first lines, one heading per group, a takeaway line above each table. Run `CHECK doc <name>.md`. Each failure names the line and the fix.
3. **Independent review.** Spawn the `logic-adversary` agent. Give it the two paths and nothing else. Save its JSON as `<name>.findings.json`. Run `CHECK findings <name>.findings.json --doc <name>.md`. Findings without an exact quote are dropped.
4. **Resolve.** For each surviving finding: fix the document, or add `"resolved": "<reason>"` to the finding when you can show it is wrong. Never delete a finding.
5. **Stamp.** `CHECK stamp <name>.md --findings <name>.findings.json`. The stamp records a hash. Any later edit to the document or skeleton invalidates it.
6. **Report.** Say which gates ran. `reviewed: false` on a stamp means gate 3 was skipped. Say so in plain words.

## Waivers

An exception goes on the offending line with its reason: `<!-- lt-allow: D4 quoting the customer's wording -->`. A waiver without a reason fails. If you waive the same rule for the same cause a second time, stop and use `encode-the-lesson` on the rule.

## Without hooks

In Claude Code the plugin's hooks run gate 2 after every write and block the end of the turn while a deliverable has no valid stamp. In a harness without hooks nothing runs by itself, so run `CHECK verify` yourself as the last step and paste its output into your reply.
