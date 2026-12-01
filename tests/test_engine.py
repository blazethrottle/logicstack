#!/usr/bin/env python3
"""The engine refuses a step whose earlier step has not passed. Each test drives the real commands on real files.

run() returns the engine-level rules it proved to fire, so tests/test_rules.py can require a proof for every rule.
Run: python tests/test_engine.py
"""
import contextlib
import io
import json
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import logicstack as ls  # noqa: E402

SK = json.loads((ROOT / "examples/newsletter.logic.json").read_text(encoding="utf-8"))
SK.pop("stamp", None)
DOC = (ROOT / "examples/newsletter.md").read_text(encoding="utf-8")
INPUTS = ["decider", "deadline", "constraints", "options"]


def call(*argv) -> tuple[int, str]:
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = ls.main([str(x) for x in argv])
    return code, out.getvalue() + err.getvalue()


def write_skeleton(doc: Path, sk=SK) -> None:
    doc.with_suffix(".logic.json").write_text(json.dumps(sk, ensure_ascii=False), encoding="utf-8")


def answer_all(doc: Path, source="user") -> None:
    for i in INPUTS:
        assert call("answer", doc, i, "--source", source, "--value", "x")[0] == 0


def to_review(doc: Path) -> None:
    """Drive a fresh job to the review stage the only way the engine allows."""
    assert call("start", "decision", doc)[0] == 0
    answer_all(doc)
    assert call("check", doc)[0] == 0
    write_skeleton(doc)
    assert call("check", doc)[0] == 0
    doc.write_text(DOC, encoding="utf-8")
    assert call("check", doc)[0] == 0


def stamp_of(doc: Path) -> dict:
    return json.loads(doc.with_suffix(".logic.json").read_text(encoding="utf-8"))["stamp"]


def run() -> tuple[set, list]:
    bad, proven = [], set()

    def expect(cond, msg):
        if not cond:
            bad.append(msg)

    with tempfile.TemporaryDirectory() as t:
        t = Path(t)
        (t / ".logicstack.json").write_text("{}", encoding="utf-8")

        # the whole path, and every refusal on the way
        doc = t / "a" / "plan.md"
        code, out = call("next", doc)
        expect(code == 1 and "No job" in out, "next without a job was not refused")
        expect(call("start", "decision", doc)[0] == 0, "start failed")
        code, out = call("check", doc)
        expect(code == 1 and "S13" in out, "intake passed with no answers")
        if code == 1 and "S13" in out:
            proven.add("S13")
        answer_all(doc)
        expect(call("check", doc)[0] == 0, "intake did not pass with every input answered")
        doc.write_text(DOC, encoding="utf-8")                      # prose before the skeleton passed
        write_skeleton(doc)
        code, out = call("check", doc)
        expect(code == 1 and "O1" in out, "O1: prose written before the skeleton passed was accepted")
        if code == 1 and "O1" in out:
            proven.add("O1")
        doc.write_text("", encoding="utf-8")
        expect(call("check", doc)[0] == 0, "skeleton stage did not pass")
        code, out = call("check", doc)
        expect(code == 1 and "empty" in out, "draft passed with an empty document")
        doc.write_text(DOC, encoding="utf-8")
        expect(call("check", doc)[0] == 0, "draft did not pass")
        code, out = call("stamp", doc)
        expect(code == 1 and "No independent review" in out, "stamped without a review")
        quote = "There are 800 subscribers"
        doc.with_suffix(".findings.json").write_text(json.dumps([{"rule": "gap", "quote": quote, "why": "w", "fix": "f"}]), encoding="utf-8")
        expect(call("review", doc)[0] == 0, "review was not recorded")
        code, out = call("stamp", doc)
        expect(code == 1 and "open" in out, "stamped with an open finding")
        # the real incident: the author rewrites the quoted sentence, the finding's quote is gone, nobody reads the new text
        doc.write_text(DOC.replace(quote, "There are 800 readers on the list"), encoding="utf-8")
        expect(call("stamp", doc)[0] == 0, "stamp failed after the finding was fixed")
        if stamp_of(doc)["reviewed"] == "before-edit":
            proven.add("F2")
        else:
            bad.append("F2: a text edited after its review was stamped reviewed: " + str(stamp_of(doc)["reviewed"]))
        expect(call("verify", doc)[0] == 0, "verify failed on a fresh stamp")
        doc.write_text(doc.read_text(encoding="utf-8") + "\nOne more sentence.\n", encoding="utf-8")
        expect(call("verify", doc)[0] == 1, "the stamp survived an edit")
        code, out = call("check", doc)
        expect(code == 1 and "back in stage review" in out, "an edited stamped job was not reopened")

        # a review with nothing to fix, on the text that is stamped
        doc2 = t / "b.md"
        to_review(doc2)
        doc2.with_suffix(".findings.json").write_text("[]", encoding="utf-8")
        expect(call("review", doc2)[0] == 0 and call("stamp", doc2)[0] == 0, "clean review did not stamp")
        expect(stamp_of(doc2)["reviewed"] == "current" and stamp_of(doc2)["skeleton_first"] is True, "clean stamp fields are wrong")

        # F3: the review loop that never converges is cut at two rounds
        doc6 = t / "f.md"
        to_review(doc6)
        doc6.with_suffix(".findings.json").write_text("[]", encoding="utf-8")
        expect(call("review", doc6)[0] == 0 and call("review", doc6)[0] == 0, "two review rounds were not accepted")
        code, out = call("review", doc6)
        if code == 1 and "F3" in out:
            proven.add("F3")
        else:
            bad.append("F3: a third review round was accepted")

        # T1: the wrong task for the question
        doc3 = t / "c.md"
        call("start", "decision", doc3)
        answer_all(doc3, "assumed")
        call("check", doc3)
        wrong = json.loads(json.dumps(SK))
        wrong["expected_response"] = "understand"
        write_skeleton(doc3, wrong)
        code, out = call("check", doc3)
        expect(code == 1 and "T1" in out, "T1: a decision task accepted the response 'understand'")
        if code == 1 and "T1" in out:
            proven.add("T1")

        # an existing document enters only with --adopt, and the stamp says so
        doc4 = t / "d.md"
        doc4.write_text(DOC, encoding="utf-8")
        expect(call("start", "decision", doc4)[0] == 1, "start accepted an existing document without --adopt")
        expect(call("start", "decision", doc4, "--adopt")[0] == 0, "--adopt was refused")
        answer_all(doc4, "assumed")
        call("check", doc4); write_skeleton(doc4); call("check", doc4); call("check", doc4)
        doc4.with_suffix(".findings.json").write_text("[]", encoding="utf-8")
        call("review", doc4)
        expect(call("stamp", doc4)[0] == 0, "adopted job did not stamp")
        s = stamp_of(doc4)
        expect(s["skeleton_first"] is False and s["assumed_inputs"] == sorted(INPUTS), "adopted stamp does not record adoption or assumed inputs")

        # the transition table: every (stage, command) pair is accepted or refused as ACCEPTS says
        pairs = 0
        for stage in ls.STAGES:
            for cmd in ("answer", "review", "stamp"):
                doc5 = t / f"t-{stage}-{cmd}.md"
                doc5.write_text(DOC, encoding="utf-8")
                write_skeleton(doc5)
                ls.save_job(doc5, {"task": "decision", "stage": stage, "adopted": False, "reviews": [],
                                   "inputs": {i: {"value": "x", "source": "user"} for i in INPUTS}})
                doc5.with_suffix(".findings.json").write_text("[]", encoding="utf-8")
                args = [cmd, doc5] + (["decider", "--source", "user", "--value", "y"] if cmd == "answer" else [])
                code, out = call(*args)
                refused = "is not accepted in stage" in out
                pairs += 1
                if refused == (stage in ls.ACCEPTS[cmd]):
                    bad.append(f"transition {stage} x {cmd}: refused={refused}, table says accepted={stage in ls.ACCEPTS[cmd]}")
        expect(pairs == len(ls.STAGES) * 3, "transition table was not walked in full")

        # a dropped job refuses further steps and is counted
        doc7 = t / "g.md"
        call("start", "decision", doc7)
        expect(call("drop", doc7)[0] == 0, "drop failed")
        code, out = call("check", doc7)
        expect(code == 1 and "was dropped" in out, "a dropped job accepted a step")

        # the log reports its denominators
        code, out = call("log", t)
        expect("of " in out and "Not in this log" in out and "jobs started:" in out and "jobs dropped: 1 of 6" in out, "log does not print its denominators or its blind spot")
        started = [l for l in out.splitlines() if l.startswith("jobs started:")]
        expect(started and int(started[0].split(":")[1]) == 6, f"log counted the wrong number of started jobs: {started}")

        # a value the file cannot hold must not destroy the job that was already saved
        doc7 = t / "broken-write.md"
        assert call("start", "decision", doc7)[0] == 0 and call("answer", doc7, "decider", "--source", "user", "--value", "the lead")[0] == 0
        try:
            call("answer", doc7, "deadline", "--source", "user", "--value", "Fri" + chr(0xDCEC))
        except UnicodeEncodeError:
            pass
        try:
            kept = json.loads(doc7.with_suffix(".job.json").read_text(encoding="utf-8"))["inputs"]
        except ValueError:
            kept = None
        expect(kept is not None and kept.get("decider", {}).get("value") == "the lead", "a failed write destroyed the saved job")
    return proven, bad


if __name__ == "__main__":
    proven, bad = run()
    print(f"engine rules proven={sorted(proven)} failures={len(bad)}")
    for b in bad:
        print(" -", b)
    sys.exit(1 if bad else 0)
