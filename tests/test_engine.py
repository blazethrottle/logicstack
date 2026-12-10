#!/usr/bin/env python3
"""The engine refuses a step whose earlier step has not passed. Each test drives the real commands on real files.

run() returns the engine-level rules it proved to fire, so tests/test_rules.py can require a proof for every rule.
Run: python tests/test_engine.py
"""
import contextlib
import hashlib
import io
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT / "hooks"))
import gate  # noqa: E402
import gen_skills  # noqa: E402
import logicstack as ls  # noqa: E402
import lt_check as lt  # noqa: E402
import lt_doc  # noqa: E402
import lt_pptx  # noqa: E402

FIXTURES = ROOT / "tests" / "fixtures"
# The purpose a person confirms for the fixture's newsletter decision. The skeleton carries it (S15).
PURPOSE = {"why": "One editor writes every issue and cannot keep a weekly rhythm going",
           "for": "the 800 subscribers and the editor who writes for them",
           "achieve": "a publishing rhythm the editor can keep for a whole year",
           "state": "one rhythm is agreed and the date of the first issue is on the team calendar"}
SK = json.loads((FIXTURES / "newsletter.logic.json").read_text(encoding="utf-8"))
SK.pop("stamp", None)
SK = {"purpose": dict(PURPOSE), **SK}
DOC = (FIXTURES / "newsletter.md").read_text(encoding="utf-8")
INPUTS = ["decider", "deadline", "constraints", "options"]
QUOTE = "There are 800 subscribers"
# A second review round reads the text again and reports something else; its one finding carries the author's reason.
SECOND = {"rule": "gap", "quote": QUOTE, "why": "the count has no date", "fix": "date it",
          "resolved": "The export date is in the source note of that line."}


def call(*argv, main=ls.main) -> tuple[int, str]:
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        try:
            code = main([str(x) for x in argv])
        except SystemExit as e:  # argparse rejects an unknown command or argument this way
            code = e.code if isinstance(e.code, int) else 2
    return code, out.getvalue() + err.getvalue()


def clean(*argv, main=ls.main) -> tuple[int, str]:
    """call, with an escaping exception reported as code -1: malformed input must be a refusal, never a traceback."""
    try:
        return call(*argv, main=main)
    except Exception as e:
        return -1, f"traceback: {type(e).__name__}: {e}"


def write_skeleton(doc: Path, sk=SK) -> None:
    doc.with_suffix(".logic.json").write_text(json.dumps(sk, ensure_ascii=False), encoding="utf-8")


def answer_all(doc: Path, source="user") -> None:
    for i in INPUTS:
        assert call("answer", doc, i, "--source", source, "--value", "x")[0] == 0


def register(doc: Path, purpose=None, **parts) -> tuple[int, str]:
    """Register a purpose proposal the way the agent does: the engine's purpose command."""
    parts = {**(purpose or PURPOSE), **parts}
    return call("purpose", doc, *[f"--{k}={v}" for k, v in parts.items()])


def card_answer(cwd: Path, questions: list, answers: dict) -> str:
    """Pipe an AskUserQuestion result into the card-answer hook, in the shape Claude Code records it, and return the
    note the hook gives the agent."""
    payload = {"cwd": str(cwd), "tool_name": "AskUserQuestion", "tool_input": {"questions": questions},
               "tool_response": {"questions": questions, "answers": answers}}
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        gate.card_answer(payload)
    text = out.getvalue().strip()
    return json.loads(text)["hookSpecificOutput"]["additionalContext"] if text else ""


def printed_card(doc: Path) -> dict:
    """The card `next` prints for the registered proposal: the JSON object between the lines that open and close it."""
    out = call("next", doc)[1]
    start = out.find('{\n "header"')
    end = out.find("\n}", start)
    return json.loads(out[start:end + 2]) if start >= 0 and end > start else {}


def ask_purpose(doc: Path, answer: str | None = None, question: str | None = None, extra=()) -> str:
    """The person answers the purpose card `next` printed (by default with its first option, the confirm label)."""
    card = printed_card(doc)
    if question is not None:
        card["question"] = question
    answers = {card["question"]: answer if answer is not None else card["options"][0]["label"]}
    answers.update({q["question"]: a for q, a in extra})
    return card_answer(ls.project_root(doc.resolve().parent), [card, *[q for q, _ in extra]], answers)


def confirm(doc: Path, purpose=None) -> None:
    """Register the purpose and let the person confirm it on the card: the only way a job passes intake."""
    code, out = register(doc, purpose)
    assert code == 0, out
    note = ask_purpose(doc)
    assert "confirmed" in note and ls.confirmed(ls.read_job(doc.with_suffix(".job.json"))), note


def begin(doc: Path, *flags, task="decision", purpose=None) -> None:
    """Open a job and have its purpose confirmed."""
    code, out = call("start", task, doc, *flags)
    assert code == 0, out
    confirm(doc, purpose)


def to_review(doc: Path) -> None:
    """Drive a fresh job to the review stage the only way the engine allows."""
    begin(doc)
    answer_all(doc)
    assert call("check", doc)[0] == 0
    write_skeleton(doc)
    assert call("check", doc)[0] == 0
    doc.write_text(DOC, encoding="utf-8")
    assert call("check", doc)[0] == 0


def stamp_of(doc: Path) -> dict:
    return json.loads(doc.with_suffix(".logic.json").read_text(encoding="utf-8"))["stamp"]


def findings(doc: Path, *items) -> None:
    doc.with_suffix(".findings.json").write_text(json.dumps(list(items), ensure_ascii=False), encoding="utf-8")


def stamped(doc: Path) -> None:
    """Drive a fresh job to a stamp after one clean review."""
    to_review(doc)
    findings(doc)
    assert call("review", doc)[0] == 0 and call("stamp", doc)[0] == 0


def log_line(folder: Path, start: str) -> str:
    return next((l for l in call("log", folder)[1].splitlines() if l.startswith(start)), "")


SCRATCH: list[Path] = []  # the one temp folder of this run; every folder a test makes goes inside it


def scratch() -> Path:
    """A fresh folder inside the run's temp folder, which run() removes at the end, also when a section fails."""
    if not SCRATCH:
        raise RuntimeError("scratch() is called only inside run()")
    return Path(tempfile.mkdtemp(dir=SCRATCH[-1]))


def project() -> Path:
    t = scratch()
    (t / ".logicstack.json").write_text("{}", encoding="utf-8")
    return t


def remove(folder: Path) -> None:
    """Delete a folder for good: a file left read-only is made writable first, and a folder that stays is an error."""
    def writable(func, path, _exc):
        os.chmod(path, 0o700)
        func(path)
    shutil.rmtree(folder, onerror=writable)


def run() -> tuple[set, list]:
    bad, proven = [], set()
    base = Path(tempfile.mkdtemp(prefix="logicstack-test-"))
    SCRATCH.append(base)
    try:
        flow(proven, bad)
        bad += truth(proven)
    finally:
        SCRATCH.pop()
        try:
            remove(base)
        except OSError as e:
            bad.append(f"the test run could not remove its temp folder {base}: {e}")
    if base.exists():
        bad.append(f"the test run left its temp folder behind: {base}")
    return proven, bad


def flow(proven: set, bad: list) -> None:
    def expect(cond, msg):
        if not cond:
            bad.append(msg)

    t = scratch()
    (t / ".logicstack.json").write_text("{}", encoding="utf-8")

    # the whole path, and every refusal on the way
    doc = t / "a" / "plan.md"
    code, out = call("next", doc)
    expect(code == 1 and "No job" in out, "next without a job was not refused")
    expect(call("start", "decision", doc)[0] == 0, "start failed")
    # O2: nothing passes intake before the person confirmed the purpose, not even with every input known
    code, out = call("check", doc)
    expect(code == 1 and "O2" in out and "S13" not in out, f"intake did not stop at the purpose first: {out.strip()[-200:]}")
    code, out = call("answer", doc, "decider", "--source", "user", "--value", "x")
    expect(code == 1 and "purpose" in out and not ls.read_job(doc.with_suffix(".job.json"))["inputs"],
           f"answer recorded an input before the purpose was confirmed: {out.strip()[-200:]}")
    code, out = register(doc)
    expect(code == 0, f"a purpose with four real parts was not registered: {out.strip()[-200:]}")
    code, out = call("check", doc)
    if code == 1 and "O2" in out:
        proven.add("O2")
    else:
        bad.append(f"O2: a registered proposal passed intake without the person's card: exit {code}")
    expect("confirmed" in ask_purpose(doc), "the person's card did not confirm the registered purpose")
    code, out = call("check", doc)
    expect(code == 1 and "S13" in out, "intake passed with no answers")
    if code == 1 and "S13" in out:
        proven.add("S13")
    answer_all(doc)
    code, out = call("check", doc)
    expect(code == 0, "intake did not pass with every input answered")
    template = out[out.find('{\n "purpose"'):]
    expect(template and all(json.dumps(v) in template.split("questions")[0] for v in PURPOSE.values()),
           f"the skeleton template does not carry the confirmed purpose: {out[:400]!r}")
    doc.write_text(DOC, encoding="utf-8")                      # prose before the skeleton passed
    write_skeleton(doc)
    code, out = call("check", doc)
    expect(code == 1 and "O1" in out, "O1: prose written before the skeleton passed was accepted")
    if code == 1 and "O1" in out:
        proven.add("O1")
    doc.write_text("", encoding="utf-8")
    # S15: the skeleton carries the confirmed purpose, all four parts, word for word
    for label, purpose in (("no purpose", None), ("three parts", {k: v for k, v in PURPOSE.items() if k != "state"}),
                           ("a different end state", {**PURPOSE, "state": "the editor feels better about the newsletter"})):
        write_skeleton(doc, {k: v for k, v in SK.items() if k != "purpose"} if purpose is None else {**SK, "purpose": purpose})
        code, out = call("check", doc)
        if code == 1 and "S15" in out:
            proven.add("S15")
        else:
            proven.discard("S15")
            bad.append(f"S15: a skeleton with {label} passed: exit {code}")
            break
    write_skeleton(doc, {**SK, "purpose": {k: "  " + v.replace(" ", "\n ") for k, v in PURPOSE.items()}})
    expect(call("check", doc)[0] == 0, "skeleton stage did not pass with the confirmed purpose, written across lines")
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
    expect(stamp_of(doc)["skeleton_first"] is False, "skeleton_first: the text existed before the skeleton passed (O1 fired), "
                                                     "yet the stamp says skeleton_first: true")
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
    expect(call("review", doc6)[0] == 0, "the first review round was not accepted")
    # a second round is a new reading: the same text and the same findings again would be refused as a repeat (F-5)
    findings(doc6, {"rule": "gap", "quote": QUOTE, "why": "the count has no date", "fix": "date it"})
    expect(call("review", doc6)[0] == 0, "a second review round with other findings was not accepted")
    code, out = call("review", doc6)
    if code == 1 and "F3" in out:
        proven.add("F3")
    else:
        bad.append("F3: a third review round was accepted")

    # T1: the wrong task for the question
    doc3 = t / "c.md"
    begin(doc3)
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
    code, out = call("check", doc4)
    expect(code == 1 and "O2" in out, "an adopted job passed intake without a confirmed purpose")
    confirm(doc4)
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
        for cmd in ("answer", "review", "stamp", "assemble"):
            doc5 = t / f"t-{stage}-{cmd}.md"
            doc5.write_text(DOC, encoding="utf-8")
            write_skeleton(doc5)
            ls.save_job(doc5, {"task": "decision", "stage": stage, "adopted": False, "reviews": [],
                               "inputs": {i: {"value": "x", "source": "user"} for i in INPUTS},
                               "purpose": {"proposal": None, "confirmed": {**PURPOSE, "at": "2026-01-01T00:00:00", "by": "card"},
                                           "corrections": []}})
            doc5.with_suffix(".findings.json").write_text("[]", encoding="utf-8")
            args = [cmd, doc5] + (["decider", "--source", "user", "--value", "y"] if cmd == "answer" else [])
            code, out = call(*args)
            refused = "is not accepted in stage" in out
            pairs += 1
            if refused == (stage in ls.ACCEPTS[cmd]):
                bad.append(f"transition {stage} x {cmd}: refused={refused}, table says accepted={stage in ls.ACCEPTS[cmd]}")
    expect(pairs == len(ls.STAGES) * 4, "transition table was not walked in full")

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
    # plan.md was stamped, then edited and reopened: it is open now, not stamped
    expect("jobs stamped: 2 of 6" in out and "jobs still open: 3 of 6" in out, "log: a reopened job is still counted as stamped")

    # a value the file cannot hold must not destroy the job that was already saved
    doc7 = t / "broken-write.md"
    begin(doc7)
    assert call("answer", doc7, "decider", "--source", "user", "--value", "the lead")[0] == 0
    try:
        call("answer", doc7, "deadline", "--source", "user", "--value", "Fri" + chr(0xDCEC))
    except UnicodeEncodeError:
        pass
    try:
        kept = json.loads(doc7.with_suffix(".job.json").read_text(encoding="utf-8"))["inputs"]
    except ValueError:
        kept = None
    expect(kept is not None and kept.get("decider", {}).get("value") == "the lead", "a failed write destroyed the saved job")


class Case:
    """One section of truth(): fresh project folders, and a list of what went wrong."""

    def __init__(self, bad: list):
        self.bad = bad

    def expect(self, cond, msg) -> None:
        if not cond:
            self.bad.append(msg)

    def new(self) -> Path:
        return project()


def findings_live_in_the_job(c: Case) -> None:
    t = c.new()
    # Deleting or emptying the findings file, or a resolved without a reason, closes nothing.
    for variant, after in (("deleted", None), ("emptied", []), ("resolved true", [{"resolved": True}]),
                           ("resolved blank", [{"resolved": " "}]), ("resolved x", [{"resolved": "x"}]),
                           ("resolved ok", [{"resolved": "ok"}]), ("resolved n/a", [{"resolved": "n/a"}])):
        d = t / f"open-{variant.replace(' ', '-')}.md"
        to_review(d)
        finding = {"rule": "gap", "quote": QUOTE, "why": "the count is stale"}
        findings(d, finding)
        c.expect(call("review", d)[0] == 0, f"F1 ({variant}): the review was not recorded")
        if after is None:
            d.with_suffix(".findings.json").unlink()
        else:
            findings(d, *[{**finding, **x} for x in after])
        code, out = call("stamp", d)
        c.expect(code == 1 and "F1" in out, f"F1: a kept finding was closed by the findings file being {variant}: stamp exit {code}")
    # An invisible format character (zero-width space or joiner) inside the quoted words leaves the visible text unchanged,
    # so it closes nothing.
    for name, mark in (("zwsp", chr(0x200B)), ("zwj", chr(0x200D)), ("word-joiner", chr(0x2060))):
        d = t / f"invisible-{name}.md"
        to_review(d)
        findings(d, {"rule": "gap", "quote": QUOTE, "why": "the count is stale"})
        call("review", d)
        d.write_text(DOC.replace(QUOTE, QUOTE[:10] + mark + QUOTE[10:]), encoding="utf-8")
        code, out = call("stamp", d)
        c.expect(code == 1 and "F1" in out, f"F1: a {name} character inside the quoted words closed the finding: stamp exit {code}")
    # A reason in words closes a finding, and survives a second round that overwrites the findings file.
    d = t / "reason.md"
    to_review(d)
    findings(d, {"rule": "gap", "quote": QUOTE, "why": "the count is stale"})
    call("review", d)
    findings(d, {"rule": "gap", "quote": QUOTE, "why": "the count is stale", "resolved": "The count comes from this week's export."})
    c.expect(call("next", d)[0] == 0, "next failed in stage review")
    findings(d)
    c.expect(call("review", d)[0] == 0, "a second review round of the current text was refused")
    code, out = call("stamp", d)
    c.expect(code == 0 and stamp_of(d)["review_rounds"] == 2, f"a resolved reason was lost when the second round overwrote the file: {out.strip()[-160:]}")
    # An empty second round does not close a finding the first round kept.
    d = t / "second-round.md"
    to_review(d)
    findings(d, {"rule": "gap", "quote": QUOTE, "why": "the count is stale"})
    call("review", d)
    call("next", d)
    findings(d)
    call("review", d)
    c.expect(call("stamp", d)[0] == 1, "F1: an empty second review closed the first round's open finding")


def review_reads_a_known_text(c: Case) -> None:
    t = c.new()
    # The reviewer read the text handed out; an edit before `review` must not turn its findings into 'dropped'.
    d = t / "moved.md"
    to_review(d)
    findings(d, {"rule": "gap", "quote": QUOTE, "why": "the count is stale"})
    d.write_text(DOC.replace(QUOTE, "There are 8000 subscribers"), encoding="utf-8")
    code, out = call("review", d)
    c.expect(code == 1 and "fresh review" in out, f"review accepted findings about a text that changed after the review was handed out: exit {code}")
    call("next", d)
    findings(d)
    c.expect(call("review", d)[0] == 0 and call("stamp", d)[0] == 0 and stamp_of(d)["reviewed"] == "current",
             "after next handed out the current text, its review was not accepted")
    d = t / "moved-skeleton.md"
    to_review(d)
    sk = json.loads(d.with_suffix(".logic.json").read_text(encoding="utf-8"))
    sk["if_not"] = "Nothing changes and the editor burns out by June."
    d.with_suffix(".logic.json").write_text(json.dumps(sk, ensure_ascii=False), encoding="utf-8")
    findings(d)
    c.expect(call("review", d)[0] == 1, "review accepted findings after the skeleton changed since the review was handed out")
    # reviewed: current only when neither the document nor the skeleton changed after the last review.
    d = t / "skeleton-after.md"
    to_review(d)
    findings(d)
    call("review", d)
    sk = json.loads(d.with_suffix(".logic.json").read_text(encoding="utf-8"))
    sk["if_not"] = "Nothing changes and the editor burns out by June."
    d.with_suffix(".logic.json").write_text(json.dumps(sk, ensure_ascii=False), encoding="utf-8")
    code, _ = call("stamp", d)
    c.expect(code == 0 and stamp_of(d)["reviewed"] == "before-edit",
             f"F2: the skeleton changed after the review, yet the stamp says reviewed: {stamp_of(d).get('reviewed')}")


def a_repeated_review_is_refused(c: Case) -> None:
    """F-5: review run again on the same text with the same findings is not a new reading. It is refused, and it does
    not use a round in the job or in the log."""
    t = c.new()
    d = t / "again.md"
    to_review(d)
    gap = {"rule": "gap", "quote": QUOTE, "why": "the count has no date", "fix": "date it"}
    findings(d, gap)
    c.expect(call("review", d)[0] == 0, "the first review was not recorded")
    code, out = call("review", d)
    c.expect(code == 1 and "not a new reading" in out and len(job_of(d)["reviews"]) == 1 and len(events(d, "review")) == 1
             and ls.review_rounds(d, job_of(d)) == 1,
             f"a review with the same text and the same findings as the last round was counted as a new round: exit {code} "
             f"{out.strip()[-300:]} rounds={ls.review_rounds(d, job_of(d))}")
    findings(d, {**gap, "why": "the same finding in other words"})
    code, out = call("review", d)
    c.expect(code == 1 and len(job_of(d)["reviews"]) == 1, f"the same findings with another reason were counted as a new round: {out.strip()[-200:]}")
    findings(d, gap, {"rule": "beyond", "quote": "One person writes every issue", "why": "the hours are not shown", "fix": "show them"})
    code, out = call("review", d)
    c.expect(code == 0 and len(job_of(d)["reviews"]) == 2, f"a review with another finding on the same text was refused: {out.strip()[-200:]}")


def claims_are_inside_the_hash(c: Case) -> None:
    d = c.new() / "claims.md"
    stamped(d)
    sk_path = d.with_suffix(".logic.json")
    c.expect(stamp_of(d).get("format") == 2 and stamp_of(d).get("engine") is True, f"an engine stamp does not carry its format: {stamp_of(d)}")
    for field, value in (("reviewed", "before-edit"), ("skeleton_first", False), ("review_rounds", 2), ("task", "report"),
                         ("assumed_inputs", ["decider"]), ("format", 1), ("purpose", "none (migrated)"),
                         ("purpose_confirmed", "2020-01-01T00:00:00"), ("spec_version", 0), ("exposure", "internal")):
        sk = json.loads(sk_path.read_text(encoding="utf-8"))
        before = dict(sk["stamp"])
        sk["stamp"][field] = value
        sk_path.write_text(json.dumps(sk, ensure_ascii=False), encoding="utf-8")
        c.expect(call("verify", d)[0] == 1, f"G1: verify passed after the stamp's {field} was edited")
        sk["stamp"] = before
        sk_path.write_text(json.dumps(sk, ensure_ascii=False), encoding="utf-8")
    c.expect(call("verify", d)[0] == 0, "verify failed on the restored stamp")


def only_an_engine_stamp_is_done(c: Case) -> None:
    t = c.new()
    plain = t / "plain" / "memo.md"
    plain.parent.mkdir()
    plain.write_text(DOC, encoding="utf-8")
    write_skeleton(plain)
    (t / "none.json").write_text("[]", encoding="utf-8")
    call("stamp", plain, "--findings", t / "none.json", main=lt.main)
    c.expect(stamp_of(plain).get("engine") is False and "reviewed" not in stamp_of(plain),
             f"a standalone stamp does not say it is not an engine stamp, or claims a review: {stamp_of(plain)}")
    code, out = call("verify", plain, main=lt.main)
    c.expect(code == 0 and "not an engine stamp" in out, "lt_check verify does not say that a standalone stamp is not an engine stamp")
    code, out = call("verify", plain)
    c.expect(code == 1 and "G1" in out and "--adopt" in out, f"verify accepted a stamp written with no job: {out.strip()}")
    legacy = t / "legacy" / "newsletter.md"
    legacy.parent.mkdir()
    for f in FIXTURES.glob("newsletter.*"):
        shutil.copy(f, legacy.parent / f.name)
    code, out = call("verify", legacy)
    c.expect(code == 1 and "--adopt" in out, "verify accepted the legacy stamp of a document that never had a job")
    d = t / "has-job.md"
    to_review(d)
    c.expect(call("stamp", d, main=lt.main)[0] == 1, "lt_check stamp wrote a stamp beside an engine job")
    c.expect(call("verify", d)[0] == 1, "verify passed a document whose job is in stage review")
    d = t / "dropped.md"
    stamped(d)
    call("drop", d)
    c.expect(call("verify", d)[0] == 1, "verify passed a stamp whose job was dropped")
    d.with_suffix(".job.json").unlink()
    c.expect(call("verify", d)[0] == 1, "a dropped job's stamp passed verify once its job file was deleted")
    c.expect(call("start", "decision", t / "blank.md", "--adopt")[0] == 1, "start --adopt accepted a document with no text")


def rounds_hold_across_restarts(c: Case) -> None:
    # The two-round limit holds per document across drop, delete and restart (counted from the append-only log).
    t = c.new()
    d = t / "plan.md"
    to_review(d)
    findings(d)
    call("review", d)
    findings(d, {"rule": "gap", "quote": QUOTE, "why": "the count has no date", "fix": "date it"})   # a second, different reading
    call("review", d)
    call("drop", d)
    d.with_suffix(".job.json").unlink()
    text = d.read_text(encoding="utf-8")
    d.unlink()
    c.expect(call("start", "decision", d)[0] == 0, "restart after a drop failed")
    confirm(d)
    answer_all(d)
    call("check", d)
    call("check", d)
    d.write_text(text, encoding="utf-8")
    call("check", d)
    findings(d)
    code, out = call("review", d)
    c.expect(code == 1 and "F3" in out, "F3: dropping, deleting and restarting the job reset the two-round review limit")
    # F-6: this job has no review of its own, so the refusal sends the agent to a draft, not to the stamp
    c.expect("stamp:" not in out and "no review of its own" in out and "draft" in out,
             f"the refused round tells the agent to stamp a job with no review of its own: {out.strip()[-300:]}")
    c.expect(call("stamp", d)[0] == 1, "a restarted job with no review of its own was stamped")
    # A restart after one round keeps that round, and the document had text before this job's skeleton.
    t = c.new()
    d = t / "plan.md"
    to_review(d)
    findings(d)
    call("review", d)
    call("drop", d)
    d.with_suffix(".job.json").unlink()
    text = d.read_text(encoding="utf-8")
    d.unlink()
    code, out = call("start", "decision", d)
    c.expect(code == 0 and "skeleton_first: false" in out, "a restart of a document that had text does not say it is not skeleton-first")
    confirm(d)
    answer_all(d)
    call("check", d)
    call("check", d)
    d.write_text(text, encoding="utf-8")
    call("check", d)
    findings(d)
    code, out = call("review", d)
    c.expect(code == 0 and call("stamp", d)[0] == 0, f"the second round of a restarted job was refused: {out.strip()[-160:]}")
    s = stamp_of(d)
    c.expect(s.get("review_rounds") == 2 and s.get("skeleton_first") is False,
             f"a restarted job's stamp under-reports rounds or over-claims skeleton_first: {s}")
    c.expect(log_line(t, "jobs stamped:") == "jobs stamped: 1 of 1 started" and log_line(t, "jobs dropped:") == "jobs dropped: 0 of 1 started",
             "log: a restarted job is counted as both stamped and dropped")


def malformed_input_is_refused(c: Case) -> None:
    t = c.new()
    cases = []
    d = t / "utf16.md"
    d.write_bytes(DOC.encode("utf-16"))
    cases.append(("start --adopt on a UTF-16 document", d.name, ("start", "decision", d, "--adopt")))
    d = t / "utf16-check.md"
    to_review(d)
    d.write_bytes(DOC.encode("utf-16"))
    cases.append(("check on a UTF-16 document", d.name, ("check", d)))
    d = t / "cp949.md"
    to_review(d)
    d.write_bytes(("# 결론\n" + DOC).encode("cp949", errors="replace"))
    cases.append(("check on a CP949 document", d.name, ("check", d)))
    for label, body in (("an object", '{"rule": "gap", "quote": "There are 800 subscribers", "why": "w"}'),
                        ("a list of strings", '["There are 800 subscribers"]'),
                        ("a BOM", "﻿[]"), ("a number as the why", '[{"rule": "gap", "quote": "There are 800 subscribers", "why": 5}]')):
        d = t / f"findings-{len(cases)}.md"
        to_review(d)
        d.with_suffix(".findings.json").write_text(body, encoding="utf-8")
        cases.append((f"review with findings that are {label}", d.with_suffix(".findings.json").name, ("review", d)))
    for label, body in (("groups as strings", json.dumps({**SK, "groups": ["Where we are", "Criteria"]})),
                        ("an array", "[]"), ("a BOM", "﻿" + json.dumps(SK)),
                        ("a conclusion as text", json.dumps({**SK, "conclusion": "Every two weeks."})),
                        ("a list as the form", json.dumps({**SK, "form": ["explain"]})),
                        ("a number as the questions", json.dumps({**SK, "questions": 5})),
                        ("true as the questions", json.dumps({**SK, "questions": True})),
                        ("a null group title", json.dumps({**SK, "groups": [{**g, "title": None} for g in SK["groups"]]}))):
        d = t / f"skeleton-{len(cases)}.md"
        begin(d)
        answer_all(d)
        call("check", d)
        d.with_suffix(".logic.json").write_text(body, encoding="utf-8")
        cases.append((f"check with a skeleton that is {label}", d.with_suffix(".logic.json").name, ("check", d)))
    for label, mutate in (("in an unknown stage", lambda j: {**j, "stage": "Review"}), ("an array", lambda j: []),
                          ("inputs as a list", lambda j: {**j, "inputs": []}), ("a list as the task", lambda j: {**j, "task": ["decision"]}),
                          ("a purpose that is a list", lambda j: {**j, "purpose": []}),
                          ("a confirmed purpose without its time",
                           lambda j: {**j, "purpose": {"proposal": None, "confirmed": {**PURPOSE, "by": "card"}, "corrections": []}}),
                          ("a BOM", None)):
        d = t / f"job-{len(cases)}.md"
        call("start", "decision", d)
        job_path = d.with_suffix(".job.json")
        job = json.loads(job_path.read_text(encoding="utf-8"))
        job_path.write_text("﻿" + json.dumps(job) if mutate is None else json.dumps(mutate(job)), encoding="utf-8")
        cases.append((f"next with a job file that is {label}", job_path.name, ("next", d)))
    d = c.new() / "not-utf8-job.md"
    call("start", "decision", d)
    d.with_suffix(".job.json").write_bytes(json.dumps({"task": "decision"}).encode("utf-16"))
    cases.append(("status with a job file that is not UTF-8", d.with_suffix(".job.json").name, ("status", d.parent)))
    d = t / "answer.md"
    begin(d)
    cases.append(("answer with a value that is not text", "decider", ("answer", d, "decider", "--source", "user", "--value", "Fri" + chr(0xDCEC))))
    for label, name, argv in cases:
        code, out = clean(*argv)
        c.expect(code == 2 and name in out and "traceback" not in out.lower(), f"malformed input: {label} gave exit {code}: {out.strip()[-160:]}")
    d = c.new() / "skeleton-gone.md"
    stamped(d)
    d.with_suffix(".logic.json").unlink()
    d.write_text(DOC + "\nedited\n", encoding="utf-8")
    code, out = clean("check", d)
    status = [l.split()[0] for l in call("status", d.parent)[1].splitlines() if l.endswith("skeleton-gone.md")]
    c.expect(code == 1 and status == ["review"], f"a stamped job whose skeleton is gone was not reopened: exit {code}, status {status}")


def log_counts_each_job_once(c: Case) -> None:
    # Jobs outside a project root keep their log in their own folder; log <dir> must still find them.
    loose = scratch()
    if ls.project_root(loose) == loose:
        for sub in ("q1", "q2"):
            call("start", "decision", loose / sub / "plan.md")
        c.expect(log_line(loose, "jobs started:") == "jobs started: 2", "log: jobs outside a project root are invisible")
    # Where the file system ignores case, Plan.md and plan.md are one document and one job.
    if os.path.normcase("A") == "a":
        t = c.new()
        begin(t / "Plan.md")
        d = t / "plan.md"
        answer_all(d)
        call("check", d)
        write_skeleton(d)
        call("check", d)
        d.write_text(DOC, encoding="utf-8")
        call("check", d)
        findings(d)
        call("review", d)
        call("stamp", d)
        c.expect(log_line(t, "jobs stamped:") == "jobs stamped: 1 of 1 started", "log: a change of case split one job in two")


def printed_commands_survive_a_space(c: Case) -> None:
    d = c.new() / "my docs" / "plan.md"
    # The printed purpose template runs when pasted, also for a part that starts with '-'.
    line = next((l for l in call("start", "decision", d)[1].splitlines() if l.startswith("Register it: ")), "")
    pasted = line[len("Register it: "):]
    for k, v in PURPOSE.items():
        pasted = pasted.replace(f'--{k}="..."', f'--{k}="{"-" + v if k == "why" else v}"')
    argv = shlex.split(pasted) if pasted else ["", "", ""]
    c.expect(len(argv) == 8 and runs_this_python(argv[0]) and Path(argv[1]).name == "logicstack.py" and argv[2] == "purpose"
             and Path(argv[3]) == d and call(*argv[2:])[0] == 0
             and (ls.proposal(ls.read_job(d.with_suffix(".job.json"))) or {}).get("why") == "-" + PURPOSE["why"],
             f"the printed purpose command does not survive a space in the path or a part that starts with '-': {argv}")
    ask_purpose(d)
    # The printed answer template runs when pasted, also for a value that starts with '-'.
    line = next((l for l in call("next", d)[1].splitlines() if l.startswith("Record each one: ")), "")
    pasted = line[len("Record each one: "):].replace("<id>", "decider").replace("user|document|assumed", "user").replace('"..."', '"-5%"')
    argv = shlex.split(pasted) if pasted else ["", "", ""]
    code, out = call(*argv[2:])
    c.expect(code == 0 and ls.read_job(d.with_suffix(".job.json"))["inputs"].get("decider", {}).get("value") == "-5%",
             f"the printed answer template fails when pasted with a value that starts with '-': {line!r} -> exit {code} {out.strip()[-120:]}")
    # Every path the guidance prints for the agent or the reviewer is one shell word, so a space cannot split it.
    for i in INPUTS:
        call("answer", d, i, "--source", "user", "--value", "x")
    sk_path = d.with_suffix(".logic.json")
    out = call("check", d)[1]
    c.expect(ls.sh(sk_path) in out, f"the skeleton stage prints the skeleton path unquoted: {out[:200]!r}")
    write_skeleton(d, {**SK, "purpose": {**PURPOSE, "why": "-" + PURPOSE["why"]}})
    out = call("check", d)[1]
    c.expect(f"Write {ls.sh(d)} from" in out, f"the draft stage prints the document path unquoted: {out[:200]!r}")
    d.write_text(DOC, encoding="utf-8")
    out = call("check", d)[1]
    c.expect(f"{ls.sh(d.resolve())} and {ls.sh(sk_path.resolve())}" in out and ls.sh(d.with_suffix(".findings.json")) in out,
             f"the review guidance prints the reviewer's paths unquoted: {out[-600:]!r}")
    # A corrected answer for the same input is one answer in the log.
    t = d.parent.parent
    c.expect(log_line(t, "intake answers:").startswith(f"intake answers: {len(INPUTS)} "),
             f"log counts a corrected answer twice: {log_line(t, 'intake answers:')!r} for {len(INPUTS)} inputs")


def runs_this_python(word: str) -> bool:
    """A printed command names the interpreter that runs the engine: a fixed 'python' is missing where only python3 exists."""
    found = shutil.which(word) or word
    try:
        return os.path.samefile(found, sys.executable)
    except OSError:
        return False


def old_stamps_migrate_once(c: Case) -> None:
    t = c.new()

    def old_format(doc: Path) -> None:
        """A stamped job as the previous engine left it: the claims outside the hash, the review stored as counts."""
        stamped(doc)
        sk_path, job_path = doc.with_suffix(".logic.json"), doc.with_suffix(".job.json")
        sk, job = json.loads(sk_path.read_text(encoding="utf-8")), json.loads(job_path.read_text(encoding="utf-8"))
        sk.pop("stamp")
        sk.pop("purpose")       # the previous engine knew no purpose
        job.pop("purpose")
        h = hashlib.sha256(doc.read_bytes().replace(b"\r\n", b"\n"))
        h.update(json.dumps(sk, ensure_ascii=False, sort_keys=True).encode())
        sk["stamp"] = {"sha256": h.hexdigest(), "task": "decision", "reviewed": "current", "review_rounds": 1,
                       "skeleton_first": True, "assumed_inputs": [], "rules": 32}
        job["reviews"] = [{"doc": hashlib.sha256(doc.read_bytes().replace(b"\r\n", b"\n")).hexdigest(), "kept": 0, "dropped": 0}]
        sk_path.write_text(json.dumps(sk, ensure_ascii=False), encoding="utf-8")
        job_path.write_text(json.dumps(job, ensure_ascii=False), encoding="utf-8")

    d = t / "old.md"
    old_format(d)
    code, out = call("verify", d)
    c.expect(code == 1 and "migrate" in out, "verify accepted an old-format stamp, or did not say to migrate it")
    code, out = call("check", d)
    c.expect(code == 1 and "migrate" in out and json.loads(d.with_suffix(".job.json").read_text(encoding="utf-8"))["stage"] == "stamped",
             "check reopened an old-format stamp that only needs a migration")
    code, out = call("migrate", d)
    s = stamp_of(d)
    c.expect(code == 0 and call("verify", d)[0] == 0 and s.get("migrated") is True and s.get("reviewed") == "current"
             and s.get("purpose") == "none (migrated)",
             f"migrate did not produce a current engine stamp marked as having no purpose: {out.strip()[-160:]} {s}")
    # next on a migrated stamp says it is stamped, and does not lead the agent to a step that removes the stamp
    out = call("next", d)[1]
    c.expect("PURPOSE FIRST" not in out and "migrated" in out and "before the next edit" in out and call("verify", d)[0] == 0
             and job_of(d)["stage"] == "stamped",
             f"next on a migrated stamp does not say it is stamped, or changed it: {out[:400]!r}")
    log = t / ".logicstack" / "log.jsonl"
    c.expect(log.is_file() and any(json.loads(l).get("event") == "migrate" for l in log.read_text(encoding="utf-8").splitlines()),
             "migrate did not log a migrate event")
    c.expect(call("migrate", d)[0] == 1, "migrate rewrote a stamp that is already current")
    d = t / "old-edited.md"
    old_format(d)
    d.write_text(DOC + "\nA late line.\n", encoding="utf-8")
    c.expect(call("migrate", d)[0] == 1 and call("verify", d)[0] == 1, "migrate carried an old stamp over a text it does not match")
    d = t / "old-claim.md"
    old_format(d)
    sk = json.loads(d.with_suffix(".logic.json").read_text(encoding="utf-8"))
    sk["stamp"]["review_rounds"] = 2
    d.with_suffix(".logic.json").write_text(json.dumps(sk, ensure_ascii=False), encoding="utf-8")
    c.expect(call("migrate", d)[0] == 1, "migrate carried a hand-edited claim into a stamp that now vouches for it")
    d = t / "old-nojob.md"
    old_format(d)
    d.with_suffix(".job.json").unlink()
    code, out = call("migrate", d)
    c.expect(code == 1 and "--adopt" in out, f"migrate rewrote a stamp that has no job file, or did not point at --adopt: {out.strip()[-160:]}")

    # migrate carries over only a stamp the engine wrote: each case breaks one condition of an otherwise valid old stamp.
    def edit_job(doc: Path, change) -> None:
        job_path = doc.with_suffix(".job.json")
        job = json.loads(job_path.read_text(encoding="utf-8"))
        change(job)
        job_path.write_text(json.dumps(job, ensure_ascii=False), encoding="utf-8")

    def edit_log(doc: Path, keep) -> None:
        rows = [json.loads(l) for l in log.read_text(encoding="utf-8").splitlines() if l.strip()]
        log.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows if keep(r, doc.name)), encoding="utf-8")

    refusals = {
        "a job not in stage stamped": (lambda doc: edit_job(doc, lambda j: j.update(stage="review")), "stage review"),
        "inputs that do not pass intake": (lambda doc: edit_job(doc, lambda j: j.update(inputs={})), "intake"),
        "no review record": (lambda doc: edit_job(doc, lambda j: j.update(reviews=[])), "no review"),
        "no stamp event in the log": (lambda doc: edit_log(doc, lambda r, n: not (r["job"] == n and r["event"] == "stamp")), "stamp event"),
        "a stamp event before the last start": (lambda doc: edit_log(doc, lambda r, n: True) or ls.record(doc, "start", task="decision"),
                                                "stamp event"),
    }
    for label, (spoil, word) in refusals.items():
        d = t / f"old-{len(label)}-{label.split()[1]}.md"
        old_format(d)
        spoil(d)
        code, out = call("migrate", d)
        c.expect(code == 1 and word in out and "--adopt" in out and stamp_of(d).get("format") is None,
                 f"migrate rewrote an old stamp with {label}, or did not say why and point at --adopt: exit {code} {out.strip()[-200:]}")
    # The verifier's case: a legacy stamp that never came from the engine, given a task key and a hand-written stamped job.
    d = t / "legacy" / "newsletter.md"
    d.parent.mkdir()
    for f in FIXTURES.glob("newsletter.*"):
        shutil.copy(f, d.parent / f.name)
    sk = json.loads(d.with_suffix(".logic.json").read_text(encoding="utf-8"))
    sk["stamp"].update(task="decision", reviewed="current", review_rounds=1, skeleton_first=True, assumed_inputs=[])
    d.with_suffix(".logic.json").write_text(json.dumps(sk, ensure_ascii=False), encoding="utf-8")
    d.with_suffix(".job.json").write_text(json.dumps({
        "task": "decision", "stage": "stamped", "adopted": False, "reviews": [{"doc": lt.fingerprint(d), "kept": 0, "dropped": 0}],
        "inputs": {i: {"value": "x", "source": "user"} for i in INPUTS}}), encoding="utf-8")
    code, out = call("migrate", d)
    c.expect(code == 1 and "--adopt" in out and call("verify", d)[0] == 1,
             f"migrate turned a hand-made stamp with a hand-written job into an engine stamp: {out.strip()[-200:]}")


def job_file_agrees_with_the_log(c: Case) -> None:
    """One edit to the job file is not enough to stamp: the reviews it holds must match the reviews the log recorded."""
    t = c.new()

    def edit_job(doc: Path, change) -> None:
        job_path = doc.with_suffix(".job.json")
        job = json.loads(job_path.read_text(encoding="utf-8"))
        change(job)
        job_path.write_text(json.dumps(job, ensure_ascii=False), encoding="utf-8")

    # T1: a review record added by hand, with no review in the log
    d = t / "added.md"
    to_review(d)
    edit_job(d, lambda j: j["reviews"].append({"round": 1, "target": j["review_target"], "findings": [], "dropped": 0}))
    code, out = call("stamp", d)
    c.expect(code == 1 and "F1" in out and "disagree" in out, f"stamp accepted a review record the log never saw: exit {code} {out.strip()[-200:]}")
    # T1b: a kept finding deleted from the job file, and the findings file deleted
    d = t / "deleted.md"
    to_review(d)
    findings(d, {"rule": "gap", "quote": QUOTE, "why": "the count is stale"})
    call("review", d)
    edit_job(d, lambda j: j["reviews"][-1].update(findings=[]))
    d.with_suffix(".findings.json").unlink()
    code, out = call("stamp", d)
    c.expect(code == 1 and "F1" in out and "disagree" in out, f"stamp accepted a job whose kept finding was deleted by hand: exit {code} {out.strip()[-200:]}")
    # the same count, other findings: the hash the log recorded differs
    d = t / "swapped.md"
    to_review(d)
    findings(d, {"rule": "gap", "quote": QUOTE, "why": "the count is stale"})
    call("review", d)
    edit_job(d, lambda j: j["reviews"][-1].update(findings=[{"rule": "gap", "quote": "a sentence that is not in the document", "why": "x"}]))
    code, out = call("stamp", d)
    c.expect(code == 1 and "disagree" in out, f"stamp accepted a job whose kept finding was swapped by hand: exit {code} {out.strip()[-200:]}")
    rows = [json.loads(l) for l in (t / ".logicstack" / "log.jsonl").read_text(encoding="utf-8").splitlines()]
    review = [r for r in rows if r["event"] == "review" and r["job"].endswith("swapped.md")]
    c.expect(review and review[0].get("kept") == 1 and isinstance(review[0].get("findings"), str),
             f"the review event does not log the kept count and a hash of the kept findings: {review}")
    # verify checks the same once the job is stamped
    d = t / "after.md"
    stamped(d)
    c.expect(call("verify", d)[0] == 0, "verify failed on a fresh stamp")
    edit_job(d, lambda j: j["reviews"].append(dict(j["reviews"][-1])))
    code, out = call("verify", d)
    c.expect(code == 1 and "G1" in out and "disagree" in out, f"verify accepted a stamped job with a review record added by hand: {out.strip()[-200:]}")
    # T2b: a hand-computed engine stamp beside a hand-written stamped job with no inputs or no review
    for label, job in (("no inputs and no review", {"inputs": {}, "reviews": []}),
                       ("no review", {"inputs": {i: {"value": "x", "source": "user"} for i in INPUTS}, "reviews": []}),
                       ("no inputs", {"inputs": {}, "reviews": [{"round": 1, "target": "x", "findings": [], "dropped": 0}]}),
                       ("no confirmed purpose", {"inputs": {i: {"value": "x", "source": "user"} for i in INPUTS},
                                                 "reviews": [{"round": 1, "target": "x", "findings": [], "dropped": 0}]})):
        d = c.new() / "forged.md"
        d.write_text(DOC, encoding="utf-8")
        write_skeleton(d)
        d.with_suffix(".job.json").write_text(json.dumps({"task": "decision", "stage": "stamped", "adopted": False, **job}), encoding="utf-8")
        sk = lt.write_stamp(d, json.loads(json.dumps(SK)), {"format": 2, "engine": True, "task": "decision", "reviewed": "current",
                                                            "review_rounds": 1, "skeleton_first": True, "assumed_inputs": [], "rules": 32})
        write_skeleton(d, sk)
        code, out = call("verify", d)
        c.expect(code == 1 and "G1" in out, f"verify accepted a forged stamp beside a hand-written stamped job with {label}: {out.strip()[-200:]}")
        code, out = call("check", d)
        c.expect(code == 1, f"check accepted a forged stamp beside a hand-written stamped job with {label}: {out.strip()[-200:]}")


def job_of(doc: Path) -> dict:
    return ls.read_job(doc.with_suffix(".job.json"))


def events(doc: Path, name: str) -> list[dict]:
    return [r for r in ls.history(doc) if r["event"] == name]


def purpose_comes_first(c: Case) -> None:
    """P-1 to P-5, P-10, P-12: the person confirms the purpose before anything else, and only a person channel records it."""
    t = c.new()
    d = t / "p.md"
    call("start", "decision", d)
    out = call("next", d)[1]
    c.expect("Register it: " in out and "[decider]" not in out,
             f"next showed more than the purpose step before the purpose was confirmed: {out[:300]!r}")
    # P-2: four parts with real text, and an end state that is not vague
    for label, parts in (("a missing part", {"state": None}), ("a blank part", {"for": "   "}), ("a one-word part", {"achieve": "x"}),
                         ("a vague end state", {"state": "the rhythm is changed as needed after each issue"}),
                         ("a vague Korean end state", {"state": "필요시 발행 주기를 바꾼다는 데 합의했다"})):
        argv = ["purpose", d] + [f"--{k}={v}" for k, v in {**PURPOSE, **parts}.items() if v is not None]
        code, out = call(*argv)
        c.expect(code == 1 and not ls.proposal(job_of(d)), f"purpose accepted {label}: exit {code} {out.strip()[-160:]}")
    # P-3: a non-interactive agent command cannot confirm; person channels exist separately
    c.expect(call("purpose", d, *[f"--{k}={v}" for k, v in PURPOSE.items()], "--confirmed")[0] == 2, "purpose took a confirming flag")
    register(d)
    c.expect(call("answer", d, "purpose", "--source", "user", "--value", "Correct")[0] == 1 and not ls.confirmed(job_of(d)),
             "answer confirmed a purpose from the command line")
    c.expect(call("check", d)[0] == 1 and not ls.confirmed(job_of(d)), "a registered proposal counted as confirmed")
    # confirm-purpose refuses when stdin is not a TTY (agent pipe)
    code, out = call("confirm-purpose", d)
    c.expect(code == 1 and "interactive terminal" in out and not ls.confirmed(job_of(d)),
             f"confirm-purpose accepted a non-TTY confirmation: exit {code} {out.strip()[-200:]}")
    # adopt-purpose refuses without --unattended
    work = t / "work.json"
    work.write_text(json.dumps({"purpose": PURPOSE}, ensure_ascii=False), encoding="utf-8")
    code, out = call("adopt-purpose", d, f"--from={work}")
    c.expect(code == 1 and "unattended" in out.lower() and not ls.confirmed(job_of(d)),
             f"adopt-purpose confirmed without --unattended: exit {code} {out.strip()[-200:]}")
    # no engine command takes a typed prompt as the person's answer: an agent could run it with any text
    for argv in (("prompt-confirm", t, "--text=Correct"), ("prompt-confirm", t)):
        code, out = call(*argv)
        c.expect(code != 0 and not ls.confirmed(job_of(d)),
                 f"an engine command confirmed a purpose from a typed prompt: {argv[0]} exit {code} {out.strip()[-200:]}")
    # the prompt channel lives only in process, behind the prompt hook: an unrelated prompt records nothing
    c.expect(not ls.prompt_confirm_purpose([d], "please continue the draft") and not ls.confirmed(job_of(d)),
             "the prompt channel recorded an unrelated prompt")
    # the confirm label confirms via the prompt channel
    out = ls.prompt_confirm_purpose([d], "Correct")
    c.expect("confirmed" in out and ls.confirmed(job_of(d)) and job_of(d)["purpose"]["confirmed"]["by"] == "prompt",
             f"the prompt channel did not confirm: {out.strip()[-200:]}")
    # the person's own words count when they mean the label (owner's decision, 2026-12-09): 맞아, 맞습니다, "맞아. 그리고 ...";
    # a yes that goes on to change something is a correction, a no is a not-quite, and unrelated text records nothing
    for text, want in (("맞아", "confirm"), ("맞습니다!", "confirm"), ("네", "confirm"), ("yes", "confirm"),
                       ("맞아. 그리고, 계획도 같이 검토해줘.", "confirm"), ("맞아, 진행해", "confirm"),
                       ("맞아, 근데 대상은 팀장 말고 CEO야", "correction"), ("네. 그런데 목적을 바꿔야 해", "correction"),
                       ("달라", "not_quite"), ("아니요", "not_quite"), ("아니 그건 다르다", "not_quite"), ("Not quite", "not_quite"),
                       ("please continue the draft", None), ("맞춤법 고쳐줘", None), ("네이버 검색해줘", None), ("", None)):
        c.expect(ls.answer_kind(text) == want, f"answer_kind({text!r}) is {ls.answer_kind(text)!r}, not {want!r}")
    variants = c.new()  # a folder of its own, so the P-12 log counts below stay those of this test's folder
    for text, confirms in (("맞아. 그리고, 계획도 같이 검토해줘.", True), ("맞아, 근데 대상은 팀장 말고 CEO야", False),
                           ("please continue the draft", False)):
        w = variants / f"variant-{abs(hash(text)) % 10000}.md"
        call("start", "decision", w)
        register(w)
        out = ls.prompt_confirm_purpose([w], text)
        job = job_of(w)
        c.expect(bool(ls.confirmed(job)) == confirms, f"the prompt channel {'did not confirm' if confirms else 'confirmed'} {text!r}: {out[-200:]!r}")
        if not confirms and text.startswith("맞아"):
            c.expect(job["purpose"]["corrections"] and job["purpose"]["corrections"][-1]["text"] == text,
                     f"a yes that changes something was not kept as a correction: {job['purpose']}")
        if not confirms and not text.startswith("맞아"):
            c.expect(not out and ls.proposal(job) and not job["purpose"]["corrections"],
                     f"the prompt channel touched a job on an unrelated prompt: {out!r}")
        call("drop", w)
    # adopt-purpose with --unattended confirms when the work definition matches
    adopted = t / "adopted.md"
    call("start", "decision", adopted)
    register(adopted)
    code, out = call("adopt-purpose", adopted, f"--from={work}", "--unattended")
    c.expect(code == 0 and "confirmed" in out and ls.confirmed(job_of(adopted))
             and job_of(adopted)["purpose"]["confirmed"]["by"] == "work-definition"
             and job_of(adopted)["purpose"]["confirmed"].get("definition"),
             f"adopt-purpose did not confirm from the work definition: exit {code} {out.strip()[-200:]}")
    # continue the card-channel checks on a fresh unconfirmed proposal
    d = t / "card.md"
    call("start", "decision", d)
    register(d)
    # the card next prints: header purpose, the four parts, the two English labels
    card = printed_card(d)
    c.expect(card.get("header") == "purpose" and [o["label"] for o in card.get("options", [])] == ["Correct", "Not quite"]
             and all(v in card.get("question", "") for v in PURPOSE.values()) and card.get("multiSelect") is False,
             f"next did not print the purpose card with the four parts and the two labels: {card}")
    # a card that does not show the registered proposal records nothing, whatever the answer
    for answer in ("Correct", "Not quite"):
        note = ask_purpose(d, answer, question=card["question"].replace(PURPOSE["state"], "the newsletter is better"))
        j = job_of(d)
        c.expect("must show" in note and not ls.confirmed(j) and ls.proposal(j) and not j["purpose"]["corrections"],
                 f"a card that did not show the registered purpose recorded {answer!r}: {note[-200:]}")
    # whitespace inside the question does not matter; the words do
    note = ask_purpose(d, "Not quite", question="  " + card["question"].replace(" ", "\n  "))
    j = job_of(d)
    c.expect(not ls.confirmed(j) and not ls.proposal(j) and [x["text"] for x in j["purpose"]["corrections"]] == ["Not quite"]
             and "register a new proposal" in note.lower() and len(events(d, "purpose-corrected")) == 1,
             f"the not-quite label was not kept as a correction, or the proposal was not cleared: {note[-200:]} {j.get('purpose')}")
    # no proposal registered: nothing is recorded
    note = card_answer(t, [card], {card["question"]: "Correct"})
    c.expect("register" in note.lower() and not ls.confirmed(job_of(d)), f"a card with no registered proposal was recorded: {note[-200:]}")
    # a typed answer is a correction too, and next shows the corrections to take in
    register(d, state="the editor and the publisher both signed off one rhythm and the first issue date")
    typed = "It is for the publisher, who pays for the newsletter"
    ask_purpose(d, typed)
    c.expect([x["text"] for x in job_of(d)["purpose"]["corrections"]] == ["Not quite", typed] and typed in call("next", d)[1],
             "a typed answer was not kept as a correction, or next does not show it")
    # two jobs with an unconfirmed proposal: nothing is recorded
    other = t / "q.md"
    call("start", "decision", other)
    register(other)
    register(d)
    note = ask_purpose(d)
    c.expect("one job at a time" in note and not ls.confirmed(job_of(d)) and not ls.confirmed(job_of(other)),
             f"a card was recorded while two jobs waited for a purpose confirmation: {note[-200:]}")
    call("drop", other)
    # a card that mixes the purpose with an input: the purpose is confirmed, the input waits for its own card
    decider = {"header": "decider", "question": "Who decides?", "multiSelect": False,
               "options": [{"label": "A", "description": "a"}, {"label": "B", "description": "b"}]}
    note = ask_purpose(d, extra=[(decider, "The editor")])
    j = job_of(d)
    c.expect(ls.confirmed(j) and j["purpose"]["confirmed"]["by"] == "card" and j["purpose"]["confirmed"]["at"]
             and "decider" not in j["inputs"] and "decider" in note and len(events(d, "purpose-confirmed")) == 1,
             f"the mixed card did not confirm the purpose and hold back the input: {note[-300:]} {j.get('inputs')}")
    # P-8: once confirmed, every next begins with the four parts and the sentence about the gates
    out = call("next", d)[1].splitlines()
    c.expect([l.split(":", 1)[1].strip() for l in out[:4]] == [PURPOSE[k] for k in ls.PARTS] and "passing them is not the goal" in out[4],
             f"next does not begin with the confirmed purpose: {out[:6]}")
    # registering the same purpose again changes nothing
    code, out = register(d)
    c.expect(code == 0 and ls.confirmed(job_of(d)), f"registering the confirmed purpose again cleared it: {out.strip()[-160:]}")
    # Korean: the engine prints the Korean labels and question; the hook takes either pair
    k = t / "k.md"
    call("start", "decision", k)
    korean = {"why": "편집자 혼자 매주 발행을 이어가기 어렵다", "for": "구독자 800명과 글을 쓰는 편집자",
              "achieve": "편집자가 1년 동안 지킬 수 있는 발행 주기", "state": "발행 주기 하나를 합의하고 첫 호 날짜를 팀 일정표에 올렸다"}
    register(k, korean)
    card = printed_card(k)
    c.expect([o["label"] for o in card.get("options", [])] == ["맞다", "다르다"]
             and card.get("question", "").endswith("이것이 이 작업을 지시하신 목적인 것 같은데 맞습니까?"),
             f"a Korean proposal did not get the Korean card: {card}")
    # the card UI may show the question on one line, so each part carries its mark and ends a sentence
    one_line = card.get("question", "").replace(ls.NL, " ")
    c.expect(all(f"{m} {n}:" in one_line for m, n in zip("①②③④", ("왜", "무엇을 위해", "이루려는 것", "도달할 상태")))
             and "어렵다. ②" in one_line, f"the Korean purpose card does not read on one line: {one_line}")
    c.expect("confirmed" in ask_purpose(k, "Correct") and ls.confirmed(job_of(k)), "the hook did not accept the English confirm label on a Korean card")
    # P-5: a new proposal on a stamped job clears the confirmation and moves the job back to intake
    s = t / "s.md"
    stamped(s)
    code, out = register(s, state="the publisher signed off one rhythm and the first issue date is on the calendar")
    j = job_of(s)
    c.expect(code == 0 and j["stage"] == "intake" and not ls.confirmed(j) and "back to intake" in out and "--adopt" in out
             and call("verify", s)[0] == 1 and "stamp" not in json.loads(s.with_suffix(".logic.json").read_text(encoding="utf-8")),
             f"a new proposal on a stamped job did not move it back to intake: exit {code} {out.strip()[-200:]} stage {j['stage']}")
    c.expect(events(s, "purpose-proposed")[-1].get("reset") is True, "the log does not record that the proposal moved the job back")
    code, out = call("verify", s)
    c.expect(code == 1 and "purpose" in out and "card" in out, f"verify after a purpose reset does not name the purpose card: {out.strip()[-200:]}")
    ask_purpose(s)
    call("check", s)
    code, out = call("check", s)
    c.expect(code == 1 and "S15" in out and "O1" in out, f"after a new purpose the old skeleton and text passed: {out.strip()[-300:]}")
    # only the card-answer hook confirms: a confirmation written into the job file by hand does not pass intake
    h = t / "h.md"
    call("start", "decision", h)
    register(h)
    job = job_of(h)
    job["purpose"]["confirmed"] = {**PURPOSE, "at": "2026-01-01T00:00:00", "by": "card"}
    job["purpose"]["proposal"] = None
    ls.save_job(h, job)
    answer_all(h)
    code, out = call("check", h)
    c.expect(code == 1 and "O2" in out, f"a purpose confirmed by editing the job file passed intake: {out.strip()[-200:]}")
    # P-10: the stamp records the card and the time, and verify needs the confirmation behind it
    v = t / "v.md"
    stamped(v)
    out = call("next", v)[1]
    c.expect("Report against the purpose" in out and "end state" in out, f"the stamped stage does not ask to report against the purpose: {out[-400:]!r}")
    st, conf = stamp_of(v), ls.confirmed(job_of(v))
    c.expect(st.get("purpose") == "card" and st.get("purpose_confirmed") == conf["at"], f"the stamp does not record the card and its time: {st}")
    job = job_of(v)
    job.pop("purpose")
    ls.save_job(v, job)
    code, out = call("verify", v)
    c.expect(code == 1 and "purpose" in out, f"verify passed a stamped job with no confirmed purpose: {out.strip()[-200:]}")
    code, out = call("check", v)
    c.expect(code == 1, "check passed a stamped job with no confirmed purpose")
    # P-12: the log counts the jobs that wait for a confirmation and the corrections the person made
    c.expect(log_line(t, "jobs waiting for a purpose confirmation:") == "jobs waiting for a purpose confirmation: 1 of 8 started",
             f"log does not count the jobs waiting for a purpose confirmation: {log_line(t, 'jobs waiting')!r}")
    c.expect(log_line(t, "purpose corrections by the person:") == "purpose corrections by the person: 2 of 9 purpose cards answered",
             f"log does not count the person's corrections: {log_line(t, 'purpose corrections')!r}")


def a_new_purpose_needs_a_new_review(c: Case) -> None:
    """A review checked the text against the purpose confirmed when it ran. After the person confirms a new purpose, the
    reviews before it do not back a stamp, and the two-round limit counts only the reviews since that confirmation."""
    d = c.new() / "reset.md"
    to_review(d)
    findings(d)
    call("review", d)
    call("next", d)
    findings(d, SECOND)                       # a second round is another reading: the same one again is refused (F-5)
    c.expect(call("review", d)[0] == 0, "the second review round before the purpose change was refused")
    new = {**PURPOSE, "state": "the publisher signed off one rhythm and the first issue date is on the calendar"}
    register(d, new)
    ask_purpose(d)
    c.expect(call("check", d)[0] == 0, "intake did not pass after the new purpose was confirmed")
    d.write_text("", encoding="utf-8")
    write_skeleton(d, {**SK, "purpose": new})
    c.expect(call("check", d)[0] == 0, "the skeleton for the new purpose did not pass")
    d.write_text(DOC, encoding="utf-8")
    c.expect(call("check", d)[0] == 0 and job_of(d)["stage"] == "review", "the draft for the new purpose did not reach review")
    code, out = call("stamp", d)
    c.expect(code == 1 and "F1" in out and "purpose changed after the last review" in out,
             f"stamp passed on reviews of an earlier purpose, or did not say why: exit {code} {out.strip()[-300:]}")
    # the log backs the job file: deleting the job's count of earlier reviews does not let them back the stamp
    job = job_of(d)
    job["purpose"]["confirmed"].pop("reviews_before", None)
    ls.save_job(d, job)
    code, out = call("stamp", d)
    c.expect(code == 1 and "purpose changed after the last review" in out,
             f"stamp passed once the job file no longer said which reviews came before the purpose: exit {code} {out.strip()[-300:]}")
    out = call("next", d)[1]
    c.expect("purpose changed after the last review" in out and "Do not start another review" not in out and "Then stamp" not in out
             and "logic-adversary" in out,
             f"next at review does not ask for a new review after the purpose changed: {out[-700:]!r}")
    findings(d)
    code, out = call("review", d)
    c.expect(code == 0 and "F3" not in out, f"the two-round limit blocked the review of the new purpose: exit {code} {out.strip()[-200:]}")
    call("next", d)
    findings(d, SECOND)
    c.expect(call("review", d)[0] == 0, "the second review round of the new purpose was refused")
    code, out = call("review", d)
    c.expect(code == 1 and "F3" in out, f"F3: a third review round of the new purpose was accepted: exit {code}")
    code, out = call("stamp", d)
    c.expect(code == 0 and call("verify", d)[0] == 0 and stamp_of(d).get("review_rounds") == 4,
             f"the review of the new purpose did not back a stamp, or the stamp under-reports the rounds: {out.strip()[-200:]} {stamp_of(d)}")
    c.expect(len(job_of(d)["reviews"]) == 4 and len(events(d, "review")) == 4, "review records or review events were deleted")
    # verify asks the same: a stamped job whose every review came before the confirmed purpose does not count
    job = job_of(d)
    job["purpose"]["confirmed"]["reviews_before"] = 4
    ls.save_job(d, job)
    code, out = call("verify", d)
    c.expect(code == 1 and "G1" in out and "purpose changed after the last review" in out,
             f"verify passed a stamped job whose every review came before the confirmed purpose: {out.strip()[-200:]}")


def misnamed_purpose_card_is_named(c: Case) -> None:
    """A purpose card under a header that is not exactly `purpose` confirms nothing, and the hook says why."""
    t = c.new()
    d = t / "m.md"
    call("start", "decision", d)
    register(d)
    card = printed_card(d)
    for header in ("Purpose", " purpose ", "PURPOSE", "목적"):
        note = card_answer(t, [{**card, "header": header}], {card["question"]: "Correct"})
        j = job_of(d)
        c.expect("exactly `purpose`" in note and not ls.confirmed(j) and ls.proposal(j) and not j["purpose"]["corrections"]
                 and not events(d, "purpose-confirmed") and not events(d, "purpose-corrected"),
                 f"a purpose card under the header {header!r} was recorded, or the hook did not name the header: {note[-200:]!r}")
    note = card_answer(t, [{"header": "Purpose", "question": "Who decides?", "options": card["options"], "multiSelect": False}],
                       {"Who decides?": "Correct"})
    c.expect("exactly `purpose`" not in note, f"a card that shows no registered proposal was taken for a purpose card: {note[-200:]!r}")


def purpose_first_without_a_skeleton(c: Case) -> None:
    """A job past intake with no confirmed purpose and no skeleton fails on the purpose (O2), not on the skeleton."""
    t = c.new()
    for stage in ("skeleton", "draft", "review"):
        d = t / f"no-purpose-{stage}.md"
        ls.save_job(d, {"task": "decision", "stage": stage, "adopted": False, "reviews": [],
                        "inputs": {i: {"value": "x", "source": "user"} for i in INPUTS}})
        code, out = call("check", d)
        c.expect(code == 1 and "O2" in out and "G1" not in out,
                 f"a job in stage {stage} with no confirmed purpose and no skeleton did not fail on the purpose first: {out.strip()[-200:]}")


def stamp_without_a_job_needs_the_card(c: Case) -> None:
    """With no job file beside it, an engine stamp counts only when its hashed claims record the card (or a migration)."""
    t = c.new()
    claims = {"format": 2, "engine": True, "task": "decision", "reviewed": "current", "review_rounds": 1, "skeleton_first": True,
              "assumed_inputs": [], "rules": len(lt.RULES)}
    for label, extra, want in (("no purpose claim", {}, 1), ("purpose: card", {"purpose": "card", "purpose_confirmed": "2026-01-01T00:00:00"}, 0)):
        d = t / f"{label.split()[0]}-{len(extra)}.md"
        d.write_text(DOC, encoding="utf-8")
        write_skeleton(d, lt.write_stamp(d, json.loads(json.dumps(SK)), {**claims, **extra}))
        code, out = call("verify", d)
        c.expect(code == want and (want == 0 or "purpose" in out), f"verify of an engine stamp with {label} and no job file gave exit {code}: {out.strip()[-200:]}")


SLIDE_INPUTS = {"audience": "The partner's head of food and drink, who has not met us", "goal": "x", "length": "15 minutes, 5 slides",
                "material": "our earlier 5-slide deck"}


def card(doc: Path, header: str, answer: str) -> str:
    """The person answers an input card whose header is the input id, as Claude Code records it. The exposure card offers
    the engine's two fixed labels; any other answer is text the person typed."""
    labels = [label for pair in ls.EXPOSURE_LABELS.values() for label, _ in pair][:2] if header == "exposure" else ["a", "b"]
    q = {"header": header, "question": f"{doc.name}: what is the answer for {header}?", "multiSelect": False,
         "options": [{"label": x, "description": x} for x in labels]}
    return card_answer(ls.project_root(doc.resolve().parent), [q], {q["question"]: answer})


def intake_card(doc: Path) -> dict:
    """The AskUserQuestion input `next` prints at intake for a deck's card-only inputs: {"questions": [...]}."""
    out = call("next", doc)[1]
    start = out.find('{\n "questions"')
    end = out.find("\n}", start)
    return json.loads(out[start:end + 2]) if start >= 0 and end > start else {}


def slides_intake(doc: Path, exposure: str | None = "External", hidden="our real aim stays with us",
                  goal: str = "x", purpose=None) -> None:
    """A slides job with its purpose confirmed and its inputs answered: the four ordinary ones by command, exposure and
    hidden on cards."""
    begin(doc, task="slides", purpose=purpose)
    for k, v in {**SLIDE_INPUTS, "goal": goal}.items():
        assert call("answer", doc, k, "--source", "user", "--value", v)[0] == 0
    if exposure is not None:
        card(doc, "exposure", exposure)
    if hidden is not None and lt.exposure_of(job_of(doc)["inputs"]) == "external":
        card(doc, "hidden", hidden)


def exposure_is_the_persons(c: Case, proven: set) -> None:
    """E1: a deck's exposure and, for an external deck, what stays hidden are the person's own answers on a card. No
    command records them, exposure counts only as one of the card's two fixed labels, and a value written into the job
    file by hand does not count."""
    t = c.new()
    d = t / "e1.md"
    begin(d, task="slides")
    for k in ("exposure", "hidden"):
        code, out = call("answer", d, k, "--source", "user", "--value", "internal")
        c.expect(code == 1 and "card" in out and k not in job_of(d)["inputs"],
                 f"the answer command recorded {k}, which only the person's card may set: exit {code} {out.strip()[-200:]}")
    for k, v in SLIDE_INPUTS.items():
        call("answer", d, k, "--source", "user", "--value", v)
    code, out = call("check", d)
    c.expect(code == 1 and "S13" in out and "'exposure'" in out and "'hidden'" not in out,
             f"intake passed without the exposure answer, or asked for hidden before the deck is known to be external: {out.strip()[-300:]}")
    # R-4: the exposure card is closed. Text the person types, even text that starts with a reading word, records nothing.
    fired = True
    for typed in ("내부 검토 후 외부에 보낼 예정", "external: sent to the partner company", "Internal.", "외부용 덱", "outside people", "external"):
        note = card(d, "exposure", typed)
        ok = "exposure" not in job_of(d)["inputs"] and "nothing recorded" in note and "label" in note
        fired &= ok
        c.expect(ok, f"E1: a typed exposure answer {typed!r} was recorded, or the note does not say to pick a label: {note[-240:]}")
    # R-9: the intake text names the card-only inputs before it allows a best guess for the others
    out = call("next", d)[1]
    c.expect(0 <= out.find("never assume or guess") < out.find("best guess"),
             f"next at intake allows a best guess before it says which inputs only the person answers: {out[:900]!r}")
    # next prints the exact card, exposure and hidden together, in the language of the purpose
    asked = intake_card(d)
    qs = asked.get("questions") or [{}]
    labels = [o.get("label") for o in qs[0].get("options") or []]
    c.expect([q.get("header") for q in qs] == ["exposure", "hidden"] and labels == ["External", "Internal"] and d.name in qs[0].get("question", ""),
             f"next does not print the exposure and hidden card together, with the two fixed labels: {asked}")
    kd = t / "k.md"
    begin(kd, task="slides", purpose=PROPOSAL_SK["purpose"])
    c.expect([o.get("label") for o in (intake_card(kd).get("questions") or [{}])[0].get("options") or []] == ["외부", "내부"],
             f"the exposure card of a Korean purpose does not carry the Korean labels: {intake_card(kd)}")
    call("drop", kd)
    q_exp, q_hid = qs[0], {**qs[1], "options": [{"label": "Our real aim is a reference", "description": "x"},
                                                  {"label": "We plan a subscription later", "description": "y"}]}
    note = card_answer(t, [q_exp, q_hid], {q_exp["question"]: "External", q_hid["question"]: "다음 투자를 위한 레퍼런스가 진짜 목적이다"})
    c.expect(lt.exposure_of(job_of(d)["inputs"]) == "external" and job_of(d)["inputs"].get("hidden", {}).get("by") == "card",
             f"the printed card, answered with its first label and a typed hidden answer, did not record both: {note[-300:]}")
    c.expect(call("check", d)[0] == 0 and job_of(d)["stage"] == "skeleton", "an external deck with every answer on cards did not pass intake")
    # a value written into the job file by hand does not match the log, whatever its source says
    for label, change in (("an edited value", lambda j: j["inputs"]["exposure"].update(value="internal")),
                          ("an assumed source", lambda j: j["inputs"]["exposure"].update(source="assumed")),
                          ("no card mark", lambda j: j["inputs"]["hidden"].pop("by"))):
        saved = json.loads(d.with_suffix(".job.json").read_text(encoding="utf-8"))
        job = job_of(d)
        change(job)
        ls.save_job(d, job)
        code, out = call("check", d)
        ok = code == 1 and "E1" in out
        fired &= ok
        c.expect(ok, f"E1: {label} in the job file passed: exit {code} {out.strip()[-200:]}")
        d.with_suffix(".job.json").write_text(json.dumps(saved, ensure_ascii=False), encoding="utf-8")
    # a later card replaces an earlier answer: the person can correct it
    note = card(d, "exposure", "Internal")
    c.expect(lt.exposure_of(job_of(d)["inputs"]) == "internal" and "internal" in note, f"a later card did not replace the exposure answer: {note[-200:]}")
    # an answer an earlier engine recorded stays readable, from its first word
    reads = {"External": "external", "external: partners": "external", "Internal.": "internal", "외부": "external", "내부 회의용": "internal",
             "외부, 투자사": "external", "  internal (team)": "internal", "externally": None, "외부용": None, "outside": None, "": None,
             "the external partner": None, "내부적": None}
    wrong = {v: lt.exposure_of({"exposure": {"value": v}}) for v in reads if lt.exposure_of({"exposure": {"value": v}}) != reads[v]}
    c.expect(not wrong, f"exposure is not read from the first word as documented: {wrong}")
    if fired and not wrong:
        proven.add("E1")


PROPOSAL_SK = json.loads((FIXTURES / "proposal.logic.json").read_text(encoding="utf-8"))
PROPOSAL_MD = (FIXTURES / "proposal.md").read_text(encoding="utf-8")
HIDDEN_ANSWER = PROPOSAL_SK["hidden"][0] + " " + PROPOSAL_SK["hidden"][1]
GOAL = PROPOSAL_SK["hidden"][2]


def external_job(doc: Path) -> None:
    """The fixture's first proposal as a job: purpose confirmed, inputs answered, exposure external, at the skeleton stage."""
    slides_intake(doc, exposure="외부", hidden=HIDDEN_ANSWER, goal=GOAL, purpose=PROPOSAL_SK["purpose"])
    assert call("check", doc)[0] == 0 and job_of(doc)["stage"] == "skeleton", call("check", doc)[1]


def external_deck_has_two_layers(c: Case, proven: set) -> None:
    """X-2: an external deck's skeleton template and gate keep the hidden point apart from the shown words."""
    t = c.new()
    d = t / "proposal.md"
    slides_intake(d, exposure="외부", hidden=HIDDEN_ANSWER, goal=GOAL, purpose=PROPOSAL_SK["purpose"])
    code, out = call("check", d)
    template = out[out.find('{\n "purpose"'):]
    c.expect(code == 0 and all(w in template for w in ('"point"', '"shown"', '"headline"', '"source_slides"', '"from"', '"source_file"',
                                                       json.dumps(HIDDEN_ANSWER, ensure_ascii=False), json.dumps(GOAL, ensure_ascii=False)))
             and '"title": "<the point' not in template and "approved_by" not in template and '"added"' not in template,
             f"the external deck's template does not carry the two layers, from and the person's hidden answer, or still holds a "
             f"pre-filled approval: {template[:600]!r}")
    internal = {k: v for k, v in PROPOSAL_SK.items() if k not in ("exposure", "hidden", "source_slides", "added", "names")}
    internal["slides"] = [{"title": s["point"], **{k: v for k, v in s.items() if k not in ("point", "shown")}} for s in PROPOSAL_SK["slides"]]
    write_skeleton(d, internal)
    code, out = call("check", d)
    c.expect(code == 1 and "E2" in out and "E7" in out, f"an external deck passed with an internal deck's skeleton: {out.strip()[-300:]}")
    # the same task run again with the five faults: the skeleton stage refuses it, one rule per fault
    write_skeleton(d, json.loads((FIXTURES / "proposal-faults.logic.json").read_text(encoding="utf-8")))
    code, out = call("check", d)
    c.expect(code == 1 and all(f"FAIL {r} " in out for r in ("E3", "E4", "E5", "E6", "E7")) and job_of(d)["stage"] == "skeleton",
             f"the first proposal with the five faults passed the skeleton stage: {out.strip()[-400:]}")
    write_skeleton(d, PROPOSAL_SK)
    code, out = call("check", d)
    c.expect(code == 0 and job_of(d)["stage"] == "draft", f"the corrected first proposal did not pass the skeleton stage: {out.strip()[-300:]}")
    d.write_text(PROPOSAL_MD, encoding="utf-8")
    code, out = call("check", d)
    c.expect(code == 0 and job_of(d)["stage"] == "review", f"the corrected storyline did not pass the draft stage: {out.strip()[-300:]}")
    # an internal deck keeps its title template and its rules (its own project: with two open slides jobs in one project
    # the card-answer hook cannot tell which job asked, and records nothing)
    i = c.new() / "internal.md"
    slides_intake(i, exposure="Internal")
    code, out = call("check", i)
    c.expect(code == 0 and '"title": "<the point of the slide, as a sentence>"' in out and '"shown"' not in out,
             f"an internal deck's template changed: {out[-500:]!r}")
    c.expect(ls.max_reviews(job_of(i)) == 2 and ls.max_reviews(job_of(d)) == 3,
             "an internal deck no longer keeps two review rounds, or an external deck has no third")
    external_review(c, proven, d)


def external_review(c: Case, proven: set, d: Path) -> None:
    """X-5: the reviewer of an external deck reads the shown copy first and records what it inferred (F5); a missing
    finding without the purpose part it serves is dropped (F4); the stamp records exposure=external."""
    code, out = call("shown", d)
    heads = [s["shown"]["headline"] for s in PROPOSAL_SK["slides"]]
    c.expect(code == 0 and all(f"{n}. {h}" in out for n, h in enumerate(heads, 1)) and "매일 아침 수확" in out
             and not any(s["point"] in out for s in PROPOSAL_SK["slides"]) and HIDDEN_ANSWER[:20] not in out,
             f"shown does not print the shown layer alone: {out[:400]!r}")
    out = call("next", d)[1]
    c.expect(f"shown {ls.sh(d.resolve())}" in out and "inferred" in out, f"the review task of an external deck does not give the shown command: {out[-700:]!r}")
    keep = {"rule": "missing", "quote": "다음 메뉴에 올릴 허브는?", "why": "상대가 답할 시점을 정하지 않았다", "fix": "언제 다시 연락할지 발표 후 정한다",
            "purpose_part": "대표가 고치지 않고 그대로 보낼 수 있다"}
    drop = {"rule": "missing", "quote": "주방 옆 1㎡ 허브 정원", "why": "완전한 제안서라면 가격표가 있어야 한다", "fix": "가격 장을 더한다"}
    named = {**drop, "quote": "설치 하루, 관리는 모라잎", "purpose_part": "state"}               # names a part, quotes nothing
    findings(d, keep, drop, named)
    code, out = call("review", d)
    f5 = code == 1 and "F5" in out and not job_of(d)["reviews"]
    c.expect(f5, f"F5: the review of an external deck was recorded without what the reviewer inferred from the shown copy: {out.strip()[-300:]}")
    findings(d, {"rule": "inferred", "wants": "주방 허브 정원을 들여놓게 하려는 것 같다", "plans": "시범 설치를 제안하려는 것 같다"}, keep, drop, named)
    code, out = call("review", d)
    rec = (job_of(d)["reviews"] or [{}])[-1]
    c.expect(code == 0 and [f["quote"] for f in rec.get("findings", [])] == [keep["quote"]] and rec.get("dropped") == 2
             and rec.get("inferred", {}).get("plans") == "시범 설치를 제안하려는 것 같다",
             f"F4: the review kept a missing finding with no purpose part, or lost the inference: {out.strip()[-300:]} {rec}")
    if f5 and code == 0 and rec.get("inferred"):
        proven.add("F5")
    out = call("next", d)[1]
    c.expect("시범 설치를 제안하려는 것 같다" in out and "added card" in out and "never by adding a slide" in out,
             f"next does not show the writer what the reviewer inferred, or that a missing finding is answered on the added card: {out[-700:]!r}")
    findings(d, {"rule": "inferred", "wants": "x y", "plans": "x y"},
             {**keep, "resolved": "The talk track asks for a date after the question; the deck stays a question."})
    code, out = call("stamp", d)
    s = stamp_of(d)
    c.expect(code == 0 and s.get("exposure") == "external" and s.get("spec_version") == 2 and "exposure=external" in out,
             f"the external deck's stamp does not record exposure=external: {out.strip()[-300:]} {s}")
    deck_file_check(c, proven, d)


def make_pptx(path: Path, slides: list[list], notes: dict | None = None, alt: dict | None = None, comments: dict | None = None,
              props: dict | None = None, modern: bool = False) -> Path:
    """A small .pptx written by hand: one text paragraph per item (an item that is a list is one paragraph split into
    runs), slide files numbered in the reverse of the presentation order (the order comes from presentation.xml), and a
    notes page per slide that carries the slide-number field. alt puts a picture's alt text on a slide, comments a
    comment (legacy, or modern when modern is true), props the document properties: {title, description, creator, ...}."""
    from xml.sax.saxutils import escape
    ns = ('xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" '
          'xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main" '
          'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"')
    rel_ns = "http://schemas.openxmlformats.org/package/2006/relationships"
    office = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"

    def shape(paras, ph=None, field=None):
        body = "".join("<a:p>" + "".join(f"<a:r><a:t>{escape(r)}</a:t></a:r>" for r in (x if isinstance(x, list) else [x])) + "</a:p>"
                       for x in paras)
        if field:
            body += f'<a:p><a:fld id="{{0}}" type="slidenum"><a:t>{field}</a:t></a:fld></a:p>'
        kind = f'<p:ph type="{ph}"/>' if ph else ""
        return f'<p:sp><p:nvSpPr><p:cNvPr id="2" name="s"/><p:cNvSpPr/><p:nvPr>{kind}</p:nvPr></p:nvSpPr><p:txBody><a:bodyPr/>{body}</p:txBody></p:sp>'

    def picture(text):
        return (f'<p:pic><p:nvPicPr><p:cNvPr id="7" name="Picture" descr="{escape(text, {chr(34): "&quot;"})}"/><p:cNvPicPr/><p:nvPr/>'
                '</p:nvPicPr><p:blipFill/><p:spPr/></p:pic>')

    n = len(slides)
    parts = {"[Content_Types].xml": '<?xml version="1.0" encoding="UTF-8"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"/>'}
    ids = "".join(f'<p:sldId id="{256 + i}" r:id="rId{i + 1}"/>' for i in range(n))
    parts["ppt/presentation.xml"] = f'<?xml version="1.0" encoding="UTF-8"?><p:presentation {ns}><p:sldIdLst>{ids}</p:sldIdLst></p:presentation>'
    parts["ppt/_rels/presentation.xml.rels"] = (f'<?xml version="1.0" encoding="UTF-8"?><Relationships xmlns="{rel_ns}">'
                                                + "".join(f'<Relationship Id="rId{i + 1}" Type="{office}/slide" Target="slides/slide{n - i}.xml"/>'
                                                          for i in range(n)) + "</Relationships>")
    for i, texts in enumerate(slides):
        f = n - i
        pic = picture(alt[i + 1]) if alt and alt.get(i + 1) else ""
        parts[f"ppt/slides/slide{f}.xml"] = (f'<?xml version="1.0" encoding="UTF-8"?><p:sld {ns}><p:cSld><p:spTree>'
                                             + shape(texts) + pic + shape([], ph="sldNum", field=str(i + 1)) + "</p:spTree></p:cSld></p:sld>")
        comment = (comments or {}).get(i + 1)
        rel = ""
        if comment and modern:
            rel = f'<Relationship Id="rId8" Type="http://schemas.microsoft.com/office/2018/10/relationships/comments" Target="../comments/modernComment_{f}.xml"/>'
            parts[f"ppt/comments/modernComment_{f}.xml"] = (
                '<?xml version="1.0" encoding="UTF-8"?><p188:cmLst xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" '
                'xmlns:p188="http://schemas.microsoft.com/office/powerpoint/2018/8/main"><p188:cm id="{1}"><p188:txBody><a:bodyPr/>'
                f'<a:p><a:r><a:t>{escape(comment)}</a:t></a:r></a:p></p188:txBody></p188:cm></p188:cmLst>')
        elif comment:
            rel = f'<Relationship Id="rId8" Type="{office}/comments" Target="../comments/comment{f}.xml"/>'
            parts[f"ppt/comments/comment{f}.xml"] = (f'<?xml version="1.0" encoding="UTF-8"?><p:cmLst {ns}><p:cm authorId="0" idx="1">'
                                                     f'<p:pos x="0" y="0"/><p:text>{escape(comment)}</p:text></p:cm></p:cmLst>')
        parts[f"ppt/slides/_rels/slide{f}.xml.rels"] = (f'<?xml version="1.0" encoding="UTF-8"?><Relationships xmlns="{rel_ns}">'
                                                        f'<Relationship Id="rId9" Type="{office}/notesSlide" Target="../notesSlides/notesSlide{f}.xml"/>'
                                                        + rel + "</Relationships>")
        note = (notes or {}).get(i + 1)
        parts[f"ppt/notesSlides/notesSlide{f}.xml"] = (f'<?xml version="1.0" encoding="UTF-8"?><p:notes {ns}><p:cSld><p:spTree>'
                                                       + shape([], ph="sldImg") + shape([note] if note else [], ph="body")
                                                       + shape([], ph="sldNum", field=str(i + 1)) + "</p:spTree></p:cSld></p:notes>")
    if props:
        core = {k: v for k, v in props.items() if k in ("title", "subject", "keywords", "description", "creator", "lastModifiedBy")}
        tag = {"title": "dc:title", "subject": "dc:subject", "keywords": "cp:keywords", "description": "dc:description",
               "creator": "dc:creator", "lastModifiedBy": "cp:lastModifiedBy"}
        parts["docProps/core.xml"] = ('<?xml version="1.0" encoding="UTF-8"?><cp:coreProperties '
                                      'xmlns:cp="http://schemas.openxmlformats.org/package/2006/metadata/core-properties" '
                                      'xmlns:dc="http://purl.org/dc/elements/1.1/">'
                                      + "".join(f"<{tag[k]}>{escape(v)}</{tag[k]}>" for k, v in core.items()) + "</cp:coreProperties>")
        app = {k: v for k, v in props.items() if k in ("Company", "Manager")}
        parts["docProps/app.xml"] = ('<?xml version="1.0" encoding="UTF-8"?><Properties '
                                     'xmlns="http://schemas.openxmlformats.org/officeDocument/2006/extended-properties">'
                                     + "".join(f"<{k}>{escape(v)}</{k}>" for k, v in app.items()) + "</Properties>")
    with zipfile.ZipFile(path, "w") as z:
        for name, data in parts.items():
            # a fixed date, so that two files with the same slides have the same bytes and the same hash
            z.writestr(zipfile.ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0)), data.encode("utf-8"))
    return path


def stop_note(folder: Path) -> tuple[int, str]:
    """The Stop hook, run in process on a project folder: its exit code and what it said."""
    err = io.StringIO()
    with contextlib.redirect_stderr(err), contextlib.redirect_stdout(io.StringIO()):
        code = gate.stop({"cwd": str(folder)})
    return code, err.getvalue()


def deck_file_check(c: Case, proven: set, d: Path) -> None:
    """X-6: the deck file of a stamped external deck must show only its stamped shown layer and carry no speaker notes."""
    t = d.parent
    shown = [[s["shown"]["headline"], *s["shown"]["body"]] for s in PROPOSAL_SK["slides"]]
    out = call("verify", d)[1]
    c.expect("Deck file: not checked" in out and "deck " in out, f"verify does not say the deck file was not checked: {out.strip()[-300:]}")
    out = call("next", d)[1]
    c.expect("not finished until the deck file" in out, f"next at the stamped stage does not say the job waits for the deck check: {out[:600]!r}")
    good = [list(x) for x in shown]
    good[0] = ["주방 옆에서", "자라는 허브", *shown[0][1:]]                           # a headline the designer broke across two lines
    good[2] = good[2] + ["3 / 5"]                                                   # a page number is allowed
    fails = {"an extra line": [*shown[:2], [*shown[2], "가격은 미팅에서 알려 드립니다"], *shown[3:]],
             "a missing headline": [shown[0], shown[1][1:], *shown[2:]],
             "a sixth slide": [*shown, ["매장 12곳 실적"]],
             "the presenter's plan": [*shown[:3], [*shown[3], "시리즈 A 준비 중"], shown[4]]}
    fired = True
    for label, slides in fails.items():
        code, out = call("deck", d, make_pptx(t / f"bad-{len(label)}.pptx", slides))
        fired &= code == 1 and "E9" in out
        c.expect(code == 1 and "E9" in out, f"E9: a deck file with {label} passed: exit {code} {out.strip()[-300:]}")
    code, out = call("deck", d, make_pptx(t / "polite.pptx", fails["an extra line"]))
    c.expect("E4" in out, f"E4 did not fire on a polite ending found in the deck file: {out.strip()[-300:]}")
    code, out = call("deck", d, make_pptx(t / "plan.pptx", fails["the presenter's plan"]))
    c.expect("E6" in out, f"E6 did not fire on a hidden literal found in the deck file: {out.strip()[-300:]}")
    # R-6: a polite ending split across runs of one paragraph, or hidden by a zero-width character, is still one
    for label, para in (("split across runs", ["제안드립", "니다"]), ("a zero-width space", "제안드립" + chr(0x200B) + "니다")):
        code, out = call("deck", d, make_pptx(t / f"runs-{len(label)}.pptx", [*shown[:4], [*shown[4], para]]))
        c.expect(code == 1 and "FAIL E4" in out, f"E4 did not fire on a polite ending {label} in the deck file: {out.strip()[-300:]}")
    code, out = call("deck", d, make_pptx(t / "notes.pptx", good, notes={4: "여기서 시범 설치 이야기를 꺼낸다"}))
    fired &= code == 1 and "E9" in out and "notes" in out
    c.expect(code == 1 and "speaker notes" in out, f"E9: a deck file with a speaker note passed: exit {code} {out.strip()[-300:]}")
    code, out = call("verify", d)
    c.expect(code == 0 and "failed the check" in out, f"verify does not report a failed deck check: {out.strip()[-300:]}")
    sent = make_pptx(t / "send.pptx", good)
    code, out = call("deck", d, sent)
    c.expect(code == 0 and "PASS (deck file checked)" in out, f"a deck file that shows only the stamped shown layer failed: {out.strip()[-400:]}")
    digest = hashlib.sha256(sent.read_bytes()).hexdigest()
    recs = ls.deck_records(job_of(d))
    rec = recs.get(digest, {})
    c.expect(rec.get("ok") is True and rec.get("sha256") == digest and rec.get("stamp") == stamp_of(d)["sha256"]
             and events(d, "deck") and events(d, "deck")[-1].get("file") == digest[:16]
             and events(d, "deck")[-1].get("stamp") == stamp_of(d)["sha256"][:16],
             f"the deck check is not recorded in the job and the log with the file's hash and the stamp: {rec}")
    code, out = call("verify", d)
    c.expect(code == 0 and "passed the check" in out and digest[:16] in out, f"verify does not say the deck file passed: {out.strip()[-300:]}")
    # R-3a: one record per file hash, and verify lists every file checked: a pass does not hide a failure
    # ten files were checked; bad-13 was written twice, and polite and plan share their bytes with two bad files
    c.expect(len(recs) == 8 and all(f"{n}.pptx" in out for n in ("send", "notes", "polite", "plan")) and "failed the check" in out,
             f"verify does not list every deck file checked against this stamp with its result: {len(recs)} records, {out.strip()[-700:]}")
    # R-3c: a record the log does not show does not count
    saved = d.with_suffix(".job.json").read_text(encoding="utf-8")
    job = job_of(d)
    forged = next(r for r in job["decks"].values() if r.get("file") == "notes.pptx")
    forged["ok"] = True
    ls.save_job(d, job)
    out = call("verify", d)[1]
    line = next((l for l in out.splitlines() if "notes.pptx" in l), "")
    c.expect("log" in line and "passed the check" not in line, f"verify counted a deck record the log does not show: {line!r}")
    d.with_suffix(".job.json").write_text(saved, encoding="utf-8")
    # R-3b: the turn does not end while a .pptx beside the stamped external deck has not passed against this stamp
    code, note = stop_note(t)
    c.expect(code == 2 and "notes.pptx" in note and "send.pptx" not in note, f"stop let the turn end with failed deck files in the folder: {code} {note[-400:]}")
    for f in t.glob("*.pptx"):
        if f.name != "send.pptx":
            f.unlink()
    old = make_pptx(t / "older.pptx", fails["an extra line"])
    os.utime(old, (1_000_000_000, 1_000_000_000))                                   # last changed before the job started
    code, note = stop_note(t)
    c.expect(code == 0, f"stop blocked a stamped external deck whose only new slide file passed: {note[-400:]}")
    make_pptx(t / "designer.pptx", [*good[:3], [*good[3], "4 / 5"], good[4]])
    code, note = stop_note(t)
    c.expect(code == 2 and "designer.pptx" in note and "deck " in note, f"stop let the turn end with an unchecked deck file beside the deck: {note[-400:]}")
    (t / "designer.pptx").unlink()
    old.unlink()
    # R-3d: the file's properties, a picture's alt text and comments are read too; the author fields are reported
    props = make_pptx(t / "props.pptx", good, props={"title": "시리즈 A 준비", "description": "함께 만들어 갑니다", "creator": "Deck Author One",
                                                     "Company": "Example Supplier Co"}, alt={2: "레퍼런스 매장 확보 사진"})
    code, out = call("deck", d, props)
    c.expect(code == 1 and "FAIL E6" in out and "title" in out and "FAIL E4" in out and "description" in out and "alt text" in out
             and "Deck Author One" in out and "Example Supplier Co" in out,
             f"the deck check did not read the file's properties and alt text, or did not report the author: {out.strip()[-700:]}")
    for modern in (False, True):
        noted = make_pptx(t / f"comment-{modern}.pptx", good, comments={3: "가격은 미팅에서 알려 드립니다"}, modern=modern)
        code, out = call("deck", d, noted)
        c.expect(code == 1 and "FAIL E9" in out and "comment" in out and "FAIL E4" in out,
                 f"a deck file with a {'modern' if modern else 'legacy'} comment passed: {out.strip()[-400:]}")
    for f in t.glob("*.pptx"):
        if f.name != "send.pptx":
            f.unlink()
    # not a .pptx, and no valid stamp: refused
    (t / "not.pptx").write_text("plain text", encoding="utf-8")
    code, out = clean("deck", d, t / "not.pptx")
    c.expect(code == 2 and "not.pptx" in out, f"a file that is not a .pptx was not refused by name: exit {code} {out.strip()[-200:]}")
    d.write_text(PROPOSAL_MD + "\n편집\n", encoding="utf-8")
    code, out = call("deck", d, sent)
    c.expect(code == 1 and "valid stamp" in out, f"deck ran without a valid stamp: exit {code} {out.strip()[-200:]}")
    d.write_text(PROPOSAL_MD, encoding="utf-8")
    if fired:
        proven.add("E9")
    # an internal deck's file is only reported
    o = c.new()
    for f in (ROOT / "examples" / "slides").glob("second-agent.*"):
        shutil.copy(f, o / f.name)
    code, out = call("deck", o / "second-agent.md", make_pptx(o / "x.pptx", [["Anything at all"], ["입니다"]], notes={1: "talk"}))
    c.expect(code == 0 and "nothing is enforced" in out and "slides with speaker notes: 1" in out,
             f"the deck check of an internal deck did more than report: exit {code} {out.strip()[-300:]}")


SLIDE6 = {"point": "지난 2년 동안 매장 12곳에 설치한 실적이 우리를 믿을 근거다", "proves": "우리가 주는 것", "from": "new",
          "evidence": "매장 12곳 목록", "source": "모라잎 설치 기록", "shown": {"headline": "매장 12곳 실적", "body": ["2024년부터"]}}
MD6 = PROPOSAL_MD + "\n6. 매장 12곳 실적\n   - 2024년부터\n   - 숨김 논점: 지난 2년 동안 매장 12곳에 설치한 실적이 우리를 믿을 근거다\n"


def added_slide_needs_the_card(c: Case) -> None:
    """R-1: every slide of an external deck says where its content comes from. A slide marked new needs the person's
    approval on the added card, which only the hook records, tied to that slide's shown words and to the log; a writer's
    approved_by is not read. The reviewer is handed the source deck when the skeleton names one."""
    t = c.new()
    d = t / "added.md"
    external_job(d)
    (t / "source.pptx").write_bytes(b"the source deck")
    sk = json.loads(json.dumps(PROPOSAL_SK))
    sk["slides"].append(json.loads(json.dumps(SLIDE6)))
    sk["source_file"] = "source.pptx"
    write_skeleton(d, sk)
    code, out = call("check", d)
    c.expect(code == 1 and "FAIL E7" in out and "Slide 6" in out and "added card" in out and job_of(d)["stage"] == "skeleton",
             f"E7: a slide marked new passed the skeleton without the person's card: {out.strip()[-400:]}")
    declared = {**sk, "added": [{"slide": 6, "approved_by": "user", "why": "the person asked for it on 1 December"}]}
    write_skeleton(d, declared)
    code, out = call("check", d)
    c.expect(code == 1 and "FAIL E7" in out and "approved_by" in out, f"E7: a writer-declared approval was read: {out.strip()[-300:]}")
    write_skeleton(d, sk)
    qs = intake_card(d).get("questions") or [{}]
    q = qs[0]
    labels = [o.get("label") for o in q.get("options") or []]
    c.expect(q.get("header") == "added" and "매장 12곳 실적" in q.get("question", "") and "2024년부터" in q.get("question", "")
             and labels == list(ls.ADDED_LABELS["ko"]) and d.name in q.get("question", ""),
             f"next does not print the added card for the new slide: {qs}")
    approve, leave = (labels + ["", ""])[:2]
    note = card_answer(t, [q], {q["question"]: leave})
    c.expect(not job_of(d).get("added") and call("check", d)[0] == 1, f"the leave-out answer recorded an approval: {note[-200:]}")
    other = {**q, "question": f"{d.name}: 6장을 넣을까요?"}
    note = card_answer(t, [other], {other["question"]: approve})
    c.expect(not job_of(d).get("added") and "word for word" in note, f"a card that did not show the slide recorded an approval: {note[-200:]}")
    note = card_answer(t, [q], {q["question"]: approve})
    h = lt.slide_hash(SLIDE6)
    c.expect([a.get("hash") for a in job_of(d).get("added") or []] == [h] and (events(d, "added-approved") or [{}])[-1].get("slide") == h,
             f"the approve label on the printed card did not record the approval, tied to the slide and logged: {note[-200:]} {job_of(d).get('added')}")
    code, out = call("check", d)
    c.expect(code == 0 and job_of(d)["stage"] == "draft", f"an approved new slide did not pass the skeleton: {out.strip()[-300:]}")
    # the approval holds the slide's shown words: changing them, or writing a matching approval by hand, needs the card again
    changed = json.loads(json.dumps(sk))
    changed["slides"][5]["shown"]["body"] = ["2024년부터 12곳"]
    write_skeleton(d, changed)
    d.write_text(MD6.replace("   - 2024년부터\n", "   - 2024년부터 12곳\n"), encoding="utf-8")
    code, out = call("check", d)
    c.expect(code == 1 and "FAIL E7" in out and "Slide 6" in out, f"E7: a new slide's approval survived a change of its shown words: {out.strip()[-300:]}")
    job = job_of(d)
    job["added"].append({"hash": lt.slide_hash(changed["slides"][5]), "slide": 6, "at": "x", "by": "card"})
    ls.save_job(d, job)
    code, out = call("check", d)
    c.expect(code == 1 and "FAIL E7" in out, f"E7: an approval written into the job file by hand passed: {out.strip()[-300:]}")
    job["added"].pop()
    ls.save_job(d, job)
    write_skeleton(d, sk)
    d.write_text(MD6, encoding="utf-8")
    code, out = call("check", d)
    c.expect(code == 0 and job_of(d)["stage"] == "review", f"the approved deck did not pass the draft: {out.strip()[-300:]}")
    out = call("next", d)[1]
    c.expect(ls.sh((t / "source.pptx").resolve()) in out and "unsourced" in out, f"the review task does not hand the reviewer the source deck: {out[-700:]!r}")
    findings(d, {"rule": "inferred", "wants": "실적을 보고 믿어 달라는 것 같다", "plans": "설치를 제안하려는 것 같다"})
    code, out = call("review", d)
    code2, out2 = call("stamp", d)
    c.expect(code == 0 and code2 == 0 and call("verify", d)[0] == 0, f"the approved deck was not stamped: {out.strip()[-200:]} {out2.strip()[-300:]}")
    saved = d.with_suffix(".job.json").read_text(encoding="utf-8")
    job = job_of(d)
    job["added"] = []
    ls.save_job(d, job)
    code, out = call("verify", d)
    c.expect(code == 1 and "Slide 6" in out, f"verify passed a stamp whose new slide has no approval in its job: {out.strip()[-300:]}")
    d.with_suffix(".job.json").write_text(saved, encoding="utf-8")
    # a source file that cannot be read is named, and no source deck means nothing is compared
    e = c.new() / "none.md"
    external_job(e)
    missing = {**json.loads(json.dumps(PROPOSAL_SK)), "source_file": "missing.pptx"}
    write_skeleton(e, missing)
    code, out = call("check", e)
    c.expect(code == 1 and "FAIL E7" in out and "missing.pptx" in out, f"E7: a source_file that is not there passed: {out.strip()[-300:]}")
    nothing = json.loads(json.dumps(PROPOSAL_SK))
    nothing["source_slides"] = None
    for s in nothing["slides"]:
        s.pop("from")
    nothing["slides"].append({k: v for k, v in SLIDE6.items() if k != "from"})
    write_skeleton(e, nothing)
    code, out = call("check", e)
    c.expect(code == 0 and "compares nothing" in out, f"a deck with no source deck did not pass, or did not say that nothing is compared: {out.strip()[-400:]}")


def shown_copy_is_reviewed(c: Case, proven: set) -> None:
    """R-2, F6: an external deck is stamped only with shown copy a review read. Each review records the shown layer; at
    the stamp it may differ only by deleted lines or slides. Hidden-layer and storyline edits stay reviewed: before-edit.
    An external deck gets three rounds, and a later round reads only shown, the hidden list and the last inference."""
    t = c.new()
    d = t / "copy.md"
    external_job(d)
    sk, md = json.loads(json.dumps(PROPOSAL_SK)), PROPOSAL_MD
    write_skeleton(d, sk)
    call("check", d)
    d.write_text(md, encoding="utf-8")
    call("check", d)

    def review(wants: str) -> tuple[int, str]:
        call("next", d)
        findings(d, {"rule": "inferred", "wants": wants, "plans": "시범 설치를 제안하려는 것 같다"})
        return call("review", d)

    def edit(change, old: str, new: str) -> None:
        nonlocal md
        change(sk)
        write_skeleton(d, sk)
        assert old in md, old
        md = md.replace(old, new)
        d.write_text(md, encoding="utf-8")

    code, out = review("주방 허브 정원을 들여놓게 하려는 것 같다")
    rec = (job_of(d)["reviews"] or [{}])[-1]
    c.expect(code == 0 and [x[:1] for x in ((rec.get("shown") or {}).get("slides") or [])[1:2]] == [["하루 만에 향 30% 감소"]]
             and isinstance((events(d, "review") or [{}])[-1].get("shown"), str),
             f"a review of an external deck did not record the shown layer it read in the job and the log: {rec.get('shown')}")
    out = call("next", d)[1]
    c.expect("Open findings: 0" in out and "Deal with each finding" not in out, f"next asks to deal with findings when none is open: {out[-600:]!r}")
    # F-5: the same review recorded again (same text, same inference, same findings) is refused and uses no round
    code, out = review("주방 허브 정원을 들여놓게 하려는 것 같다")
    c.expect(code == 1 and "not a new reading" in out and len(job_of(d)["reviews"]) == 1 and len(events(d, "review")) == 1,
             f"an external deck's review recorded twice on the same text was counted as a second round: {out.strip()[-300:]}")
    # F-5: the target and the kept findings decide; the same review with its inference worded otherwise is refused too
    code, out = review("주방에 허브 정원을 놓게 하려는 것 같다")
    c.expect(code == 1 and "not a new reading" in out and len(job_of(d)["reviews"]) == 1 and len(events(d, "review")) == 1,
             f"the same text and findings with the inference worded otherwise were counted as a new round: {out.strip()[-300:]}")
    # a hidden-layer edit after the review: stamped, reviewed before-edit
    edit(lambda s: s["slides"][2].update(point="주방 옆 1제곱미터 벽에서 매일 아침 필요한 만큼 딴다"),
         "숨김 논점: 주방 옆 1제곱미터 벽에서 매일 아침 쓸 만큼만 딴다", "숨김 논점: 주방 옆 1제곱미터 벽에서 매일 아침 필요한 만큼 딴다")
    code, out = call("stamp", d)
    c.expect(code == 0 and stamp_of(d).get("reviewed") == "before-edit", f"a hidden-layer edit after the review blocked the stamp: {out.strip()[-300:]}")
    # a deleted line: still the copy the review read
    edit(lambda s: s["slides"][1]["shown"]["body"].pop(), "   - 주방에 닿을 땐 이미 지친 잎\n", "")
    c.expect(call("check", d)[0] == 1 and job_of(d)["stage"] == "review", "an edit after the stamp did not reopen the job")
    code, out = call("stamp", d)
    c.expect(code == 0, f"a shown line deleted after the review blocked the stamp: {out.strip()[-300:]}")
    # a rewritten headline: nobody read it, so no stamp until a review of the final shown copy
    edit(lambda s: s["slides"][4]["shown"].update(headline="다음 메뉴의 허브는?"), "5. 다음 메뉴에 올릴 허브는?", "5. 다음 메뉴의 허브는?")
    call("check", d)
    code, out = call("stamp", d)
    f6 = code == 1 and "FAIL F6" in out and "다음 메뉴의 허브는?" in out and "final shown copy" in out
    c.expect(f6, f"F6: an external deck was stamped with a shown line no review read: {out.strip()[-400:]}")
    out = call("next", d)[1]
    task = out[out.find("later round"):] if "later round" in out else ""
    c.expect(task and f"shown {ls.sh(d.resolve())} --hidden" in task and "Do not start another review" not in out
             and "only" in task and "3" in out, f"next does not hand out the cheap later-round review of the final shown copy: {out[-900:]!r}")
    # F-2: the rewritten slide is named, with what its from claims, and that no source file is there to check it against
    c.expect("slide 5 (source pages 5)" in task and "off-stage" in task and "No readable source_file" in task,
             f"the later round's task does not name the rewritten slide: {task[:900]!r}")
    code, out = call("shown", d, "--hidden")
    c.expect(code == 0 and PROPOSAL_SK["hidden"][0] in out and "주방 허브 정원을 들여놓게 하려는 것 같다" in out and "다음 메뉴의 허브는?" not in out,
             f"shown --hidden does not print the hidden list and the last inference alone: {out[:500]!r}")
    code, out = review("허브 정원을 들여놓게 하려는 것 같다")
    code2, out2 = call("stamp", d)
    c.expect(code == 0 and code2 == 0 and call("verify", d)[0] == 0, f"a review of the final shown copy did not let the stamp through: {out2.strip()[-300:]}")
    # the job file's record of the shown copy is checked against the log
    saved = d.with_suffix(".job.json").read_text(encoding="utf-8")
    job = job_of(d)
    job["reviews"][-1]["shown"]["slides"][0][0] = "다른 제목"
    ls.save_job(d, job)
    code, out = call("verify", d)
    f6 &= code == 1
    c.expect(code == 1, f"verify passed a job whose recorded shown copy was edited by hand: {out.strip()[-300:]}")
    d.with_suffix(".job.json").write_text(saved, encoding="utf-8")
    # round 3 is the last; after it, copy that changed again cannot be stamped and is reported as a draft
    edit(lambda s: s["slides"][0]["shown"].update(headline="주방 옆 허브"), "1. 주방 옆에서 자라는 허브", "1. 주방 옆 허브")
    call("check", d)
    code, out = review("허브 정원 제안 같다")
    c.expect(code == 0 and call("stamp", d)[0] == 0, f"an external deck did not get a third review round: {out.strip()[-300:]}")
    edit(lambda s: s["slides"][0]["shown"].update(headline="주방 옆 작은 허브"), "1. 주방 옆 허브", "1. 주방 옆 작은 허브")
    call("check", d)
    code, out = call("stamp", d)
    nxt = call("next", d)[1]
    c.expect(code == 1 and "FAIL F6" in out and "draft" in nxt and "주방 옆 작은 허브" in nxt,
             f"with its three rounds used, changed shown copy was stamped, or next does not say to report a draft: {out.strip()[-300:]} {nxt[-500:]!r}")
    code, out = review("x y z w")
    c.expect(code == 1 and "F3" in out, f"an external deck got a fourth review round: {out.strip()[-200:]}")
    # F-6: where F6 blocks the stamp, the refusal of a fourth round does not send the agent to stamp but to a draft
    c.expect("stamp:" not in out and "cannot be stamped" in out and "draft" in out and "주방 옆 작은 허브" in out,
             f"the refused fourth round tells the agent to stamp a deck F6 blocks: {out.strip()[-400:]}")
    if f6:
        proven.add("F6")


def short_shown_lines_are_quoted(c: Case) -> None:
    """F-1: on an external deck a finding that quotes one whole shown line is kept at any length, also with the number
    shown prints before a headline; review prints every dropped finding with its rule, its quote and why; a short quoted
    line closes when it is no longer a shown line, even where the same words stay in the storyline's hidden notes."""
    t = c.new()
    d = t / "short.md"
    external_job(d)
    sk, md = json.loads(json.dumps(PROPOSAL_SK)), PROPOSAL_MD
    sk["slides"][0]["shown"]["headline"] = "다음 미팅 요청"                      # the ask on the cover, six letters
    md = md.replace("1. 주방 옆에서 자라는 허브", "1. 다음 미팅 요청")
    write_skeleton(d, sk)
    call("check", d)
    d.write_text(md, encoding="utf-8")
    code, out = call("check", d)
    c.expect(code == 0 and job_of(d)["stage"] == "review", f"the short-cover deck did not reach review: {out.strip()[-300:]}")
    call("next", d)
    ask = {"rule": "exposed", "quote": "다음 미팅 요청", "why": "표지가 한 번 더 만나자는 요청을 드러낸다", "fix": "표지에서 요청을 뺀다"}
    numbered = {**ask, "quote": "1. 다음 미팅 요청"}                              # as shown prints it
    visit = {"rule": "broken", "quote": "주 1회 방문", "why": "누가 방문하는지 빠져 어색하다", "fix": "관리 방문 주 1회"}
    part = {"rule": "wordy", "quote": "미팅 요청", "why": "x y", "fix": "x y"}      # part of a line, under the floor
    absent = {"rule": "gap", "quote": "이 문장은 문서 어디에도 없는 문장이다", "why": "x y", "fix": "x y"}
    findings(d, {"rule": "inferred", "wants": "한 번 더 만나기를 바란다", "plans": "다음 미팅에서 시범 설치를 제안할 것"},
             ask, numbered, visit, part, absent)
    code, out = call("review", d)
    rec = (job_of(d)["reviews"] or [{}])[-1]
    kept = sorted(f["quote"] for f in rec.get("findings", []))
    c.expect(code == 0 and kept == sorted([ask["quote"], numbered["quote"], visit["quote"]]) and rec.get("dropped") == 2,
             f"F1: a finding that quotes one whole shown line was dropped, or one that quotes part of a line was kept: {kept} {out.strip()[:400]}")
    head = out[:out.find("The gates check")]
    c.expect(all(w in head for w in ("미팅 요청", "wordy", "whole shown line", "이 문장은 문서 어디에도 없는 문장이다", "not in the document")),
             f"review does not print each dropped finding with its rule, its quote and why it was dropped: {head[-600:]!r}")
    # the broken line is deleted from the slide; its words stay in the storyline's hidden evidence, and the finding closes
    sk["slides"][3]["shown"]["body"].remove("주 1회 방문")
    md = md.replace("   - 주 1회 방문\n", "")
    write_skeleton(d, sk)
    d.write_text(md, encoding="utf-8")
    c.expect("주 1회 방문" in md, "the test needs the deleted line's words to stay in the storyline's hidden notes")
    open_now = [f["quote"] for f in ls.open_findings(d, job_of(d))]
    c.expect(open_now and "주 1회 방문" not in open_now and "다음 미팅 요청" in open_now,
             f"a finding on a short shown line did not close once the line left the slide, or the cover's did: {open_now}")
    code, out = call("stamp", d)
    c.expect(code == 1 and "다음 미팅 요청" in out, f"an external deck was stamped with an open finding on its short cover line: {out.strip()[-300:]}")


def a_later_round_checks_changed_slides(c: Case) -> None:
    """F-2: a slide added after the first review round is not in the shown layer that round read. The later round's task
    then names it with what its from claims, hands over the source deck with the command that prints a .pptx, and says
    that unsourced and off-stage apply to it; shown --hidden tells the reviewer the same, with the confirmed purpose.
    pages prints a .pptx page by page and says why it cannot read another file."""
    t = c.new()
    d = t / "later.md"
    external_job(d)
    make_pptx(t / "source.pptx", [[s["shown"]["headline"], *s["shown"]["body"]] for s in PROPOSAL_SK["slides"]],
              alt={3: "벽면 허브 정원 사진"})
    src = ls.sh((t / "source.pptx").resolve())
    sk = {**json.loads(json.dumps(PROPOSAL_SK)), "source_file": "source.pptx"}
    write_skeleton(d, sk)
    call("check", d)
    d.write_text(PROPOSAL_MD, encoding="utf-8")
    call("check", d)
    out = call("next", d)[1]
    c.expect(f"pages {src}" in out and "unsourced" in out, f"the first round's task does not give the command that prints the source deck: {out[-600:]!r}")
    # F-6: that task hands over more than two paths, so it does not say "two paths only"
    c.expect("two paths only" not in out and "besides them only what this task names" in out and "nothing from the conversation" in out,
             f"the review task says two paths only while it also hands over commands and the source deck: {out[-900:]!r}")
    findings(d, {"rule": "inferred", "wants": "주방 옆 허브 정원을 들여놓게 하려는 것 같다", "plans": "시범 설치를 제안하려는 것 같다"})
    code, out = call("review", d)
    c.expect(code == 0, f"the first review round was not recorded: {out.strip()[-300:]}")
    # a track-record slide added after the first round, claiming page 4 of the source deck, which does not have it
    sk["slides"].append({**json.loads(json.dumps(SLIDE6)), "from": [4]})
    write_skeleton(d, sk)
    d.write_text(MD6, encoding="utf-8")
    code, out = call("check", d)
    c.expect(code == 0 and job_of(d)["stage"] == "review", f"the deck with a slide added after the first round did not pass check: {out.strip()[-300:]}")
    out = call("next", d)[1]
    task = out[out.find("later round"):] if "later round" in out else ""
    c.expect(task and "slide 6 (source pages 4)" in task and "slide 5 (" not in task and "unsourced" in task and "off-stage" in task
             and f"pages {src}" in task, f"the later round's task does not name the added slide, its from, the source deck and the rules "
                                         f"that apply to it: {task[:1200]!r}")
    code, out = call("shown", d, "--hidden")
    c.expect(code == 0 and "slide 6 (source pages 4)" in out and "off-stage" in out and f"pages {src}" in out
             and PROPOSAL_SK["purpose"]["state"] in out and PROPOSAL_SK["purpose"]["achieve"] in out,
             f"shown --hidden does not give the later reviewer the changed slide, the source deck and the confirmed purpose: {out[-900:]!r}")
    # pages prints the source deck the reviewer is handed, and says why it cannot read another file
    code, out = call("pages", t / "source.pptx")
    c.expect(code == 0 and "Page 4:" in out and "   설치 하루, 관리는 모라잎" in out and "alt text: 벽면 허브 정원 사진" in out and "Not read" in out,
             f"pages does not print the source deck page by page: {out[:600]!r}")
    (t / "source.pdf").write_bytes(b"%PDF-1.4 not a slide file")
    code, out = call("pages", t / "source.pdf")
    c.expect(code == 1 and "not a .pptx" in out, f"pages does not say why it cannot read a PDF: exit {code} {out.strip()[-200:]}")
    (t / "broken.pptx").write_bytes(b"not a zip package")
    code, out = call("pages", t / "broken.pptx")
    c.expect(code == 2 and "zip" in out, f"pages does not say why it cannot read a broken .pptx: exit {code} {out.strip()[-200:]}")


def printed_input(out: str, marker: str) -> dict:
    """The AskUserQuestion input {"questions": [...]} that next prints after a marker line, or {}."""
    start = out.find('{\n "questions"', out.find(marker)) if marker in out else -1
    end = out.find("\n}", start)
    return json.loads(out[start:end + 2]) if start >= 0 and end > start else {}


def exposed_needs_the_persons_card(c: Case, proven: set) -> None:
    """F-3, F7: on an external deck an exposed finding whose quoted line is still shown closes only by the person's keep
    answer on the exposed card, one card per shown line, which only the card-answer hook records, tied to the line and the
    hidden items it showed and confirmed by the log. A resolved reason the writer wrote fails the stamp; the stamp carries
    exposed_kept, and verify and the stamped next name the line."""
    t = c.new()
    d = t / "exposed.md"
    external_job(d)
    sk, md = json.loads(json.dumps(PROPOSAL_SK)), PROPOSAL_MD
    sk["slides"][0]["shown"]["headline"] = "다음 미팅 요청"
    md = md.replace("1. 주방 옆에서 자라는 허브", "1. 다음 미팅 요청")
    write_skeleton(d, sk)
    call("check", d)
    d.write_text(md, encoding="utf-8")
    call("check", d)
    call("next", d)
    inferred = {"rule": "inferred", "wants": "한 번 더 만나기를 바란다", "plans": "다음 미팅에서 시범 설치를 제안할 것"}
    ask = {"rule": "exposed", "quote": "다음 미팅 요청", "why": "표지가 한 번 더 만나자는 요청을 드러낸다", "fix": "표지에서 요청을 뺀다",
           "hidden": GOAL}
    numbered = {**ask, "quote": "1. 다음 미팅 요청", "why": "shown이 찍은 그대로 옮긴 같은 표지 줄"}   # the same line, as shown prints it
    findings(d, inferred, ask, numbered)
    code, out = call("review", d)
    c.expect(code == 0 and len((job_of(d)["reviews"] or [{}])[-1].get("findings") or []) == 2,
             f"the review with two exposed findings on the cover was not recorded: {out.strip()[-300:]}")
    findings(d, inferred, {**ask, "resolved": "의도한 표현이다"}, {**numbered, "resolved": "의도한 표현이다"})   # the writer's word only
    code, out = call("stamp", d)
    f7 = code == 1 and "FAIL F7" in out and "다음 미팅 요청" in out
    c.expect(f7, f"F7: an exposed finding on a shown line was closed by the writer's resolved reason: {out.strip()[-300:]}")
    out = call("next", d)[1]
    qs = printed_input(out, "shown line(s) carry an exposed finding").get("questions") or [{}]
    q = qs[0]
    labels = [o.get("label") for o in q.get("options") or []]
    c.expect(len(qs) == 1 and q.get("header") == "exposed" and "다음 미팅 요청" in q.get("question", "") and GOAL in q.get("question", "")
             and labels == ["둔다", "고친다"] and d.name in q.get("question", ""),
             f"next does not print one exposed card for the line, with the line, the hidden item word for word and the two labels: {qs}")
    c.expect(ls.EXPOSED_LABELS["en"] == ("Keep it", "Change it"), f"the English exposed labels are not Keep it / Change it: {ls.EXPOSED_LABELS}")
    keep, change = (labels + ["", ""])[:2]
    note = card_answer(t, [q], {q["question"]: change})
    c.expect(not job_of(d).get("exposed") and events(d, "exposed-declined") and call("stamp", d)[0] == 1,
             f"the change label kept the exposed line: {note[-200:]}")
    other = {**q, "question": q["question"].replace(GOAL, GOAL[:10])}
    note = card_answer(t, [other], {other["question"]: keep})
    c.expect(not job_of(d).get("exposed") and "nothing recorded" in note, f"a card that is not the printed one kept the line: {note[-200:]}")
    # a keep written into the job file by hand is not in the log
    pair = ls.exposed_hash("다음 미팅 요청", GOAL)
    job = job_of(d)
    job["exposed"] = [{"hash": pair, "by": "card", "at": "x"}]
    ls.save_job(d, job)
    code, out = call("stamp", d)
    c.expect(code == 1 and "FAIL F7" in out, f"F7: a keep written into the job file by hand closed the exposed finding: {out.strip()[-300:]}")
    job["exposed"] = []
    ls.save_job(d, job)
    note = card_answer(t, [q], {q["question"]: keep})
    c.expect([r.get("hash") for r in job_of(d).get("exposed") or []] == [pair] and (events(d, "exposed-kept") or [{}])[-1].get("pairs") == [pair],
             f"the keep label on the printed card was not recorded once, tied to the line and the hidden item, and logged: {note[-200:]} "
             f"{job_of(d).get('exposed')}")
    code, out = call("stamp", d)
    c.expect(code == 0 and "exposure=external exposed_kept=1" in out and stamp_of(d).get("exposed_kept") == 1 and "다음 미팅 요청" in out,
             f"a line the person kept on the exposed card did not stamp with exposed_kept=1 and name the line: {out.strip()[-300:]} {stamp_of(d)}")
    code, out = call("verify", d)
    nxt = call("next", d)[1]
    c.expect(code == 0 and "다음 미팅 요청" in out and "exposed_kept=1" in out and GOAL in out and "다음 미팅 요청" in nxt and "exposed_kept=1" in nxt,
             f"verify and the stamped next do not name the line the person kept: {out.strip()[-300:]} {nxt[-400:]!r}")
    saved = d.with_suffix(".job.json").read_text(encoding="utf-8")
    job = job_of(d)
    job["exposed"] = []
    ls.save_job(d, job)
    code, out = call("verify", d)
    c.expect(code == 1 and "F7" in out, f"verify passed a stamp whose kept exposed line has no card in its job: {out.strip()[-300:]}")
    d.with_suffix(".job.json").write_text(saved, encoding="utf-8")
    c.expect(call("verify", d)[0] == 0, "verify failed once the job's keep was restored")
    if f7 and stamp_of(d).get("exposed_kept") == 1:
        proven.add("F7")


def a_slide_shows_one_table(c: Case) -> None:
    """R-7: shown prints a slide's table rows, and the example builder puts the cells in the slide file, where the deck
    check reads them as the slide's own text."""
    t = c.new()
    sk = json.loads(json.dumps(PROPOSAL_SK))
    rows = [["수확 직후", "향 100"], ["하루 뒤", "향 70"]]
    sk["slides"][1]["shown"]["table"] = rows
    d = t / "table.md"
    write_skeleton(d, sk)
    code, out = call("shown", d)
    c.expect(code == 0 and "   수확 직후 | 향 100" in out and "   하루 뒤 | 향 70" in out, f"shown does not print the table rows: {out[:500]!r}")
    built = t / "table.pptx"
    run = subprocess.run([sys.executable, str(ROOT / "tools" / "lt_pptx.py"), str(d), str(built)], capture_output=True, text=True)
    slides = lt.read_pptx(built) if built.is_file() else []
    c.expect(run.returncode == 0 and slides and all(x in slides[1]["texts"] for x in ("수확 직후", "향 70")) and not lt.check_deck(slides, sk),
             f"the built slide file does not carry the table cells as the slide's text: {run.stderr[-200:]} {slides[1:2]} "
             f"{lt.check_deck(slides, sk) if slides else ''}")


def tiny_png(w: int, h: int) -> bytes:
    """A valid w x h grey PNG, written with zlib, so the tests carry no picture file."""
    import struct
    import zlib

    def chunk(kind: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)
    rows = b"".join(b"\x00" + b"\x80" * w for _ in range(h))
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 0, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(rows)) + chunk(b"IEND", b""))


def build_assembles_the_stamped_deck(c: Case) -> None:
    """build makes the slide file of a stamped deck from its stamp alone, with the pictures it is given, and the deck
    check passes it by construction; the file is the same byte for byte on every run."""
    t = c.new()
    for f in (ROOT / "examples" / "slides").glob("grocer-proposal.*"):
        if f.suffix != ".pptx":
            shutil.copy(f, t / f.name)
    d = t / "grocer-proposal.md"
    sk = json.loads(d.with_suffix(".logic.json").read_text(encoding="utf-8"))
    pics = t / "pictures"
    pics.mkdir()
    (pics / "2.png").write_bytes(tiny_png(40, 20))
    (pics / "3.png").write_bytes(tiny_png(100, 20))                                # wide: goes under the text, across the slide
    out = t / "send.pptx"
    code, text = call("build", d, out, "--pictures", pics)
    slides = lt.read_pptx(out) if out.is_file() else []
    digest = hashlib.sha256(out.read_bytes()).hexdigest() if out.is_file() else ""
    rec = ls.deck_records(job_of(d)).get(digest, {})
    c.expect(code == 0 and "PASS (deck file checked)" in text and "slides 2" in text and rec.get("ok") is True
             and len(slides) == len(sk["slides"]) and not lt.check_deck(slides, sk, lt.read_props(out)),
             f"build did not make a slide file the deck check passes and records: exit {code} {text.strip()[-400:]}")
    if not slides:
        return
    with zipfile.ZipFile(out) as z:
        s2 = z.read("ppt/slides/slide2.xml").decode("utf-8")
        s3 = z.read("ppt/slides/slide3.xml").decode("utf-8")
        names = z.namelist()
    c.expect('name="Picture 2"' in s2 and "descr=" not in s2 and "ppt/media/image2.png" in names and slides[1]["alt"] == [],
             f"the picture of slide 2 is not in the file, or carries alt text the deck check would read: {names}")
    pic_x = [int(x) for x in re.findall(r'name="Picture \d+".*?<a:off x="(\d+)"', s2 + s3)]
    c.expect(len(pic_x) == 2 and pic_x[0] > lt_pptx.W // 2 and pic_x[1] < lt_pptx.W // 4,
             f"a picture does not take the right half, or a wide one does not run under the text: {pic_x}")
    # what sits under the body is placed under its wrapped height: PowerPoint 16 wrapped this line in two in a half-width
    # box, and the table drawn under one line's height covered the second (2026-12-03)
    half = lt_pptx.W // 2 - lt_pptx.M - int(0.2 * lt_pptx.IN)
    c.expect(lt_pptx.lines_of("항목4: 가나다라 마바사아 자차카타 파하가나 다라마바 사아자차", 2000, half) >= 2
             and lt_pptx.lines_of("We ask you to choose today how to fix slow support: a full-time agent", 2800, lt_pptx.W - 2 * lt_pptx.M) >= 2,
             "the layout counts a line PowerPoint wraps as one line, so the next box covers it")
    # PowerPoint breaks a Korean word in two unless latinLnBrk is 0 (seen in PowerPoint 16, 2026-12-03: 확 / 장)
    c.expect(s2.count("<a:pPr ") == s2.count('latinLnBrk="0"') > 0, "a paragraph may break inside a Korean word")
    c.expect(all(lt.squash(s["shown"]["headline"]) in lt.squash(" ".join(got["texts"])) for s, got in zip(sk["slides"], slides)),
             "a built slide does not show its stamped headline")
    again = t / "again.pptx"
    call("build", d, again, "--pictures", pics)
    c.expect(again.is_file() and again.read_bytes() == out.read_bytes(), "two builds of the same stamp and pictures differ")
    # every file in the pictures folder is used or refused by name
    for bad, why in (("cover.png", "cover.png"), ("12.png", "slides 1 to"), ("2.jpg", "two pictures")):
        (pics / bad).write_bytes(tiny_png(4, 4))
        code, text = call("build", d, t / "x.pptx", "--pictures", pics)
        c.expect(code == 1 and why in text and not (t / "x.pptx").exists(), f"build took a pictures folder holding {bad}: exit {code} {text.strip()[-200:]}")
        (pics / bad).unlink()
    jpeg = b"\xff\xd8\xff\xe0\x00\x10JFIF\x00\x01\x01\x00\x00\x01\x00\x01\x00\x00\xff\xc0\x00\x11\x08\x00\x30\x00\x50\x03"
    c.expect(lt_pptx.picture_size(jpeg + b"\x00" * 16, "a.jpg") == (80, 48), "the size of a JPEG is not read from its frame header")
    code, text = call("build", d, t / "send.key")
    c.expect(code == 1 and ".pptx" in text, f"build wrote something other than a .pptx: exit {code} {text.strip()[-200:]}")
    d.write_text(d.read_text(encoding="utf-8") + "\n편집\n", encoding="utf-8")
    code, text = call("build", d, t / "y.pptx")
    c.expect(code == 1 and "valid stamp" in text and not (t / "y.pptx").exists(), f"build ran without a valid stamp: exit {code} {text.strip()[-200:]}")
    # an internal deck gets its titles, and the deck check only reports
    o = c.new()
    for f in (ROOT / "examples" / "slides").glob("second-agent.*"):
        shutil.copy(f, o / f.name)
    code, text = call("build", o / "second-agent.md", o / "internal.pptx")
    c.expect(code == 0 and "stamped titles not found as written: 0" in text, f"build of an internal deck lost its titles: {text.strip()[-300:]}")


def card_reaches_one_of_two_decks(c: Case) -> None:
    """With two open slides jobs in one project, a card-only answer goes to the job the question names, else to the one
    job that still lacks it; a card that fits both records nothing and names a remedy that exists."""
    t = c.new()
    a, b = t / "a.md", t / "b.md"
    begin(a, task="slides")
    begin(b, task="slides")

    def ask(question: str, answer: str) -> str:
        q = {"header": "exposure", "question": question, "multiSelect": False,
             "options": [{"label": "External", "description": "x"}, {"label": "Internal", "description": "y"}]}
        return card_answer(t, [q], {question: answer})

    note = ask("Will people outside see this deck?", "External")
    c.expect("exposure" not in job_of(a)["inputs"] and "exposure" not in job_of(b)["inputs"] and "file name" in note
             and "answer <doc>" not in note, f"a card that fits two decks recorded an answer or named a refused command: {note[-300:]}")
    note = ask("Will people outside see a.md?", "External")
    c.expect(lt.exposure_of(job_of(a)["inputs"]) == "external" and "exposure" not in job_of(b)["inputs"],
             f"a card that names a.md did not go to a.md alone: {note[-300:]}")
    note = ask("Will people outside see this deck?", "Internal")
    c.expect(lt.exposure_of(job_of(b)["inputs"]) == "internal" and lt.exposure_of(job_of(a)["inputs"]) == "external",
             f"a card did not go to the only deck that still lacked the answer: {note[-300:]}")
    note = ask("Will people outside see this deck?", "Internal")
    c.expect(lt.exposure_of(job_of(a)["inputs"]) == "external" and "file name" in note,
             f"with two decks holding an answer, an unnamed card replaced one of them: {note[-300:]}")
    note = ask("Will people outside see a.md, after all?", "Internal")
    c.expect(lt.exposure_of(job_of(a)["inputs"]) == "internal" and lt.exposure_of(job_of(b)["inputs"]) == "internal",
             f"a card naming a.md did not correct its answer: {note[-300:]}")
    # the card next prints, exposure and hidden in one call, reaches its own deck while another deck is open
    e = t / "e.md"
    begin(e, task="slides")
    asked = intake_card(e)
    qs = asked.get("questions") or []
    answers = {q["question"]: ("External" if q["header"] == "exposure" else "our real aim stays with us") for q in qs}
    note = card_answer(t, qs, answers) if len(qs) == 2 else "no card printed"
    c.expect(lt.exposure_of(job_of(e)["inputs"]) == "external" and job_of(e)["inputs"].get("hidden", {}).get("value") == "our real aim stays with us",
             f"the printed exposure and hidden card did not reach its deck with two other decks open: {note[-300:]}")


def old_slides_stamps_still_verify(c: Case) -> None:
    """X-8: a slides job stamped before exposure existed keeps verifying, because its stamp records no spec_version; once it
    is edited or its purpose is reset, the current rules apply."""
    def copy(folder: Path) -> Path:
        for f in (ROOT / "examples" / "slides").glob("second-agent.*"):
            shutil.copy(f, folder / f.name)
        return folder / "second-agent.md"

    d = copy(c.new())
    c.expect("spec_version" not in stamp_of(d) and "exposure" not in job_of(d)["inputs"], "the shipped slides example already has the new inputs")
    code, out = call("verify", d)
    c.expect(code == 0, f"a slides stamp written before the exposure inputs no longer verifies: {out.strip()[-200:]}")
    d.write_text(d.read_text(encoding="utf-8") + "\nOne more line for the presenter.\n", encoding="utf-8")
    code, out = call("check", d)
    c.expect(code == 1 and job_of(d)["stage"] == "review", f"an edited old slides stamp was not reopened: {out.strip()[-200:]}")
    code, out = call("stamp", d)
    c.expect(code == 1 and "S13" in out and "'exposure'" in out, f"an edited old slides job was stamped without the exposure answer: {out.strip()[-300:]}")
    card(d, "exposure", "Internal")
    code, out = call("stamp", d)
    s = stamp_of(d)
    c.expect(code == 0 and s.get("spec_version") == 2 and s.get("exposure") == "internal" and "exposure=internal" in out
             and call("verify", d)[0] == 0, f"the re-stamp does not carry spec_version and exposure: {out.strip()[-200:]} {s}")
    # the stamp's exposure claim must match the person's answer in the job
    job = job_of(d)
    job["inputs"]["exposure"]["value"] = "external: partners"
    job["inputs"]["hidden"] = {"value": "our plan", "source": "user", "by": "card"}
    ls.save_job(d, job)
    code, out = call("verify", d)
    c.expect(code == 1 and "exposure" in out, f"verify passed a stamp whose exposure claim differs from the job's answer: {out.strip()[-200:]}")
    # a purpose reset on an old slides job asks for exposure at intake
    d = copy(c.new())
    register(d, state="the leadership team has picked one option by the end of the slot and the job is posted by 5 December")
    ask_purpose(d)
    for k, v in SLIDE_INPUTS.items():
        d_job = job_of(d)
        if k not in d_job["inputs"]:
            call("answer", d, k, "--source", "user", "--value", v)
    code, out = call("check", d)
    c.expect(code == 1 and "S13" in out and "'exposure'" in out, f"a purpose reset on an old slides job did not ask for exposure: {out.strip()[-300:]}")


# Each markdown example and the fragments file tests/fixtures/assemble/ holds for it.
ASSEMBLED = {"decision/billing-model": "billing-model", "market-analysis/ebike-service": "ebike-service",
             "plan/referral-launch": "referral-launch", "report/support-backlog": "support-backlog",
             "research/conversion-drop": "conversion-drop", "strategy/roaster-focus": "roaster-focus"}
# A Korean skeleton: the labels follow the document's own words.
KO_SK = {"questions": [{"text": "이번 분기 신규 가입은 어디까지 왔나?", "type": "status"}], "expected_response": "understand",
         "form": "parallel", "conclusion": {"text": "이번 분기 신규 가입은 1,200명으로 목표 1,500명의 80퍼센트다."},
         "groups": [{"title": "가입 경로", "basis": "경로별",
                     "items": [{"text": "검색으로 들어온 가입은 700명이다.", "kind": "fact", "source": "분석 도구, 11월 30일"},
                               {"text": "광고로 들어온 가입은 500명이다.", "kind": "fact", "source": "광고 관리 화면, 11월 30일"}]},
                    {"title": "남은 한 달", "basis": "남은 기간",
                     "items": [{"text": "남은 한 달에 300명을 더하려면 주당 75명이 필요하다.", "kind": "judgment",
                                "criterion": "최근 4주 평균은 주당 60명"},
                               {"text": "12월 광고 예산은 정해지지 않았다.", "kind": "unknown", "find": "마케팅 팀장에게 12월 5일까지 묻는다"}]}],
         "risks": [], "if_not": "", "unverified": ["검색 가입 집계는 중복 가입을 빼지 않았다."]}
KO_FR = {"title": "이번 분기 신규 가입 현황",
         "groups": {"가입 경로": {"takeaway": "가입 1,200명 가운데 700명이 검색에서 왔다."},
                    "남은 한 달": {"takeaway": "목표까지 남은 300명은 주당 75명이 필요하고, 최근 평균은 주당 60명이다."}}}


def reader_strings(sk: dict) -> list[str]:
    """Every string of the skeleton a reader needs. The group basis and the ids are for the writer and the checks."""
    names = {c["id"]: c["name"] for c in sk.get("criteria") or []}
    out = [q["text"] for q in sk["questions"]] + [sk["conclusion"]["text"]]
    for g in sk["groups"]:
        out.append(g["title"])
        for it in g["items"]:
            out.append(it["text"])
            if it["kind"] == "fact":
                out.append(it["source"])
            elif it["kind"] == "unknown":
                out.append(it["find"])
            else:
                ids = [x.strip() for x in it["criterion"].split(",")]
                out += [names[x] for x in ids] if all(x in names for x in ids) else [it["criterion"]]
    out += [c[k] for c in sk.get("criteria") or [] for k in ("name", "why")] + [o["name"] for o in sk.get("options") or []]
    out += [v for row in (sk.get("matrix") or {}).values() for v in row.values()]
    out += [m[k] for m in sk.get("method") or [] for k in ("who", "what", "by")]
    out += list(sk.get("risks") or []) + list(sk.get("unverified") or []) + list(sk.get("shared_context") or [])
    return out + ([sk["if_not"]] if (sk.get("if_not") or "").strip() else [])


def refusal(sk: dict, frag: dict, change, words: str) -> str:
    """What is wrong when the fragments, changed by change(), still lay out, or do not name the problem with words."""
    f = json.loads(json.dumps(frag))
    change(f)
    found = lt_doc.problems(sk, f)
    try:
        lt_doc.assemble(sk, f)
        raised = False
    except lt_doc.Unusable:
        raised = True
    return "" if raised and any(words in p for p in found) else f"not refused with {words!r}: {found}"


def assemble_lays_out_the_skeleton(c: Case) -> None:
    """The assembler lays out each markdown example from its skeleton and a fragments file: the document passes the
    document rules as laid out, holds every reader-facing word of the skeleton, puts the evaluation once and after the facts,
    and is the same on every run. A fragments file that cannot be laid out is refused with every problem named."""
    for ex, fx in ASSEMBLED.items():
        sk = json.loads((ROOT / "examples" / f"{ex}.logic.json").read_text(encoding="utf-8"))
        sk.pop("stamp", None)
        frag = json.loads((FIXTURES / "assemble" / f"{fx}.fragments.json").read_text(encoding="utf-8"))
        try:
            text = lt_doc.assemble(sk, frag)
        except lt_doc.Unusable as e:
            c.expect(False, f"{ex}: the fixture does not lay out: {e}")
            continue
        c.expect(lt.check_doc(text, sk) == [], f"{ex}: the assembled document fails the document rules: {lt.check_doc(text, sk)}")
        flat = lt.norm(text)
        lost = [s for s in reader_strings(sk) + [frag["title"], frag["ask"]] + [e["takeaway"] for e in frag["groups"].values()]
                if lt.norm(s) not in flat]
        c.expect(not lost, f"{ex}: the assembled document leaves out words of the skeleton or the fragments: {lost[:3]}")
        backwards = {**frag, "groups": dict(reversed(list(frag["groups"].items())))}
        c.expect(lt_doc.assemble(sk, backwards) == text, f"{ex}: the layout depends on the order of the fragments file")
        c.expect("(continued)" not in text and "\r" not in text, f"{ex}: a list is continued across a label, or a line ends in CR")
        lines = text.splitlines()
        heads = [(i, l[3:]) for i, l in enumerate(lines) if l.startswith("## ")]
        c.expect(len({lt.norm(h) for _, h in heads}) == len(heads), f"{ex}: two headings say the same: {[h for _, h in heads]}")
        if sk.get("matrix"):
            ev = frag["evaluation"]
            rows = [i for i, l in enumerate(lines) if l.startswith("| " + lt_doc.LABELS["en"]["option"] + " |")]
            host = next(n for n, (_, h) in enumerate(heads) if h == ev.get("in", ev.get("after")))
            # in: the table sits in the host group's section; after: the next section is the evaluation, and holds it
            sec = host if "in" in ev else host + 1
            end = heads[sec + 1][0] if sec + 1 < len(heads) else len(lines)
            c.expect(len(rows) == 1 and heads[sec][0] < rows[0] < end and ("in" in ev or heads[sec][1] == "Criteria and evaluation"),
                     f"{ex}: the evaluation is not laid out once, in or right after {ev.get('in', ev.get('after'))!r}: rows {rows}, headings {heads}")
    # Korean labels come from the document's own words
    text = lt_doc.assemble(KO_SK, KO_FR)
    c.expect(lt.check_doc(text, KO_SK) == [] and all(w in text for w in ("**질문**", "**결론**", "(출처: 분석 도구, 11월 30일)", "**판단**",
                                                                         "**아직 모르는 것**", "(확인 방법:", "## 미확인", "**미확인**:"))
             and "Question" not in text and "**사실**" not in text,
             f"a Korean skeleton does not get Korean labels, or a group of one kind gets a kind label: {text[:600]!r}")

    # every problem is named, and nothing is laid out while one is left
    sk = json.loads((ROOT / "examples/decision/billing-model.logic.json").read_text(encoding="utf-8"))
    frag = json.loads((FIXTURES / "assemble" / "billing-model.fragments.json").read_text(encoding="utf-8"))
    plan = json.loads((ROOT / "examples/plan/referral-launch.logic.json").read_text(encoding="utf-8"))
    pfrag = json.loads((FIXTURES / "assemble" / "referral-launch.fragments.json").read_text(encoding="utf-8"))
    for s, f, change, words in (
            (sk, frag, lambda f: f.update(note="one more line"), "Unknown key 'note'"),
            (sk, frag, lambda f: f["groups"]["Where we are"].pop("parts"), "6 items of kind fact"),
            (sk, frag, lambda f: f["groups"]["Where we are"]["parts"][1]["items"].pop(), "leave out item(s) [5]"),
            (sk, frag, lambda f: f["groups"]["Where we are"]["parts"][1]["items"].append(0), "already in part 0"),
            (sk, frag, lambda f: f["groups"]["How to run it"].update(takeaway="It is cheap. It is quick."), "must be one sentence"),
            (KO_SK, KO_FR, lambda f: f.update(title="결론: " + KO_SK["conclusion"]["text"]), "repeats the conclusion"),
            (sk, frag, lambda f: f.update(title="<the subject in a few words, not the conclusion>"), "placeholder"),
            (sk, frag, lambda f: f.pop("ask"), "ask is missing"),
            (sk, frag, lambda f: f["groups"].pop("How to run it"), "groups['How to run it'] is missing"),
            (sk, frag, lambda f: f["groups"].update({"Next steps": {"takeaway": "One more."}}), "not a group title"),
            (sk, frag, lambda f: f["evaluation"].pop("in"), "exactly one of in"),
            (sk, frag, lambda f: f["evaluation"].update(after="Where we are"), "exactly one of in"),
            (sk, frag, lambda f: (f["evaluation"].pop("in"), f["evaluation"].update(after="Where we are")), "would repeat the group"),
            (plan, pfrag, lambda f: f["groups"]["Count cost and result by 30 June"]["steps"].append(1), "already shown"),
            (plan, pfrag, lambda f: f["groups"]["Count cost and result by 30 June"]["steps"].append(14), "is not a step"),
            (plan, pfrag, lambda f: f.pop("method"), "method must be"),
            (plan, pfrag, lambda f: f["groups"]["Count cost and result by 30 June"]["steps"].append(0), "every step of the skeleton is shown"),
            (plan, pfrag, lambda f: f.update(unverified=[{"label": "a", "items": [0, 1]}, {"label": "b", "items": [2]}]), "leave out item(s) [3]"),
            (sk, frag, lambda f: f.update(risks=[{"label": "a", "items": [0]}, {"label": "b", "items": [0]}]), "already in part 0")):
        problem = refusal(s, f, change, words)
        c.expect(not problem, problem)
    # a closing list of more than 5 goes under labels; until it does, it is named with every other problem at once
    many = json.loads(json.dumps(plan))
    many["unverified"] += ["The FAQ page has not been read by support.", "The launch email has not been tested in the student mail app."]
    found = lt_doc.problems(many, {**pfrag, "title": "<the subject>"})
    c.expect(any("unverified holds 6 items" in p for p in found) and any("placeholder" in p for p in found),
             f"a long unverified list and a fragments problem are not named together: {found}")
    split = {**pfrag, "unverified": [{"label": "Assumptions", "items": [0, 3]}, {"label": "Not in writing or not checked", "items": [1, 2, 4, 5]}]}
    text = lt_doc.assemble(many, split)
    c.expect(lt.check_doc(text, many) == [] and "**Unverified: Assumptions**" in text and "**Unverified: Not in writing or not checked**" in text,
             f"the unverified list is not laid out under its labels: {text[-700:]!r}")
    broken = json.loads(json.dumps(sk))
    broken["groups"][0]["items"][0].pop("source")
    c.expect(any("S8" in p for p in lt_doc.problems(broken, frag)), "a skeleton that fails its own check was laid out")

    # a skeleton the S rules pass can still lack what the layout prints: refused, never a traceback (code review, 2026-12-03)
    def crash(s, f) -> str:
        try:
            lt_doc.assemble(s, f)
        except lt_doc.Unusable:
            pass
        except Exception as e:
            return f"{type(e).__name__}: {e}"
        return ""
    for n, change in enumerate((
            lambda s: s["criteria"][0].pop("name"), lambda s: s["criteria"][0].update(name=None), lambda s: s["criteria"][0].update(name=""),
            lambda s: s["options"][1].pop("name"), lambda s: s["options"][1].update(id=None),
            lambda s: s["groups"][0]["items"][0].pop("text"), lambda s: s["groups"][0]["items"][0].update(text=None),
            lambda s: s["matrix"]["a"].update(c1=None), lambda s: s["matrix"]["a"].update(zz="x"), lambda s: s["matrix"].update(zz={"c1": "x"}),
            lambda s: s["matrix"].update(a=None), lambda s: (s.update(form="parallel"), s.pop("criteria")),
            lambda s: s.update(method="x"), lambda s: s.update(method=[{"who": "a"}]), lambda s: s.update(risks="x"),
            lambda s: s.update(risks=[None]), lambda s: s.update(shared_context=[1]), lambda s: s.update(if_not=5),
            lambda s: s["questions"][0].update(text=None), lambda s: s.update(groups="x"), lambda s: s["groups"].append(5),
            lambda s: s.update(conclusion=None), lambda s: s.update(matrix=[]))):
        s = json.loads(json.dumps(sk))
        change(s)
        problem = crash(s, frag)
        c.expect(not problem, f"skeleton change {n} gives a traceback instead of a refusal: {problem}")
    c.expect(not crash(sk, None) and not crash(sk, []) and not crash("x", frag), "a fragments file or a skeleton of the wrong type gives a traceback")
    ebike = json.loads((ROOT / "examples/market-analysis/ebike-service.logic.json").read_text(encoding="utf-8"))
    efrag = json.loads((FIXTURES / "assemble" / "ebike-service.fragments.json").read_text(encoding="utf-8"))
    ebike["options"] = [{"id": "a", "name": "Add it"}, {"id": "b", "name": "Wait a year"}]
    ebike["matrix"] = {o: {f"k{i}": f"Cell {o}{i}" for i in range(6)} for o in ("a", "b")}
    efrag["evaluation"] = {"after": ebike["groups"][0]["title"], "takeaway": "Adding it wins on each criterion.", "change_condition": "No parts."}
    c.expect(any("a matrix needs the options and the criteria" in p for p in lt_doc.problems(ebike, efrag)),
             "a matrix with no criteria was laid out, or crashed")
    ebike["criteria"] = [{"id": f"k{i}", "name": f"Criterion {i}", "why": f"Reason {i}"} for i in range(6)]
    c.expect(any("6 criteria" in p for p in lt_doc.problems(ebike, efrag)), "a list of 6 criteria was laid out (D7)")
    twice = json.loads(json.dumps(sk))
    twice["groups"][2]["title"] = "Criteria and evaluation."
    c.expect(any("the same title" in p for p in lt_doc.problems(twice, frag)), "two groups with the same title were laid out")
    c.expect(any("same as the group title" in p for p in lt_doc.problems(sk, {**frag, "title": "Where we are"})),
             "a document title equal to a group title was laid out")
    c.expect(lt_doc.problems(sk, {**frag, "title": "Billing"}) == [], "a title that names the subject was refused as a repeat of the conclusion")
    abbrev = json.loads(json.dumps(frag))
    abbrev["groups"]["How to run it"]["takeaway"] = "The U.S. office adds the clause, e.g. by 4 January, vs. the old template."
    c.expect(lt_doc.problems(sk, abbrev) == [], f"an abbreviation was read as the end of a sentence: {lt_doc.problems(sk, abbrev)}")
    missteps = json.loads(json.dumps(plan))
    missteps["groups"][3]["title"] = "Missteps so far"
    mfrag = json.loads(json.dumps(pfrag))
    mfrag["groups"]["Missteps so far"] = mfrag["groups"].pop("Count cost and result by 30 June")
    c.expect(not any("would repeat" in p for p in lt_doc.problems(missteps, mfrag)), "the heading Steps was read as a repeat of 'Missteps so far'")
    # line breaks inside skeleton text become spaces; a fragment holding one is refused
    lines = json.loads(json.dumps(sk))
    lines["groups"][0]["items"][0]["source"] = "receivables report,\r\n30 November"
    lines["groups"][1]["title"] = "Criteria and\nevaluation"
    lfrag = json.loads(json.dumps(frag))
    lfrag["groups"]["Criteria and\nevaluation"] = lfrag["groups"].pop("Criteria and evaluation")
    lfrag["evaluation"]["in"] = "Criteria and\nevaluation"
    text = lt_doc.assemble(lines, lfrag)
    c.expect("\r" not in text and "## Criteria and evaluation\n" in text and lt.check_doc(text, lines) == [],
             f"a line break in the skeleton reached the document: {lt.check_doc(text, lines)}")
    c.expect(any("must be one sentence" in p for p in lt_doc.problems(sk, {**frag, "groups": {**frag["groups"], "How to run it": {"takeaway": "a\rb"}}})),
             "a takeaway holding a carriage return was laid out")

    # standalone: no engine, no job
    t = c.new()
    (t / "b.logic.json").write_text(json.dumps(sk), encoding="utf-8")
    (t / "b.fragments.json").write_text(json.dumps(frag), encoding="utf-8")
    code, out = call(t / "b.logic.json", t / "b.fragments.json", main=lt_doc.main)
    c.expect(code == 0 and out == lt_doc.assemble(sk, frag), f"lt_doc.py does not print the document on its own: exit {code} {out[-200:]}")
    run = subprocess.run([sys.executable, str(ROOT / "tools" / "lt_doc.py"), str(t / "b.logic.json"), str(t / "b.fragments.json")],
                         capture_output=True)
    c.expect(run.returncode == 0 and run.stdout == lt_doc.assemble(sk, frag).encode("utf-8"),
             f"lt_doc.py run as a program does not print the document's bytes (CRLF on Windows?): exit {run.returncode}")
    code, out = call("--template", t / "b.logic.json", main=lt_doc.main)
    tpl = json.loads(out) if code == 0 else {}
    c.expect(set(tpl.get("groups", {})) == {g["title"] for g in sk["groups"]} and tpl["evaluation"].get("in") == "Criteria and evaluation"
             and len(tpl["groups"]["Where we are"].get("parts", [])) == 2,
             f"the template does not name every group, place the evaluation in its group, or split the group of 6 facts: {out[:400]}")
    (t / "t.fragments.json").write_text(out, encoding="utf-8")
    code, out = call(t / "b.logic.json", t / "t.fragments.json", main=lt_doc.main)
    c.expect(code == 1 and "placeholder" in out, f"a template left as it is was laid out: exit {code} {out[-200:]}")


def assemble_writes_the_draft(c: Case) -> None:
    """assemble writes the document of a markdown job and runs check; it does not overwrite a hand edit; a finding is
    dealt with in the skeleton or the fragments file; the stamp claims assembled only when assembling again gives the
    stamped text."""
    t = c.new()
    sk = json.loads((ROOT / "examples/decision/billing-model.logic.json").read_text(encoding="utf-8"))
    sk.pop("stamp")
    frag = json.loads((FIXTURES / "assemble" / "billing-model.fragments.json").read_text(encoding="utf-8"))
    d = t / "billing.md"
    begin(d, purpose=sk["purpose"])
    code, out = call("assemble", d)
    c.expect(code == 1 and "is not accepted in stage intake" in out, f"assemble ran in intake: exit {code} {out.strip()[-200:]}")
    answer_all(d)
    call("check", d)
    write_skeleton(d, sk)
    call("check", d)
    out = call("next", d)[1]
    c.expect(job_of(d)["stage"] == "draft" and f"assemble {ls.sh(d)}" in out and "billing.fragments.json" in out
             and '"Where we are"' in out and '"in": "Criteria and evaluation"' in out and f"B. Write {ls.sh(d)} from" in out,
             f"the draft stage does not offer assemble with a template of the skeleton's groups: {out[:600]}")
    code, out = call("assemble", d)
    c.expect(code == 1 and "No fragments file" in out and not ls.has_text(d), f"assemble ran without a fragments file: {out.strip()[-200:]}")
    kept = d.with_suffix(".logic.json").read_text(encoding="utf-8")
    d.with_suffix(".logic.json").write_text("{", encoding="utf-8")
    code, out = call("next", d)
    c.expect(code == 0 and "needs a readable skeleton" in out, f"next in the draft stage fails on an unreadable skeleton: exit {code} {out.strip()[-200:]}")
    d.with_suffix(".logic.json").write_text(kept, encoding="utf-8")
    ls.fragments_of(d).write_text(json.dumps(frag), encoding="utf-8")
    code, out = call("assemble", d)
    first = d.read_bytes()
    c.expect(code == 0 and "PASS" in out and job_of(d)["stage"] == "review" and first == lt_doc.assemble(sk, frag).encode("utf-8")
             and job_of(d)["assembled"]["sha256"] == hashlib.sha256(first).hexdigest() and len(events(d, "assemble")) == 1,
             f"assemble did not write the laid-out text and move the job to review: exit {code} {out.strip()[-300:]}")
    # a hand edit is not overwritten
    d.write_bytes(first + b"\nA line written by hand.\n")
    code, out = call("assemble", d)
    c.expect(code == 1 and "did not write" in out and d.read_bytes().endswith(b"by hand.\n"), f"assemble overwrote a hand edit: {out.strip()[-200:]}")
    d.write_bytes(first)
    # a finding is dealt with in the fragments file, then the document is assembled again
    findings(d, {"rule": "gap", "quote": "one template change and two calls", "why": "the calls are not named", "fix": "name them"})
    code, out = call("review", d)
    nxt = call("next", d)[1]
    c.expect(code == 0 and "This document was assembled: deal with each finding in the skeleton or the fragments file" in nxt,
             f"the review stage of an assembled job does not say where to deal with a finding: {nxt[-500:]}")
    frag["groups"]["How to run it"]["takeaway"] = "The deposit needs a template clause by 4 January and a call to each late payer before 8 January."
    ls.fragments_of(d).write_text(json.dumps(frag), encoding="utf-8")
    code, out = call("assemble", d)
    c.expect(code == 0 and b"a call to each late payer" in d.read_bytes(), f"assemble in review did not rewrite the document: {out.strip()[-300:]}")
    code, out = call("stamp", d)
    s = stamp_of(d)
    c.expect(code == 0 and "assembled=true" in out and s.get("assembled") is True and s["reviewed"] == "before-edit"
             and call("verify", d)[0] == 0, f"the stamp of an assembled document does not claim it: exit {code} {out.strip()[-300:]}")
    # a hand edit after the stamp: check reopens, and the new stamp does not claim assembled
    d.write_bytes(d.read_bytes() + b"\nThe partners see this on 28 December.\n")
    c.expect(call("check", d)[0] == 1 and job_of(d)["stage"] == "review", "a hand edit after the stamp did not reopen the job")
    code, out = call("stamp", d)
    c.expect(code == 0 and "assembled" not in stamp_of(d) and "assembled=true" not in out,
             f"a hand-edited document was stamped as assembled: {out.strip()[-200:]}")
    code, out = call("assemble", d)
    c.expect(code == 1 and "did not write" in out, "assemble overwrote a stamped hand edit")
    # emptied, it is assembled again; in the stamped stage the new text voids the stamp and check reopens the job
    d.write_bytes(b"")
    code, out = call("assemble", d)
    c.expect(code == 1 and "The stamp is void" in out and job_of(d)["stage"] == "review" and ls.is_assembled(d, job_of(d)),
             f"assemble in the stamped stage did not write the text and reopen the job: exit {code} {out.strip()[-300:]}")
    code, out = call("stamp", d)
    c.expect(code == 0 and stamp_of(d).get("assembled") is True, f"the re-assembled document was not stamped as assembled: {out.strip()[-200:]}")
    # the claim is proven by assembling again: a fragments file changed after assemble leaves it out
    d.write_bytes(b"")
    call("check", d)
    call("assemble", d)
    frag["groups"]["Where we are"]["close"] = "The renewals decide how much cash arrives next quarter."
    ls.fragments_of(d).write_text(json.dumps(frag), encoding="utf-8")
    code, out = call("stamp", d)
    c.expect(code == 0 and "assembled" not in stamp_of(d), f"the stamp claimed assembled for text the fragments no longer give: {out.strip()[-200:]}")
    c.expect(log_line(t, "jobs assembled:") == "jobs assembled: 1 of 1 started"
             and log_line(t, "stamped as assembled:") == "stamped as assembled: 0 of 1 stamped",
             f"log does not count assembled jobs and stamps: {call('log', t)[1]}")
    # a document written by hand is stamped as before, whatever fragments file lies beside it (code review, 2026-12-03)
    h = t / "hand.md"
    to_review(h)
    ls.fragments_of(h).write_text("{not json", encoding="utf-8")
    findings(h)
    call("review", h)
    code, out = call("stamp", h)
    c.expect(code == 0 and "assembled" not in stamp_of(h), f"a hand-written document with a fragments file beside it was not stamped: {out.strip()[-300:]}")
    # a deck is not assembled here; a malformed record of the last assemble is refused
    deck = t / "deck.md"
    call("start", "slides", deck)
    code, out = call("assemble", deck)
    c.expect(code == 1 and "slides job" in out and "build" in out, f"assemble ran on a slides job: {out.strip()[-200:]}")
    job = job_of(d)
    job["assembled"] = "yes"
    ls.save_job(d, job)
    code, out = call("next", d)
    c.expect(code == 2 and "assembled must be an object" in out, f"a malformed assembled record was read: exit {code} {out.strip()[-200:]}")


def examples_carry_engine_stamps(c: Case) -> None:
    loose_docs = sorted(p.name for p in (ROOT / "examples").glob("*.md") if p.name != "README.md")
    c.expect(not loose_docs, f"examples/ holds documents outside a task folder: {loose_docs}")
    readme = (ROOT / "examples" / "README.md").read_text(encoding="utf-8")
    for doc in sorted((ROOT / "examples").glob("*/*.md")):
        code, out = call("verify", doc)
        # F6 applies to every external stamp: one whose final shown copy no review read is a draft until a real review,
        # and the examples README must say so for that file.
        waits = (code == 1 and "no review read" in out and any(doc.name in l and "waits for a review of its final shown copy" in l
                                                                for l in readme.splitlines()))
        c.expect(code == 0 or waits, f"example {doc.relative_to(ROOT).as_posix()} has no valid engine stamp: {out.strip()[-160:]}")
        # The deck file of an external example is not shipped: its builder must make the very file the deck check recorded
        # against the current stamp. A record from an earlier stamp stays in the job, but that text is gone, so it cannot
        # be rebuilt; verify ignores it too.
        sk = doc.with_suffix(".logic.json")
        skel = json.loads(sk.read_text(encoding="utf-8")) if sk.is_file() else {}
        stamp = (skel.get("stamp") or {}).get("sha256")
        recs = [r for r in (ls.deck_records(job_of(doc)).values() if doc.with_suffix(".job.json").is_file() else [])
                if r.get("stamp") == stamp]
        c.expect(not (code == 0 and skel.get("exposure") == "external") or recs,
                 f"example {doc.name}: an external deck stamped without a deck check against its current stamp")
        for rec in recs:
            built = c.new() / rec["file"]
            run = subprocess.run([sys.executable, str(ROOT / "tools" / "lt_pptx.py"), str(doc), str(built)],
                                 capture_output=True, text=True)
            got = hashlib.sha256(built.read_bytes()).hexdigest() if built.is_file() else run.stderr.strip()[-160:]
            c.expect(rec.get("ok") is True and got == rec.get("sha256"),
                     f"example {doc.name}: the rebuilt deck file is not the one the deck check passed: {got} vs {rec}")


def docs_match_the_code(c: Case) -> None:
    """The docs and the generated skills are what an agent acts on, so a command, a form or an install step they name
    must be one the code accepts."""
    for task, spec in ls.specs().items():
        sentence = re.search(r"and uses (.*?)\.$", gen_skills.render(spec, Path(spec["guide"]).read_text(encoding="utf-8")), re.M)
        named = re.findall(r"`([^`]+)`", sentence.group(0)) if sentence else []
        c.expect(named and set(named) <= lt.FORMS, f"the {task} skill names the form(s) {named}; the skeleton accepts only {sorted(lt.FORMS)}")

    help_text = call("--help")[1]
    commands = set(re.search(r"\{([a-z,\-]+)\}", help_text).group(1).split(","))
    docs = {p: p.read_text(encoding="utf-8") for p in [ROOT / "README.md", ROOT / "README.ko.md", ROOT / "CONTRIBUTING.md",
                                                       *ROOT.glob("docs/*.md"), *ROOT.glob("skills/*/SKILL.md")]}
    for p, text in docs.items():
        for word in re.findall(r"(?:logicstack\.py|`ENGINE) ([a-z-]+)", text):
            c.expect(word in commands, f"{p.relative_to(ROOT).as_posix()} names an engine command that does not exist: {word}")
    for cmd in sorted(commands):
        for name in ("README.md", "README.ko.md"):
            c.expect(f"logicstack.py {cmd}" in docs[ROOT / name], f"{name} does not list the engine command {cmd}")
        c.expect(f"`ENGINE {cmd}" in docs[ROOT / "skills/logic-gate/SKILL.md"], f"logic-gate does not mention the engine command {cmd}")

    # Every skill finds the engine two folders above itself, so an install that copies skills/ alone loses it.
    for name, copy in (("README.md", "copy"), ("README.ko.md", "복사")):
        lines = [l for l in docs[ROOT / name].splitlines() if l.startswith("Grok Build")]
        c.expect(lines and all(copy not in l and "tools/" in l for l in lines),
                 f"{name} tells Grok Build users to copy the skills away from tools/ and specs/: {lines}")
    c.expect(chr(0x2014) not in docs[ROOT / "README.ko.md"], "README.ko.md holds an em dash")

    # The purpose: the reviewer looks for it, the router and every task skill start with it, and the docs state the limit.
    brief = (ROOT / "agents/logic-adversary.md").read_text(encoding="utf-8")
    c.expect("| `purpose` |" in brief, "the reviewer brief has no purpose failure to look for")
    # R-8: on a deck for people outside the reviewer reports shown copy that is broken; the ban on wording comments covers
    # the hidden layer and other tasks only
    # R-9: the slides guide and PROCESS.md say plainly what the code catches, what only the reviewer catches and what nobody
    # catches, for each of the five faults; the purpose step of a deck says its end state must not need the deck to ask
    for name in ("specs/slides/guide.md", "docs/PROCESS.md"):
        text = (ROOT / name).read_text(encoding="utf-8")
        c.expect(all(w in text for w in ("What the code catches", "What only the reviewer catches", "What nobody catches"))
                 and all(w in text for w in ("cover", "polite", "source deck", "plain text", "explain")),
                 f"{name} does not say, for each fault, what the code catches, what only the reviewer catches and what nobody catches")
    # F-1: the reviewer brief states the quote length the code applies, and the whole-shown-line exception
    floor = getattr(lt, "QUOTE_MIN", None)
    rule_line = next((l for l in brief.splitlines() if l.startswith("- `quote`")), "")
    c.expect(floor and f"at least {floor} letters or digits" in rule_line and "one whole shown line" in rule_line,
             f"the reviewer brief's quote rule is not the one the code applies (at least {floor}, or one whole shown line): {rule_line!r}")
    # F-4: E4 has no list of spoken polite forms; a shown line that ends in one (해요체) is the reviewer's wordy finding, and
    # both tables say so for the polite-endings fault
    wordy = next((l for l in brief.splitlines() if l.startswith("| `wordy` |")), "")
    c.expect("해요체" in wordy, f"the reviewer brief does not make a shown line in a spoken polite form (해요체) a wordy finding: {wordy!r}")
    for name in ("specs/slides/guide.md", "docs/PROCESS.md"):
        row = next((l for l in (ROOT / name).read_text(encoding="utf-8").splitlines() if l.lower().startswith("| written polite")), "")
        c.expect("해요체" in row and "`wordy`" in row, f"{name}: the polite-endings row does not say the reviewer catches a 해요체 line as wordy: {row!r}")
    k = c.new() / "purpose-deck.md"
    call("start", "slides", k)
    out = call("next", k)[1]
    c.expect("must not need the deck to state" in out, f"the purpose step of a deck does not say its end state must not need the deck to state the ask: {out[:900]!r}")
    # F-6: before the person answered exposure the note, and the line after the registered proposal, say when they apply
    register(k)
    out = call("next", k)[1]
    c.expect("If people outside your organisation will see this deck" in out and "If people outside will see it and this end state" in out
             and "\nIf this end state" not in out, f"the purpose step of a deck whose exposure is not answered speaks as if it were external: {out[:1200]!r}")
    # F-6: an internal deck may state its ask, so its purpose step (here after a new proposal sent it back to intake) has no note
    i = c.new() / "purpose-internal.md"
    slides_intake(i, exposure="Internal")
    register(i, why="the team must pick one of two launch dates this week")
    out = call("next", i)[1]
    c.expect("PURPOSE FIRST" in out and "own ask" not in out and "must not need the deck" not in out,
             f"the purpose step of an internal deck carries the note for a deck for people outside: {out[:900]!r}")
    # F-6: the docs state the round limit as it is, and the review task does not say "two paths only" while it names more
    gate_skill = docs[ROOT / "skills/logic-gate/SKILL.md"]
    c.expect("refuses a third." not in gate_skill and "a fourth for a deck for people outside" in gate_skill
             and "two-round limit" not in docs[ROOT / "docs/PROCESS.md"] and "two-round limit" not in Path(ls.__file__).read_text(encoding="utf-8"),
             "the docs still state a two-round limit, or that the engine refuses a third round, for a deck that gets three")
    for name in ("skills/logic-gate/SKILL.md", "docs/PROCESS.md"):
        c.expect("and the skeleton path, and nothing else" not in docs[ROOT / name] and "skeleton and nothing else:" not in docs[ROOT / name],
                 f"{name} says the reviewer gets the two paths and nothing else, while the external review task names more")
    # F-6: the who-catches tables say that no reviewer reads the slide file and name the file fields deck does not read
    for name in ("specs/slides/guide.md", "docs/PROCESS.md"):
        row = next((l for l in (ROOT / name).read_text(encoding="utf-8").splitlines() if l.lower().startswith("| words only the slide file")), "")
        cells = row.split("|")
        c.expect(len(cells) == 6 and "no reviewer reads the slide file" in cells[3]
                 and all(w in cells[4] for w in ("paraphrase", "title", "alt text", "category", "hyperlink tooltips", "shape names", "file name")),
                 f"{name}: the who-catches table does not say that no reviewer reads the slide file, or does not list the fields deck does not read: {row!r}")
    style = next((l for l in brief.splitlines() if l.startswith("- No style")), "")
    c.expect("| `broken` |" in brief and "| `unsourced` |" in brief and "shown copy" in style and "hidden layer" in style,
             f"the reviewer brief has no broken rule, or its ban on wording comments still covers the shown copy: {style!r}")
    router = docs[ROOT / "skills/logic-mode/SKILL.md"]
    c.expect("confirming the purpose with the person through a card" in router and "nothing is written before that" in router,
             "logic-mode does not say that work starts by confirming the purpose through a card")
    for task, spec in ls.specs().items():
        c.expect("`ENGINE purpose <doc>`" in docs[ROOT / "skills" / spec["skill"] / "SKILL.md"], f"the {task} skill does not start with the purpose")
    for name, words in (("README.md", "person channel"), ("README.ko.md", "사람 채널"),
                        ("docs/harness.md", "person channel"), ("docs/PROCESS.md", "person channel")):
        c.expect(words in docs[ROOT / name], f"{name} does not say that purpose confirmation needs a person channel")

    # The write hooks are registered for these tools only; the docs must not promise more.
    matchers = {h.get("matcher") for ev in json.loads((ROOT / "hooks/hooks.json").read_text(encoding="utf-8"))["hooks"].values() for h in ev}
    c.expect("Write|Edit|MultiEdit" in matchers, f"hooks.json matchers changed: {matchers}; update this test and the docs")
    c.expect("AskUserQuestion|AskQuestion" in matchers or "AskUserQuestion" in matchers,
             f"hooks.json has no AskUserQuestion / AskQuestion matcher: {matchers}")
    process = docs[ROOT / "docs/PROCESS.md"]
    for row in ("| before a write |", "| right after a write |"):
        line = next((l for l in process.splitlines() if l.startswith(row)), "")
        c.expect("other tool" in line.rsplit("|", 2)[-2], f"PROCESS.md row {row!r} does not say that a write by another tool skips the hook")


def truth(proven: set | None = None) -> list[str]:
    """The stamp says only what the program can prove, and only the engine writes a stamp that counts as done.
    Each section runs on its own, so a crash in one is reported and does not hide the others. A section that proves a
    rule fires takes the set of proven rules as its second argument."""
    bad: list[str] = []
    proven = set() if proven is None else proven
    for section in (findings_live_in_the_job, review_reads_a_known_text, a_repeated_review_is_refused, claims_are_inside_the_hash, only_an_engine_stamp_is_done,
                    rounds_hold_across_restarts, malformed_input_is_refused, log_counts_each_job_once, printed_commands_survive_a_space,
                    old_stamps_migrate_once, job_file_agrees_with_the_log, purpose_comes_first, a_new_purpose_needs_a_new_review,
                    misnamed_purpose_card_is_named, purpose_first_without_a_skeleton, stamp_without_a_job_needs_the_card,
                    exposure_is_the_persons, card_reaches_one_of_two_decks, old_slides_stamps_still_verify, external_deck_has_two_layers,
                    a_slide_shows_one_table, build_assembles_the_stamped_deck, short_shown_lines_are_quoted, a_later_round_checks_changed_slides, exposed_needs_the_persons_card, added_slide_needs_the_card, shown_copy_is_reviewed, examples_carry_engine_stamps,
                    assemble_lays_out_the_skeleton, assemble_writes_the_draft, docs_match_the_code):
        try:
            section(Case(bad), proven) if section.__code__.co_argcount == 2 else section(Case(bad))
        except Exception as e:
            bad.append(f"{section.__name__} crashed: {type(e).__name__}: {e}")
    return bad


if __name__ == "__main__":
    proven, bad = run()
    print(f"engine rules proven={sorted(proven)} failures={len(bad)}")
    for b in bad:
        print(" -", b)
    sys.exit(1 if bad else 0)
