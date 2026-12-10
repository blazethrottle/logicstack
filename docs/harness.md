# Using logicstack in each harness

The skills are plain markdown, and the engine and the checker are two Python files, so they run anywhere an agent can read a file and run a command. What differs is how the person confirms a purpose and how much is enforced without the agent's cooperation.

Takeaway: a job needs a person channel to confirm its purpose. Claude Code, Grok, Grok Build and unattended bots each have a channel; a non-interactive agent command does not.

Service name: the product people open is **Grok Build**. On disk and in hook payloads the paths and fields still say `cursor` (`~/.cursor/hooks.json`, `cursor_version`, `hooks/cursor-hooks.json`) so existing installs keep working. Do not rename those keys.

| harness | skills | review agent | hooks | what enforces the gate |
|---|---|---|---|---|
| Claude Code | install the plugin (`/plugin marketplace add blazethrottle/logicstack` then `/plugin install logicstack@logicstack`) | `logicstack:logic-adversary` subagent | yes (plugin `hooks/hooks.json`) | person channel (AskUserQuestion card), stages, hooks, CI if you add it |
| Grok | keep the whole folder; `python tools/install_harness.py` adds it to `[skills] paths` | spawn a subagent with `agents/logic-adversary.md` | yes: Grok runs the hooks of the Claude Code plugin (`grok inspect` lists them under Hooks), so install the plugin rather than a second hook file | person channel, stages, hooks |
| Grok Build | keep the whole folder; `python tools/install_harness.py` adds the hooks beside the ones already in `~/.cursor/hooks.json` | spawn a general subagent with `agents/logic-adversary.md` | yes (`beforeSubmitPrompt`; AskQuestion does not fire tool hooks) | person channel (prompt label or TTY), stages, hooks |
| Grok Bot (unattended) | clone or point at this repo; run `tools/logicstack.py` with Python 3.9+ | a second agent with `agents/logic-adversary.md` | no: nothing holds the turn while a deliverable has no stamp | `adopt-purpose --unattended` from a work definition that already holds the four parts. The engine checks that the parts match, not that a person approved the file |

## Wire once (Grok Build · Grok · check)

```text
python tools/install_harness.py
python tools/install_harness.py --check
```

`--check` reports: skills and `hooks/run.sh` present, Grok Build hooks wired under `~/.cursor/hooks.json`, Grok `~/.grok/config.toml`, and whether Claude Code has `enabledPlugins.logicstack@logicstack`.

Claude Code still needs the marketplace plugin install (or `claude --plugin-dir /path/to/logicstack`). After a version bump, reload the plugin so the machine does not keep an older build.

## Person channels for the purpose

Every job starts with its purpose. The agent registers a proposal in four parts. It becomes the purpose only when a person channel records the confirmation:

| channel | `by` in the job | how |
|---|---|---|
| card | `card` | AskUserQuestion / AskQuestion; card-answer hook |
| prompt | `prompt` | the person's next chat message says `맞다` / `Correct` or the same in their own words (`맞아`, `맞습니다`, `네`, `yes`, or a first sentence like that followed by something else to do); a yes that goes on to change the proposal (`맞아, 근데 대상은 …`) is kept as a correction, and a no (`달라`, `아니요`) as not quite; prompt-confirm hook |
| tty | `tty` | the person runs `logicstack.py confirm-purpose <doc>` in an interactive terminal. The check stops a piped answer, not an agent that starts a pseudo-terminal (`script`): treat it as the person's own terminal only |
| work-definition | `work-definition` | unattended `adopt-purpose --from <file.json> --unattended` when the file's purpose matches the proposal |

A purpose the agent assumes or forges with `answer` / a piped fake card is the guess the purpose step exists to stop.

### Grok Bot: work definition

Unattended bots do not get a live person channel. Put the four parts the person already approved in a JSON file (see [examples/work-definition.json](../examples/work-definition.json)), register that purpose on the job, then:

```text
python tools/logicstack.py purpose <doc.md> --why="..." --for="..." --achieve="..." --state="..."
python tools/logicstack.py adopt-purpose <doc.md> --from work-definition.json --unattended
```

The registered proposal and the file must match word for word. There is no Stop hook for the bot: run `logicstack.py verify <doc.md>` (and your own CI) before treating the document as done.

## Paths

Skills refer to `<plugin>`: the folder that holds `skills/`, `agents/` and `tools/`. From any `SKILL.md` it is two levels up. The engine is `python <plugin>/tools/logicstack.py`; the rules it runs live in `tools/lt_check.py`. On systems where Python 3 is `python3`, use that. The commands the engine and the hooks print name the interpreter that ran them, so they run as printed.

## The review agent without subagents

In Claude Code, if a subagent cannot be spawned, open a fresh session that has not seen the drafting conversation. Give it three things: `agents/logic-adversary.md`, the document, the skeleton. Save its JSON output beside the document as `<name>.findings.json`. The author's session then runs `logicstack.py review <doc>` and continues from there. A review done in the session that wrote the document does not count.

## Without the engine

A harness that can run `tools/lt_check.py` but not the engine can still check a skeleton and a document, and `lt_check.py stamp <doc>` writes a standalone stamp. It records only that the S and D rules passed for that text: no job, intake or review is behind it. `lt_check.py verify` accepts it and says so; `logicstack.py verify`, the `Stop` hook and the CI recipe in [PROCESS.md](PROCESS.md) refuse it, because done means an engine stamp. `lt_check.py stamp` also refuses a document that has an engine job. `tools/lt_doc.py <doc.logic.json> <doc.fragments.json>` lays a skeleton and a fragments file out as a document without the engine, or names every problem that stops it.

## Hooks

`hooks/hooks.json` is the Claude Code / Grok matcher-group form. `hooks/cursor-hooks.json` is the Grok Build form (file name kept for compatibility). Each runs `sh hooks/run.sh <mode>`, which starts `hooks/gate.py` with the first of `python3`, `python` and `py -3` that runs Python 3.9 or later. On Windows without Git for Windows, `sh` is usually missing: install Git for Windows. When no Python is found, the session-start hook tells the person and the other hooks report an error without blocking.

- `SessionStart` / `sessionStart`: deliverables go through the engine; purpose first on a person channel; list of tasks.
- `PreToolUse` on write tools: refuse markdown in a deliverables folder without a job, confirmed purpose and passed skeleton.
- `PostToolUse` on write tools: run `lt_check doc` when a skeleton sits beside the file.
- `PostToolUse` on `AskUserQuestion|AskQuestion`: card-answer (channel card). Grok Build's AskQuestion does not fire this; use prompt-confirm there.
- `UserPromptSubmit` / `beforeSubmitPrompt`: prompt-confirm (channel prompt).
- `Stop` / `stop`: block once while a deliverable has no valid engine stamp. Grok Build cannot hold a turn open, so there the hook sends the list back once as a follow-up message (`followup_message`, only while `loop_count` is 0).

Grok Build sends `cursor_version` and `workspace_roots` and reads its own answers (`additional_context`, `permission`, `continue`, `followup_message`); `gate.py` takes the first workspace root as the working directory and answers in that form. Claude Code and Grok get the Claude Code form.

Only `Write`, `Edit` and `MultiEdit` reach the write hooks. A file written by a shell command, a connector (a docs or drive tool) or an artifact skips them, and the `Stop` hook catches it only as a markdown file inside a deliverables folder, or beside a job or a skeleton. A copy sent to a connector is not covered by the stamp: send only text the engine has stamped.

Folders named `.git`, `.claude` (which holds the plugin cache), `node_modules`, `.venv`, `venv`, `dist` and `build`, and any folder with a `pyvenv.cfg` (a virtual environment), are skipped. A draft you want to keep unstamped should not sit beside a `.logic.json` or a `.job.json` or inside a deliverables folder, or should live in one of those folders.

Deliverables folders are named in `.logicstack.json`: `{"deliverables": ["reports"]}`. Folders whose skeletons and jobs are not deliverables (test fixtures, templates) can be left out of the `Stop` check with `"ignore": ["tests/fixtures"]`; a deliverables folder is checked even when it is listed there.

`logicstack.py assemble <doc>` writes the document itself, so no write hook sees it: it runs check on what it wrote. In any harness, `logicstack.py` refuses a command that the job's stage does not accept. Purpose confirmation and a deck's `exposure` and `hidden` answers need a person channel; without them a job stays in intake.

For a deck that people outside will see, the reviewer is also given `logicstack.py shown <doc>`, which prints only the words the audience will see, and runs it before it reads the document and the skeleton. After the stamp, `logicstack.py build <doc> <file.pptx>` assembles the deck file from it and checks it. Before a deck file made or changed any other way is sent, run `logicstack.py deck <doc> <file.pptx>` in any harness: it needs no hook.
