# Using logicstack in each harness

The skills are plain markdown and the checker is one Python file, so they run anywhere an agent can read a file and run a command. What differs is how much is enforced without the agent's cooperation.

Takeaway: only Claude Code runs the gates by itself; elsewhere the last gate is a command the agent or the repository must run.

| harness | skills | review agent | hooks | what enforces the gate |
|---|---|---|---|---|
| Claude Code | installed as a plugin, invoked as `/logicstack:<name>` | `logicstack:logic-adversary` subagent | yes | hooks, plus CI if you add it |
| Cursor | copy or link `skills/` into `.cursor/skills/` or `~/.cursor/skills/` | spawn a general subagent and give it `agents/logic-adversary.md` as its brief | no | the skill's last step, plus CI |
| Other agents | point the agent at `skills/logic-mode/SKILL.md` and tell it where the folder is | a second agent or a fresh session with `agents/logic-adversary.md` as its brief | no | the skill's last step, plus CI |

## Paths

Skills refer to `<plugin>`: the folder that holds `skills/`, `agents/` and `tools/`. From any `SKILL.md` it is two levels up. The checker is `python <plugin>/tools/lt_check.py`. On systems where Python 3 is `python3`, use that.

## The review agent without subagents

If the harness cannot spawn a subagent, open a fresh session that has not seen the drafting conversation. Give it three things: `agents/logic-adversary.md`, the document, the skeleton. Save its JSON output beside the document as `<name>.findings.json`. The author's session then runs `lt_check findings` and continues from there. A review done in the session that wrote the document does not count.

## Claude Code hooks

`hooks/hooks.json` registers two hooks.

- `PostToolUse` on `Write|Edit|MultiEdit`: when the written file is `<name>.md` or `<name>.logic.json` and both files exist, it runs `lt_check doc`. Failures are returned to the agent with exit code 2.
- `Stop`: looks under the working directory for `*.logic.json` with a matching `.md`, and runs `lt_check verify` on each. If any has no valid stamp it blocks the stop once with exit code 2. On the next stop it prints the failure and exits 0.

Folders named `.git`, `node_modules`, `.venv`, `venv`, `dist` and `build` are skipped. A draft you want to keep unstamped should not sit beside a `.logic.json`, or should live in one of those folders.
