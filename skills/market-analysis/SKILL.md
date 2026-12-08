---
name: market-analysis
description: "Analyse a market, a set of competitors or a business situation: frame what the analysis must decide, cover the space without gaps, observe before inferring, and end with what it means for the reader. Use for market sizing, competitor scans, segment analysis, landscape reviews and 'what is going on with X' questions."
---
<!-- Generated from specs/market-analysis/ by tools/gen_skills.py. Edit the spec or guide.md there, then regenerate. -->

# Market analysis

`<plugin>` is the folder two levels above this file. `ENGINE` below means `python <plugin>/tools/logicstack.py`.

## Start

1. Before you write anything, open a job: `ENGINE start market-analysis <path/to/document.md>`. The document must have no text yet.
2. Confirm the purpose with the person through a card; nothing is written before that. Draft its four parts (why, for what, what to achieve, the end state) from the conversation, register them with `ENGINE purpose <doc>`, and ask the card that `ENGINE next <doc>` prints. The gates check whether the document serves that purpose; passing them is not the goal.
3. Do what `ENGINE next <doc>` says, then run `ENGINE check <doc>`. Repeat until the stamp. The engine refuses a step whose earlier step has not passed.
4. Report against the purpose: what the document now makes possible, and what still has to happen for the end state to be reached. Then the stamp line as the engine printed it, with the assumed inputs and anything unverified.

## What the engine asks for after the purpose

Takeaway: fill these from the conversation and the documents, and ask the person only for what is left.

| id | question | why it is needed |
|---|---|---|
| `decision` | Which decision will this analysis feed (enter or not, which segment first, how to price, who to watch)? | "Analyse the market" is not a question. The frame is chosen from the decision. |
| `scope` | Which market exactly: product, customers, region and period? | Sizes and competitor lists change with the boundary. |
| `known` | Which data or sources do we already have, and which must be used or avoided? | It stops repeated research and fixes which numbers the reader already trusts. |
| `rivals` | Which competitors or alternatives does the reader already have in mind? | A competitor set chosen by search order misses the ones the reader cares about. |

This task answers a `status` or `what` or `whether` or `which` question, expects the response `understand` or `feedback` or `decide`, and uses the `explain` form for a which question or any comparison of options, otherwise the `parallel` form.

An analysis is done when it changes what the reader will do. A tour of everything you found is not an analysis.

## What to do at each stage

1. **Intake.** Find the decision behind the request: enter or not, which segment first, how to price, who to watch. The question in the skeleton comes from that decision.
2. **Skeleton.** Lay out the space before you research. Choose the frame that fits the decision and write its empty boxes first. Each box becomes a group.

   Takeaway: pick the frame from the decision, then fill every box or mark it empty.

   | the decision is about | a frame that covers it |
   |---|---|
   | the overall situation | customers / competitors / our own position (add channels when distribution matters) |
   | how to sell | product / price / place / promotion, all aimed at one named customer |
   | where growth or loss comes from | a formula: revenue = customers x purchases x price |
   | where customers drop off | the steps from first hearing of us to buying again |
   | who to target | segments split on one basis the customer would recognise |

3. **Skeleton.** Fill the boxes with facts, each with a source and a date. An empty box is a finding: record it as an item of kind `unknown` with `find` (how it could be found), and write "not found" in the document. Do not let the boxes you could fill stand in for the whole.
4. **Skeleton.** Observe, box by box: one line each, with numbers, that a reader who saw none of the data could picture. Then infer across boxes. Look for what several observations share, and for what one box implies for another ("every growing competitor sells through one channel only; we sell through four"). Every inference is a judgment with its premise named.
5. **Draft.** Answer the question. State what it means for the decision. If the analysis cannot support a recommendation, say what it does support and what is missing.

## Numbers

For every figure you rely on, be ready to say: what it measures, of whom, when, in what unit, and from which source. Two sources that quote the same original count once. If two sources disagree, show both values; do not average them into one. A figure you calculated is labelled as an estimate, with the formula.

## What makes these fail

- The frame was chosen because it is familiar, and a part of the situation that matters fell outside it.
- Observations stop at "the market is growing". From what to what, by when, according to whom?
- The inference is not supported by the boxes shown, or contradicts one of them.
- The competitor list is whoever came up first in search. State how the set was chosen.
- The question was about the situation and the document ends in a strategy nobody asked for, or the reverse.
