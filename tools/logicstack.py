#!/usr/bin/env python3
"""logicstack engine: keeps the stage of each deliverable in a file and refuses a step whose earlier step has not passed.

A job is one document. Beside `report.md` live `report.job.json` (stage, intake answers, reviews),
`report.logic.json` (the reasoning skeleton) and `report.findings.json` (the last review).

  tasks                                          list the task specs
  start <task> <doc.md> [--adopt]                open a job. The document must not exist yet (--adopt records that it did)
  next <doc.md>                                  say what the current stage needs
  answer <doc.md> <id> --source S --value V      record one intake answer (S: user, document or assumed)
  check <doc.md>                                 run the current stage's gate. On pass, move to the next stage
  review <doc.md> [findings.json]                record an independent review of the text as it is now
  stamp <doc.md>                                 stamp a reviewed document
  verify <doc.md>                                fail unless the stamp matches the current text
  drop <doc.md>                                  abandon a job. The files stay; the hooks stop asking for a stamp
  status [dir]                                   list the jobs under a folder and their stage
  log [dir]                                      count what the jobs under a folder did

Exit code 0 = pass, 1 = the gate or the stage refused, 2 = usage error or unreadable input.
Standard library only. The rules themselves live in lt_check.py.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import lt_check as lt  # noqa: E402

ROOT = HERE.parent
STAGES = ["intake", "skeleton", "draft", "review", "stamped"]
# command -> the stages that accept it. Every other pair is refused (tests/test_engine.py walks the whole table).
ACCEPTS = {
    "answer": {"intake", "skeleton", "draft", "review"},
    "check": set(STAGES),
    "review": {"review"},
    "stamp": {"review"},
}
MAX_REVIEWS = 2
NL = chr(10)
ME = "python " + str(Path(__file__).resolve()).replace("\\", "/")


class Refused(Exception):
    """The stage or a gate said no. The message tells the agent what to do next."""


def specs() -> dict[str, dict]:
    out = {}
    for f in sorted((ROOT / "specs").glob("*/spec.json")):
        spec = json.loads(f.read_text(encoding="utf-8"))
        spec["guide"] = (f.parent / "guide.md").as_posix()
        out[spec["task"]] = spec
    return out


def paths(doc: Path) -> tuple[Path, Path, Path]:
    return doc.with_suffix(".job.json"), doc.with_suffix(".logic.json"), doc.with_suffix(".findings.json")


def project_root(start: Path) -> Path:
    for d in [start, *start.parents]:
        if (d / ".logicstack.json").is_file() or (d / ".git").exists():
            return d
    return start


def record(doc: Path, event: str, **fields) -> None:
    root = project_root(doc.resolve().parent)
    log = root / ".logicstack" / "log.jsonl"
    log.parent.mkdir(exist_ok=True)
    try:
        name = doc.resolve().relative_to(root).as_posix()
    except ValueError:
        name = doc.name
    row = {"at": time.strftime("%Y-%m-%dT%H:%M:%S"), "job": name, "event": event, **fields}
    with log.open("a", encoding="utf-8") as f:
        f.write(json.dumps(row, ensure_ascii=False) + "\n")


def load_job(doc: Path) -> dict:
    job_path = paths(doc)[0]
    if not job_path.is_file():
        raise Refused(f"No job for {doc.name}. Open one first: {ME} start <task> {doc.as_posix()}  (tasks: {', '.join(specs())})")
    job = json.loads(job_path.read_text(encoding="utf-8"))
    if job["stage"] == "dropped":
        raise Refused(f"The job for {doc.name} was dropped. To work on it again, delete {job_path.name} and start a new job "
                      f"(add --adopt if the document has text).")
    return job


def write_json(path: Path, value, indent: int = 2) -> None:
    """Replace the file only after the new content is fully on disk, so a write that fails leaves the old file."""
    data = (json.dumps(value, ensure_ascii=False, indent=indent) + "\n").encode("utf-8")
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_bytes(data)
    os.replace(tmp, path)


def save_job(doc: Path, job: dict) -> None:
    write_json(paths(doc)[0], job)


def spec_of(job: dict) -> dict:
    return specs()[job["task"]]


def has_text(doc: Path) -> bool:
    return doc.is_file() and bool(doc.read_text(encoding="utf-8").strip())


def gate(doc: Path, job: dict) -> list[tuple[str, str]]:
    """The failures that keep the job in its current stage."""
    spec, stage = spec_of(job), job["stage"]
    _, sk_path, _ = paths(doc)
    if stage == "intake":
        return lt.check_inputs(spec, job["inputs"])
    if not sk_path.is_file():
        return [("G1", f"No skeleton file: {sk_path.name}. Write the skeleton before the prose.")]
    sk = json.loads(sk_path.read_text(encoding="utf-8"))
    fails = lt.check_inputs(spec, job["inputs"]) + lt.check_skeleton(sk) + lt.check_task(sk, spec)
    deck = spec.get("output") == "deck"
    if deck:
        fails += lt.check_slides(sk)
    if stage == "skeleton":
        if has_text(doc) and not job.get("adopted"):
            fails.append(("O1", f"{doc.name} already has text, but the skeleton has not passed. Move the text away, pass the skeleton, then write from it."))
        return fails
    if not has_text(doc):
        return fails + [("G1", f"{doc.name} is empty. Write it from the skeleton.")]
    text = doc.read_text(encoding="utf-8")
    return fails + lt.check_doc(text, sk) + (lt.check_storyline(text, sk) if deck else [])


def template(spec: dict) -> str:
    """A skeleton to fill in, shaped for the task, so the agent does not have to look the format up."""
    qtypes = spec["question_types"]
    sk: dict = {"questions": [{"text": "<the question, one sentence ending in ?>", "type": "|".join(qtypes)}],
                "expected_response": "|".join(spec["responses"]),
                "form": spec["form"] or "parallel|explain",
                "conclusion": {"text": "<the answer, one sentence, at most 240 characters>"}}
    if "whether" in qtypes:
        sk["conclusion"]["stance"] = "yes|no (only for a whether question)"
    if spec["form"] != "parallel":
        sk["conclusion"].update(choice="<option id (only for a which question)>", because=["<criterion id (explain form)>"])
        sk["options"] = [{"id": "a", "name": "<every option, including doing nothing>"}]
        sk["criteria"] = [{"id": "c1", "name": "<2 to 4 criteria>", "why": "<why this criterion matters here>"}]
        sk["matrix"] = {"a": {"c1": "<every option on every criterion>"}}
    sk["groups"] = [{"title": "<2 to 5 groups; each title becomes a heading>", "basis": "<what this split is based on>",
                     "items": [{"text": "<a fact>", "kind": "fact", "source": "<where it comes from>"},
                               {"text": "<a judgment>", "kind": "judgment", "criterion": "<what it rests on>"}]}]
    if "how" in qtypes:
        sk["method"] = [{"who": "<one owner>", "what": "<one action>", "by": "<date or observable event>"}]
    if spec.get("output") == "deck":
        sk["slides"] = [{"title": "<the point of the slide, as a sentence>", "proves": "<a group title, question or conclusion>",
                         "evidence": "<the one chart, table or few lines>", "source": "<needed when there is a number>"}]
    sk.update(risks=["<needed when the response is decide or act>"], if_not="<what happens if nothing is done>",
              unverified=["<what you could not check; [] when nothing>"],
              shared_context=["<conventions the reader already knows; optional>"])
    return json.dumps(sk, ensure_ascii=False, indent=1)


def open_findings(doc: Path) -> list[dict]:
    """A finding is closed when its quoted words are gone from the document, or when it carries resolved."""
    findings_path = paths(doc)[2]
    if not findings_path.is_file():
        return []
    kept, _ = lt.check_findings(json.loads(findings_path.read_text(encoding="utf-8")), doc.read_text(encoding="utf-8"))
    return [f for f in kept if not f.get("resolved")]


CLOSE = ("A finding closes when its quoted words are no longer in the document. If you dealt with it and the quoted words stay "
         "(you added text elsewhere, or the quote is the question itself), add 'resolved': '<what you changed, or why the finding is wrong>' to it.")


def list_open(found: list[dict]) -> list[str]:
    return [f"  open [{f.get('rule')}] {str(f.get('quote'))[:90]!r}" for f in found]


def guidance(doc: Path, job: dict) -> str:
    spec, stage = spec_of(job), job["stage"]
    d = doc.as_posix()
    job_path, sk_path, findings_path = paths(doc)
    head = f"STAGE {stage} ({STAGES.index(stage) + 1} of {len(STAGES)}) - task {spec['task']} - {doc.name}\n"
    thinking = ", ".join((ROOT / "skills" / s / "SKILL.md").as_posix() for s in spec.get("thinking", []))
    if stage == "intake":
        lines = [head, "Fill each input from the conversation and the documents first. Ask the person only for what is left,",
                 "in their language, in one message.",
                 "In Claude Code use AskUserQuestion: one question per open input, the header set to the input id, and 2 to 4 options that are",
                 "likely answers drawn from the context. The person can always choose Other and type their own. Without that tool,",
                 "ask in a numbered list and end your turn; the job waits in this stage.",
                 "If the person told you not to ask, or cannot be asked, record your best guess as assumed. It is reported as unverified.", ""]
        for item in spec["inputs"]:
            got = job["inputs"].get(item["id"])
            mark = f"answered ({got['source']})" if got else "OPEN"
            lines.append(f"  [{item['id']}] {mark}: {item['ask']}  Why: {item['why']}")
        lines += ["", f"Record each one: {ME} answer {d} <id> --source user|document|assumed --value \"...\"", f"Then: {ME} check {d}"]
        return "\n".join(lines)
    if stage == "skeleton":
        return "\n".join([head, f"Write the reasoning skeleton to {sk_path.as_posix()}. Write no prose yet: {doc.name} must stay empty until this passes.",
                          "Fill this in. Where a value shows choices (a|b), pick one. Leave out the keys marked 'only for' a case that is not yours.",
                          ("This task uses the explain form: options, criteria and matrix are required." if spec["form"] == "explain" else
                           "This task uses the parallel form: there are no options, criteria or matrix." if spec["form"] == "parallel" else
                           "Form: use explain (options, criteria, matrix) for a which question or whenever you compare options; otherwise parallel, "
                           "and leave out options, criteria, matrix, choice and because."),
                          "An item is a fact with a source, a judgment with a criterion, or an unknown with find (how it could be found out).",
                          template(spec),
                          f"Read the task guide: {spec['guide']}",
                          (f"Background, only if you need it: {thinking}" if thinking else ""),
                          f"Then: {ME} check {d}"])
    if stage == "draft":
        return "\n".join([head, f"Write {d} from the skeleton.",
                          "- Copy conclusion.text word for word into the first 12 non-empty lines.",
                          "- Every group title appears in a heading. Other headings from the guide's shape are allowed around them.",
                          "- A takeaway line ('Takeaway: ...') sits within three lines above each table or code block.",
                          "- A sentence that claims a change carries a number. No flat list has more than 5 items.",
                          "If you later change the conclusion or a group title, change the skeleton and the document together.",
                          "In Claude Code a hook reruns these rules after every write. While you are mid-edit, finish the edit, then run check.",
                          f"Shape and common failures: {spec['guide']}", f"Then: {ME} check {d}"])
    if stage == "review":
        reviews = job["reviews"]
        lines = [head]
        if not reviews:
            lines += ["Get an independent review. Spawn the logic-adversary agent (" + (ROOT / "agents/logic-adversary.md").as_posix() + ")",
                      f"(agent type logicstack:logic-adversary in Claude Code) and give it two paths only: {doc.resolve().as_posix()}",
                      f"and {sk_path.resolve().as_posix()}. Do not review your own text.",
                      f"Save its JSON array as {findings_path.as_posix()}", f"Then: {ME} review {d}"]
        else:
            found = open_findings(doc)
            current = reviews[-1]["doc"] == lt.fingerprint(doc)
            lines += [f"Reviews so far: {len(reviews)}. Open findings: {len(found)}. The last review read " + ("this text." if current else "an earlier text."),
                      *list_open(found), "Deal with each finding in the document. " + CLOSE,
                      f"Then stamp: {ME} stamp {d}",
                      "The stamp records reviewed: before-edit when you edited after the review. That is the normal case: report it as it is.",
                      "Do not start another review on your own. One more round is accepted (two in total) only when the person asked",
                      "for a review of the final text; a third is refused."]
        return "\n".join(lines)
    return "\n".join([head, "Stamped. Report which gates ran, the stamp's reviewed value, and the assumed inputs.",
                      f"Any edit voids the stamp. After an edit run: {ME} check {d}"])


def cmd_start(a) -> int:
    doc = Path(a.doc)
    all_specs = specs()
    if a.task not in all_specs:
        raise Refused(f"Unknown task {a.task!r}. Tasks: {', '.join(all_specs)}")
    job_path = paths(doc)[0]
    if job_path.is_file():
        raise Refused(f"{job_path.name} already exists. Continue it: {ME} next {doc.as_posix()}")
    if has_text(doc) and not a.adopt:
        raise Refused(f"{doc.name} already has text. A job starts before the prose. To bring an existing document under the gate, "
                      f"add --adopt; the stamp will then record skeleton_first: false.")
    doc.parent.mkdir(parents=True, exist_ok=True)
    job = {"task": a.task, "stage": "intake", "adopted": bool(a.adopt), "inputs": {}, "reviews": []}
    save_job(doc, job)
    record(doc, "start", task=a.task, adopted=bool(a.adopt))
    print(guidance(doc, job))
    return 0


def cmd_next(a) -> int:
    doc = Path(a.doc)
    print(guidance(doc, load_job(doc)))
    return 0


def cmd_answer(a) -> int:
    doc = Path(a.doc)
    job = load_job(doc)
    refuse_unless(job, "answer", doc)
    ids = [i["id"] for i in spec_of(job)["inputs"]]
    if a.id not in ids:
        raise Refused(f"Task {job['task']!r} has no input {a.id!r}. Inputs: {', '.join(ids)}")
    if a.source not in lt.SOURCES or not a.value.strip():
        raise Refused(f"An answer needs a value and a source, one of {sorted(lt.SOURCES)}.")
    job["inputs"][a.id] = {"value": a.value.strip(), "source": a.source}
    save_job(doc, job)
    record(doc, "answer", id=a.id, source=a.source)
    left = [i for i in ids if i not in job["inputs"]]
    print(f"Recorded {a.id} ({a.source}). " + (f"Still open: {', '.join(left)}" if left else f"All inputs answered. Run: {ME} check {doc.as_posix()}"))
    return 0


def refuse_unless(job: dict, cmd: str, doc: Path) -> None:
    if job["stage"] not in ACCEPTS[cmd]:
        raise Refused(f"`{cmd}` is not accepted in stage {job['stage']} (accepted in: {', '.join(s for s in STAGES if s in ACCEPTS[cmd])}). "
                      f"See what this stage needs: {ME} next {doc.as_posix()}")


def cmd_check(a) -> int:
    doc = Path(a.doc)
    job = load_job(doc)
    _, sk_path, _ = paths(doc)
    if job["stage"] == "stamped":
        sk = json.loads(sk_path.read_text(encoding="utf-8")) if sk_path.is_file() else {}
        if (sk.get("stamp") or {}).get("sha256") == lt.digest(doc, sk_path):
            print("PASS (stamped)")
            return 0
        job["stage"] = "review"
        save_job(doc, job)
        record(doc, "reopen")
        print(f"The document or the skeleton changed after the stamp, so the stamp is void and the job is back in stage review. "
              f"When your edit is finished, stamp again: {ME} stamp {doc.as_posix()}")
        return 1
    fails = gate(doc, job)
    record(doc, "check", stage=job["stage"], ok=not fails, rules=sorted({r for r, _ in fails}))
    if fails:
        return lt.report(fails)
    if job["stage"] != "review":
        job["stage"] = STAGES[STAGES.index(job["stage"]) + 1]
        save_job(doc, job)
    print("PASS\n" + guidance(doc, job))
    return 0


def cmd_review(a) -> int:
    doc = Path(a.doc)
    job = load_job(doc)
    refuse_unless(job, "review", doc)
    if len(job["reviews"]) >= MAX_REVIEWS:
        lt.report([("F3", f"This job already had {MAX_REVIEWS} review rounds. Reviews of a text that keeps changing do not converge. "
                          f"Fix or resolve what is open and stamp: {ME} stamp {doc.as_posix()}")])
        return 1
    findings_path = Path(a.findings) if a.findings else paths(doc)[2]
    if not findings_path.is_file():
        raise Refused(f"No findings file: {findings_path.as_posix()}. Save the reviewer's JSON array there (an empty array is a valid review).")
    findings = json.loads(findings_path.read_text(encoding="utf-8"))
    if findings_path != paths(doc)[2]:
        write_json(paths(doc)[2], findings, indent=1)
    kept, dropped = lt.check_findings(findings, doc.read_text(encoding="utf-8"))
    job["reviews"].append({"doc": lt.fingerprint(doc), "kept": len(kept), "dropped": len(dropped)})
    save_job(doc, job)
    record(doc, "review", round=len(job["reviews"]), kept=len(kept), dropped=len(dropped))
    print(json.dumps({"round": len(job["reviews"]), "kept": kept, "dropped": len(dropped)}, ensure_ascii=False, indent=1))
    print(guidance(doc, job))
    return 0


def cmd_stamp(a) -> int:
    doc = Path(a.doc)
    job = load_job(doc)
    refuse_unless(job, "stamp", doc)
    _, sk_path, _ = paths(doc)
    fails = gate(doc, job)
    if not job["reviews"]:
        fails.append(("F1", f"No independent review is recorded. Run: {ME} next {doc.as_posix()}"))
    elif open_findings(doc):
        found = open_findings(doc)
        fails.append(("F1", f"{len(found)} review finding(s) are open." + NL + NL.join(list_open(found)) + NL + CLOSE))
    if fails:
        record(doc, "stamp", ok=False, rules=sorted({r for r, _ in fails}))
        return lt.report(fails)
    reviewed = "current" if job["reviews"][-1]["doc"] == lt.fingerprint(doc) else "before-edit"
    assumed = sorted(k for k, v in job["inputs"].items() if v["source"] == "assumed")
    sk = json.loads(sk_path.read_text(encoding="utf-8"))
    sk["stamp"] = {"sha256": lt.digest(doc, sk_path), "task": job["task"], "reviewed": reviewed, "review_rounds": len(job["reviews"]),
                   "skeleton_first": not job.get("adopted"), "assumed_inputs": assumed, "rules": len(lt.RULES)}
    write_json(sk_path, sk)
    job["stage"] = "stamped"
    save_job(doc, job)
    record(doc, "stamp", ok=True, reviewed=reviewed, rounds=len(job["reviews"]), assumed=len(assumed))
    print(f"PASS (stamp written) task={job['task']} reviewed={reviewed} review_rounds={len(job['reviews'])} "
          f"skeleton_first={not job.get('adopted')} assumed_inputs={assumed or 'none'}")
    print(f"The stamp is stored in {sk_path.name}. Any later edit to the document or the skeleton voids it.")
    return 0


def cmd_drop(a) -> int:
    doc = Path(a.doc)
    job = load_job(doc)
    was = job["stage"]
    job["stage"] = "dropped"
    save_job(doc, job)
    record(doc, "drop", stage=was)
    print(f"Dropped the job for {doc.name} (it was in stage {was}). The files stay. The document is a draft without a stamp.")
    return 0


def cmd_verify(a) -> int:
    return lt.main(["verify", a.doc])


def jobs_under(folder: Path) -> list[tuple[Path, dict]]:
    skip = {".git", "node_modules", ".venv", "venv", "dist", "build"}
    out = []
    for f in sorted(folder.rglob("*.job.json")):
        if not skip & set(f.relative_to(folder).parts):
            out.append((f, json.loads(f.read_text(encoding="utf-8"))))
    return out


def cmd_status(a) -> int:
    folder = Path(a.dir)
    found = jobs_under(folder)
    print(f"jobs={len(found)} under {folder.as_posix()}")
    for f, job in found:
        print(f"  {job['stage']:<9} {job['task']:<16} {f.relative_to(folder).as_posix()[:-len('.job.json')]}.md")
    return 0


def cmd_log(a) -> int:
    root = project_root(Path(a.dir).resolve())
    log = root / ".logicstack" / "log.jsonl"
    rows = [json.loads(l) for l in log.read_text(encoding="utf-8").splitlines() if l.strip()] if log.is_file() else []
    started = {r["job"] for r in rows if r["event"] == "start"}
    stamped = {r["job"] for r in rows if r["event"] == "stamp" and r.get("ok")}
    failed: dict[str, int] = {}
    for r in rows:
        if r["event"] == "check" and not r.get("ok"):
            for rule in r.get("rules", []):
                failed[rule] = failed.get(rule, 0) + 1
    answers = [r for r in rows if r["event"] == "answer"]
    by_source = {s: len([r for r in answers if r["source"] == s]) for s in sorted(lt.SOURCES)}
    print(f"log: {log.as_posix()} ({len(rows)} events)")
    print(f"jobs started: {len(started)}")
    print(f"jobs stamped: {len(stamped & started)} of {len(started)} started")
    dropped = {r["job"] for r in rows if r["event"] == "drop"}
    print(f"jobs dropped: {len(dropped & started)} of {len(started)} started")
    print(f"jobs still open: {len(started - stamped - dropped)} of {len(started)} started")
    print(f"intake answers: {len(answers)} (" + ", ".join(f"{k} {v}" for k, v in by_source.items()) + ")")
    print(f"reviews: {len([r for r in rows if r['event'] == 'review'])}")
    print("gate failures by rule: " + (", ".join(f"{k} {v}" for k, v in sorted(failed.items())) or "none"))
    print("Not in this log: requests that never opened a job. Count those from the conversation history.")
    return 0


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8")
        except Exception:
            pass
    ap = argparse.ArgumentParser(prog="logicstack")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("tasks")
    p = sub.add_parser("start"); p.add_argument("task"); p.add_argument("doc"); p.add_argument("--adopt", action="store_true")
    for name in ("next", "check", "stamp", "verify", "drop"):
        sub.add_parser(name).add_argument("doc")
    p = sub.add_parser("answer"); p.add_argument("doc"); p.add_argument("id")
    p.add_argument("--source", required=True); p.add_argument("--value", required=True)
    p = sub.add_parser("review"); p.add_argument("doc"); p.add_argument("findings", nargs="?")
    for name in ("status", "log"):
        sub.add_parser(name).add_argument("dir", nargs="?", default=".")
    a = ap.parse_args(argv)
    try:
        if a.cmd == "tasks":
            for task, spec in specs().items():
                print(f"{task:<16} {spec['description'].split('.')[0]}.")
            return 0
        return globals()["cmd_" + a.cmd](a)
    except Refused as e:
        print(f"REFUSED {e}", file=sys.stderr)
        return 1
    except (OSError, json.JSONDecodeError, KeyError) as e:
        print(f"logicstack: {type(e).__name__}: {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
