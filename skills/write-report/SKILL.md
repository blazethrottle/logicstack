---
name: write-report
description: "Write a report a busy reader can act on: status updates, results of finished work, incident summaries, weekly reviews. Answer first, grounds in a few non-overlapping groups, no work log. Use when asked to report, summarise, update or write up."
---
<!-- Generated from specs/report/ by tools/gen_skills.py. Edit the spec or guide.md there, then regenerate. -->

# Write a report

`<plugin>` is the folder two levels above this file. `ENGINE` below means `python <plugin>/tools/logicstack.py`.

## Start

1. Before you write anything, open a job: `ENGINE start report <path/to/document.md>`. The document must have no text yet.
2. Confirm the purpose with the person through a card; nothing is written before that. Draft its four parts (why, for what, what to achieve, the end state) from the conversation, register them with `ENGINE purpose <doc>`, and ask the card that `ENGINE next <doc>` prints. The gates check whether the document serves that purpose; passing them is not the goal.
3. Do what `ENGINE next <doc>` says, then run `ENGINE check <doc>`. Repeat until the stamp. The engine refuses a step whose earlier step has not passed.
4. Report against the purpose: what the document now makes possible, and what still has to happen for the end state to be reached. Then the stamp line as the engine printed it, with the assumed inputs and anything unverified.

## What the engine asks for after the purpose

Takeaway: fill these from the conversation and the documents, and ask the person only for what is left.

| id | question | why it is needed |
|---|---|---|
| `reader` | Who reads this, and what will they do after reading it? | The depth and the grouping follow the reader's next step. |
| `question` | What does the reader want to know? Say it as one question. | A report that answers a question nobody asked gets sent back. |
| `scope` | Which period, project or part of the business does it cover? | The whole must be named before it can be split without gaps. |
| `sources` | Where are the facts: which files, data, logs or people? | Every fact in the report carries its source. |

This task answers a `status` or `what` question, expects the response `understand` or `feedback` or `act`, and uses the `parallel` form.

A report answers a question about how things stand. It is not a record of what you did.

## Shape

Use the parallel form: one conclusion, 2 to 5 groups of grounds side by side.

```text
Question:    what was asked, as a question
Conclusion:  the answer, one sentence
I need:      nothing / your view on X / a decision on Y

## <group 1 title>
## <group 2 title>
## <group 3 title>

Risks / Unverified
```

## What to do at each stage

1. **Skeleton.** A report's question is `status` or `what`. If the honest answer is a recommendation, the reader asked a `whether` or `which` question: start the `decision` task instead.
2. **Skeleton.** Collect what you know and group it on a basis that matches how the reader will use it: by decision, by owner, by a part of the business the reader recognises. Not by the order you worked in and not by your own file or task structure.
3. **Skeleton.** Summarise each group, then all groups together. The combined line is your conclusion.
4. **Draft.** Set the depth by the reader's next "why?". Stop one level below the last question they would ask. Everything deeper goes in an appendix or stays out.

## Rules that the gate checks

- The conclusion sentence sits in the first lines.
- A change comes with its number: "build time fell from 4 min 10 s to 1 min 30 s (median of 3 runs)", not "build time improved".
- A condition is observable: "roll back if the error rate doubles", not "roll back if needed".
- No chronological narration. "First I… then I…" is a work log.
- A table has a takeaway line above it.

## Rules that only you can check

- Each ground is a fact or a judgment, and the reader can tell which.
- What you could not verify is listed, not smoothed over.
- If the work found a problem outside the question, it appears as a separate, clearly labelled proposal after the answer.
