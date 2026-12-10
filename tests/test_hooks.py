#!/usr/bin/env python3
"""The hook entry answers each Claude Code event the way the harness expects. Each case pipes a real event payload in.

Run: python tests/test_hooks.py
"""
from __future__ import annotations

import contextlib
import io
import json
import os
import shlex
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
GATE = [sys.executable, str(ROOT / "hooks" / "gate.py")]
ENGINE = [sys.executable, str(ROOT / "tools" / "logicstack.py")]
CHECK = [sys.executable, str(ROOT / "tools" / "lt_check.py")]
OPTS = [{"label": "A", "description": "a"}, {"label": "B", "description": "b"}]


def hook(mode: str, payload: dict, env: dict | None = None) -> tuple[int, str, str]:
    """The harness pipes UTF-8 JSON with the characters unescaped, whatever the console code page is."""
    r = subprocess.run(GATE + [mode], input=json.dumps(payload, ensure_ascii=False).encode("utf-8"), capture_output=True,
                       env={**os.environ, **(env or {})})
    return r.returncode, r.stdout.decode("utf-8").strip(), r.stderr.decode("utf-8").strip()


def engine(*args) -> int:
    return subprocess.run(ENGINE + [str(a) for a in args], capture_output=True).returncode


def engine_out(*args) -> str:
    r = subprocess.run(ENGINE + [str(a) for a in args], capture_output=True)
    return (r.stdout.decode("utf-8") + r.stderr.decode("utf-8")).replace("\r\n", "\n")


PURPOSE = {"why": "The sales team keeps missing quarterly targets", "for": "the head of sales and the four account managers",
           "achieve": "a decision the head of sales can act on this quarter",
           "state": "the head of sales has picked one option and told the team by Friday"}
KO_PURPOSE = {"why": "영업팀이 분기 목표를 계속 놓친다", "for": "영업 총괄과 담당자 네 명",
              "achieve": "영업 총괄이 이번 분기에 실행할 결정", "state": "영업 총괄이 선택지 하나를 고르고 금요일까지 팀에 알렸다"}


def purpose_card(doc: Path) -> dict:
    """The card the engine prints after a proposal is registered."""
    out = engine_out("next", doc)
    start = out.find('{\n "header"')
    end = out.find("\n}", start)
    return json.loads(out[start:end + 2]) if start >= 0 and end > start else {"question": "", "options": [{"label": ""}]}


def confirm(cwd: Path, doc: Path, purpose=None, env=None) -> tuple[int, str]:
    """Register the purpose, then pipe the person's answer to the purpose card into the hook, as Claude Code does."""
    engine("purpose", doc, *[f"--{k}={v}" for k, v in (purpose or PURPOSE).items()])
    q = purpose_card(doc)
    code, out, _ = hook("card-answer", {"cwd": str(cwd), "tool_name": "AskUserQuestion", "tool_input": {"questions": [q]},
                                        "tool_response": {"questions": [q], "answers": {q["question"]: q["options"][0]["label"]}}}, env)
    return code, out


def denied(out: str) -> bool:
    return bool(out) and json.loads(out)["hookSpecificOutput"].get("permissionDecision") == "deny"


def reason(out: str) -> str:
    return json.loads(out)["hookSpecificOutput"].get("permissionDecisionReason", "") if out.startswith("{") else ""


def write(t: Path, p: Path) -> dict:
    return {"cwd": str(t), "tool_name": "Write", "tool_input": {"file_path": str(p), "content": "x"}}


def project(t: Path, folders=("reports",)) -> Path:
    """A repository whose .logicstack.json names deliverables folders."""
    (t / ".git").mkdir(parents=True)
    (t / ".logicstack.json").write_text(json.dumps({"deliverables": list(folders)}), encoding="utf-8")
    for f in folders:
        (t / f).mkdir(parents=True, exist_ok=True)
    return t


def job_of(doc: Path) -> dict:
    return json.loads(doc.with_suffix(".job.json").read_text(encoding="utf-8"))


def set_stage(doc: Path, stage: str) -> None:
    job = job_of(doc)
    job["stage"] = stage
    doc.with_suffix(".job.json").write_text(json.dumps(job), encoding="utf-8")


def stamped_copy(folder: Path, name: str) -> Path:
    """A copy of a shipped example: the stamp covers the text, not the file name, so it stays valid."""
    for f in (ROOT / "examples" / "decision").glob("billing-model.*"):
        shutil.copy(f, folder / (name + f.name[len("billing-model"):]))
    return folder / f"{name}.md"


def card(t: Path, header: str, question: str, answer: str) -> tuple[int, str, str]:
    qs = [{"header": header, "question": question, "options": OPTS, "multiSelect": False}]
    return hook("card-answer", {"cwd": str(t), "tool_name": "AskUserQuestion", "tool_input": {"questions": qs},
                                "tool_response": {"questions": qs, "answers": {question: answer}}})


def main_flow(expect) -> None:
    code, out, _ = hook("session-start", {})
    ctx = json.loads(out)["hookSpecificOutput"]["additionalContext"] if out else ""
    expect(code == 0 and "start <task>" in ctx and "decision" in ctx, "session-start does not name the engine and the tasks")

    with tempfile.TemporaryDirectory() as t:
        t = Path(t)
        (t / ".logicstack.json").write_text(json.dumps({"deliverables": ["reports"]}), encoding="utf-8")
        (t / "reports").mkdir()
        doc = t / "reports" / "q3.md"

        expect(denied(hook("pre-write", write(t, doc))[1]), "pre-write let a deliverable be written with no job")
        expect(not hook("pre-write", write(t, t / "notes" / "scratch.md"))[1], "pre-write refused a file outside the deliverables folders")
        expect(not hook("pre-write", write(t, t / "reports" / "data.csv"))[1], "pre-write refused a non-markdown file")

        engine("start", "decision", doc)
        expect(denied(hook("pre-write", write(t, doc))[1]), "pre-write let prose be written before the skeleton passed")

        # the person answers two cards. The payload has the shape Claude Code records for AskUserQuestion.
        questions = [{"header": "decider", "question": "Who decides?", "options": OPTS, "multiSelect": False},
                     {"header": "deadline", "question": "By when?", "options": OPTS, "multiSelect": False}]
        answers = {"Who decides?": "The head of sales", "By when?": "Friday"}
        payload = {"cwd": str(t), "tool_name": "AskUserQuestion", "tool_input": {"questions": questions},
                   "tool_response": {"questions": questions, "answers": answers}}
        # P-4: before the person confirmed the purpose, no input is recorded
        code, out, _ = hook("card-answer", payload)
        expect(not job_of(doc)["inputs"] and "purpose" in out, f"card-answer recorded inputs before the purpose was confirmed: {out[-200:]}")
        # P-11: a job that waits for the purpose confirmation, with no text yet, does not block the turn
        engine("purpose", doc, *[f"--{k}={v}" for k, v in KO_PURPOSE.items()])
        expect(hook("stop", {"cwd": str(t)})[0] == 0, "stop blocked a job that waits for the person to confirm its purpose")
        # the person confirms a Korean purpose on a machine whose console is not UTF-8
        legacy = {"PYTHONIOENCODING": "cp949:surrogateescape", "PYTHONUTF8": "0"}
        code, out = confirm(t, doc, KO_PURPOSE, legacy)
        conf = job_of(doc).get("purpose", {}).get("confirmed") or {}
        expect(code == 0 and {k: conf.get(k) for k in KO_PURPOSE} == KO_PURPOSE and conf.get("by") == "card",
               f"card-answer did not confirm a Korean purpose under a legacy console encoding: {out[-300:]}")
        code, out, _ = hook("card-answer", payload)
        job = job_of(doc)
        expect(job["inputs"].get("decider") == {"value": "The head of sales", "source": "user"} and "deadline" in job["inputs"],
               f"card-answer did not record the person's answers: {job['inputs']}")

        # a Korean answer on a machine whose console is not UTF-8 (a real session lost the job file this way)
        legacy = {"PYTHONIOENCODING": "cp949:surrogateescape", "PYTHONUTF8": "0"}
        q = [{"header": "constraints", "question": "조건은 무엇인가요?", "options": OPTS, "multiSelect": False}]
        hook("card-answer", {"cwd": str(t), "tool_name": "AskUserQuestion", "tool_input": {"questions": q},
                             "tool_response": {"questions": q, "answers": {"조건은 무엇인가요?": "참석 10명 이하, 1박 2일"}}}, legacy)
        job = job_of(doc)
        expect(job["inputs"].get("constraints") == {"value": "참석 10명 이하, 1박 2일", "source": "user"},
               f"card-answer did not record a Korean answer under a legacy console encoding: {job['inputs'].get('constraints')}")

        expect(hook("stop", {"cwd": str(t)})[0] == 0, "stop blocked a job that waits for the person's answers")

        job["stage"] = "draft"
        doc.with_suffix(".job.json").write_text(json.dumps(job), encoding="utf-8")
        code, _, err = hook("stop", {"cwd": str(t)})
        expect(code == 2 and "reports/q3.md" in err, "stop let the turn end with an unstamped job")
        expect(hook("stop", {"cwd": str(t), "stop_hook_active": True})[0] == 0, "stop blocked twice")
        engine("drop", doc)
        expect(hook("stop", {"cwd": str(t)})[0] == 0, "stop blocked a dropped job")
        doc.with_suffix(".job.json").write_text(json.dumps(job), encoding="utf-8")
        expect(not hook("pre-write", write(t, doc))[1], "pre-write refused the draft after the skeleton passed")

    with tempfile.TemporaryDirectory() as t:
        t = Path(t)
        payload = {"cwd": str(t), "tool_name": "Write", "tool_input": {"file_path": str(t / "reports" / "q3.md")}}
        expect(not hook("pre-write", payload)[1], "pre-write refused a file in a project that lists no deliverables folder")
        expect(hook("stop", {"cwd": str(t)})[0] == 0, "stop blocked an empty project")

    # only an engine stamp counts as done at the end of a turn
    with tempfile.TemporaryDirectory() as t:
        t = project(Path(t), ())
        stamped_copy(t, "billing-model")
        expect(hook("stop", {"cwd": str(t)})[0] == 0, "stop blocked a document with an engine stamp")
        sk = json.loads((ROOT / "tests" / "fixtures" / "newsletter.logic.json").read_text(encoding="utf-8"))
        sk.pop("stamp")
        shutil.copy(ROOT / "tests" / "fixtures" / "newsletter.md", t / "memo.md")
        (t / "memo.logic.json").write_text(json.dumps(sk, ensure_ascii=False), encoding="utf-8")
        subprocess.run(CHECK + ["stamp", str(t / "memo.md")], capture_output=True)
        code, _, err = hook("stop", {"cwd": str(t)})
        expect(code == 2 and "memo.md" in err, "stop let the turn end on a stamp written by lt_check with no job and no review")

    # a command in a refusal still runs when the path holds a space
    with tempfile.TemporaryDirectory() as t:
        t = Path(t)
        (t / ".logicstack.json").write_text(json.dumps({"deliverables": ["my reports"]}), encoding="utf-8")
        doc = t / "my reports" / "q3.md"
        engine("start", "decision", doc)
        why = reason(hook("pre-write", write(t, doc))[1])
        argv = shlex.split(why.split("Run: ", 1)[-1]) if "Run: " in why else []
        expect(argv[-2:-1] == ["next"] and Path(argv[-1]) == doc, f"pre-write printed a command that breaks on a space: {argv}")


def writes_outside_the_write_tools(expect) -> None:
    """A shell command or a connector skips the write hooks, so the end of the turn checks every deliverables folder."""
    with tempfile.TemporaryDirectory() as t:
        t = project(Path(t))
        (t / "reports" / "q3.md").write_text("# Q3 decision\nWe pick B.\n", encoding="utf-8")  # what `cat > reports/q3.md` leaves
        code, _, err = hook("stop", {"cwd": str(t)})
        expect(code == 2 and "reports/q3.md" in err and "--adopt" in err,
               f"stop let a deliverable written by a shell command end the turn with no job and no stamp: {code} {err[-300:]}")
        (t / "reports" / "q3.md").unlink()
        engine("start", "decision", t / "reports" / "q4.md")
        dropped = t / "reports" / "q5.md"
        engine("start", "decision", dropped)
        engine("drop", dropped)
        dropped.write_text("# an abandoned draft\n", encoding="utf-8")
        stamped_copy(t / "reports", "billing-model")
        code, _, err = hook("stop", {"cwd": str(t)})
        expect(code == 0, f"stop blocked a deliverable that is stamped, waits in intake with no text, or was dropped: {err[-300:]}")
        (t / "reports" / "sub").mkdir()
        (t / "reports" / "sub" / "Notes.MD").write_text("notes\n", encoding="utf-8")
        code, _, err = hook("stop", {"cwd": str(t)})
        expect(code == 2 and "reports/sub/Notes.MD" in err, f"stop missed an unstamped markdown file deeper in a deliverables folder: {err[-300:]}")
    _, out, _ = hook("session-start", {})
    ctx = json.loads(out)["hookSpecificOutput"]["additionalContext"] if out else ""
    expect("connector" in ctx and "deliverables folder" in ctx and "stamped" in ctx,
           "session-start does not say that a write outside Write and Edit skips the write gate, and that only stamped text leaves")
    expect("confirming the purpose with the person on a person channel" in ctx
           and "Nothing is written before the person confirms it" in ctx,
           "session-start does not say that work starts by confirming the purpose on a person channel")


def hook_commands() -> dict[str, dict]:
    """Each hook of hooks.json, keyed by the gate mode it runs."""
    out = {}
    for groups in json.loads((ROOT / "hooks" / "hooks.json").read_text(encoding="utf-8"))["hooks"].values():
        for group in groups:
            for h in group["hooks"]:
                out[h["command"].rsplit(" ", 1)[-1]] = h
    return out


def launcher_finds_python(expect) -> None:
    """macOS has only python3, Windows often only python, and a name on PATH can be a stub that runs nothing.
    Each case runs the command from hooks.json through sh, with only the listed programs on PATH."""
    commands = hook_commands()
    expect(set(commands) == {"session-start", "pre-write", "post-edit", "card-answer", "prompt-confirm", "stop"},
           f"hooks.json does not register the expected hooks: {sorted(commands)}")
    expect(all(not h["command"].startswith("python") for h in commands.values()),
           "a hook command starts python by one fixed name, which is missing on some systems")
    real_sh = shutil.which("sh")
    if not real_sh:
        print("note: launcher cases not run, because no sh is on PATH")
        return
    posix = lambda p: str(p).replace("\\", "/")
    with tempfile.TemporaryDirectory() as t:
        t = Path(t)
        plugin = t / "my plugin"
        for part in ("hooks", "tools", "specs", "agents"):
            shutil.copytree(ROOT / part, plugin / part, ignore=shutil.ignore_patterns("__pycache__"))
        proj = project(t / "proj")
        payload = json.dumps(write(proj, proj / "reports" / "q3.md")).encode("utf-8")
        run_py = f"exec '{posix(sys.executable)}' \"$@\""

        def shell(command: str, folder: Path, data: bytes, root: str | None = str(plugin)) -> subprocess.CompletedProcess:
            env = {k: v for k, v in os.environ.items() if k != "CLAUDE_PLUGIN_ROOT"}
            env["PATH"] = str(folder)
            if root is not None:
                env["CLAUDE_PLUGIN_ROOT"] = root
            return subprocess.run([real_sh, "-c", command], input=data, capture_output=True, env=env)

        cases = {"only python3": {"python3": run_py}, "only python": {"python": run_py},
                 "a python3 that runs nothing, and python": {"python3": "exit 49", "python": run_py},
                 "only the py launcher": {"py": '[ "$1" = -3 ] && shift; ' + run_py}, "no python": {}}
        for n, (label, programs) in enumerate(cases.items()):
            folder = t / f"bin{n}"
            folder.mkdir()
            for name, body in {"sh": f"exec '{posix(real_sh)}' \"$@\"", **programs}.items():
                (folder / name).write_bytes(("#!/bin/sh\n" + body + "\n").encode("utf-8"))
                (folder / name).chmod(0o755)
            r = shell(commands["pre-write"]["command"], folder, payload)
            out, err = r.stdout.decode("utf-8", "replace").strip(), r.stderr.decode("utf-8", "replace").strip()
            if not programs:
                expect(r.returncode not in (0, 2) and "Python" in err,
                       f"with no Python the pre-write hook did not say so: exit {r.returncode} {err[-200:]}")
                r = shell(commands["session-start"]["command"], folder, b"{}")
                msg = json.loads(r.stdout or b"{}").get("systemMessage", "")
                expect(r.returncode == 0 and "Python" in msg, f"with no Python the session start did not tell the user: {r.stdout[-200:]}")
                continue
            expect(r.returncode == 0 and denied(out), f"the pre-write hook did not run with {label} on PATH: exit {r.returncode} {err[-300:]}")
            argv = shlex.split(reason(out).split("Open one before writing: ", 1)[-1]) if denied(out) else ["''"]
            runs = shell(shlex.quote(argv[0]) + " -c 'import sys'", folder, b"").returncode == 0
            expect(runs, f"with {label} on PATH, the printed command starts with {argv[0]!r}, which does not run there")
        # Claude Code may put the plugin path into the command itself instead of the environment.
        command = commands["pre-write"]["command"].replace("${CLAUDE_PLUGIN_ROOT}", str(plugin))
        r = shell(command, t / "bin1", payload, root=None)
        expect(r.returncode == 0 and denied(r.stdout.decode("utf-8").strip()),
               f"the pre-write hook did not run with the plugin path written into the command: {r.stderr.decode('utf-8', 'replace')[-300:]}")


def adopt_and_drop_keep_the_write_gate(expect) -> None:
    with tempfile.TemporaryDirectory() as t:
        t = project(Path(t))
        doc = t / "reports" / "q3.md"
        expect(engine("start", "decision", doc, "--adopt") == 1, "start --adopt accepted a document that has no text")
        expect(denied(hook("pre-write", write(t, doc))[1]), "pre-write let a deliverable be written after start --adopt on a missing document")
        engine("start", "decision", doc)
        doc.write_text("# Q3 decision\nWe pick B.\n", encoding="utf-8")
        code, _, err = hook("stop", {"cwd": str(t)})
        expect(code == 2 and "reports/q3.md" in err, "stop let the turn end on a job still in intake whose document has text")
        # an adopted document has text from the start, so its job in intake is not parked either
        adopted = t / "reports" / "q6.md"
        adopted.write_text("# an older draft\n", encoding="utf-8")
        engine("start", "decision", adopted, "--adopt")
        why = reason(hook("pre-write", write(t, adopted))[1])
        expect("purpose" in why, f"pre-write let an adopted document be written before its purpose was confirmed: {why!r}")
        confirm(t, adopted)
        expect(not hook("pre-write", write(t, adopted))[1], "pre-write refused an adopted document after its purpose was confirmed")
        code, _, err = hook("stop", {"cwd": str(t)})
        expect(code == 2 and "reports/q6.md" in err, "stop let the turn end on an adopted document whose job is still in intake")
        other = t / "reports" / "q4.md"
        engine("start", "decision", other)
        engine("drop", other)
        why = reason(hook("pre-write", write(t, other))[1])
        expect("dropped" in why and "start" in why, f"pre-write let a dropped job's document be written again without a new job: {why!r}")


def config_and_path_variants(expect) -> None:
    with tempfile.TemporaryDirectory() as t:
        t = project(Path(t), ("reports", "sub/reports"))
        cfg = t / ".logicstack.json"
        good = cfg.read_bytes()
        for label, raw in (("a UTF-8 BOM", b"\xef\xbb\xbf" + good), ("UTF-16", good.decode("utf-8").encode("utf-16")),
                           ("deliverables as text", b'{"deliverables": "reports"}'), ("a top-level list", b'["reports"]'),
                           ("a number as a folder", b'{"deliverables": [1]}')):
            cfg.write_bytes(raw)
            code, out, err = hook("pre-write", write(t, t / "reports" / "q3.md"))
            expect(code == 2 and ".logicstack.json" in err and "Traceback" not in err,
                   f"pre-write did not refuse a config with {label}, naming the file: exit {code} {err[-200:]}")
            code, _, err = hook("stop", {"cwd": str(t)})
            expect(code == 2 and ".logicstack.json" in err and "Traceback" not in err,
                   f"stop did not report a config with {label}: exit {code} {err[-200:]}")
            code, out, _ = hook("pre-write", write(t, cfg))
            expect(code == 0 and not out, f"pre-write refused the write that would fix a config with {label}")
        cfg.write_bytes(good)
        expect(denied(hook("pre-write", write(t, t / "reports" / "Q3.MD"))[1]), "pre-write let a .MD deliverable through")
        (t / "sub" / ".logicstack.json").write_text("{}", encoding="utf-8")
        expect(denied(hook("pre-write", write(t, t / "sub" / "reports" / "a.md"))[1]),
               "a config with no deliverables in a subfolder hid the folders named above it")
        link = t / "out"
        try:
            os.symlink(t / "reports", link, target_is_directory=True)
        except OSError:
            if os.name == "nt":
                subprocess.run(["cmd", "/c", "mklink", "/J", str(link), str(t / "reports")], capture_output=True)
        if link.exists():
            expect(denied(hook("pre-write", write(t, link / "q3.md"))[1]), "pre-write let a deliverable be written through a link to the folder")
        else:
            print("note: link case not run, because no symlink or junction could be made here")


def stop_reads_only_job_files(expect) -> None:
    with tempfile.TemporaryDirectory() as t:
        t = project(Path(t))
        (t / "src").mkdir()
        doc = t / "reports" / "q3.md"
        engine("start", "decision", doc)
        set_stage(doc, "draft")
        doc.write_text("# draft\n", encoding="utf-8")
        code, _, err = hook("stop", {"cwd": str(t / "src")})
        expect(code == 2 and "reports/q3.md" in err, "stop missed a draft after the agent ran cd into a subfolder")
        (t / "ci").mkdir()
        (t / "ci" / "nightly.job.json").write_text('{"name": "nightly"}', encoding="utf-8")
        (t / "ci" / "other.job.json").write_text("[]", encoding="utf-8")
        (t / "ci" / "deploy.job.json").write_text('{"task": "build", "stage": "deploy"}', encoding="utf-8")
        code, _, err = hook("stop", {"cwd": str(t)})
        expect(code == 2 and "reports/q3.md" in err and "ci/" not in err and "Traceback" not in err,
               f"stop did not skip files that are not job files: exit {code} {err[-300:]}")
        code, _, err = card(t, "decider", "Who decides?", "The lead")
        expect(code == 0 and "Traceback" not in err, f"card-answer crashed on a file that is not a job file: {err[-200:]}")
        (t / "ci" / "broken.job.json").write_text('{"task": "decision", "stage": "draft", "inputs": []}', encoding="utf-8")
        code, _, err = hook("stop", {"cwd": str(t)})
        expect(code == 2 and "broken.job.json" in err and "Traceback" not in err,
               f"stop did not name a job file it cannot read: exit {code} {err[-300:]}")


def marked_above(folder: Path) -> bool:
    return any((d / ".git").exists() or (d / ".logicstack.json").is_file() for d in [folder, *folder.parents])


def stop_stays_inside_the_project(expect) -> None:
    """Stop looks only through the project that holds the working directory, and never walks a tree with no project."""
    with tempfile.TemporaryDirectory() as t:
        t = Path(t)
        if marked_above(t):
            print("note: no-project case not run, because the temp folder sits inside a repository or a logicstack project")
        else:
            doc = t / "stray" / "q.md"
            engine("start", "decision", doc)
            set_stage(doc, "draft")
            doc.write_text("# draft\n", encoding="utf-8")
            code, _, err = hook("stop", {"cwd": str(t)})
            expect(code == 0, f"stop walked a folder that is in no project and blocked: exit {code} {err[-200:]}")
            (t / ".git").mkdir()
            code, _, err = hook("stop", {"cwd": str(t)})
            expect(code == 2 and "stray/q.md" in err, f"stop did not block on an unstamped job inside a project: exit {code} {err[-200:]}")
    with tempfile.TemporaryDirectory() as t:
        t = project(Path(t))
        # folders that hold other tools' copies or installed packages are never entered
        for folder in (".claude/plugins/cache/logicstack/examples", "node_modules/pkg", "myenv/lib", ".git/x"):
            (t / folder).mkdir(parents=True, exist_ok=True)
            shutil.copy(ROOT / "tests" / "fixtures" / "newsletter.md", t / folder / "memo.md")
            shutil.copy(ROOT / "tests" / "fixtures" / "newsletter.logic.json", t / folder / "memo.logic.json")
        (t / "myenv" / "pyvenv.cfg").write_text("home = x\n", encoding="utf-8")
        code, _, err = hook("stop", {"cwd": str(t)})
        expect(code == 0, f"stop looked inside .claude, node_modules, .git or a virtual environment: exit {code} {err[-300:]}")


def stop_waits_for_a_background_reviewer(expect) -> None:
    with tempfile.TemporaryDirectory() as t:
        t = project(Path(t), ())
        doc = t / "q3.md"
        engine("start", "decision", doc)
        set_stage(doc, "review")
        doc.write_text("# text\n", encoding="utf-8")
        reviewer = {"id": "a1", "type": "subagent", "status": "running", "description": "review of q3.md",
                    "agent_type": "logicstack:logic-adversary"}
        expect(hook("stop", {"cwd": str(t), "stop_hook_active": False, "background_tasks": [reviewer]})[0] == 0,
               "stop blocked while the review subagent was still running")
        shell_task = {"id": "s1", "type": "shell", "status": "running", "description": "tail logs", "command": "tail -f x"}
        expect(hook("stop", {"cwd": str(t), "background_tasks": [shell_task]})[0] == 2, "stop let the turn end because a shell task was running")
        code, out, _ = hook("stop", {"cwd": str(t), "stop_hook_active": True})
        shown = json.loads(out).get("systemMessage", "") if out.startswith("{") else ""
        expect(code == 0 and "q3.md" in shown, f"the second stop did not show the unstamped list to the user: {out[-200:]!r}")


def card_answer_finds_the_job_that_asked(expect) -> None:
    with tempfile.TemporaryDirectory() as t:
        t = Path(t)
        (t / ".git").mkdir()
        old, new = t / "old" / "research.md", t / "new" / "report.md"
        engine("start", "research", old)
        confirm(t, old)
        engine("start", "report", new)
        confirm(t, new)
        engine("answer", new, "scope", "--source", "assumed", "--value", "EU only")
        _, out, _ = card(t, "scope", "Which regions does the report cover?", "EU and UK")
        expect(job_of(old)["inputs"].get("scope") is None and job_of(new)["inputs"]["scope"]["source"] == "assumed"
               and "old/research.md" in out and "new/report.md" in out,
               f"card-answer recorded an answer into a job that did not ask, or did not name the documents: {out[-300:]}")
        context = json.loads(out)["hookSpecificOutput"]["additionalContext"] if out.startswith("{") else ""
        expect('--value="<the answer>"' in context, f"card-answer prints an answer template that breaks on a value with a space or a '-': {out[-300:]}")
        # the report's scope came from a document and the person confirms or corrects it: the research job did not ask
        engine("answer", new, "scope", "--source", "document", "--value", "EU only")
        _, out, _ = card(t, "scope", "Which regions does the report cover?", "EU and UK")
        expect(job_of(old)["inputs"].get("scope") is None and job_of(new)["inputs"]["scope"]["source"] == "document"
               and "old/research.md" in out and "new/report.md" in out,
               f"card-answer recorded a confirmation of one job's answer into another job: {out[-300:]}")
        engine("answer", new, "scope", "--source", "assumed", "--value", "EU only")
        shutil.rmtree(t / "old")
        _, out, _ = card(t, "scope", "Which regions does the report cover?", "EU and UK")
        expect(job_of(new)["inputs"]["scope"] == {"value": "EU and UK", "source": "user"} and "new/report.md" in out,
               f"card-answer kept a guess the person corrected: {job_of(new)['inputs']['scope']} {out[-200:]}")
        _, out, _ = card(t, "reader", "Who reads it?", "-CFO")
        expect(job_of(new)["inputs"].get("reader") == {"value": "-CFO", "source": "user"}, f"card-answer lost an answer that starts with '-': {out[-200:]}")


def card_answer_stays_inside_the_project(expect) -> None:
    """Like the Stop hook, the card-answer hook looks only through the project that holds the working directory, and
    outside a project only through the working directory itself. Each case has one job, so no other rule can hide a miss."""
    with tempfile.TemporaryDirectory() as t:
        t = Path(t)
        if marked_above(t):
            print("note: no-project card cases not run, because the temp folder sits inside a repository or a logicstack project")
            return
        # the purpose card, sent from the folder above, does not reach the job below it
        waiting = t / "wait" / "plan.md"
        engine("start", "decision", waiting)
        confirm(t, waiting)
        expect(not job_of(waiting).get("purpose", {}).get("confirmed"),
               "outside a project, card-answer confirmed the purpose of a job in a subfolder of the working directory")
    with tempfile.TemporaryDirectory() as t:
        t = Path(t)
        # an input card, sent from the folder above, does not reach a job below it whose purpose is confirmed
        deeper = t / "sub" / "plan.md"
        engine("start", "decision", deeper)
        confirm(deeper.parent, deeper)
        expect(job_of(deeper).get("purpose", {}).get("confirmed"), "outside a project, card-answer did not confirm the purpose in the working directory")
        card(t, "decider", "Who decides?", "The lead")
        expect(job_of(deeper)["inputs"].get("decider") is None,
               "outside a project, card-answer looked into a subfolder of the working directory")
        card(deeper.parent, "decider", "Who decides?", "The lead")
        expect(job_of(deeper)["inputs"].get("decider") == {"value": "The lead", "source": "user"},
               "outside a project, card-answer did not find the job in the working directory itself")
    with tempfile.TemporaryDirectory() as t:
        t = project(Path(t) / "proj", ())
        outside = t.parent / "other" / "plan.md"
        engine("start", "decision", outside)
        confirm(outside.parent, outside)
        expect(job_of(outside).get("purpose", {}).get("confirmed"), "card-answer did not confirm the purpose of a job in its own folder")
        card(t, "decider", "Who decides?", "The lead")
        expect(job_of(outside)["inputs"].get("decider") is None, "card-answer recorded an answer into a job outside the project")


def stop_verifies_in_process(expect) -> None:
    """A turn end must not start one process per stamped document."""
    sys.path.insert(0, str(ROOT / "hooks"))
    import gate
    with tempfile.TemporaryDirectory() as t:
        t = project(Path(t), ())
        for i in range(5):
            stamped_copy(t, f"r{i}")
        calls = []
        real = subprocess.run

        def counting(*a, **k):
            calls.append(a)
            return real(*a, **k)

        subprocess.run = counting
        try:
            with contextlib.redirect_stderr(io.StringIO()), contextlib.redirect_stdout(io.StringIO()):
                code = gate.stop({"cwd": str(t)})
        finally:
            subprocess.run = real
        expect(code == 0 and not calls, f"stop started {len(calls)} processes to check 5 stamped documents (exit {code})")


def old_slides_stamp_ends_the_turn(expect) -> None:
    """A slides job stamped before the exposure inputs existed still counts as done at the end of a turn."""
    with tempfile.TemporaryDirectory() as t:
        t = project(Path(t), ())
        for f in (ROOT / "examples" / "slides").glob("second-agent.*"):
            shutil.copy(f, t / f.name)
        code, _, err = hook("stop", {"cwd": str(t)})
        expect(code == 0, f"stop blocked a slides stamp written before the exposure inputs existed: {err[-300:]}")
        q = [{"header": "exposure", "question": "Who sees it?", "options": OPTS, "multiSelect": False}]
        engine_answer = subprocess.run(ENGINE + ["answer", str(t / "second-agent.md"), "exposure", "--source", "user", "--value", "internal"],
                                       capture_output=True)
        expect(engine_answer.returncode == 1, "the answer command recorded exposure, which only the person's card may set")
        hook("card-answer", {"cwd": str(t), "tool_name": "AskUserQuestion", "tool_input": {"questions": q},
                             "tool_response": {"questions": q, "answers": {"Who sees it?": "internal"}}})
        expect("exposure" not in job_of(t / "second-agent.md")["inputs"], "card-answer recorded an input into a stamped job")


def exposure_card_through_the_hook(expect) -> None:
    """The person's Korean exposure answer reaches the job through the hook process itself, also when the console is not
    UTF-8, and the engine reads it as external."""
    sys.path.insert(0, str(ROOT / "tools"))
    import lt_check as lt
    with tempfile.TemporaryDirectory() as t:
        t = project(Path(t), ())
        doc = t / "deck.md"
        engine("start", "slides", doc)
        confirm(t, doc, KO_PURPOSE)
        legacy = {"PYTHONIOENCODING": "cp949:surrogateescape", "PYTHONUTF8": "0"}
        q = [{"header": "exposure", "question": "deck.md: 외부 사람이 봅니까?", "options": OPTS, "multiSelect": False}]
        code, out, err = hook("card-answer", {"cwd": str(t), "tool_name": "AskUserQuestion", "tool_input": {"questions": q},
                                              "tool_response": {"questions": q, "answers": {q[0]["question"]: "내부 검토 후 외부에 보낼 예정"}}}, legacy)
        expect("exposure" not in job_of(doc)["inputs"] and "label" in out,
               f"the hook process recorded a typed exposure answer instead of asking for one of the two labels: {out[-300:]} {err[-200:]}")
        for header, answer in (("exposure", "외부"), ("hidden", "다음 투자를 위한 레퍼런스가 진짜 목적이다")):
            q = [{"header": header, "question": f"{header}을 알려 주세요", "options": OPTS, "multiSelect": False}]
            code, out, err = hook("card-answer", {"cwd": str(t), "tool_name": "AskUserQuestion", "tool_input": {"questions": q},
                                                  "tool_response": {"questions": q, "answers": {q[0]["question"]: answer}}}, legacy)
            expect(code == 0 and "Traceback" not in err, f"card-answer failed on the {header} card: {err[-200:]}")
        inputs = job_of(doc)["inputs"]
        expect(lt.exposure_of(inputs) == "external" and inputs.get("hidden", {}).get("by") == "card"
               and inputs["hidden"]["value"] == "다음 투자를 위한 레퍼런스가 진짜 목적이다",
               f"the hook process did not record the Korean exposure and hidden answers under a legacy console: {inputs}")


def added_card_through_the_hook(expect) -> None:
    """The person's Korean approval of a slide marked new reaches the job through the hook process itself, under a console
    that is not UTF-8, tied to the slide's shown words and logged."""
    sys.path.insert(0, str(ROOT / "tools"))
    import lt_check as lt
    with tempfile.TemporaryDirectory() as t:
        t = project(Path(t), ())
        doc = t / "deck.md"
        engine("start", "slides", doc)
        confirm(t, doc, KO_PURPOSE)
        for k in ("audience", "goal", "length", "material"):
            engine("answer", doc, k, "--source", "user", "--value", "x y")
        legacy = {"PYTHONIOENCODING": "cp949:surrogateescape", "PYTHONUTF8": "0"}
        for header, answer in (("exposure", "외부"), ("hidden", "다음 투자를 위한 레퍼런스가 진짜 목적이다")):
            card(t, header, f"deck.md: {header}", answer)
        engine("check", doc)
        sk = json.loads((ROOT / "tests" / "fixtures" / "proposal.logic.json").read_text(encoding="utf-8"))
        sk["slides"].append({"point": "지난 2년 동안 매장 12곳에 설치한 실적이 우리를 믿을 근거다", "proves": "우리가 주는 것", "from": "new",
                             "evidence": "매장 12곳 목록", "source": "모라잎 설치 기록", "shown": {"headline": "매장 12곳 실적", "body": []}})
        doc.with_suffix(".logic.json").write_text(json.dumps(sk, ensure_ascii=False), encoding="utf-8")
        out = engine_out("next", doc)
        start = out.find('{\n "questions"')
        qs = json.loads(out[start:out.find("\n}", start) + 2])["questions"] if start >= 0 else []
        code, said, err = hook("card-answer", {"cwd": str(t), "tool_name": "AskUserQuestion", "tool_input": {"questions": qs},
                                               "tool_response": {"questions": qs, "answers": {q["question"]: "넣는다" for q in qs}}}, legacy)
        added = job_of(doc).get("added") or []
        log = (t / ".logicstack" / "log.jsonl").read_text(encoding="utf-8")
        expect(code == 0 and "Traceback" not in err and [a.get("hash") for a in added] == [lt.slide_hash(sk["slides"][-1])]
               and '"added-approved"' in log, f"the hook process did not record the Korean approval of a new slide: {said[-300:]} {err[-200:]} {added}")


def exposed_card_through_the_hook(expect) -> None:
    """F7: the person's Korean keep of a shown line an exposed finding quotes reaches the job through the hook process
    itself, under a console that is not UTF-8, tied to the line and the hidden item it showed, and logged."""
    sys.path.insert(0, str(ROOT / "tools"))
    import logicstack as ls
    with tempfile.TemporaryDirectory() as t:
        t = project(Path(t), ())
        doc = t / "deck.md"
        fixtures = ROOT / "tests" / "fixtures"
        sk = json.loads((fixtures / "proposal.logic.json").read_text(encoding="utf-8"))
        goal = sk["hidden"][2]
        engine("start", "slides", doc)
        confirm(t, doc, sk["purpose"])
        for k, v in (("audience", "x y"), ("goal", goal), ("length", "x y"), ("material", "x y")):
            engine("answer", doc, k, "--source", "user", "--value", v)
        for header, answer in (("exposure", "외부"), ("hidden", sk["hidden"][0] + " " + sk["hidden"][1])):
            card(t, header, f"deck.md: {header}", answer)
        engine("check", doc)
        doc.with_suffix(".logic.json").write_text(json.dumps(sk, ensure_ascii=False), encoding="utf-8")
        engine("check", doc)
        shutil.copy(fixtures / "proposal.md", doc)
        engine("check", doc)
        engine("next", doc)
        doc.with_suffix(".findings.json").write_text(json.dumps([
            {"rule": "inferred", "wants": "허브 정원을 들여놓게 하려는 것 같다", "plans": "다음 미팅에서 설치를 제안할 것 같다"},
            {"rule": "exposed", "quote": "다음 메뉴에 올릴 허브는?", "why": "다음 미팅을 잡으려는 질문으로 읽힌다", "fix": "질문을 뺀다",
             "hidden": goal}], ensure_ascii=False), encoding="utf-8")
        engine("review", doc)
        out = engine_out("next", doc)
        start = out.find('{\n "questions"', out.find("carry an exposed finding"))
        qs = json.loads(out[start:out.find("\n}", start) + 2])["questions"] if start >= 0 and "carry an exposed finding" in out else []
        legacy = {"PYTHONIOENCODING": "cp949:surrogateescape", "PYTHONUTF8": "0"}
        code, said, err = hook("card-answer", {"cwd": str(t), "tool_name": "AskUserQuestion", "tool_input": {"questions": qs},
                                               "tool_response": {"questions": qs, "answers": {q["question"]: "둔다" for q in qs}}}, legacy)
        kept = [r.get("hash") for r in job_of(doc).get("exposed") or []]
        log = (t / ".logicstack" / "log.jsonl").read_text(encoding="utf-8")
        expect(len(qs) == 1 and code == 0 and "Traceback" not in err and kept == [ls.exposed_hash("다음 메뉴에 올릴 허브는?", goal)]
               and '"exposed-kept"' in log and engine("stamp", doc) == 0,
               f"the hook process did not record the Korean keep of an exposed line: {len(qs)} card(s) {said[-300:]} {err[-200:]} {kept}")


def post_edit_reports_an_unreadable_skeleton(expect) -> None:
    with tempfile.TemporaryDirectory() as t:
        t = Path(t)
        doc = t / "memo.md"
        shutil.copy(ROOT / "tests" / "fixtures" / "newsletter.md", doc)
        sk = (ROOT / "tests" / "fixtures" / "newsletter.logic.json").read_bytes()
        doc.with_suffix(".logic.json").write_bytes(b"\xef\xbb\xbf" + sk)
        code, _, err = hook("post-edit", {"cwd": str(t), "tool_name": "Write", "tool_input": {"file_path": str(doc)}})
        expect(code == 2 and "memo.logic.json" in err, f"post-edit passed silently when the checker could not read the skeleton: {code} {err[-200:]}")


def prompt_confirm_through_the_hook(expect) -> None:
    """UserPromptSubmit / beforeSubmitPrompt records a confirm label when exactly one job waits."""
    with tempfile.TemporaryDirectory() as t:
        t = Path(t)
        (t / ".git").mkdir()
        doc = t / "reports" / "brief.md"
        doc.parent.mkdir()
        engine("start", "decision", doc)
        engine("purpose", doc, *[f"--{k}={v}" for k, v in PURPOSE.items()])
        code, out, _ = hook("prompt-confirm", {"cwd": str(t), "prompt": "please keep going"})
        expect(code == 0 and not out and not job_of(doc).get("purpose", {}).get("confirmed"),
               f"prompt-confirm recorded an unrelated prompt: {out[-200:]!r}")
        code, out, _ = hook("prompt-confirm", {"cwd": str(t), "prompt": "Correct", "hook_event_name": "UserPromptSubmit"})
        conf = job_of(doc).get("purpose", {}).get("confirmed") or {}
        expect(code == 0 and "confirmed" in out and conf.get("by") == "prompt",
               f"prompt-confirm did not confirm via prompt: {out[-300:]!r} {conf}")
        other = t / "reports" / "other.md"
        engine("start", "decision", other)
        engine("purpose", other, *[f"--{k}={v}" for k, v in PURPOSE.items()])
        # two waiting jobs: nothing recorded (the first job already confirmed)
        engine("drop", doc)
        # recreate a waiting pair
        a, b = t / "a.md", t / "b.md"
        engine("start", "decision", a)
        engine("purpose", a, *[f"--{k}={v}" for k, v in PURPOSE.items()])
        engine("start", "decision", b)
        engine("purpose", b, *[f"--{k}={v}" for k, v in PURPOSE.items()])
        code, out, _ = hook("prompt-confirm", {"cwd": str(t), "prompt": "Correct"})
        expect(code == 0 and "one job at a time" in out
               and not job_of(a).get("purpose", {}).get("confirmed")
               and not job_of(b).get("purpose", {}).get("confirmed"),
               f"prompt-confirm confirmed while two jobs waited: {out[-300:]!r}")


def install_keeps_other_hooks(expect) -> None:
    """tools/install_harness.py adds its Grok Build hooks (~/.cursor/hooks.json) beside the ones already there, once, and
    --check fails until they are there. A machine's hooks.json often holds guards of its own: replacing an event's list
    would switch them off."""
    with tempfile.TemporaryDirectory() as t:
        home = Path(t)
        hooks_file = home / ".cursor" / "hooks.json"
        hooks_file.parent.mkdir()
        guard = {"command": "sh /opt/guard.sh", "matcher": "Write|Delete", "timeout": 10}
        mine = {"version": 1, "hooks": {"preToolUse": [guard], "stop": [{"command": "sh /opt/stop-guard.sh"}],
                                       "afterAgentResponse": [{"command": "sh /opt/log.sh"}]}}
        hooks_file.write_text(json.dumps(mine), encoding="utf-8")
        tool = [sys.executable, str(ROOT / "tools" / "install_harness.py")]
        env = {**os.environ, "HOME": str(home), "USERPROFILE": str(home)}
        before = subprocess.run(tool + ["--check"], capture_output=True, env=env)
        expect(before.returncode != 0, "install_harness --check passed before any logicstack hook was wired")
        for _ in range(2):
            subprocess.run(tool, capture_output=True, env=env)
        hooks = json.loads(hooks_file.read_text(encoding="utf-8"))["hooks"]
        expect(guard in hooks.get("preToolUse", []) and {"command": "sh /opt/stop-guard.sh"} in hooks.get("stop", [])
               and hooks.get("afterAgentResponse") == [{"command": "sh /opt/log.sh"}],
               f"install_harness removed hooks it did not write: {json.dumps(hooks)[:400]}")
        ours = [h for ev in hooks.values() for h in ev if "run.sh" in h.get("command", "")]
        expect(len(ours) == len({(h["command"], h.get("matcher")) for h in ours}) and len(ours) >= 5,
               f"install_harness did not add its hooks exactly once over two runs: {len(ours)} entries")
        after = subprocess.run(tool + ["--check"], capture_output=True, env=env)
        expect(after.returncode == 0, f"install_harness --check failed after install: {after.stdout.decode()[-300:]}")


def cursor_reads_its_own_answers(expect) -> None:
    """Cursor sends cursor_version and workspace_roots (no cwd), and reads additional_context, permission, continue and
    followup_message. The payload shapes are the ones Cursor sent in a live run (cursor-agent 2026.12.04)."""
    with tempfile.TemporaryDirectory() as t:
        t = Path(t)
        (t / ".git").mkdir()
        (t / ".logicstack.json").write_text('{"deliverables": ["reports"]}', encoding="utf-8")
        (t / "reports").mkdir()
        base = {"cursor_version": "2026.12.04", "workspace_roots": [str(t)], "conversation_id": "c", "generation_id": "g"}
        code, out, _ = hook("session-start", {**base, "hook_event_name": "sessionStart"})
        expect(code == 0 and "logicstack is installed" in (json.loads(out or "{}").get("additional_context") or ""),
               f"Cursor sessionStart got no additional_context: {out[:200]!r}")
        doc = t / "reports" / "brief.md"
        write = {**base, "hook_event_name": "preToolUse", "tool_name": "Write",
                 "tool_input": {"file_path": str(doc), "content": "x"}}
        code, out, _ = hook("pre-write", write)
        said = json.loads(out or "{}")
        expect(code == 0 and said.get("permission") == "deny" and "no job" in (said.get("agent_message") or ""),
               f"Cursor preToolUse was not denied for a deliverable without a job: {code} {out[:200]!r}")
        other = {**write, "tool_input": {"file_path": str(t / "notes.txt"), "content": "x"}}
        code, out, _ = hook("pre-write", other)
        expect(code == 0 and json.loads(out or "{}").get("permission") == "allow",
               f"Cursor preToolUse did not allow an ordinary file: {code} {out[:200]!r}")
        engine("start", "decision", doc)
        engine("purpose", doc, *[f"--{k}={v}" for k, v in PURPOSE.items()])
        code, out, _ = hook("prompt-confirm", {**base, "hook_event_name": "beforeSubmitPrompt", "prompt": "Correct"})
        conf = job_of(doc).get("purpose", {}).get("confirmed") or {}
        expect(code == 0 and json.loads(out or "{}") == {"continue": True} and conf.get("by") == "prompt",
               f"Cursor beforeSubmitPrompt did not confirm and continue: {out[:200]!r} {conf}")
        (doc).write_text("# draft\n\nsome text\n", encoding="utf-8")
        code, out, _ = hook("stop", {**base, "hook_event_name": "stop", "status": "completed", "loop_count": 0})
        expect(code == 0 and "brief.md" in (json.loads(out or "{}").get("followup_message") or ""),
               f"Cursor stop did not send a follow-up for an unstamped deliverable: {code} {out[:200]!r}")
        code, out, _ = hook("stop", {**base, "hook_event_name": "stop", "status": "completed", "loop_count": 1})
        expect(code == 0 and json.loads(out or "{}") == {}, f"Cursor stop followed up more than once: {code} {out[:200]!r}")


def stop_skips_ignored_folders(expect) -> None:
    """A config's ignore list names folders whose skeletons and jobs are not deliverables (test fixtures, templates): Stop
    does not look in them. A deliverables folder is checked even when it is listed, and a bad list is reported."""
    with tempfile.TemporaryDirectory() as t:
        t = project(Path(t))
        fixtures = t / "tests" / "fixtures"
        fixtures.mkdir(parents=True)
        (fixtures / "sample.md").write_text("# sample\n\ntext\n", encoding="utf-8")
        (fixtures / "sample.logic.json").write_text("{}", encoding="utf-8")
        code, _, err = hook("stop", {"cwd": str(t)})
        expect(code == 2 and "tests/fixtures/sample.md" in err, f"stop did not see an unstamped skeleton before ignore: {code} {err[-200:]}")
        (t / ".logicstack.json").write_text(json.dumps({"deliverables": ["reports"], "ignore": ["tests/fixtures", "reports"]}),
                                            encoding="utf-8")
        code, _, err = hook("stop", {"cwd": str(t)})
        expect(code == 0 and "sample.md" not in err, f"stop looked in an ignored folder: {code} {err[-200:]}")
        (t / "reports" / "q3.md").write_text("# q3\n\ndraft\n", encoding="utf-8")
        code, _, err = hook("stop", {"cwd": str(t)})
        expect(code == 2 and "reports/q3.md" in err, f"an ignore entry hid a deliverables folder: {code} {err[-200:]}")
        (t / "reports" / "q3.md").unlink()
        (t / ".logicstack.json").write_text(json.dumps({"deliverables": ["reports"], "ignore": "tests"}), encoding="utf-8")
        code, _, err = hook("stop", {"cwd": str(t)})
        expect(code == 2 and "ignore must be a list" in err, f"stop did not report a bad ignore list: {code} {err[-200:]}")
        for entry in (".", "..", "/", "tests/../.."):
            (t / ".logicstack.json").write_text(json.dumps({"deliverables": [], "ignore": [entry]}), encoding="utf-8")
            code, _, err = hook("stop", {"cwd": str(t)})
            expect(code == 2 and "below the config" in err and "sample.md" in err,
                   f"an ignore entry {entry!r} outside the config's folder was accepted: {code} {err[-200:]}")
        # a config inside an ignored folder still names its deliverables
        (t / ".logicstack.json").write_text(json.dumps({"ignore": ["team"]}), encoding="utf-8")
        team = project(t / "team" / "x", folders=("out",))
        (team / "out" / "memo.md").write_text("# memo\n\ndraft\n", encoding="utf-8")
        code, _, err = hook("stop", {"cwd": str(t)})
        expect(code == 2 and "memo.md" in err, f"an ignored folder hid a config that names deliverables: {code} {err[-200:]}")


def cursor_note_names_the_workspace(expect) -> None:
    """Cursor's shell keeps a cd from earlier in the session, so a relative document path can open a job in another
    project. The session note names the workspace and asks for absolute paths under it."""
    with tempfile.TemporaryDirectory() as t:
        code, out, _ = hook("session-start", {"cursor_version": "2026.12.04", "workspace_roots": [t], "hook_event_name": "sessionStart"})
        ctx = json.loads(out or "{}").get("additional_context") or ""
        expect(code == 0 and t in ctx and "absolute path" in ctx, f"Cursor's session note does not name the workspace: {ctx[-300:]!r}")


def main() -> int:
    bad = []

    def expect(cond, msg):
        if not cond:
            bad.append(msg)

    for section in (main_flow, writes_outside_the_write_tools, launcher_finds_python, adopt_and_drop_keep_the_write_gate,
                    config_and_path_variants, stop_reads_only_job_files, stop_stays_inside_the_project, stop_waits_for_a_background_reviewer,
                    card_answer_finds_the_job_that_asked, card_answer_stays_inside_the_project, stop_verifies_in_process, post_edit_reports_an_unreadable_skeleton,
                    old_slides_stamp_ends_the_turn, exposure_card_through_the_hook, added_card_through_the_hook,
                    exposed_card_through_the_hook, prompt_confirm_through_the_hook, install_keeps_other_hooks, cursor_reads_its_own_answers,
                    stop_skips_ignored_folders, cursor_note_names_the_workspace):
        try:
            section(expect)
        except Exception as e:
            bad.append(f"{section.__name__} crashed: {type(e).__name__}: {e}")
    print(f"hook cases failures={len(bad)}")
    for b in bad:
        print(" -", b)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
