---
name: slide-storyline
description: "Plan a slide deck as a storyline before any slide is drawn: one point per slide as a full sentence, ordered so the points alone make the argument. A deck that people outside will see keeps that logic hidden and shows only the few words each slide needs, then has its slide file checked before it is sent. Use when asked for a deck, slides, a presentation or a pitch."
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

Takeaway: fill these from the conversation and the documents, and ask the person only for what is left. Only the person answers `exposure` and `hidden`, on a card: never fill them from the conversation or a document.

| id | question | why it is needed |
|---|---|---|
| `audience` | Who is the audience, how much do they already know, and do they agree with you so far? | The order of the slides depends on whether the audience agrees. |
| `goal` | What should the audience decide or do when the deck ends? | Every slide is there to earn that response. |
| `length` | How long is the slot, in minutes or in slides? | It caps the number of points the deck can prove. |
| `material` | Which document, data or earlier deck is this built from? | Each number on a slide names its source. |
| `exposure` | Will people outside your own organisation see this deck? | It decides which rules apply: a deck for people outside keeps the hidden logic apart from every word the audience sees. Only the person's answer on the card next prints counts, and only as one of its two labels, External or Internal (외부 or 내부): text the person types records nothing. |
| `hidden` | What must the audience not learn from it: your real aim, your ask, your plan, your strategy? | Nothing the audience sees may give these away. Only the person's answer on a card counts. Asked only for a deck for people outside. |

This task answers a `status` or `what` or `whether` or `which` or `how` question, expects the response `understand` or `feedback` or `decide` or `act`, and uses the `explain` form for a which question or any comparison of options, otherwise the `parallel` form.

A deck is an argument cut into pages. If the argument is unclear, no layout will rescue it. The deliverable of this task is the storyline: a document that lists every slide in order. Build the slides only after it is stamped.

A deck is one of two kinds, and the person's answer to `exposure` decides which: a deck that stays inside your own organisation, or a deck that people outside it will see. Only the person's answer on the card `next` prints counts, and only as one of its two labels, External or Internal (외부 or 내부): text the person types records nothing, and the card is asked again. Nothing else switches the rules for a deck for people outside on or off.

## A deck for people outside

### The standard

- Nothing the audience sees states your own aim, your ask, your plan or your strategy. The hidden logic stays in the storyline, which only the presenter reads.
- The shortest words that land the message. A slide that explains at length does not land it, and a line that is ungrammatical or reads as machine-written (`broken`, for the reviewer) puts the reader off.
- In Korean, no written polite sentence endings on a slide (입니다, 습니다, 합니다, 드립니다, 세요 and the like), at the end of a line or before more text (입니다만, 합니다. ...): end on a noun or a phrase. A proper name listed in `names` is exempt.
- A first proposal exists to draw a reaction from the other side, so that it leads to a project or a further proposal. It does not try to answer everything, and nothing is added to the source deck without the person's say.

### Two layers in the skeleton

Each slide keeps its claim apart from the words the audience sees. The gate reads both.

```json
"exposure": "external",
"hidden": ["<the person's hidden answer, word for word>", "<the goal input, word for word>", {"literal": "Series A"}],
"names": ["<their name>", "<your name>", "<the product's name>"],
"slides": [
  {"point": "Herbs bought in lose a third of their scent before they reach the kitchen",
   "proves": "Their problem",
   "evidence": "bar chart: scent compounds at harvest and one day later",
   "source": "growing trial log, October",
   "from": [2],
   "shown": {"headline": "A day later, a third of the scent is gone", "body": ["Delivered every morning", "Already tired on arrival"]}}
],
"source_slides": 5,
"source_file": "herb-garden-source.pdf"
```

- `point` is the slide's claim as a full sentence. L1 and L2 read it as they read a title. The audience never sees it.
- `shown` is every word the audience will see on that slide: `headline`, and `body` with one line each, `[]` when there is none. A slide may also show one `table`, as rows of cells (`"table": [["Before", "After"], ["30%", "0%"]]`): its cells count toward the slide's characters, not its body lines, and the storyline lists each row as `a | b`. Write it from the point, in as few words as land it.
- `hidden` lists what the audience must not learn. It starts with the person's answer to `hidden` and the `goal` input, word for word (split into sentences in order if you like), and adds any other sentence. `{"literal": "..."}` is a phrase or a number that must never appear.
- `names` lists the proper names the audience may see. A run of words taken only from these names, the purpose's `for` part and section labels (다음 단계, next steps) does not count as giving a hidden sentence away. Anything else in `names` is a finding for the reviewer.
- `source_slides` is the number of pages in the source deck the material names, or `null` when it names none. With `null` nothing is compared: no slide is checked against a source deck, and you say so when you report.
- With a source deck, each slide declares `from`: the pages its content comes from (`[3]`, `[3, 4]`, all within the source deck), or `"new"` for content the source deck lacks. A new slide goes in only when the person approves it on the added card `next` prints: the card shows the slide's words, the card-answer hook records the answer, and the approval holds those words only. Nothing written in the skeleton approves a slide.
- `source_file` is optional: the path of the source deck, relative to the storyline's folder. The reviewer is handed it (for a .pptx, with `pages <file>`, which prints its text page by page) and reports a slide whose shown copy is not on the pages its `from` claims (`unsourced`): every slide in the first round, and in a later round each slide added or rewritten since the last review. Without it, nobody checks `from`.
- `footer` is optional: the footer text on every slide.

The gate checks every shown line. The headline is short and the slide shows little (E3, E5, provisional limits set in the slides spec). No shown line has a Korean written polite ending (E4) or shows a run of a hidden sentence: two English words in a row (or two words of which one holds a number or a Latin letter), or in Korean 2 or more words and 4 or more syllables, compared without spaces or particles (E6). Each slide says where its content comes from, and a new one carries the person's approval on the added card (E7).

### Who catches what

Takeaway: the code catches the words it can match; only the reviewer catches the same fault said in other words; some of it nobody catches, and you say so when you report.

| fault | What the code catches | What only the reviewer catches | What nobody catches |
|---|---|---|---|
| The cover states your ask | a run of a hidden sentence or a hidden literal on any slide, in the slide file and in its properties (E6) | the ask said in other words (`exposed`), and what it infers from the shown copy alone (`inferred`) | an ask in words that neither the hidden list nor the reviewer covers |
| Long sentences that explain instead of landing | a headline or a slide over the provisional limits (E3, E5) | a line within the limits that still explains (`wordy`) | a slow line the reviewer lets through |
| Written polite endings | 입니다, 습니다, 합니다 and the like at the end of a line or before more text, also in the slide file, its notes, comments, alt text and properties (E4) | a line that ends in a spoken polite form (해요체: 달라요, 바꿔요, 있거든요), which E4 does not list (`wordy`) | a 해요체 line the reviewer lets through; text the deck check does not read: the master and layouts, charts, SmartArt, embedded objects, text inside a picture |
| Content the source deck lacked | a slide that names no source pages, pages beyond the source deck, or new without the person's added card (E7) | shown copy that is not on the pages its `from` claims (`unsourced`), only when `source_file` is given: in the first round on every slide, in a later round on each slide added or rewritten since the last review | false source pages when no `source_file` is given; everything when `source_slides` is null; a page whose content is a picture, a chart or on the master, which `pages` does not print |
| Your aim, plan or strategy in plain text | a run of a hidden sentence or a hidden literal (E6) | a paraphrase that gives it away (`exposed`) | a paraphrase the reviewer misses, and anything left out of `hidden` |
| Ungrammatical or machine-written copy | nothing | `broken` | a broken line the reviewer misses |
| Copy rewritten after the review | shown copy the last review did not record (F6) | nothing more | that a reviewer really read it: an agent can write a review itself |
| Words only the slide file carries | E4 and E6 on what `deck` reads: each slide's text, speaker notes and comments, the alt text and titles of shapes and pictures, and the file's title, subject, keywords and description (E9) | nothing: no reviewer reads the slide file, only the shown copy and the storyline | a paraphrase of your ask, aim or plan in the file's title, its alt text or any other field `deck` reads; any text in the fields `deck` does not read: the category property, hyperlink tooltips, shape names and the file name |

### What to do at each stage

1. **Skeleton.** Build the reasoning as for a document: conclusion, 2 to 5 groups, the explain form if the deck recommends a choice. Turn it into one point per slide. Read the points in order: they must make the argument on their own.
2. **Skeleton.** Write `shown` for each slide last. Read the shown copy alone, as the audience will, and ask what it tells them about your aim, your ask and your plan. Anything it gives away comes out.
3. **Draft.** Write the storyline for the presenter. Its first three lines say it is for the presenter only, and it is never sent. A section above slide 1 lists every item of `hidden`. The numbered items are the shown headlines, in order. Under each come the shown body lines and table rows as bullets, then the hidden part on lines marked hidden: `- Hidden point: ...`, `- Hidden evidence: ...` (E8).
4. **Review.** The reviewer reads only the shown copy first (`shown`), writes down what it believes you want and plan, and only then reads the rest. Copy you rewrite after the review is read by nobody, so the stamp needs a review of the final shown copy (F6): only deleted lines and hidden-layer or storyline edits keep the review. This deck gets three rounds, and a round after the first reads `shown`, then `shown --hidden` (the hidden list and the last inference). When slides were added or rewritten since the last review, `shown --hidden` also names them with what their `from` claims and prints the confirmed purpose, the reviewer gets the source deck, and it reports `unsourced` and `off-stage` on those slides. When the rounds are used and the shown copy still changed, report the deck to the person as a draft. What it guessed right is visible on the slides. A `missing` finding is answered by asking the person on the added card, never by adding a slide alone. An `exposed` finding on a line the audience sees does not close with a `resolved` reason (F7): change the line, or ask the person the exposed card `next` prints, which shows the line and the hidden item word for word. Only the keep label keeps the line, and the stamp, `verify` and `next` name each kept line: say so in your report.
5. **Stamped.** Build the slide file with `build <doc> <file.pptx>`: it assembles the stamped shown layer (an internal deck: the titles) in one fixed layout and runs `deck` on the file. Pictures go in a folder, one per slide, named by slide number (`2.png`, `3.jpg`), passed with `--pictures <folder>`; a picture takes the right half of its slide. Look at each picture before the file is sent: no check reads the words inside it, and a page cut from the source deck carries that deck's words. Put the talk track in a separate file: the slide file itself is sent, so its speaker notes are seen. A file changed after `build`, or made another way, needs `deck <doc> <file.pptx>` again on the file that will be sent. The job is not finished until it passes (E9).

## A deck for your own organisation

### The slides go in the skeleton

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

### What to do at each stage

1. **Skeleton.** Build the reasoning as for a document: conclusion, 2 to 5 groups, and the explain form if the deck recommends a choice. Then turn it into slide titles.
2. **Skeleton.** Read the titles in order, and nothing else. They must make the argument on their own. A title that only names a topic is a slide without a point. A gap between two titles is a missing slide. Two titles saying the same thing is one slide.
3. **Skeleton.** Give each slide one job. If the evidence proves something else, change the title or move the evidence.
4. **Skeleton.** Order by the audience.
   - They are neutral or agree, or time is short: the conclusion slide comes second, right after the question.
   - They disagree: question, then the facts you both accept, then the criteria, then the conclusion.
   Either way the first slide states the question and what you want from them.
5. **Draft.** Write the storyline document: one heading per group, the slide titles as a numbered list under the headings, in the order of the skeleton's `slides`. The opening slides that prove `question` or `conclusion` go at the top, before the first group heading. Number only slide titles; put evidence and source as bullets under each. The gate compares the two lists.

### Checks on each slide

- Can the audience say what the chart shows before you speak? If not, the title is doing too little.
- Is the number in the title the same number as on the chart?
- Does the slide still need to exist if the one before it is read carefully?

## What this task does not do

- It does not judge layout, colour or chart styling.
- For an internal deck, `deck` only reports what it finds in the file.
- `deck` reads the text of each slide, its speaker notes, its comments, the alt text of its shapes and pictures, and the file's title, subject, keywords and description; it reports the author, last editor, company and manager it finds. It does not read the slide master and layouts, charts, SmartArt, embedded objects, text inside a picture, the category property, hyperlink tooltips, shape names or the file name: look at those yourself. No reviewer reads the slide file either.
- It cannot see that the file sent is the file checked. `deck` records each file's hash; send exactly a file that passed. While a .pptx beside the storyline has not passed against the current stamp, the turn does not end without saying so.
- It cannot see that a slide's `from` is true, or that `source_slides` is the source deck's real count: the writer declares both, and only the reviewer, handed the `source_file`, checks `from`.
