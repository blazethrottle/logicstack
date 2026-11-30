# logicstack

Skills that make an agent structure its reasoning before it writes, and gates that fail the work when the structure is missing.

[한국어 안내](README.ko.md)

Agents write fluent documents that bury the answer, recommend without criteria, and narrate their own process. Telling them to "be logical" is advice, and advice is skipped. logicstack turns the advice into checks:

- The agent writes a small **skeleton** file first: the question, the conclusion, the groups of grounds, and for a choice the full option x criterion grid. A script rejects a skeleton with holes in it.
- The document is checked against the skeleton: conclusion first, one heading per group, numbers on every claimed change, no vague conditions, no work log.
- An **independent agent** that did not write the document tries to break its reasoning. A finding survives only if it quotes the document exactly.
- A **stamp** records that all of this passed for exactly this text. Edit the text and the stamp is void.
- In Claude Code, **hooks** run the checks after every write and stop the agent from ending its turn while a deliverable has no valid stamp.

## Install

Claude Code:

```text
/plugin marketplace add blazethrottle/logicstack
/plugin install logicstack@logicstack
```

Or try it without installing: `claude --plugin-dir /path/to/logicstack`.

Cursor, Grok Bot and other harnesses: copy or link `skills/` and `agents/` into the folder your harness reads, and see [docs/harness.md](docs/harness.md). There are no hooks outside Claude Code, so the skills tell the agent to run the last gate itself.

Requires Python 3.9 or later on the PATH as `python`. No packages.

## Use

Type `/logicstack:logic-mode` followed by the work, or just ask for a report, a recommendation or an analysis. The router picks the skills.

Takeaway: one router, five skills that shape the thinking, four that shape a deliverable, one that keeps the rules honest.

| skill | what it does |
|---|---|
| `logic-mode` | Router. Frames the question, picks the skills below, ends in the gate |
| `frame-the-question` | Turns a request into the question to answer and the response you want |
| `split-and-group` | Splits a whole, or sorts a pile, into parts with no overlap, no gap and one basis |
| `so-what-check` | Draws a conclusion from material and proves the material supports it |
| `set-criteria` | Sets criteria when none were given and evaluates every option on each |
| `logic-gate` | Skeleton check, document check, independent review, stamp |
| `write-report` | Status, results, summaries |
| `decision-request` | Asking a person for a choice or an approval |
| `market-analysis` | Markets, competitors, business situations |
| `slide-storyline` | A deck as an argument, before any slide is drawn |
| `encode-the-lesson` | Turns a correction given twice into a check that fails |

## The gates

```text
python tools/lt_check.py skeleton report.logic.json     # 1. is the reasoning complete?
python tools/lt_check.py doc report.md                  # 2. does the document follow it?
python tools/lt_check.py findings report.findings.json --doc report.md   # 3. which review findings are real?
python tools/lt_check.py stamp report.md --findings report.findings.json # 4. record the pass
python tools/lt_check.py verify report.md               # 5. is the stamp still valid?
```

The rules are listed in [RULES.md](RULES.md), which is generated from the code. The process is in [docs/PROCESS.md](docs/PROCESS.md). A worked example is in [examples/](examples/).

## What is enforced, and what is not

Takeaway: the higher the row, the harder it is to skip.

| level | enforced by | catches |
|---|---|---|
| structure | the skeleton file must exist and parse | starting to write without a question or a conclusion |
| type | `lt_check skeleton` | a conclusion that does not answer the question, one-option "choices", judgments without criteria, no stated risk |
| lint | `lt_check doc` | buried conclusion, vague conditions, changes without numbers, work logs, long flat lists |
| review | `logic-adversary` + `lt_check findings` | overlap, gaps, leaps, claims beyond the data |
| gate | stamp, hooks, CI | reporting a draft as done |

Known limits:

- A document written with no skeleton is not seen by the hooks. The skills require the skeleton; a repository can require it with `lt_check verify` in pre-commit or CI.
- Overlap and leaps of logic need understanding, so they rest on the review agent. That layer is probabilistic.
- The word lists cover English and Korean.
- Tested so far on a small number of real documents. Expect false positives; waive them on the line with a reason and open an issue.

## Rules are proven or they do not exist

Every rule has a test that breaks a passing example in exactly the way the rule forbids and checks that the rule fires. A rule without such a test fails the test run. CI also checks that `RULES.md` matches the code and that the shipped examples carry a valid stamp.

```text
python tests/test_rules.py
```

To add or change a rule, see [CONTRIBUTING.md](CONTRIBUTING.md).

## Credits

The enforcement design follows ideas from [pstack](https://github.com/cursor/plugins/tree/main/pstack) by Lauren Tan: fix mistakes at the highest level that can hold them, prove every check fails on a real mistake, and keep only review findings that are proven. pstack applies them to code; logicstack applies them to documents. No pstack text or code is included.

The reasoning methods (answer first, non-overlapping groups, "so what / why so", explicit criteria) are long-established practice in structured business writing. All skill text and examples here are original.

## License

MIT
