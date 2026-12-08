---
name: decision-request
description: "Ask a person for a decision or an approval so that they can decide in one read: options, criteria with reasons, every option evaluated, a recommendation, the risk, and what happens if nothing is done. Use when you need a choice, a go/no-go, a sign-off or a prioritisation from someone."
---
<!-- Generated from specs/decision/ by tools/gen_skills.py. Edit the spec or guide.md there, then regenerate. -->

# Decision request

`<plugin>` is the folder two levels above this file. `ENGINE` below means `python <plugin>/tools/logicstack.py`.

## Start

1. Before you write anything, open a job: `ENGINE start decision <path/to/document.md>`. The document must have no text yet.
2. Confirm the purpose with the person through a card; nothing is written before that. Draft its four parts (why, for what, what to achieve, the end state) from the conversation, register them with `ENGINE purpose <doc>`, and ask the card that `ENGINE next <doc>` prints. The gates check whether the document serves that purpose; passing them is not the goal.
3. Do what `ENGINE next <doc>` says, then run `ENGINE check <doc>`. Repeat until the stamp. The engine refuses a step whose earlier step has not passed.
4. Report against the purpose: what the document now makes possible, and what still has to happen for the end state to be reached. Then the stamp line as the engine printed it, with the assumed inputs and anything unverified.

## What the engine asks for after the purpose

Takeaway: fill these from the conversation and the documents, and ask the person only for what is left.

| id | question | why it is needed |
|---|---|---|
| `decider` | Who makes this decision? | The criteria and the depth are set for that person. |
| `deadline` | By when is the decision needed, and what happens at that point? | It sets the cost of not deciding. |
| `constraints` | What is already fixed and cannot change (budget, people, dates, earlier decisions)? | An option that breaks a fixed constraint is not an option. |
| `options` | Which options are already on the table, including doing nothing? | The person may already hold a view. Every option they have in mind must be evaluated. |

This task answers a `whether` or `which` question, expects the response `decide`, and uses the `explain` form.

The reader should be able to say yes, no, or "use a different criterion" after one read, without asking you anything.

## Shape

Use the explain form: shared facts, then how you judge, then the judgment.

```text
Question:        the decision, as a question
Recommendation:  one sentence, with the criteria it rests on
I need:          your decision by <date or event>, and what I will do on each answer

## Where we are          facts the reader can verify
## Criteria and evaluation   Takeaway line, then the option x criterion table
## How to run it         who does what by when, for the recommended option

Risk / If we do nothing / Unverified
```

## What to do at each stage

1. **Skeleton.** The question type is `whether` or `which`. The response is `decide`. Separate facts from judgments. Facts go first and must be ones the reader will not dispute. If they might, the document will stall there: add the source.
2. **Skeleton.** Show every option in the matrix, including the ones you reject and doing nothing. The options the person named in the intake are all there.
3. **Draft.** Say what happens on each answer. "If yes, I start Monday and the first result is due on the 14th. If no, the current setup stays and the backlog grows by about 20 tickets a week."
4. **Draft.** State the risk of your own recommendation and the condition under which you would change it.

## What makes these fail

- Only the favoured option is evaluated. The reader cannot see why the others lost.
- The criteria appear nowhere, or appear without a reason.
- The cost of not deciding is missing, so the request looks optional.
- Two decisions in one request. Split them, and ask the one the other depends on first.
- The reader holds a different view and the request opens with the conclusion as if it were settled. In that case keep the structure but present the facts and criteria before the recommendation, after stating the question and what you need.
