---
name: research-brief
description: "Research a question and report what the sources support: desk research, source reviews, fact checks, background briefs, comparisons of what is known. Covers the question without gaps, keeps facts and judgments apart, and ends with an answer. Use when asked to research, look into, investigate, fact-check or find out about something."
---
<!-- Generated from specs/research/ by tools/gen_skills.py. Edit the spec or guide.md there, then regenerate. -->

# Research brief

`<plugin>` is the folder two levels above this file. `ENGINE` below means `python <plugin>/tools/logicstack.py`.

## Start

1. Before you write anything, open a job: `ENGINE start research <path/to/document.md>`. The document must have no text yet.
2. Confirm the purpose with the person through a card; nothing is written before that. Draft its four parts (why, for what, what to achieve, the end state) from the conversation, register them with `ENGINE purpose <doc>`, and ask the card that `ENGINE next <doc>` prints. The gates check whether the document serves that purpose; passing them is not the goal.
3. Do what `ENGINE next <doc>` says, then run `ENGINE check <doc>`. Repeat until the stamp. The engine refuses a step whose earlier step has not passed.
4. Report against the purpose: what the document now makes possible, and what still has to happen for the end state to be reached. Then the stamp line as the engine printed it, with the assumed inputs and anything unverified.

## What the engine asks for after the purpose

Takeaway: fill these from the conversation and the documents, and ask the person only for what is left.

| id | question | why it is needed |
|---|---|---|
| `question` | Which question or claim must the research settle? | Sources are collected to answer a question. A pile of findings with no question has no conclusion. |
| `use` | What will be done with the answer? | It sets how sure the answer has to be and where to stop. |
| `scope` | Which period, region and kinds of source are in, and which are out? | The coverage is laid out before the search, so a missing part shows as an empty box. |
| `depth` | How much time is this worth, and how certain does the answer need to be? | Research has no natural end. The stopping rule is set before it starts. |

This task answers a `what` or `status` or `whether` or `which` question, expects the response `understand` or `feedback` or `decide`, and uses the `explain` form for a which question or any comparison of options, otherwise the `parallel` form.

Research is done when the question has an answer the sources support, with what is still unknown stated beside it. A list of everything found is not research.

## Shape

```text
Question:    the question or claim, as a question
Answer:      one sentence: what the sources support
I need:      nothing / your view / a decision on X

## <part 1 of the question>     what the sources show, then "what this shows"
## <part 2 of the question>
## <part 3 of the question>

Unverified / What would change the answer
```

## What to do at each stage

1. **Skeleton.** Write the question from the intake. A claim to check is a `whether` question. "What do we know about X" is a `what` or `status` question.
2. **Skeleton.** Before searching, split the question into the parts that must all be answered for the whole to be answered. One basis, no overlap, no gap. These are the groups. A part where you find nothing stays in the document as "not found", with where it could be found. In the skeleton it is an item of kind `unknown` with `find`.
3. **Skeleton.** Collect. For each source record what it says, who says it, and the date. A current fact (a price, a rule, a person's role, a version) is checked on the day, not recalled.
4. **Skeleton.** For each part write one line: what these sources show. Then one line for all parts together. That line is the answer. Test it backwards: if someone doubts it, do the sources shown answer them without help?
5. **Draft.** Keep facts and judgments apart on the page. A fact has a source. A judgment says what it rests on.

## Sources

- Two sources that repeat the same original count once. Find the original.
- When sources disagree, show both and say which you weigh more, and why.
- A source you could not open is not evidence that nothing exists. Say it was not reached.
- A number carries its unit, its date, and what it counts.

## What makes these fail

- Findings are listed in the order they were found, with no answer at the end.
- The answer says more than the sources show. The sources say sales rose; the answer says the campaign worked.
- Only the sources that agree with the first impression were kept.
- The search stopped when time ran out, and the document does not say which parts were not covered.
