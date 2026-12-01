#!/usr/bin/env python3
"""Claude Code hook entry for logicstack.

session-start : tell the agent that deliverables go through the engine, and list the tasks.
pre-write     : before Write/Edit of a markdown file inside a deliverables folder, refuse it unless a job exists
                and its skeleton has passed. Deliverables folders are listed in <project>/.logicstack.json:
                {"deliverables": ["reports", "docs/decisions"]}. Without that file this hook refuses nothing.
post-edit     : after Write/Edit of a document that has a skeleton beside it, run the document rules.
                On failure exit 2, so the failures go back to the agent.
card-answer   : after AskUserQuestion, record the answer whose header is the id of an open intake input.
stop          : before the agent ends its turn, every job must be stamped and every skeleton must carry a valid engine stamp
                (logicstack.py verify: a stamp written by lt_check alone does not count).
                A job that waits for the person's answers (stage intake) or was dropped does not block.
                Exit 2 blocks the stop once. When the harness reports a stop hook is already active the hook
                lets the turn end, so a failing gate can never trap a session.

A document outside a deliverables folder with no job and no skeleton is not seen here. See docs/PROCESS.md.
"""
import json
import shlex
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
TOOLS = HERE.parent / "tools"
CHECK = [sys.executable, str(TOOLS / "lt_check.py")]
ENGINE = [sys.executable, str(TOOLS / "logicstack.py")]


def sh(path) -> str:
    """One shell word, so that a printed command still runs when the path holds a space."""
    return shlex.quote(str(path).replace("\\", "/"))


ENGINE_TEXT = "python " + sh(TOOLS / "logicstack.py")
SKIP = {".git", "node_modules", ".venv", "venv", "dist", "build"}
SIDE = (".logic.json", ".job.json", ".findings.json")


def run(cmd, *args):
    r = subprocess.run(cmd + list(args), capture_output=True, text=True, encoding="utf-8")
    return r.returncode, (r.stderr or r.stdout).strip()


def read_json(path: Path) -> dict:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}


def sibling(path: Path, old: str, new: str) -> Path:
    return path.with_name(path.name[: -len(old)] + new)


def under(root: Path, pattern: str):
    for f in root.rglob(pattern):
        if not SKIP & set(f.relative_to(root).parts):
            yield f


def in_deliverables(path: Path) -> bool:
    """True when the nearest .logicstack.json above the path lists a deliverables folder that holds it."""
    for d in path.parents:
        cfg = d / ".logicstack.json"
        if cfg.is_file():
            for folder in read_json(cfg).get("deliverables") or []:
                try:
                    path.relative_to(d / folder)
                    return True
                except ValueError:
                    continue
            return False
    return False


def session_start() -> int:
    tasks = []
    for f in sorted((HERE.parent / "specs").glob("*/spec.json")):
        spec = read_json(f)
        tasks.append(f"{spec.get('task')} ({spec.get('title')})")
    text = (
        "logicstack is installed. When the person asks for something they will read and act on "
        "(a report, a decision request, an analysis, a strategy, a plan, research notes, a deck), do not start writing. "
        f"Open a job first: `{ENGINE_TEXT} start <task> <path/to/document.md>`, then do what `next` says and run `check` "
        "until the engine stamps the document. The engine refuses a step whose earlier step has not passed. "
        f"Tasks: {', '.join(tasks)}. "
        "A one-line answer, a typo fix, a lookup or a reply that stays in the chat needs no job. "
        "The person can also start a task by name with /logicstack:<skill>."
    )
    print(json.dumps({"hookSpecificOutput": {"hookEventName": "SessionStart", "additionalContext": text}}))
    return 0


def pre_write(data: dict) -> int:
    raw = str((data.get("tool_input") or {}).get("file_path", ""))
    if not raw:
        return 0
    path = Path(raw)
    if not path.is_absolute():
        path = Path(data.get("cwd") or ".") / path
    if path.suffix != ".md" or not in_deliverables(path):
        return 0
    job = read_json(path.with_suffix(".job.json"))
    if not job:
        reason = (f"logicstack: {path.name} is in a deliverables folder and has no job. Open one before writing: "
                  f"{ENGINE_TEXT} start <task> {sh(path)}  (list the tasks: {ENGINE_TEXT} tasks)")
    elif job.get("stage") in ("intake", "skeleton") and not job.get("adopted"):
        reason = (f"logicstack: the job for {path.name} is in stage {job.get('stage')}. The skeleton must pass before the prose. "
                  f"Run: {ENGINE_TEXT} next {sh(path)}")
    else:
        return 0
    print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                                             "permissionDecisionReason": reason}}))
    return 0


def post_edit(data: dict) -> int:
    path = Path(str((data.get("tool_input") or {}).get("file_path", "")))
    doc = sibling(path, ".logic.json", ".md") if path.name.endswith(".logic.json") else path
    if doc.suffix != ".md" or not doc.is_file() or not doc.with_suffix(".logic.json").is_file():
        return 0
    if not doc.read_text(encoding="utf-8").strip():
        return 0
    code, out = run(CHECK, "doc", str(doc))
    if code == 1:
        print(f"logicstack: {doc.name} and its skeleton do not pass the gate together. If you are part-way through changing both, "
              f"finish the other file. Otherwise fix these before you continue.\n{out}", file=sys.stderr)
        return 2
    return 0


def card_answer(data: dict) -> int:
    """Answers arrive keyed by the question text. The header of each question carries the input id."""
    response = data.get("tool_response") if isinstance(data.get("tool_response"), dict) else {}
    questions = response.get("questions") or (data.get("tool_input") or {}).get("questions") or []
    answers = response.get("answers") or {}
    root = Path(data.get("cwd") or ".")
    open_jobs = [(f, read_json(f)) for f in under(root, "*.job.json")]
    open_jobs = [(f, job) for f, job in open_jobs if job.get("stage") in ("intake", "skeleton", "draft", "review")]
    notes = []
    for q in questions:
        header, value = str(q.get("header", "")), answers.get(q.get("question"))
        if not header or not isinstance(value, str) or not value.strip():
            continue
        hits = []
        for f, job in open_jobs:
            spec = read_json(HERE.parent / "specs" / str(job.get("task")) / "spec.json")
            if header in [i["id"] for i in spec.get("inputs", [])] and header not in job.get("inputs", {}):
                hits.append(f)
        if len(hits) == 1:
            code, out = run(ENGINE, "answer", str(sibling(hits[0], ".job.json", ".md")), header, "--source", "user", "--value", value)
            notes.append(out if code == 0 else f"could not record {header}: {out}")
        elif len(hits) > 1:
            notes.append(f"{header}: {len(hits)} open jobs wait for this input. Record it yourself with `answer`.")
    if notes:
        print(json.dumps({"hookSpecificOutput": {"hookEventName": "PostToolUse",
                                                 "additionalContext": "logicstack recorded the person's answers: " + " | ".join(notes)}}))
    return 0


def stop(data: dict) -> int:
    root = Path(data.get("cwd") or ".")
    bad, parked = set(), set()
    for f in under(root, "*.job.json"):
        stage = read_json(f).get("stage")
        name = sibling(f, ".job.json", ".md").relative_to(root).as_posix()
        if stage in ("intake", "dropped"):
            parked.add(name)
        elif stage != "stamped":
            bad.add(name)
    for sk in under(root, "*.logic.json"):
        doc = sibling(sk, ".logic.json", ".md")
        if doc.relative_to(root).as_posix() in parked:
            continue
        if doc.is_file() and run(ENGINE, "verify", str(doc))[0] != 0:  # only an engine stamp counts as done
            bad.add(doc.relative_to(root).as_posix())
    if bad:
        print("logicstack: these deliverables have no valid stamp: " + ", ".join(sorted(bad))
              + f"\nContinue each with `{ENGINE_TEXT} next <doc>`, or tell the user which gate did not pass and why."
              + " Do not report them as done.", file=sys.stderr)
        return 0 if data.get("stop_hook_active") else 2
    return 0


def main():
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8")
        except Exception:
            pass
    mode = sys.argv[1] if len(sys.argv) > 1 else ""
    if mode == "session-start":
        return session_start()
    try:
        data = json.loads(sys.stdin.buffer.read().decode("utf-8"))  # the harness sends UTF-8 whatever the console code page is
    except Exception:
        data = {}
    modes = {"pre-write": pre_write, "post-edit": post_edit, "card-answer": card_answer, "stop": stop}
    return modes[mode](data) if mode in modes else 0


if __name__ == "__main__":
    sys.exit(main())
