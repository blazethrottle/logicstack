#!/usr/bin/env python3
"""The hook entry answers each Claude Code event the way the harness expects. Each case pipes a real event payload in.

Run: python tests/test_hooks.py
"""
import json
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
GATE = [sys.executable, str(ROOT / "hooks" / "gate.py")]
ENGINE = [sys.executable, str(ROOT / "tools" / "logicstack.py")]


def hook(mode: str, payload: dict) -> tuple[int, str, str]:
    r = subprocess.run(GATE + [mode], input=json.dumps(payload), capture_output=True, text=True, encoding="utf-8")
    return r.returncode, r.stdout.strip(), r.stderr.strip()


def denied(out: str) -> bool:
    return bool(out) and json.loads(out)["hookSpecificOutput"].get("permissionDecision") == "deny"


def main() -> int:
    bad = []

    def expect(cond, msg):
        if not cond:
            bad.append(msg)

    code, out, _ = hook("session-start", {})
    ctx = json.loads(out)["hookSpecificOutput"]["additionalContext"] if out else ""
    expect(code == 0 and "start <task>" in ctx and "decision" in ctx, "session-start does not name the engine and the tasks")

    with tempfile.TemporaryDirectory() as t:
        t = Path(t)
        (t / ".logicstack.json").write_text(json.dumps({"deliverables": ["reports"]}), encoding="utf-8")
        (t / "reports").mkdir()
        doc = t / "reports" / "q3.md"
        write = lambda p: {"cwd": str(t), "tool_name": "Write", "tool_input": {"file_path": str(p), "content": "x"}}

        expect(denied(hook("pre-write", write(doc))[1]), "pre-write let a deliverable be written with no job")
        expect(not hook("pre-write", write(t / "notes" / "scratch.md"))[1], "pre-write refused a file outside the deliverables folders")
        expect(not hook("pre-write", write(t / "reports" / "data.csv"))[1], "pre-write refused a non-markdown file")

        subprocess.run(ENGINE + ["start", "decision", str(doc)], capture_output=True)
        expect(denied(hook("pre-write", write(doc))[1]), "pre-write let prose be written before the skeleton passed")

        # the person answers two cards. The payload has the shape Claude Code records for AskUserQuestion.
        opts = [{"label": "A", "description": "a"}, {"label": "B", "description": "b"}]
        questions = [{"header": "decider", "question": "Who decides?", "options": opts, "multiSelect": False},
                     {"header": "deadline", "question": "By when?", "options": opts, "multiSelect": False}]
        answers = {"Who decides?": "The head of sales", "By when?": "Friday"}
        code, out, _ = hook("card-answer", {"cwd": str(t), "tool_name": "AskUserQuestion", "tool_input": {"questions": questions},
                                            "tool_response": {"questions": questions, "answers": answers}})
        job = json.loads(doc.with_suffix(".job.json").read_text(encoding="utf-8"))
        expect(job["inputs"].get("decider") == {"value": "The head of sales", "source": "user"} and "deadline" in job["inputs"],
               f"card-answer did not record the person's answers: {job['inputs']}")

        expect(hook("stop", {"cwd": str(t)})[0] == 0, "stop blocked a job that waits for the person's answers")

        job["stage"] = "draft"
        doc.with_suffix(".job.json").write_text(json.dumps(job), encoding="utf-8")
        code, _, err = hook("stop", {"cwd": str(t)})
        expect(code == 2 and "reports/q3.md" in err, "stop let the turn end with an unstamped job")
        expect(hook("stop", {"cwd": str(t), "stop_hook_active": True})[0] == 0, "stop blocked twice")
        subprocess.run(ENGINE + ["drop", str(doc)], capture_output=True)
        expect(hook("stop", {"cwd": str(t)})[0] == 0, "stop blocked a dropped job")
        doc.with_suffix(".job.json").write_text(json.dumps(job), encoding="utf-8")
        expect(not hook("pre-write", write(doc))[1], "pre-write refused the draft after the skeleton passed")

    with tempfile.TemporaryDirectory() as t:
        t = Path(t)
        payload = {"cwd": str(t), "tool_name": "Write", "tool_input": {"file_path": str(t / "reports" / "q3.md")}}
        expect(not hook("pre-write", payload)[1], "pre-write refused a file in a project that lists no deliverables folder")
        expect(hook("stop", {"cwd": str(t)})[0] == 0, "stop blocked an empty project")

    print(f"hook cases failures={len(bad)}")
    for b in bad:
        print(" -", b)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
