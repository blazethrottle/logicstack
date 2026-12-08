---
name: strategy
description: "Set a strategy or a direction: where to focus, what to stop, which path to take toward a goal. Lays out the situation without gaps, puts every direction on the table, judges them on stated criteria and says what will not be done. Use when asked for a strategy, a direction, positioning, priorities for a period, or 'what should we focus on'."
---
<!-- Generated from specs/strategy/ by tools/gen_skills.py. Edit the spec or guide.md there, then regenerate. -->

# Strategy

`<plugin>` is the folder two levels above this file. `ENGINE` below means `python <plugin>/tools/logicstack.py`.

## Start

1. Before you write anything, open a job: `ENGINE start strategy <path/to/document.md>`. The document must have no text yet.
2. Confirm the purpose with the person through a card; nothing is written before that. Draft its four parts (why, for what, what to achieve, the end state) from the conversation, register them with `ENGINE purpose <doc>`, and ask the card that `ENGINE next <doc>` prints. The gates check whether the document serves that purpose; passing them is not the goal.
3. Do what `ENGINE next <doc>` says, then run `ENGINE check <doc>`. Repeat until the stamp. The engine refuses a step whose earlier step has not passed.
4. Report against the purpose: what the document now makes possible, and what still has to happen for the end state to be reached. Then the stamp line as the engine printed it, with the assumed inputs and anything unverified.

## What the engine asks for after the purpose

Takeaway: fill these from the conversation and the documents, and ask the person only for what is left.

| id | question | why it is needed |
|---|---|---|
| `goal` | What is the goal, how will success be measured, and by when? | A strategy is a way to a goal. Without the measure, any direction can be defended. |
| `resources` | What is available and what is fixed: people, budget, assets, commitments already made? | A direction that the resources cannot carry is not an option. |
| `position` | Where do we stand today: customers, competitors, our own strengths and weaknesses? Or where is that data? | The facts both sides accept come first. Disputed facts stall the discussion. |
| `directions` | Which directions are already being considered, including carrying on as now? | Every direction the reader has in mind must be evaluated, or the choice will be reopened. |

This task answers a `which` or `whether` question, expects the response `decide` or `feedback`, and uses the `explain` form.

A strategy is a choice of direction under limits, with its reasons, and with what will not be done. A list of everything worth doing is not a strategy.

## Shape

Use the explain form: the facts both sides accept, then how you judge, then the judgment.

```text
Question:        which direction, as a question
Recommendation:  one sentence, with the criteria it rests on
I need:          your decision or your view, by <date or event>

## Where we stand              facts: customers, competitors, our own position (one group, or one group each as sub-headings)
## Directions and how we judge them   Takeaway line, then the direction x criterion table
## What we will do and what we will not
## First moves                 who does what by when

Risk / If we do nothing / Unverified
```

## What to do at each stage

1. **Skeleton.** State the goal with its measure and date, from the intake. The question is `which` direction, or `whether` to take one.
2. **Skeleton.** Describe the situation as facts, split so that nothing falls between the parts: the customers, the competitors, our own position. Give each fact its source. For each part write one line that says what the facts add up to.
3. **Skeleton.** Put every direction on the table: the ones the reader named, carrying on as now, and at least one you would not pick. A direction is specific enough when you can say what stops because of it.
4. **Skeleton.** Set 2 to 4 criteria from the goal and the limits, each with the reason it matters here. Say which criterion wins when they pull apart: write the ranking into each criterion's `why`. Fill every cell of the matrix.
5. **Draft.** State the choice with its criteria in the sentence. Then state what will not be done because of it. A strategy that stops nothing has chosen nothing.
6. **Draft.** Give the first moves: who does what by when. Then the risk of the chosen direction and the observable condition that would make you revisit it.

## What makes these fail

- The situation is a tour of facts with no "so what" line. The reader cannot see what the facts add up to.
- Only the favoured direction is evaluated, or a criterion appears during evaluation that was never stated.
- The direction fits every company: "focus on the customer", "strengthen the brand". Name the customer, the product, the channel, the number.
- The goal has no measure, so no direction can be shown to fail.
- Nothing is given up. Every current activity survives the strategy.
- The criteria come from what is easy to measure, not from the goal.
