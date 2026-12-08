---
name: logic-mode
description: "Router for any work a person will read and act on: a report, a decision request, a strategy, a plan, a market analysis, research, a slide deck. Opens a job in the logicstack engine, which asks for the missing inputs, checks the reasoning skeleton and the document, and stamps the result. Use for /logic-mode or when asked to write, summarize, analyze, plan, research or recommend."
---

# logic-mode

`<plugin>` is the folder two levels above this file. `ENGINE` below means `python <plugin>/tools/logicstack.py`.

## Non-negotiables

- Work starts by confirming the purpose with the person through a card; nothing is written before that. Draft its four parts (why, for what, what to achieve, the end state) from the conversation, register them with `ENGINE purpose <doc>`, and ask the card that `ENGINE next <doc>` prints. The gates check whether the document serves that purpose; passing them is not the goal.
- Do not start writing. Open a job, and let the engine say what comes next: `ENGINE next <doc>`, then `ENGINE check <doc>`, until the stamp.
- The engine holds the order of the stages: intake, skeleton, draft, review, stamped. It refuses a step whose earlier step has not passed. When it refuses, do what its message says. Do not work around it.
- Ask the person only for the inputs you cannot fill from the conversation or a document. Ask once, in one message, in their language. Record a guess for an input as `assumed`. The purpose is never assumed.
- You do not review your own reasoning. The `logic-adversary` agent does, with nothing but the document and the skeleton.
- When a gate fails, fix the document. Do not weaken the skeleton to match weak prose.
- A document without a stamp is a draft, and you call it a draft.

## Pick the task

Takeaway: one task per deliverable. `ENGINE tasks` prints this list from the specs.

| The person wants | Task | Start it with |
|---|---|---|
| a status, a result, a summary of work done | `report` | `ENGINE start report <doc.md>` |
| a choice, a go/no-go, an approval | `decision` | `ENGINE start decision <doc.md>` |
| a direction, priorities, what to focus on | `strategy` | `ENGINE start strategy <doc.md>` |
| how a piece of work will be done | `plan` | `ENGINE start plan <doc.md>` |
| a market, competitors, a business situation | `market-analysis` | `ENGINE start market-analysis <doc.md>` |
| what the sources say about a question | `research` | `ENGINE start research <doc.md>` |
| a deck or a presentation | `slides` | `ENGINE start slides <doc.md>` |

A request that holds a direction and its execution is two deliverables: `strategy` or `decision` first, then `plan`.

## Small work

A one-line answer, a typo fix, a lookup or a reply that stays in the chat needs no job. Check one thing: did you answer the question that was asked.

## Reply

Open with the question and the conclusion. Say against the confirmed purpose what the document now makes possible, and what still has to happen for the end state to be reached. Then paste the stamp line the engine printed: the task, `reviewed`, the review rounds, `skeleton_first`, the assumed inputs. List what is unverified. If a gate did not pass, say which one and why.

## The same correction arrives a second time

Use `encode-the-lesson`: turn it into a rule that fails, with a test that proves it fires.
