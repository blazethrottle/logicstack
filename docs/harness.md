# Using logicstack in each harness

The skills are plain markdown, and the engine and the checker are two Python files, so they run anywhere an agent can read a file and run a command. What differs is how much is enforced without the agent's cooperation.

Takeaway: a job needs the person's purpose confirmation, which only the Claude Code card-answer hook records, so only Claude Code runs a job through the engine.

| harness | skills | review agent | hooks | what enforces the gate |
|---|---|---|---|---|
| Claude Code | installed as a plugin, invoked as `/logicstack:<name>` | `logicstack:logic-adversary` subagent | yes | the purpose card, the engine's stages and the hooks, plus CI if you add it |
| Cursor | keep the whole logicstack folder on disk (the skills call `tools/` and `specs/`), and link its `skills/` into `.cursor/skills/` or `~/.cursor/skills/` | spawn a general subagent and give it `agents/logic-adversary.md` as its brief | no | none for a job: no purpose can be confirmed, so no job passes intake; `lt_check.py` checks a skeleton and a document |
| Other agents | point the agent at `skills/logic-mode/SKILL.md` and tell it where the folder is | a second agent or a fresh session with `agents/logic-adversary.md` as its brief | no | as Cursor |

## The purpose needs Claude Code

Every job starts with its purpose, and the purpose counts only when the person confirms it by answering a card (`AskUserQuestion`) that the Claude Code card-answer hook records. No engine command confirms a purpose. A harness without Claude Code hooks therefore cannot confirm one, so no job passes intake and the engine cannot run a job to a stamp there. This is a known limit, and there is no fallback: a purpose the agent assumes or reads from a document is the guess the purpose step exists to stop.

## Paths

Skills refer to `<plugin>`: the folder that holds `skills/`, `agents/` and `tools/`. From any `SKILL.md` it is two levels up. The engine is `python <plugin>/tools/logicstack.py`; the rules it runs live in `tools/lt_check.py`. On systems where Python 3 is `python3`, use that. The commands the engine and the hooks print name the interpreter that ran them, so they run as printed.

## The review agent without subagents

In Claude Code, if a subagent cannot be spawned, open a fresh session that has not seen the drafting conversation. Give it three things: `agents/logic-adversary.md`, the document, the skeleton. Save its JSON output beside the document as `<name>.findings.json`. The author's session then runs `logicstack.py review <doc>` and continues from there. A review done in the session that wrote the document does not count.

## Without the engine

A harness that can run `tools/lt_check.py` but not the engine can still check a skeleton and a document, and `lt_check.py stamp <doc>` writes a standalone stamp. It records only that the S and D rules passed for that text: no job, intake or review is behind it. `lt_check.py verify` accepts it and says so; `logicstack.py verify`, the `Stop` hook and the CI recipe in [PROCESS.md](PROCESS.md) refuse it, because done means an engine stamp. `lt_check.py stamp` also refuses a document that has an engine job.

## Claude Code hooks

`hooks/hooks.json` registers five hooks. Each runs `sh hooks/run.sh <mode>`, which starts `hooks/gate.py` with the first of `python3`, `python` and `py -3` that runs Python 3.9 or later. Claude Code runs hook commands with `sh` on macOS and Linux and with Git Bash on Windows. On Windows without Git for Windows, Claude Code runs hooks in PowerShell, where `sh` is usually missing: the hooks then fail, and Claude Code blocks a write when its `PreToolUse` hook fails that way. Install Git for Windows. When no Python is found, the session-start hook tells the person and the other hooks report an error without blocking.

- `SessionStart`: adds a short note to the session: deliverables go through the engine, work starts by confirming the purpose with the person through a card and nothing is written before that, with the command to open a job and the list of tasks, and what the hooks cannot see (below).
- `PreToolUse` on `Write|Edit|MultiEdit`: when the target is a markdown file (`.md` in any case) inside a deliverables folder, it denies the write unless a job exists for the file, the job was not dropped, the person confirmed its purpose, and its skeleton has passed (an adopted job: its purpose was confirmed). A dropped job does not reopen the gate: writing that document again needs a new job. Deliverables folders are named in `.logicstack.json`: `{"deliverables": ["reports"]}`. Every `.logicstack.json` in a folder above the file counts, and links and junctions are resolved first. A config that cannot be read (not UTF-8, a byte order mark, not an object, `deliverables` not a list of folder names) refuses markdown writes below it with exit code 2 and a message that names the file and the fault. In a project without a config this hook denies nothing.
- `PostToolUse` on `Write|Edit|MultiEdit`: when the written file is `<name>.md` or `<name>.logic.json` and both files exist, it runs `lt_check doc`. Failures, and files the checker cannot read, are returned to the agent with exit code 2.
- `PostToolUse` on `AskUserQuestion`: a question with the header `purpose` is the purpose card. The hook hands it to the engine in process (`answer_purpose_card`), which confirms the registered proposal when the question shows its four parts word for word and the answer is a confirm label (`맞다` or `Correct`), keeps any other answer as a correction, and records nothing when the question does not show the proposal or more than one open job waits for a confirmation. This is the only way a purpose is confirmed. A question whose header is `exposure` or `hidden` (a deck's inputs that only the person answers) is recorded in process too, for the one open slides job whose purpose was confirmed before the card, and a later card replaces an earlier answer; this is the only way they are recorded. For any other question: when its header is the id of an input that exactly one open job has, that job's purpose was confirmed before this card, and the job still waits for the input (no value, or only an assumed one), it records the person's answer with the source `user` and names the document. When more than one open job has that input, it records nothing and says which documents they are. It looks for jobs in the same project as the `Stop` hook; outside a project, only in the working directory itself, not below it.
- `Stop`: looks through the project that holds the working directory: the nearest folder at or above it that has `.logicstack.json` or `.git`, so a `cd` into a subfolder hides nothing. With neither (a home folder, for example), it checks nothing and lets the turn end. A document is reported when its job is not stamped, when a skeleton sits beside it without a valid engine stamp, or when it is a markdown file in a deliverables folder without one, whatever wrote it. A job that waits in intake while its document has no text (for its purpose confirmation or its inputs), or was dropped, is not reported. A `*.job.json` whose task and stage are not logicstack ones belongs to another tool and is skipped; one that is not valid JSON is reported. If anything is reported, the hook blocks the stop once with exit code 2. On the next stop it shows the list to the person as a message and exits 0. While a subagent runs in the background (the reviewer, often), the session is paused and nothing blocks.

Only `Write`, `Edit` and `MultiEdit` reach the write hooks. A file written by a shell command, a connector (a docs or drive tool) or an artifact skips them, and the `Stop` hook catches it only as a markdown file inside a deliverables folder, or beside a job or a skeleton. A copy sent to a connector is not covered by the stamp: send only text the engine has stamped.

Folders named `.git`, `.claude` (which holds the plugin cache), `node_modules`, `.venv`, `venv`, `dist` and `build`, and any folder with a `pyvenv.cfg` (a virtual environment), are skipped. A draft you want to keep unstamped should not sit beside a `.logic.json` or a `.job.json` or inside a deliverables folder, or should live in one of those folders.

In any harness, `logicstack.py` refuses a command that the job's stage does not accept. Only the purpose confirmation and a deck's `exposure` and `hidden` answers need the hook, and without them a job stays in intake.

For a deck that people outside will see, the reviewer is also given `logicstack.py shown <doc>`, which prints only the words the audience will see, and runs it before it reads the document and the skeleton. After the stamp, `logicstack.py build <doc> <file.pptx>` assembles the deck file from it and checks it. Before a deck file made or changed any other way is sent, run `logicstack.py deck <doc> <file.pptx>` in any harness: it needs no hook.
