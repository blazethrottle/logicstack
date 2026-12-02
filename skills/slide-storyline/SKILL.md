---
name: slide-storyline
description: "Plan a slide deck as a storyline before any slide is drawn: one message per slide written as a full sentence, slides ordered so the titles alone make the argument. Use when asked for a deck, slides, a presentation or a pitch."
---
<!-- Generated from specs/slides/ by tools/gen_skills.py. Edit the spec or guide.md there, then regenerate. -->

# Slide storyline

`<plugin>` is the folder two levels above this file. `ENGINE` below means `python <plugin>/tools/logicstack.py`.

## Start

1. Before you write anything, open a job: `ENGINE start slides <path/to/document.md>`. The document must have no text yet.
2. Confirm the purpose with the person through a card; nothing is written before that. Draft its four parts (why, for what, what to achieve, the end state) from the conversation, register them with `ENGINE purpose <doc>`, and ask the card that `ENGINE next <doc>` prints. The gates check whether the document serves that purpose; passing them is not the goal.
3. Do what `ENGINE next <doc>` says, then run `ENGINE check <doc>`. Repeat until the stamp. The engine refuses a step whose earlier step has not passed.
4. Report against the purpose: what the document now makes possible, and what still has to happen for the end state to be reached. Then the stamp line as the engine printed it, with the assumed inputs and anything unverified.

## What the engine asks for after the purpose

Takeaway: fill these from the conversation and the documents, and ask the person only for what is left.

| id | question | why it is needed |
|---|---|---|
| `audience` | Who is the audience, how much do they already know, and do they agree with you so far? | The order of the slides depends on whether the audience agrees. |
| `goal` | What should the audience decide or do when the deck ends? | Every slide is there to earn that response. |
| `length` | How long is the slot, in minutes or in slides? | It caps the number of points the deck can prove. |
| `material` | Which document, data or earlier deck is this built from? | Each number on a slide names its source. |
| `exposure` | Will people outside your own organisation see this deck? | It decides which rules apply: a deck for people outside keeps the hidden logic apart from every word the audience sees. Only the person's answer on a card counts, and it must start with the word external or internal (외부 or 내부), so the card's option labels start with those words. |
| `hidden` | What must the audience not learn from it: your real aim, your ask, your plan, your strategy? | Nothing the audience sees may give these away. Only the person's answer on a card counts. Asked only for a deck for people outside. |

This task answers a `status` or `what` or `whether` or `which` or `how` question, expects the response `understand` or `feedback` or `decide` or `act`, and uses the `explain` form for a which question or any comparison of options, otherwise the `parallel` form.

A deck is an argument cut into pages. If the argument is unclear, no layout will rescue it. The deliverable of this task is the storyline: a document that lists every slide title in order. Build the slides only after it is stamped.

## The slides go in the skeleton

Add a `slides` list to the skeleton. The gate reads it.

```json
"slides": [
  {"title": "Churn doubled in the under-25 segment after the price change",
   "proves": "Where we are",
   "evidence": "line chart: monthly churn by age band, 12 months",
   "source": "billing export, 2 June"}
]
```

- `title` is a full sentence that states the point of the slide. "Churn doubled in the under-25 segment after the price change", not "Churn analysis".
- `proves` is the title of the group this slide supports, or `question` or `conclusion` for the opening slides.
- `evidence` is the one chart, table or few lines that prove the title.
- `source` is required when the title or the evidence carries a number.

## What to do at each stage

1. **Skeleton.** Build the reasoning as for a document: conclusion, 2 to 5 groups, and the explain form if the deck recommends a choice. Then turn it into slide titles.
2. **Skeleton.** Read the titles in order, and nothing else. They must make the argument on their own. A title that only names a topic is a slide without a point. A gap between two titles is a missing slide. Two titles saying the same thing is one slide.
3. **Skeleton.** Give each slide one job. If the evidence proves something else, change the title or move the evidence.
4. **Skeleton.** Order by the audience.
   - They are neutral or agree, or time is short: the conclusion slide comes second, right after the question.
   - They disagree: question, then the facts you both accept, then the criteria, then the conclusion.
   Either way the first slide states the question and what you want from them.
5. **Draft.** Write the storyline document: one heading per group, the slide titles as a numbered list under the headings, in the order of the skeleton's `slides`. The opening slides that prove `question` or `conclusion` go at the top, before the first group heading. Number only slide titles; put evidence and source as bullets under each. The gate compares the two lists.

## Checks on each slide

- Can the audience say what the chart shows before you speak? If not, the title is doing too little.
- Is the number in the title the same number as on the chart?
- Does the slide still need to exist if the one before it is read carefully?

## What this task does not do

It does not check the deck file. Many decks hold their titles in plain text boxes, so a script cannot tell which text is the title. Layout, colour and chart styling are also outside it. Build the slides from the stamped storyline and keep each title as it was stamped.
