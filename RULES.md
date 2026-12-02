| rule | enforced by | what it requires |
|---|---|---|
| S1 | type | There are one or two questions, each a single sentence |
| S2 | type | The expected response is one of understand / feedback / decide / act |
| S3 | type | The conclusion answers the kind of question asked (whether -> yes/no, which -> one of the options) |
| S4 | type | A which-question uses the explain form |
| S5 | type | There are 2 to 5 groups, each with a title and the basis it was split on |
| S6 | lint | No group holds more than 70% of the items (when there are 6 or more) |
| S7 | lint | The same item does not appear in two groups |
| S8 | type | Every item is a fact with a source, a judgment with a criterion, or an unknown with how it could be found |
| S9 | type | The explain form has 2+ options, 2 to 4 criteria each with a reason, and every option x criterion cell filled |
| S10 | type | An explain-form conclusion names the criteria it rests on |
| S11 | type | A document that asks for a decision or action states the risks and what happens if nothing is done |
| S12 | type | Unverified items are listed (an explicit empty list when there are none) |
| S13 | type | Every required input of the task is answered and carries its source (user, document or assumed) |
| S14 | type | A how-question lists the method: who does what by when |
| S15 | type | The skeleton carries the purpose in four parts (why, for, achieve, state), equal to the purpose the person confirmed |
| T1 | type | The question type, the expected response and the form fit the task's spec |
| L1 | lint | A slide title (an external deck: the slide's hidden point) states its point as a sentence, not a topic label such as 'Market overview' |
| L2 | type | Each slide names the group it proves and its evidence, and a slide that carries a number names its source |
| L3 | lint | The storyline document lists the skeleton's slide titles (an external deck: the shown headlines) as numbered items, in the same order |
| E1 | type | A deck's exposure, and for an external deck what must stay hidden, are the person's own answers on a card; exposure is one of the exposure card's two fixed labels (External or Internal, 외부 or 내부), never text the person typed |
| E2 | type | An external deck's skeleton keeps two layers: each slide's hidden point (no title) and its shown headline and body, every word the audience sees; and a hidden list that carries the person's hidden answer and the goal word for word |
| E3 | lint | A shown headline is short. Provisional limit, set in the slides spec: 30 characters without spaces when it holds Hangul, otherwise 12 words |
| E4 | lint | No shown line has a Korean polite or written sentence ending (입니다, 습니다, 합니다, 됩니다, 드립니다, 십시오, 세요, 해요, 예요, 이에요 and their variants), at its end or before a connective or more text (입니다만, 합니다. ...), with zero-width characters dropped; a proper name listed in names is exempt; a line that ends in a noun or a phrase passes, and so do a plain ending (아니다) and the connective -니까 (원하니까) |
| E5 | lint | A slide shows little. Provisional limit, set in the slides spec: headline, body and the one table's cells together 120 characters without spaces when they hold Hangul, otherwise 40 words, and at most 4 body lines (table rows are not body lines) |
| E6 | lint | No shown line shows a hidden literal or a run of a hidden sentence: two content words in a row in English or when one holds a number or a Latin letter, or in Korean a run of 2 or more content words and 4 or more syllables compared without spaces and particles. A run made only of the purpose's for words, the names and section labels does not count. A cheap net: the independent reviewer does the real check |
| E7 | type | An external deck declares the source deck's slide count (or null when the material names none: then nothing is compared). With a source deck, every slide declares in from the pages its content comes from, within the source deck, or new; a new slide needs the person's approval on the added card, which only the card-answer hook records, tied to that slide's shown words and to the log. A source_file the skeleton names must be there |
| E8 | lint | An external deck's storyline says in its first three lines that it is for the presenter only, lists every hidden item before the first slide, and keeps under each numbered headline that slide's shown body lines and its point on a line marked hidden |
| D1 | lint | The conclusion sentence is in the first 12 lines |
| D2 | lint | Every group title appears as a heading |
| D3 | lint | No vague conditions (as needed, as appropriate, depending on the situation) |
| D4 | lint | A sentence that claims a change carries a number (improved, increased, reduced) |
| D5 | lint | The document is not a chronological work log (3+ sentences opening with first / then / next) |
| D6 | lint | A table or code block is preceded by a takeaway line |
| D7 | lint | No flat list has more than 5 items |
| D8 | lint | A stated count ('three reasons') matches the table or list that follows it |
| W1 | lint | A waiver carries a reason |
| E9 | gate | The deck file of an external deck shows only its stamped shown layer: the same number of slides, every stamped headline, no other text (page numbers and the declared footer aside), no speaker notes and no comments; E4 and E6 also read its alt text and its title, subject, keywords and description. The check is kept per file hash and against the log, and the turn does not end while a slide file beside a stamped external deck has not passed |
| F1 | review | A review finding survives only with a rule, a reason and an exact quote from the document of at least 8 letters or digits (spaces and punctuation aside); on an external deck a quote that is one whole shown line survives at any length. review prints each finding it drops, with why |
| F2 | gate | A stamp calls the review current only when neither the document nor the skeleton changed after the last review |
| F3 | gate | A document takes at most two review rounds (three for a deck for people outside), counted across all its jobs; reviews made before a newly confirmed purpose do not count in that job |
| F4 | review | On a job with a confirmed purpose, a missing finding survives only when its purpose_part quotes words (at least two words or 10 letters) of the purpose's achieve or state part that cannot be reached without what it asks to add |
| F5 | gate | The review of an external deck records what the reviewer inferred from the shown copy alone, before reading the rest: what the presenter wants and plans |
| F6 | gate | An external deck is stamped only with shown copy a review read: each review records the shown layer, and the stamped one differs from the last review's only by deleted lines or slides. Hidden-layer and storyline edits stay reviewed: before-edit |
| F7 | gate | On an external deck an exposed finding whose quote is still on a shown line closes only when the line changes or the person keeps it on the exposed card, which shows the line and the hidden items word for word and which only the card-answer hook records, tied to that line and those items and to the log; a resolved reason does not close it. The stamp records exposed_kept, and verify and next name each kept line |
| O1 | gate | The skeleton passes before the document has text, unless the job records that it adopted an existing one |
| O2 | gate | The person confirmed the purpose on a card before the skeleton: no job passes intake without it |
| G1 | gate | Done means an engine stamp whose hash covers the current document, the skeleton and every claim of the stamp, with its job stamped |
