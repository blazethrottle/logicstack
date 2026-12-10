# The quality process

A deliverable is done when `logicstack.py verify` passes: the document carries an engine stamp that matches the current document, skeleton and claims, and its job, when the job file is there, is in stage stamped, holds the purpose the person confirmed on a card, and agrees with the event log. Section 2 ends with what the stamp does not prove. Until then it is a draft and is called a draft.

`ENGINE` below means `python tools/logicstack.py`.

## 1. The purpose comes first

Takeaway: every job is driven by its purpose, the person confirms it on a card before anything else, and the gates check whether the document serves it.

An agent that takes "finish the document" as its goal treats the gates as obstacles. So no job passes intake until the person has confirmed its purpose, in four parts:

| part | what it says |
|---|---|
| `why` | why this work is being done |
| `for` | what it is done for: whom or what it serves |
| `achieve` | what the person wants to achieve through it |
| `state` | the state that must be reached, observable: someone could look and say yes or no |

The purpose is never left blank and never guessed. The agent drafts the four parts from the conversation and registers them as a proposal with `ENGINE purpose <doc> --why="..." --for="..." --achieve="..." --state="..."`. Each part needs real text (at least two words or 10 letters), and `state` may not use a vague term the D3 rule knows. A proposal is not a confirmation. `ENGINE next <doc>` then prints the card to ask: the header `purpose`, a question that shows the four parts word for word and asks whether this is the purpose of the request, and two options, `맞다` / `다르다` when the proposal is in Korean and `Correct` / `Not quite` otherwise.

Only the person confirms, by answering that card in Claude Code (`AskUserQuestion`), and only the card-answer hook records it. No engine command confirms a purpose. The hook compares the question with the registered proposal after collapsing whitespace:

- the confirm label (either language), on a card that shows the registered proposal: the proposal becomes the confirmed purpose, stored with the time and `by: "card"`;
- a card that does not show the registered proposal: nothing is recorded, and the hook says the card must show it;
- a card that shows the registered proposal under another header (`Purpose`, ` purpose ` or `목적`): nothing is recorded, and the hook says the header must be exactly `purpose`;
- any other answer (the not-quite label, or text the person typed): stored as a correction, the proposal is cleared, and the agent registers a new proposal that takes the correction in and asks again;
- more than one open job with an unconfirmed proposal: nothing is recorded; ask about one job at a time.

Until the purpose is confirmed, in a job that is not stamped (for a stamp migrated from the older format, see section 2), `next` shows only this step, `check` fails O2 in every stage (also when there is no skeleton yet), `verify` names the purpose card as the next step, `answer` is refused, the card-answer hook records no other input for the job, and the write hook refuses the document. Registering a proposal on a job that is past intake, or whose purpose is confirmed, clears the confirmation and moves the job back to intake: everything after intake was built for the old purpose. A document that already has text then meets O1 again at the skeleton stage: move the text away, pass the skeleton for the new purpose, and write again. The reviews recorded before the person confirms the new purpose stay in the job file and the log, but they checked the text against the old purpose, so they no longer back a stamp: `stamp` (F1) and `verify` (G1) need a review recorded since that confirmation, `next` at the review stage asks for a new one, and the round limit (F3) does not count this job's rounds from before it.

### Where the purpose is kept

- The job file holds a `purpose` object: `proposal` (the four parts and the time it was registered, or null), `confirmed` (the four parts, the time, `by` as a person channel (`card`, `prompt`, `tty` or `work-definition`) and `reviews_before`, the number of review records the job held when the person confirmed it, or null). When the log holds a `start` for the document, the reviews it logged since that start before the last `purpose-confirmed` are counted too, and the larger count holds, so that editing the job file alone does not bring an earlier purpose's reviews back, and `corrections` (each `{text, at}`). A job file without it, written by an earlier engine, has no purpose.
- The skeleton holds a top-level `purpose` object with the four parts, equal to the confirmed purpose (whitespace collapsed). The template `next` prints has it filled in. The writer and the reviewer receive only the skeleton and the document, so this puts the purpose in front of both, and inside the stamp's hash.
- The stamp holds `purpose: "<channel>"` (the person channel) and `purpose_confirmed: <time>`. `migrate` marks a stamp it carries over from the older format `purpose: "none (migrated)"`.
- The event log holds `purpose-proposed` (with `reset: true` when it moved the job back to intake), `purpose-confirmed` (with a short hash of the four parts and the channel) and `purpose-corrected`. `stamp` and `verify` refuse a confirmed purpose that does not match the last `purpose-confirmed` event since the job started.

Purpose confirmation needs a person channel (card hook, prompt-confirm hook, interactive confirm-purpose, or unattended adopt-purpose from an approved work definition). A non-interactive agent command cannot confirm a purpose.

## 2. The path of one deliverable

Takeaway: a job moves one stage at a time, and only `ENGINE check` moves it.

| stage | the agent does | the gate passes when | if it fails |
|---|---|---|---|
| intake | `ENGINE start <task> <doc>` while the document has no text (`--adopt` for one that has), `ENGINE purpose` and a person channel for the purpose card, then `ENGINE answer` for each input | the person confirmed the purpose on a person channel (O2), and every required input has a value and a source (S13) | register a proposal and ask its card; fill an input from the conversation or a document, or ask the person |
| skeleton | writes `<name>.logic.json`, starting from the template `next` prints | no S rule fails, the purpose is the confirmed one word for word (S15), the question fits the task (T1), and the document is still empty unless the job adopted it (O1) | write no prose; settle the question, conclusion and criteria |
| draft | writes `<name>.fragments.json` and runs `ENGINE assemble <doc>`, or writes `<name>.md` from the skeleton by hand | no D rule fails | fix the line named in the failure; a justified exception gets a waiver with a reason on that line |
| review | gets an independent review, runs `ENGINE review`, fixes or resolves, runs `ENGINE stamp` | this job recorded a review since the person confirmed its current purpose, no finding is open, at most two rounds per document (three for a deck for people outside) across all its jobs, not counting this job's rounds from before its current purpose (F1, F3); a deck for people outside also needs its shown copy read by a review (F6) | fix each finding, or add a `resolved` reason in words; deleting a finding closes nothing |
| stamped | reports against the purpose (what the document now makes possible, what still has to happen for the end state), then the stamp line | `ENGINE verify` matches the current files and claims, and the job holds the purpose the person confirmed (G1) | after an edit, `ENGINE check` reopens the job at review |

`ENGINE drop <doc>` abandons a job in any stage and removes its stamp. The files stay as a draft, and the review rounds the job used still count.

In the draft stage of a markdown task, `ENGINE assemble <doc>` writes the document from the skeleton and `<name>.fragments.json` (tools/lt_doc.py, standard library, the same bytes on every run), then runs check. The fragments file holds only what the skeleton does not: a title that does not repeat the conclusion, the ask, one takeaway sentence per group, labels that split a group's items, the risks or the unverified list into lists of at most 5, the method steps each group shows, and where the evaluation goes (in a group, or right after one). A key the format does not name, a placeholder left from the template `next` prints, a takeaway of more than one sentence and a heading that would repeat a group title are refused, all in one message. The document holds every reader-facing word of the skeleton and nothing else, so what the reader needs goes in the skeleton. `assemble` refuses to overwrite text it did not write (the job keeps the hash of the text it last wrote); in the review stage a finding is dealt with in the skeleton or the fragments file, then the document is assembled again, and in the stamped stage the new text voids the stamp and check reopens the job. The stamp records `assembled: true` only when assembling the skeleton and the fragments file again gives the stamped text byte for byte; the fragments file itself is not in the stamp. `lt_doc.py <doc.logic.json> <doc.fragments.json>` does the same without the engine and prints the document; `lt_doc.py --template <doc.logic.json>` prints a fragments file to start from.

The author never performs the review. The reviewer receives the document and the skeleton (for a deck for people outside, also the commands and the source deck the review task names) and nothing else: no chat, no notes, no explanation of intent. When the engine hands out the review task (on entering the review stage, or on `ENGINE next`), it records the fingerprint of the document and the skeleton. `ENGINE review` refuses findings once either file has changed since: get a fresh review of the current text, or run `ENGINE next` again. It also refuses a review that equals the last recorded round (the same text and the same kept findings, however a deck's inference is worded): that is the same reading recorded twice, so it is not recorded and uses no round. A finding is kept only with a rule, a reason and a quote of at least 8 letters or digits (spaces and punctuation aside) that is in the document; on a deck for people outside a quote that is one whole shown line (a headline, a body line, a table row or cell, or the footer, with or without the number `shown` prints) is kept at any length, and it closes once it is no longer a shown line. `review` prints every finding it drops, with its rule, its quote and why. The job keeps every finding a review kept. A finding closes only when its quoted words are gone from the document or it carries a `resolved` reason in the findings file: at least two words or 10 letters, such as what changed or why the finding is wrong. `true`, an empty string, `"x"`, `"ok"` or `"n/a"` is not a reason. On a deck for people outside, an `exposed` finding whose quote is still on a shown line does not close with a `resolved` reason (F7): the line changes (and the new copy needs a review, F6), or the person keeps it on the exposed card, as described below.

The stamp is stored in the skeleton file and says what it can prove:

- `reviewed: current` or `before-edit`: whether the document or the skeleton changed after the last review (F2). For a deck for people outside, `before-edit` covers hidden-layer and storyline edits and deleted shown lines only: F6 refuses any other change to the shown copy.
- `review_rounds`: the review rounds this document has had, across all its jobs.
- `skeleton_first: true` or `false`: true only when the skeleton passed before the document had text. It is false for an adopted document, when text appeared before the skeleton passed, and when an earlier job for the same document had text.
- `assumed_inputs`: the inputs the agent guessed. Treat them as unverified.
- `purpose: "card"` and `purpose_confirmed`: the person confirmed the purpose on a card, and when. The skeleton the hash covers carries that purpose.
- `spec_version`: the version of the task spec the job was judged by. A stamp without it was written before the spec had versions and is judged by version 1: `verify` does not ask it for an input added later (a deck's `exposure` and `hidden`). Every job that is not stamped is judged by the current spec, so an old stamped job meets the new inputs as soon as it is edited (`check` reopens it) or its purpose is reset.
- `exposure: external` or `internal`, for a deck: the person's answer. `verify` refuses a stamp whose `exposure` differs from the answer the job holds.
- `exposed_kept`, for a deck for people outside: how many shown lines an `exposed` finding quotes that the person kept on the exposed card (F7). `verify` refuses a stamp whose count differs from the keeps the job and the log hold, and `verify` and `next` name each kept line.
- `format: 2` and `engine: true`. The hash covers the document, the skeleton and every field of the stamp, so editing a claim voids it.

The job file and the event log are checked against each other. Each `ENGINE review` logs how many findings it kept and a short hash of them. `ENGINE stamp` (F1) and `ENGINE verify` (G1) refuse when the job's review records do not match the reviews logged for the document since its last `start`, in number, kept count or hash. `verify` also refuses a stamped job with no review record, or none recorded since the person confirmed its current purpose, with inputs that fail intake, or without the purpose the person confirmed (a confirmed purpose in the job, the stamp's `purpose: "card"` and its time, the same purpose in the skeleton, and a matching `purpose-confirmed` event), unless the stamp says `migrated: true`. `check` reopens such a job, and the Stop hook reports it. When the log holds no `start` for the document (a fresh clone, a deleted log), there is nothing to compare, and the job file is checked alone.

A document stamped by the previous engine version needs `ENGINE migrate <doc>` once: its stamp has no `format` field, and `verify` refuses it. `migrate` rewrites the stamp, marks it `migrated: true` and `purpose: "none (migrated)"` (no person confirmed a purpose for it) and logs the change. `ENGINE next` on such a job says it is stamped and that a purpose must be confirmed only before the next edit, because registering one removes the stamp. It does so only when the old stamp still matches the files, its claims match the job file, the job is stamped with a review record and inputs that pass intake, and the event log holds an ok `stamp` event for the document after its last `start`. Otherwise it refuses and says to start again with `ENGINE start <task> <doc> --adopt`.

### A deck for people outside

Takeaway: when the person answers that people outside will see a deck, its hidden logic and the words the audience sees are kept apart, checked, and checked again in the slide file before it is sent.

A slides job asks two more inputs, and only the person answers them, on a card: `exposure` (will people outside your own organisation see this deck?) and, for an external deck, `hidden` (what must the audience not learn: your real aim, your ask, your plan, your strategy?). The card-answer hook records them in process; `ENGINE answer` refuses them, an assumed or document answer fails intake (E1), and an answer written into the job file by hand does not match the log. The exposure card is closed: `next` prints it, with two fixed labels, `External` / `Internal` when the purpose is in English and `외부` / `내부` when it is in Korean, together with the hidden card, in one call. The hook records exposure only when the answer is one of those labels; text the person types (even "내부 검토 후 외부에 보낼 예정", which starts with a reading word) records nothing, and the note says to pick a label. An answer an earlier engine recorded from free text stays readable from its first word. The hidden answer is the person's own words: the option they pick or the text they type. No flag, skeleton field or command turns the external rules on or off.

| layer | what it holds | what checks it |
|---|---|---|
| hidden | each slide's `point` (its claim as a sentence), `hidden` (the person's hidden answer and the goal, word for word, plus other sentences and `{"literal": ...}` phrases), the storyline document | L1, L2 on `point`; E2; the reviewer |
| shown | each slide's `shown`: `headline`, `body` and at most one `table` (rows of cells), every word the audience will see; an optional `footer` | E3 headline short, E4 no Korean written polite ending, E5 little text per slide, E6 no run of a hidden sentence and no hidden literal |
| scope | `source_slides` (the source deck's page count, or null: then nothing is compared), each slide's `from` (its source pages, or `"new"`), an optional `source_file`; the person's approval of each new slide on the `added` card, recorded by the hook only, tied to that slide's shown words and to the log | E7; the reviewer's `unsourced`, only when `source_file` is given |
| storyline | the presenter's document: says so in its first three lines, lists every hidden item before slide 1, numbers the shown headlines, keeps each slide's body lines and its point (on a line marked hidden) under it | L3, E8 |
| slide file | the .pptx that will be sent | `ENGINE deck <doc> <file.pptx>`: E9, with E4 and E6 on every text found |

The limits of E3 and E5 are provisional and kept in `specs/slides/spec.json` (`shown_limits`): a headline of at most 30 characters without spaces when it holds Hangul, otherwise 12 words; a slide of at most 120 characters without spaces or 40 words, and at most 4 body lines. E6 compares content words (function words dropped, a Korean word without one verb ending and one particle, a one-syllable stem too when the particle fits it, so 번을 is 번 but 가을 stays) and is a cheap net. In English it fires on two content words in a row of a hidden sentence, and so it does for a Korean pair in which one word holds a number or a Latin letter (투자 50억, AI 구독). In Korean it compares with the spaces removed, so 공동판매 matches a hidden 공동 판매, and fires on a run that covers at least 2 content words and at least 4 syllables, so 한 번 alone does not fire. A run made only of the purpose's `for` words, the `names` and section labels (다음 단계, next steps) does not count. `names` lists the proper names the audience may see; the reviewer treats any other entry as a finding.

The review of an external deck starts with `ENGINE shown <doc>`, which prints only the shown copy. The reviewer writes down what it believes the presenter wants and plans before it reads anything else; `ENGINE review` refuses an array without that `inferred` object (F5) and keeps it in the job, and `next` shows it to the writer. Its findings add `exposed` (a hidden item can be inferred from the shown copy), `wordy`, `broken` (a shown line that is ungrammatical or reads as machine-written) and `off-stage`. The reviewer comments on the wording of the shown copy only; the hidden layer and every other task keep the rule against wording comments.

An `exposed` finding whose quote is still on a shown line closes only when the line changes or the person keeps it (F7); a `resolved` reason the writer adds does not close it, and `stamp` fails F7 while one waits. `next` prints one exposed card per such line: the header `exposed`, a question that shows the line and the hidden items the findings name, word for word (every hidden item when a finding names none), and two labels, `둔다` / `고친다` when the purpose is in Korean and `Keep it` / `Change it` otherwise. Only the keep label, recorded by the card-answer hook, keeps the line: the job holds one record per line and hidden item, and the log an `exposed-kept` event with their hashes, so a keep written into the job file by hand does not count, and a changed line or a new hidden item asks the card again. The stamp records `exposed_kept`, the number of kept lines, and `stamp`, `verify` and the stamped `next` name each of them.

Copy rewritten after a review is read by nobody, so the stamp of an external deck needs a review of the shown copy it carries (F6). Each review records the shown layer it read (every headline, body line and table row, in order, and the footer) in the job, and its hash in the log. At `stamp` the shown layer must equal the last review's, or differ from it only by deleted lines or slides; any other change fails with a request for a review of the final shown copy. `verify` checks the same, against the job and the log, so a stamp whose review recorded no shown layer fails too. An external deck gets three review rounds, and a round after the first is cheap: the reviewer is handed `ENGINE shown <doc>` and, after it has written its inference, `ENGINE shown <doc> --hidden` (the hidden list, the names and the last round's inference), and not the document or the skeleton. When the shown copy of a slide is not in the shown layer the last review recorded (a slide added or rewritten since), the task names those slides with what each claims in `from`, hands over the source deck when `source_file` is named, and says that `unsourced` and `off-stage` apply to them; `shown --hidden` then also names them and prints the confirmed purpose, so the reviewer has what those two rules need. When the three rounds are used and the shown copy still differs, the job cannot be stamped: `next` says to report it to the person as a draft, with the lines no review read and the findings still open. Edits to the hidden layer or the storyline alone keep today's behaviour: the stamp records `reviewed: before-edit`. Internal decks and every other task keep two rounds and no F6. On every job with a confirmed purpose, a `missing` finding whose `purpose_part` does not quote words (at least two words or 10 letters) of the purpose's `achieve` or `state` part is dropped (F4). When the skeleton names a readable `source_file`, the review task hands it to the reviewer, which adds `unsourced` (a slide whose shown copy is not on the pages its `from` claims). `ENGINE pages <file.pptx>` prints a .pptx source deck page by page with the reader `deck` uses (each slide's paragraphs, speaker notes and alt text), says what it does not read, and refuses any other file with the reason. On an external deck a `missing` finding is answered by asking the person on the added card, never by adding a slide alone.

After the stamp, `ENGINE build <doc> <file.pptx> [--pictures <folder>]` assembles the slide file from the stamp (tools/lt_pptx.py, standard library, the same bytes on every run): the shown layer of an external deck or the titles of an internal one, in one fixed layout, with the folder's picture n.png or n.jpg on slide n and no alt text. It refuses a folder holding any other file, then runs the deck check on what it wrote. `ENGINE deck <doc> <file.pptx>` reads each slide's text (the runs of a paragraph joined, zero-width characters dropped), its speaker notes, its comments (legacy and modern), the alt text and titles of its shapes and pictures, and the file's properties (standard library, slide order from `presentation.xml`). It needs a valid stamp. For an external deck it fails when the file has another number of slides, misses a stamped headline, shows text that is not in that slide's stamped shown layer (page numbers and the declared footer aside), or carries speaker notes or comments: the file itself is sent, so its notes and comments are seen. E4 and E6 also read the alt text and the title, subject, keywords and description properties; the author-like properties (creator, last modified by, company, manager) are reported, not checked. It does not read the slide master and layouts, charts, SmartArt, embedded objects, the pixels of pictures, the category property, hyperlink tooltips, shape names or the file name. It keeps one record per file hash in the job and logs each check with the file's hash and the stamp. `verify` and `next` list every file checked against the current stamp with its result, so a pass on one file does not hide a failure of another, and a record the log does not show does not count. The Stop hook blocks the turn once while a .pptx in the document's folder, changed after the job started, has not passed the check against the current stamp (the skeleton's `source_file` aside). For an internal deck, `deck` only reports.

#### What the code catches, what only the reviewer catches, what nobody catches

Takeaway: for each of the five faults of a first proposal, the code catches the words it can match, the reviewer catches the same fault in other words, and the rest is said in the report.

| fault | What the code catches | What only the reviewer catches | What nobody catches |
|---|---|---|---|
| the cover states the presenter's ask | E6 on the shown copy, the slide file and its properties | `exposed`, `inferred`, `broken` for an ungrammatical cover | an ask in words neither the hidden list nor the reviewer covers |
| long sentences that explain | E3, E5 (provisional limits) | `wordy` | a slow line within the limits that the reviewer lets through |
| written polite endings | E4 on the shown copy and on everything `deck` reads | a line that ends in a spoken polite form (해요체: 달라요, 바꿔요, 있거든요), which E4 does not list (`wordy`) | a 해요체 line the reviewer lets through; text `deck` does not read (master, layouts, charts, SmartArt, embedded objects, text inside pictures) |
| content the source deck lacked | E7: every slide's `from`, and the person's added card for a new slide | `unsourced`, only with a `source_file`: every slide in the first round, and in a later round each slide added or rewritten since the last review | false source pages without a `source_file`; everything when `source_slides` is null; a page whose content is a picture, a chart or on the master, which `pages` does not print |
| the aim, plan or strategy in plain text | E6 runs and literals | `exposed` | a paraphrase the reviewer misses; what `hidden` leaves out |
| words only the slide file carries | E4 and E6 on everything `deck` reads (E9) | nothing: no reviewer reads the slide file, only the shown copy and the storyline | a paraphrase of the ask, aim or plan in the file's title, its alt text or any other field `deck` reads; any text in the fields `deck` does not read: the category property, hyperlink tooltips, shape names and the file name |

Copy rewritten after the review is caught by F6; nothing proves the reviewer read it (see below).

### What the stamp does not prove

- That a reviewer ran. Nothing attests the reviewer's run: an agent could write an empty review itself. F6 proves that a review was recorded for the final shown copy, not that anyone read it.
- That the person read the purpose card. The hook checks that the card showed the registered purpose word for word and that the answer was the confirm label.
- That the person, and not the agent, answered the card. The hook reads what it is given: an agent that can run commands can pipe a made-up card answer into `hooks/gate.py card-answer` itself, and the log then shows a confirmation like any other.
- That the confirmed purpose matches the log when the log holds no `start` for the document (a fresh clone, a deleted log): then the job file is checked alone.
- That nobody edited the files. The job file, the findings file and the event log are plain files that an agent with file access can edit. The cross-checks raise the cost of a false stamp from one edited file to two forged ones; they do not make it impossible.
- That the engine computed the hash. The hash has no secret key, so anyone can recompute it.
- That the review count is complete. Renaming the document or deleting the event log (it is not committed) starts a new history: the round limit and the cross-checks start again.
- That a copy sent elsewhere is the stamped text. A write through a connector or an artifact leaves no local file, and no hook sees it.
- That a change claim carries an amount. D4 accepts any number, so a date or a year ("in 2024", "by 6 May") passes it.
- That `source_slides` is the source deck's real count, or that a slide's `from` is true. The writer declares both; only the reviewer checks `from`, and only when the skeleton names a readable `source_file`. With `source_slides: null` nothing is compared.
- That the file sent is the file `deck` checked. The job records its hash; the engine cannot see what is sent, and the Stop hook sees only .pptx files in the document's own folder. Text on the slide master and layouts, in charts, SmartArt and embedded objects, and text inside pictures, is not read.
- That nothing shown gives a hidden item away. E6 catches a run of a hidden sentence (two English words, or 4 Korean syllables over 2 words) and listed literals, not a paraphrase or a shorter run; the reviewer's `exposed` check is the real one, and it is probabilistic. The limits of E3 and E5 are provisional.

`python tools/lt_check.py stamp <doc>` writes a standalone stamp (`engine: false`) for a harness that cannot run the engine. It records only that the S and D rules passed. `lt_check.py verify` accepts it and says it is not an engine stamp; `logicstack.py verify`, the `Stop` hook and the CI recipe below refuse it. To bring such a document under the engine: `ENGINE start <task> <doc> --adopt`.

## 3. Where it is enforced

Takeaway: the further down the table, the harder to skip.

| point | what enforces it | can it be skipped |
|---|---|---|
| deciding to open a job | the session-start note and the skill descriptions | yes, both are text |
| the purpose | only the Claude Code card-answer hook records the person's confirmation, and a deck's exposure and hidden answers; the engine refuses intake without them (O2, E1) and a skeleton whose purpose differs (S15) | not through the engine; in a harness without the hook no job passes intake |
| the order of the steps | the engine refuses a command the current stage does not accept | not through the engine; an agent that never opens a job is not in it |
| before a write | Claude Code `PreToolUse` hook refuses a `Write`, `Edit` or `MultiEdit` of a markdown file in a deliverables folder that has no job, whose job was dropped, or whose skeleton has not passed | yes: outside the folders named in `.logicstack.json`, and by any other tool (a shell command, a connector, an artifact), which the hook never sees |
| right after a write | Claude Code `PostToolUse` hook runs the document rules after a `Write`, `Edit` or `MultiEdit` of a document that has a skeleton | yes: by having no skeleton, or by writing with another tool |
| at the end of a turn | Claude Code `Stop` hook, inside a project (the nearest folder with `.logicstack.json` or `.git`), blocks once while a job has no stamp (unless it waits in intake, for its purpose confirmation or its inputs, with no text yet, or was dropped), a skeleton has no valid engine stamp, a markdown file in a deliverables folder has none, whatever wrote it, or a .pptx beside a stamped deck for people outside, changed after its job started, has not passed the deck check against the stamp | it blocks once, then shows the list to the person and lets the turn end, so a session cannot be trapped; it does not block while a subagent runs in the background; a document outside the deliverables folders with no job and no skeleton is not seen, nor is a copy sent to a connector, nor anything when the working directory is in no project |
| on commit or merge | `ENGINE verify` in pre-commit or CI, which accepts only an engine stamp | not without changing the repository's settings |
| the rules themselves | CI: every rule has a proving test, `RULES.md` matches the code, the skills match the specs | no |

Harnesses wire person channels through `hooks/hooks.json`, `hooks/cursor-hooks.json` (Grok Build; file name kept) or `tools/install_harness.py`. Without a person channel a job cannot pass intake; `lt_check.py` can still check a skeleton and a document, and the last two rows still apply.

To require the gate in your own repository, add a CI step:

```text
for f in reports/*.md; do python path/to/logicstack/tools/logicstack.py verify "$f" || exit 1; done
```

## 4. Measuring

`ENGINE log <folder>` reads the event log the engine keeps in `<project>/.logicstack/log.jsonl` and prints, each with its denominator: jobs started (one per document; a restarted job counts once), jobs stamped, dropped and still open, jobs waiting for a purpose confirmation, the purpose corrections the person made out of the purpose cards answered, intake answers by source, reviews, and gate failures by rule. The engine also counts each document's review rounds from this log, so keep it.

The log holds only jobs. A request that never opened a job is not in it. To know how often the agent opens a job when it should, count the requests from the conversation history and compare.

## 5. Changing a rule

1. A correction given twice for the same kind of mistake becomes a rule candidate. Once is a fix.
2. Try the highest level first: can the engine's stages or the skeleton make the mistake impossible? Can a lint rule find it in the text? Does it need the reviewer's understanding? Only if none of these work does it become a line in a guide.
3. Add the rule together with a test that reproduces the mistake: a mutation in `tests/test_rules.py`, or a case in `tests/test_engine.py` for a rule that fires through the stages. If the rule does not fire, it is not added.
4. Regenerate the table: `python tools/lt_check.py rules > RULES.md`.
5. A rule that blocks correct writing twice for the same cause gets fixed, not waived a third time. Both cases go into the tests as text that must pass.
6. A rule whose mistake can no longer occur is deleted with its test.

## 6. Changing or adding a task

A task is `specs/<task>/spec.json` (the inputs, the question types, the form) and `specs/<task>/guide.md` (the prose). Edit them, run `python tools/gen_skills.py`, and add one stamped example under `examples/<task>/`. CI fails when a generated skill differs from its spec.

## 7. What a report says about the gates

- Against the confirmed purpose: what the document now makes possible, and what still has to happen for the end state to be reached.
- The stamp line as the engine printed it: the task, `reviewed`, the review rounds, `skeleton_first`, the assumed inputs, `purpose=card`, and for a deck `exposure` (and `exposed_kept` for a deck for people outside).
- For a deck for people outside: whether the slide file that will be sent passed `deck`, with its hash, and each shown line the person kept on the exposed card (`exposed_kept`), with the hidden item the reviewer found it gives away.
- How many waivers the document carries, and their reasons.
- Which findings were marked resolved without a change, and why.
- What is unverified.
