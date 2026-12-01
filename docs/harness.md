# Using logicstack in each harness

The skills are plain markdown and the checker is one Python file, so they run anywhere an agent can read a file and run a command. What differs is how much is enforced without the agent's cooperation.

Takeaway: the engine holds the order everywhere; only Claude Code also has hooks that act without the agent's cooperation.

| harness | skills | review agent | hooks | what enforces the gate |
|---|---|---|---|---|
| Claude Code | installed as a plugin, invoked as `/logicstack:<name>` | `logicstack:logic-adversary` subagent | yes | the engine's stages and the hooks, plus CI if you add it |
| Cursor | keep the whole logicstack folder on disk (the skills call `tools/` and `specs/`), and link its `skills/` into `.cursor/skills/` or `~/.cursor/skills/` | spawn a general subagent and give it `agents/logic-adversary.md` as its brief | no | the engine's stages, plus CI |
| Other agents | point the agent at `skills/logic-mode/SKILL.md` and tell it where the folder is | a second agent or a fresh session with `agents/logic-adversary.md` as its brief | no | the engine's stages, plus CI |

## Paths

Skills refer to `<plugin>`: the folder that holds `skills/`, `agents/` and `tools/`. From any `SKILL.md` it is two levels up. The engine is `python <plugin>/tools/logicstack.py`; the rules it runs live in `tools/lt_check.py`. On systems where Python 3 is `python3`, use that.

## The review agent without subagents

If the harness cannot spawn a subagent, open a fresh session that has not seen the drafting conversation. Give it three things: `agents/logic-adversary.md`, the document, the skeleton. Save its JSON output beside the document as `<name>.findings.json`. The author's session then runs `logicstack.py review <doc>` and continues from there. A review done in the session that wrote the document does not count.

## Claude Code hooks

`hooks/hooks.json` registers five hooks.

- `SessionStart`: adds a short note to the session: deliverables go through the engine, with the command to open a job and the list of tasks.
- `PreToolUse` on `Write|Edit|MultiEdit`: when the target is a markdown file inside a deliverables folder, it denies the write unless a job exists for the file and its skeleton has passed. Deliverables folders are named in `.logicstack.json` at the project root: `{"deliverables": ["reports"]}`. In a project without that file this hook denies nothing.
- `PostToolUse` on `Write|Edit|MultiEdit`: when the written file is `<name>.md` or `<name>.logic.json` and both files exist, it runs `lt_check doc`. Failures are returned to the agent with exit code 2.
- `PostToolUse` on `AskUserQuestion`: when a question's header is the id of an open intake input of exactly one job, it records the person's answer with the source `user`.
- `Stop`: looks under the working directory for jobs that are not stamped and for `*.logic.json` files whose document has no valid stamp. If it finds any, it blocks the stop once with exit code 2. On the next stop it prints the failure and exits 0.

Folders named `.git`, `node_modules`, `.venv`, `venv`, `dist` and `build` are skipped. A draft you want to keep unstamped should not sit beside a `.logic.json` or a `.job.json`, or should live in one of those folders.

The engine itself needs no hook. In any harness, `logicstack.py` refuses a command that the job's stage does not accept.
