# logicstack

An engine and a set of skills that make an agent structure its reasoning before it writes business documents, and that refuse the next step when the structure is missing.

[한국어 안내](README.ko.md)

Agents write fluent documents that bury the answer, recommend without criteria, and narrate their own process. Telling them to "be logical" is advice, and advice is skipped. logicstack puts the procedure in a program:

- One **task** per kind of business deliverable: a report, a decision request, a strategy, a work plan, a market analysis, a research brief, a slide storyline. Each task is a small spec file.
- The **engine** opens a job for a document and keeps its stage in a file: inputs, skeleton, draft, review, stamp. It refuses a step whose earlier step has not passed.
- The engine first lists what the work needs from the person. The agent fills what it can from the conversation and asks only for the rest.
- The agent writes a **skeleton** before any prose: the question, the conclusion, the groups of grounds, and for a choice the full option x criterion grid. A script rejects a skeleton with holes in it.
- The document is checked against the skeleton: conclusion first, one heading per group, numbers on every claimed change, no vague conditions, no work log.
- An **independent agent** that did not write the document tries to break its reasoning. A finding survives only if it quotes the document exactly.
- A **stamp** records that all of this passed for exactly this text, and whether the review read the final text. Edit the text and the stamp is void.
- In Claude Code, **hooks** tell the agent about the engine when a session starts, refuse a write into a deliverables folder that has no job, run the checks after every write, and stop the agent from ending its turn while a job, or a file in a deliverables folder, has no stamp.

## Install

Claude Code:

```text
/plugin marketplace add blazethrottle/logicstack
/plugin install logicstack@logicstack
```

Or try it without installing: `claude --plugin-dir /path/to/logicstack`.

Cursor and other harnesses: copy or link `skills/` and `agents/` into the folder your harness reads, and see [docs/harness.md](docs/harness.md). There are no hooks outside Claude Code. The engine still refuses out-of-order steps there, because the order lives in the engine and not in a hook.

Requires Python 3.9 or later on the PATH as `python3`, `python` or `py -3`. No packages. On Windows the Claude Code hooks run under Git Bash, so install Git for Windows.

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
python tools/logicstack.py start decision reports/pricing.md   # open a job; the document must not exist yet
python tools/logicstack.py next reports/pricing.md             # what the current stage needs
python tools/logicstack.py answer reports/pricing.md decider --source user --value "Head of sales"
python tools/logicstack.py check reports/pricing.md            # run the stage's gate; on pass, move on
python tools/logicstack.py review reports/pricing.md           # record the independent review
python tools/logicstack.py stamp reports/pricing.md            # record the pass
python tools/logicstack.py verify reports/pricing.md           # is the stamp still valid?
python tools/logicstack.py status .                            # jobs under a folder and their stage
python tools/logicstack.py log .                               # how many jobs started, stamped, failed which rule
```

The rules are listed in [RULES.md](RULES.md), which is generated from the code. The process is in [docs/PROCESS.md](docs/PROCESS.md). One worked example per task is in [examples/](examples/).

To make the hooks guard a folder, name it in `.logicstack.json` at the root of your project: `{"deliverables": ["reports"]}`. Every markdown file in that folder then needs an engine stamp before the agent can end its turn without being stopped once.

## What is enforced, and what is not

Takeaway: the higher the row, the harder it is to skip.

| level | enforced by | catches |
|---|---|---|
| order | the engine's stages | prose before the skeleton, a stamp before a review, a step taken out of turn |
| inputs | the task spec, rule S13 | starting without knowing who decides, by when, or what is fixed |
| type | the skeleton rules | a conclusion that does not answer the question, one-option "choices", judgments without criteria, a plan with no owner or date, no stated risk |
| lint | the document rules | buried conclusion, vague conditions, changes without numbers, work logs, long flat lists |
| review | `logic-adversary`, quote check | overlap, gaps, leaps, claims beyond the data |
| gate | stamp, hooks, CI | reporting a draft as done, calling an edited text "reviewed" |

Known limits:

- Whether the agent opens a job at all still rests on text: the session-start note and the skill descriptions. A document written outside a deliverables folder with no job is not seen by anything.
- The write hooks see only `Write`, `Edit` and `MultiEdit`. A file written by a shell command or a connector is caught only at the end of the turn, and only inside a deliverables folder. A copy sent to a connector is not covered by the stamp.
- The engine records that the skeleton passed before the document was registered. It cannot see prose drafted somewhere else first.
- Overlap and leaps of logic need understanding, so they rest on the review agent. That layer is probabilistic, and its independence is not checked by code.
- A review of a text that keeps changing does not converge. The engine takes at most two review rounds and records `reviewed: before-edit` when the text changed after the last one.
- The deck task stamps the storyline document. It does not check a slide file: many decks keep titles in plain text boxes, where a script cannot tell which text is the title.
- The word lists cover English and Korean.
- Tested so far on a small number of real documents. Expect false positives; waive them on the line with a reason and open an issue.

## Rules are proven or they do not exist

Every rule has a test that breaks a passing example in exactly the way the rule forbids and checks that the rule fires. A rule without such a test fails the test run. CI also checks that `RULES.md` matches the code, that the generated skills match their specs, and that the shipped examples carry a valid stamp.

```text
python tests/test_rules.py     # every rule fires on its mutation; runs the engine tests too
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
