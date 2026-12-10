# logicstack

An engine and a set of skills that make an agent structure its reasoning before it writes business documents, and that refuse the next step when the structure is missing.

[한국어 안내](README.ko.md)

Agents write fluent documents that bury the answer, recommend without criteria, and narrate their own process. Telling them to "be logical" is advice, and advice is skipped. logicstack puts the procedure in a program:

- One **task** per kind of business deliverable: a report, a decision request, a strategy, a work plan, a market analysis, a research brief, a slide storyline. Each task is a small spec file.
- The **engine** opens a job for a document and keeps its stage in a file: intake, skeleton, draft, review, stamped. It refuses a step whose earlier step has not passed.
- Every job is driven by its **purpose**: why the work is done, what it is for, what the person wants to achieve, and the end state that must be reached. The agent drafts the four parts from the conversation; the purpose counts only when the person confirms it on a card. Nothing else moves before that. The gates then check whether the document serves this purpose; passing them is not the goal.
- The engine then lists what the work needs from the person. The agent fills what it can from the conversation and asks only for the rest.
- The agent writes a **skeleton** before any prose: the question, the conclusion, the groups of grounds, and for a choice the full option x criterion grid. A script rejects a skeleton with holes in it.
- The document is checked against the skeleton: conclusion first, one heading per group, numbers on every claimed change, no vague conditions, no work log.
- A **deck that people outside will see** keeps two layers: the hidden logic, and the few words each slide shows. Nothing shown may state your aim, ask, plan or strategy, no Korean written polite ending reaches a slide, a slide whose content the source deck lacks needs the person's card, the stamp carries only shown copy a review read, and the slide file is checked against the stamp before it is sent.
- An **independent agent** that did not write the document tries to break its reasoning. A finding survives only if it quotes the document exactly.
- A **stamp** records that all of this passed for exactly this document and skeleton, and whether the review read the final text. Its hash covers the text and every claim the stamp makes. Edit the document, the skeleton or the stamp and the stamp is void.
- **Hooks** (Claude Code, Grok, Grok Build via `install_harness.py`) tell the agent about the engine when a session starts, record purpose confirmation on a person channel, refuse a write into a deliverables folder that has no job, run the checks after every write, and stop the agent from ending its turn while a job, or a file in a deliverables folder, has no stamp.

## Install

Claude Code:

```text
/plugin marketplace add blazethrottle/logicstack
/plugin install logicstack@logicstack
```

Or try it without installing: `claude --plugin-dir /path/to/logicstack`.

Grok Build, Grok and other harnesses: keep the whole logicstack folder in one place and link its `skills/` into the folder your harness reads (or run `python tools/install_harness.py`). Every skill runs the engine in `tools/` and reads `specs/` two folders above itself, so a skill moved out of the folder cannot find them. See [docs/harness.md](docs/harness.md). Purpose confirmation needs a person channel: the card-answer hook (Claude AskUserQuestion / Grok AskQuestion), the prompt-confirm hook on the person's next chat label, interactive `confirm-purpose`, or unattended `adopt-purpose` from an approved work definition. A non-interactive agent command cannot confirm a purpose. On disk, Grok Build still uses `~/.cursor/` paths and `cursor_version` hook fields; those names stay for compatibility.

Requires Python 3.9 or later on the PATH as `python3`, `python` or `py -3`. No packages. On Windows the hooks run under Git Bash, so install Git for Windows.

## Use

Ask for a report, a recommendation, a plan or an analysis. With the plugin installed, the session already knows to open a job. You can also start by hand: `/logicstack:logic-mode`, or a task skill by name.

Takeaway: seven task skills start automatically or by name; the thinking skills are called by the engine's guidance or by name.

| skill | task | what it is for |
|---|---|---|
| `write-report` | `report` | status, results, summaries of work done |
| `decision-request` | `decision` | asking a person for a choice or an approval |
| `strategy` | `strategy` | a direction, priorities, what to stop |
| `work-plan` | `plan` | who does what by when |
| `market-analysis` | `market-analysis` | markets, competitors, business situations |
| `research-brief` | `research` | what the sources support about a question |
| `slide-storyline` | `slides` | a deck as an argument, before any slide is drawn |
| `logic-mode` | | router: picks the task and opens the job |
| `frame-the-question`, `split-and-group`, `so-what-check`, `set-criteria` | | thinking skills (by name only) |
| `logic-gate` | | reference for the engine, the files and the stamp (by name only) |
| `encode-the-lesson` | | turns a correction given twice into a check that fails (by name only) |

The task skills are generated from `specs/<task>/`, which the engine also reads. A skill cannot say one thing while the engine checks another.

## The engine

```text
python tools/logicstack.py tasks                               # the tasks and what each is for
python tools/logicstack.py start decision reports/pricing.md   # open a job; the document must have no text yet
python tools/logicstack.py start report reports/q3.md --adopt  # open a job for a document that already has text
python tools/logicstack.py purpose reports/pricing.md --why="..." --for="..." --achieve="..." --state="..."
                                                               # register the purpose; the person confirms it on a person channel
python tools/logicstack.py confirm-purpose reports/pricing.md  # interactive TTY only: the person confirms the proposal
python tools/logicstack.py adopt-purpose reports/pricing.md --from work.json --unattended
                                                               # unattended only: adopt a matching approved work definition
python tools/logicstack.py next reports/pricing.md             # what the current stage needs; first, the purpose card
python tools/logicstack.py answer reports/pricing.md decider --source user --value="Head of sales"
python tools/logicstack.py assemble reports/pricing.md         # draft: write the document from the skeleton and pricing.fragments.json, then check
python tools/logicstack.py check reports/pricing.md            # run the stage's gate; on pass, move on
python tools/logicstack.py review reports/pricing.md           # record the independent review
python tools/logicstack.py stamp reports/pricing.md            # record the pass
python tools/logicstack.py verify reports/pricing.md           # is there a valid engine stamp, and is the job stamped?
python tools/logicstack.py shown reports/deck.md              # only what the audience of a deck for people outside sees
python tools/logicstack.py build reports/deck.md deck.pptx    # after the stamp: assemble the slide file from it (--pictures DIR), then deck (experimental)
python tools/logicstack.py deck reports/deck.md deck.pptx     # before sending: the slide file shows only the stamped shown layer
python tools/logicstack.py pages source.pptx                 # the text of a .pptx page by page, such as the source deck a reviewer checks
python tools/logicstack.py drop reports/pricing.md             # abandon the job and remove its stamp; the files stay
python tools/logicstack.py migrate reports/pricing.md          # once: rewrite a stamp from an earlier engine version
python tools/logicstack.py status .                            # jobs under a folder and their stage
python tools/logicstack.py log .                               # how many jobs started, stamped, failed which rule
```

The rules are listed in [RULES.md](RULES.md), which is generated from the code. The process, the stamp's fields and the migration of old stamps are in [docs/PROCESS.md](docs/PROCESS.md). One worked example per task is in [examples/](examples/). The engine's guidance and the skill text are in English.

To make the hooks guard a folder, name it in `.logicstack.json` at the root of your project: `{"deliverables": ["reports"]}`. Every markdown file in that folder then needs an engine stamp before the agent can end its turn without being stopped once.

## What is enforced, and what is not

Takeaway: the higher the row, the harder it is to skip.

| level | enforced by | catches |
|---|---|---|
| purpose | the purpose card, rules O2 and S15 | work toward a goal the person never confirmed, a skeleton that drifts from the confirmed purpose |
| order | the engine's stages | prose before the skeleton, a stamp before a review, a step taken out of turn |
| inputs | the task spec, rule S13 | starting without knowing who decides, by when, or what is fixed |
| type | the skeleton rules | a conclusion that does not answer the question, one-option "choices", judgments without criteria, a plan with no owner or date, no stated risk |
| lint | the document rules | buried conclusion, vague conditions, changes without numbers, work logs, long flat lists |
| exposure | the person's exposure answer, rules E1 to E9 and F6 | a deck for people outside that shows your aim, ask, plan or strategy, explains at length, uses written polite endings, adds slides to the source deck without the person's say, carries copy no review read, or whose slide file differs from the stamp |
| review | `logic-adversary`, quote check | overlap, gaps, leaps, claims beyond the data |
| gate | stamp, hooks, CI | reporting a draft as done, calling an edited text "reviewed" |

Known limits:

- Only the person confirms a purpose, on a person channel (card hook, prompt-confirm hook, interactive confirm-purpose, or unattended adopt-purpose from an approved work definition). A non-interactive agent command cannot confirm a purpose.
- The hook checks that the card showed the registered purpose word for word and that the answer was the confirm label. It cannot see whether the person read it, nor whether the person answered at all: an agent that can run commands can pipe a made-up card answer into the hook itself.
- Whether the agent opens a job at all still rests on text: the session-start note and the skill descriptions. A document written outside a deliverables folder with no job is not seen by anything.
- The write hooks see only `Write`, `Edit` and `MultiEdit`. A file written by a shell command is caught only at the end of the turn, and only inside a deliverables folder. A write through a connector or an artifact leaves no local file, so no hook sees it, and the stamp does not cover that copy.
- The engine records that the skeleton passed before the document was registered. It cannot see prose drafted somewhere else first.
- Overlap and leaps of logic need understanding, so they rest on the review agent. That layer is probabilistic. Code checks neither its independence nor that a reviewer ran at all: an agent could write an empty review itself, and the engine cannot tell it from one a reviewer returned.
- The engine refuses findings for a text that changed after it handed out the review. Running `next` after an edit hands out the new text, so findings about the old text can then be recorded against it.
- A review of a text that keeps changing does not converge. The engine takes at most two review rounds per document (three for a deck for people outside, whose stamp needs a review of its final shown copy), counted across its jobs in the event log, so dropping or restarting a job does not reset them while the log is kept. Renaming the document or deleting the log (it is not committed) starts the count again. A job with no review of its own cannot be stamped, so a document whose two rounds were used by an earlier job stays a draft. When the person confirms a new purpose, the reviews made before it no longer count toward the stamp or the limit of this job, so the new purpose gets its own review. The stamp records `reviewed: before-edit` when the document or the skeleton changed after the last review.
- The job file, the findings file and the event log are plain files that an agent with file access can edit, and the stamp's hash has no secret key. `stamp` and `verify` check the job's reviews against the log, so a false stamp takes two forged files instead of one edit; that makes it harder, not impossible. In a folder without job files (for example a repository that does not commit them), a stamp computed by hand passes `verify`.
- A document stamped by the previous engine version needs `logicstack.py migrate` once before `verify` accepts it. The migrated stamp says `purpose: "none (migrated)"`: no person confirmed a purpose for it. A stamp from before the purpose step that was not migrated does not count; open the job again.
- The `Stop` hook looks at the whole project, so it also reports another session's unstamped job in the same repository.
- A deck's exposure (external or internal) and what must stay hidden are the person's answers on a card, recorded only by the card-answer hook; like the purpose, a made-up card answer piped into the hook cannot be told apart.
- For a deck for people outside, the limits on headline length and text per slide (E3, E5) are provisional, kept in `specs/slides/spec.json` to be tuned. E6 is a cheap net: it catches a run of a hidden sentence (two English words in a row, or in Korean at least 2 words and 4 syllables, compared without spaces or particles) or a listed literal, not a paraphrase; the reviewer does the real check.
- A slide whose content the source deck lacks is marked `new` and goes in only with the person's approval on the added card, recorded by the hook like the other cards (E7). The source deck's page count and each slide's source pages are the writer's declaration; only the reviewer checks them, when it is handed the source deck.
- `logicstack.py build` is experimental. It lays every slide out in one fixed layout (a title, lines of text, a table, one picture), which leaves much of a slide empty and has no place for number cards, steps, role cards or full-bleed pictures. Check every slide by eye before you send a file it built. The next release reworks it.
- `logicstack.py deck` checks the .pptx it is given and records its hash per file; it cannot see that the file sent is that file. It reads the slide text, speaker notes, comments, alt text and the file's title, subject, keywords and description: text on the slide master and layouts, in charts, SmartArt and embedded objects, and text inside pictures, is not read. The `Stop` hook reports a .pptx beside a stamped deck for people outside that has not passed. For an internal deck it only reports.
- A slides job stamped before the exposure inputs existed keeps verifying: its stamp records no `spec_version`. Once it is edited or its purpose changes, the current rules apply and the person answers the exposure card.
- The word lists cover English and Korean, and they lean towards missing a case rather than blocking correct prose. D4 accepts any number as the amount of a change, so a date or a year satisfies it.
- Tested so far on a small number of real documents. Expect false positives; waive them on the line with a reason and open an issue.

## Rules are proven or they do not exist

Every rule has a test that breaks a passing example in exactly the way the rule forbids and checks that the rule fires. A rule without such a test fails the test run. CI also checks that `RULES.md` matches the code, that the generated skills match their specs, and that the shipped examples carry a valid engine stamp.

```text
python tests/test_rules.py     # every rule fires on its mutation; runs the engine tests too
python tests/test_engine.py    # the engine refuses out-of-order steps; the docs name only real commands
python tests/test_hooks.py     # each hook answers its event
python tests/test_skills.py    # every skill has a name and a description
python tools/gen_skills.py --check
```

To add or change a rule or a task, see [CONTRIBUTING.md](CONTRIBUTING.md).

## Credits

The enforcement design follows ideas from [pstack](https://github.com/cursor/plugins/tree/main/pstack) by Lauren Tan: fix mistakes at the highest level that can hold them, prove every check fails on a real mistake, and keep only review findings that are proven. pstack applies them to code; logicstack applies them to documents. No pstack text or code is included.

The reasoning methods (answer first, non-overlapping groups, "so what / why so", explicit criteria) are long-established practice in structured business writing. All skill text and examples here are original.

## License

MIT
