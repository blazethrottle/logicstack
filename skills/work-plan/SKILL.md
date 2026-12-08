---
name: work-plan
description: "Plan how a piece of work will be done: a project plan, a launch plan, a quarterly plan, an operating plan, a proposal for new work. Who does what by when, split without gaps, each step with an observable finish line. Use when asked for a plan, a roadmap, a schedule, a proposal or 'how do we do X'."
---
<!-- Generated from specs/plan/ by tools/gen_skills.py. Edit the spec or guide.md there, then regenerate. -->

# Work plan

`<plugin>` is the folder two levels above this file. `ENGINE` below means `python <plugin>/tools/logicstack.py`.

## Start

1. Before you write anything, open a job: `ENGINE start plan <path/to/document.md>`. The document must have no text yet.
2. Confirm the purpose with the person through a card; nothing is written before that. Draft its four parts (why, for what, what to achieve, the end state) from the conversation, register them with `ENGINE purpose <doc>`, and ask the card that `ENGINE next <doc>` prints. The gates check whether the document serves that purpose; passing them is not the goal.
3. Do what `ENGINE next <doc>` says, then run `ENGINE check <doc>`. Repeat until the stamp. The engine refuses a step whose earlier step has not passed.
4. Report against the purpose: what the document now makes possible, and what still has to happen for the end state to be reached. Then the stamp line as the engine printed it, with the assumed inputs and anything unverified.

## What the engine asks for after the purpose

Takeaway: fill these from the conversation and the documents, and ask the person only for what is left.

| id | question | why it is needed |
|---|---|---|
| `outcome` | What must be true when the work is done, and how will we see it? | Steps are derived from the finish line, not from the list of things that could be done. |
| `deadline` | What is the end date, and which dates in between are fixed? | The sequence is built backwards from fixed dates. |
| `people` | Who is available to do the work, and who approves it? | Every step needs one owner. A step owned by "the team" is owned by nobody. |
| `limits` | What is fixed: budget, dependencies on others, things that must not change? | A plan that ignores a limit fails at that limit. |

This task answers a `how` or `which` or `whether` or `what` question, expects the response `decide` or `act` or `feedback`, and uses the `explain` form for a which question or any comparison of options, otherwise the `parallel` form.

A plan answers "how do we do this": who does what by when. A list of intentions with no owner and no date is not a plan.

## One question or two

- The direction is agreed and only the execution is open: one `how` question.
- The direction is not agreed yet: two questions. First `which` or `whether` (the direction), then `how` (the execution). Write both in the skeleton. If the reader is likely to disagree with the direction, settle that in a `decision` or `strategy` task first and plan afterwards.

## The method goes in the skeleton

A `how` question needs a `method` list. The gate reads it.

```json
"method": [
  {"who": "Dana", "what": "sign the venue contract", "by": "14 March"},
  {"who": "Lee", "what": "publish the registration page", "by": "21 March"}
]
```

Each step has one owner by name or role, one action, and a date or an event that can be observed.

## Shape

```text
Question:    how do we <outcome> by <date>
Conclusion:  the plan in one sentence: the approach, the end date, the biggest dependency
I need:      your approval / your people / a decision on X, by <date>

## What done looks like        the outcome and how we will see it
## <phase or deliverable 1>    each group of the skeleton is a heading; under it a Takeaway line, then who / what / by when
## <phase or deliverable 2>
## What we depend on           people, budget, other teams, decisions
## Out of scope

Risk / If we do nothing / Unverified
```

## What to do at each stage

1. **Skeleton.** Start from the finish line in the intake: what must be true, and how it will be seen. Work backwards from fixed dates.
2. **Skeleton.** Split the work so that nothing falls between the parts and no part is counted twice: by phase, by deliverable, or by owner. One basis, stated. Keep 2 to 5 groups.
3. **Skeleton.** Give every step one owner and one date. Write the finish of each step as something a third person could check: "contract signed", not "venue handled".
4. **Draft.** Name what the plan depends on and who must act for each dependency. Name what is out of scope, so nobody assumes it is included.
5. **Draft.** State the risk that would move the end date and what you will do when it shows.

## What makes these fail

- Steps without an owner or a date. "Improve onboarding in Q2" is a wish.
- A slogan in place of a method: "strengthen collaboration". What will someone do on Monday?
- The steps are the order you thought of them, not a split of the whole. A part of the work is missing and nobody notices until late.
- Every step is on the critical path and no dependency is named.
- The plan answers how, but the reader has not yet agreed that it should be done.
