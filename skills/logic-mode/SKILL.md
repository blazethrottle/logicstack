---
name: logic-mode
description: "Router for any work a person will read and act on: a report, a plan, a decision request, an analysis, research notes, a slide storyline. Frames the question, builds a reasoning skeleton, writes from it and passes the gate. Use for /logic-mode or when asked to write, summarize, analyze, plan or recommend."
---

# logic-mode

`<plugin>` is the folder two levels above this file. Other skills live at `<plugin>/skills/<name>/SKILL.md`. The checker is `python <plugin>/tools/lt_check.py`.

## Non-negotiables

- The first thing you produce is the question, not prose. Restate what was asked as one or two questions and say what you want the reader to do with the answer.
- A deliverable is a document with a skeleton beside it (`<name>.logic.json`) and a valid stamp. Anything else is a draft, and you call it a draft.
- You do not review your own reasoning. The `logic-adversary` agent does, with nothing but the document and the skeleton.
- When a gate fails, fix the document. Do not weaken the skeleton to match weak prose.
- When you could not pass a gate, say which one and why. Never report a draft as done.

## Route

Takeaway: every route ends in `logic-gate`.

| The work | Read these skills, in order |
|---|---|
| Any deliverable, first step | `frame-the-question` |
| Material to organise (notes, data, sources, a long brief) | `split-and-group`, then `so-what-check` |
| A choice or a recommendation | `set-criteria`, then `decision-request` |
| A status, a result, a summary of work done | `write-report` |
| A market, a competitor set, a business situation | `market-analysis` |
| Slides | `slide-storyline` |
| Before handing anything over | `logic-gate` |
| The same correction arrives a second time | `encode-the-lesson` |

## Small work

A one-line answer, a typo fix or a lookup needs no skeleton. Check one thing: did you answer the question that was asked.

## Reply

Open with the question and the conclusion. Then say which gates ran and which did not. List what is unverified.
