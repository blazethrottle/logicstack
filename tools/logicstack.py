#!/usr/bin/env python3
"""logicstack engine: keeps the stage of each deliverable in a file and refuses a step whose earlier step has not passed.

A job is one document. Beside `report.md` live `report.job.json` (stage, intake answers, reviews and the findings they kept),
`report.logic.json` (the reasoning skeleton, and the stamp) and `report.findings.json` (the reviewer's output, where the
author writes resolved reasons).

  tasks                                          list the task specs
  start <task> <doc.md> [--adopt]                open a job. The document must have no text yet (--adopt: it must have text)
  next <doc.md>                                  say what the current stage needs
  answer <doc.md> <id> --source S --value V      record one intake answer (S: user, document or assumed)
  check <doc.md>                                 run the current stage's gate. On pass, move to the next stage
  review <doc.md> [findings.json]                record an independent review of the text the review task was handed out for
  stamp <doc.md>                                 stamp a reviewed document
  verify <doc.md>                                fail unless an engine stamp matches the current text and its job is stamped
  migrate <doc.md>                               rewrite an old-format engine stamp that still matches into the current format
  drop <doc.md>                                  abandon a job and remove its stamp. The files stay; the hooks stop asking for a stamp
  status [dir]                                   list the jobs under a folder and their stage
  log [dir]                                      count what the jobs under a folder did

Exit code 0 = pass, 1 = the gate or the stage refused, 2 = usage error or unreadable input.
Standard library only. The rules themselves live in lt_check.py.
"""
from __future__ import annotations

import argparse
import functools
import hashlib
import json
import os
import shlex
import shutil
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
SKIP = {".git", ".claude", "node_modules", ".venv", "venv", "dist", "build"}


def sh(path) -> str:
    """One shell word, so that a printed command still runs when the path holds a space."""
    return shlex.quote(str(path).replace("\\", "/"))


def interpreter() -> str:
    """The Python that runs this file, as a command word: its short name when PATH finds the same program under it,
    else its full path. A fixed name fails where only python3 exists (macOS) or only python (Windows)."""
    for name in ("python3", "python"):
        found = shutil.which(name)
        try:
            if found and os.path.samefile(found, sys.executable):
                return name
        except OSError:
            continue
    return sh(sys.executable)


ME = interpreter() + " " + sh(Path(__file__).resolve())


class Refused(Exception):
    """The stage or a gate said no. The message tells the agent what to do next."""


@functools.lru_cache(maxsize=None)
def specs() -> dict[str, dict]:
    # Read once per process: the Stop hook checks every job of a project in one process, and each check asks for them.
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


def job_key(name: str) -> str:
    # normcase folds case where the file system does (Windows), so Plan.md and plan.md stay one job in the log.
    return os.path.normcase(name).replace("\\", "/")


def log_of(doc: Path) -> tuple[Path, str]:
    """The log that holds this document's events, and the document's name in it."""
    resolved = doc.resolve()
    root = project_root(resolved.parent)
    try:
        name = resolved.relative_to(root).as_posix()
    except ValueError:
        name = doc.name
    return root / ".logicstack" / "log.jsonl", job_key(name)


def record(doc: Path, event: str, **fields) -> None:
    log, name = log_of(doc)
    log.parent.mkdir(exist_ok=True)
    row = {"at": time.strftime("%Y-%m-%dT%H:%M:%S"), "job": name, "event": event, **fields}
    with log.open("a", encoding="utf-8") as f:
        f.write(json.dumps(row, ensure_ascii=False) + "\n")


def read_log(log: Path) -> list[dict]:
    """The events of a log. Read once per version of the file: the Stop hook verifies many documents in one process."""
    try:
        st = log.stat()
    except OSError:
        return []
    return _read_log(str(log), st.st_mtime_ns, st.st_size)


@functools.lru_cache(maxsize=16)
def _read_log(where: str, _mtime: int, _size: int) -> list[dict]:
    log = Path(where)
    if not log.is_file():
        return []
    rows = []
    for n, line in enumerate(lt.read_text(log, "event log").splitlines(), 1):
        if not line.strip():
            continue
        try:
            row = json.loads(line)
        except json.JSONDecodeError:
            row = None
        if not isinstance(row, dict) or not isinstance(row.get("job"), str) or not isinstance(row.get("event"), str):
            raise lt.BadInput(f"{log.as_posix()}: line {n} is not an event {{job, event, ...}}. The log is append-only: restore that line.")
        rows.append({**row, "job": job_key(row["job"])})
    return rows


def history(doc: Path) -> list[dict]:
    """Every logged event of this document, across all the jobs it has had."""
    log, name = log_of(doc)
    return [r for r in read_log(log) if r["job"] == name]


def review_rounds(doc: Path, job: dict) -> int:
    """Review rounds this document has had in any job. The log is append-only, so dropping, deleting or restarting a job
    does not reset the count; the job's own count covers a log that is not there (another clone, a shipped example)."""
    return max(len(job["reviews"]), sum(1 for r in history(doc) if r["event"] == "review"))


def findings_hash(found: list[dict]) -> str:
    """A short hash of the kept findings (rule and quote, not the resolved reasons added later). The review event logs it,
    so that editing the findings the job keeps no longer matches the log. It has no key: it raises the cost of a false
    stamp from one edited file to two, and does not make it impossible."""
    keys = sorted(finding_key(f) for f in found if isinstance(f, dict))
    return hashlib.sha256(json.dumps(keys, ensure_ascii=False).encode("utf-8")).hexdigest()[:16]


def since_last_start(doc: Path) -> list[dict] | None:
    """This document's events after its last start, or None when the log holds no start for it (no log, another clone,
    a job file written by hand): then there is nothing to compare the job file with."""
    rows = history(doc)
    starts = [i for i, r in enumerate(rows) if r["event"] == "start"]
    return rows[starts[-1] + 1:] if starts else None


def kept_count(review: dict) -> int | None:
    # A record from the previous engine stores the count; a current one stores the findings themselves.
    if "kept" in review:
        return review["kept"] if isinstance(review["kept"], int) else None
    return len(review["findings"]) if isinstance(review.get("findings"), list) else None


def log_disagrees(doc: Path, job: dict) -> str:
    """Why the job's review records do not match the reviews the log recorded for this document since its last start,
    or "" when they match or the log holds no start for the document."""
    events = since_last_start(doc)
    if events is None:
        return ""
    logged = [r for r in events if r["event"] == "review" and r.get("ok", True)]
    records = job["reviews"]
    head = f"The job file and the event log disagree for {doc.name}: "
    tail = " Something edited one of them. Drop the job and start again, or restore the file that was edited."
    if len(records) != len(logged):
        return head + f"the job holds {len(records)} review record(s), the log {len(logged)} review(s) since the job started." + tail
    for n, (rec, ev) in enumerate(zip(records, logged), 1):
        if kept_count(rec) != ev.get("kept"):
            return head + f"review {n} kept {ev.get('kept')} finding(s) in the log and {kept_count(rec)} in the job." + tail
        if isinstance(ev.get("findings"), str) and (not isinstance(rec.get("findings"), list) or findings_hash(rec["findings"]) != ev["findings"]):
            return head + f"the findings review {n} kept are not the ones the log recorded." + tail
    return ""


def job_problem(doc: Path, job: dict, sk: dict) -> str:
    """Why a stamped job does not back its stamp, or "": it needs a review and inputs that pass intake (unless the stamp
    was migrated from a job the previous engine ran), and it must agree with the log."""
    if not (sk.get("stamp") or {}).get("migrated"):
        if not job["reviews"]:
            return f"The stamp matches, but the job for {doc.name} records no review, so the stamp is not backed by one."
        if lt.check_inputs(spec_of(job), job["inputs"]):
            return f"The stamp matches, but the job for {doc.name} holds inputs that do not pass intake, so the stamp is not backed by them."
    return log_disagrees(doc, job)


def had_text(rows: list[dict]) -> bool:
    """Whether the log shows the document with text at some point."""
    return any(r.get("text") or r["event"] in ("review", "stamp", "reopen", "migrate") or (r["event"] == "start" and r.get("adopted"))
               for r in rows)


def job_shape(job) -> str | None:
    if not isinstance(job, dict):
        return "the job file must be a JSON object {...}"
    tasks = specs()
    if not isinstance(job.get("task"), str) or job["task"] not in tasks:
        return f"task must be one of {', '.join(tasks)}, not {job.get('task')!r}"
    if job.get("stage") not in STAGES + ["dropped"]:
        return f"stage must be one of {', '.join(STAGES + ['dropped'])}, not {job.get('stage')!r}"
    inputs = job.get("inputs")
    if not isinstance(inputs, dict) or not all(isinstance(v, dict) and isinstance(v.get("value"), str) and isinstance(v.get("source"), str)
                                               for v in inputs.values()):
        return "inputs must be an object {id: {value, source}} with text values"
    reviews = job.get("reviews")
    if not isinstance(reviews, list) or not all(isinstance(r, dict) for r in reviews):
        return "reviews must be a list of objects"
    for r in reviews:
        found = r.get("findings")
        if found is not None and (not isinstance(found, list) or not all(isinstance(f, dict) for f in found)):
            return "the findings of a review must be a list of objects"
    return None


def read_job(job_path: Path) -> dict:
    job = lt.read_json(job_path, "job file")
    problem = job_shape(job)
    if problem:
        raise lt.BadInput(f"{job_path.as_posix()}: {problem}.")
    return job


def load_job(doc: Path) -> dict:
    job_path = paths(doc)[0]
    if not job_path.is_file():
        raise Refused(f"No job for {doc.name}. Open one first: {ME} start <task> {sh(doc)}  (tasks: {', '.join(specs())})")
    job = read_job(job_path)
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
    return doc.is_file() and bool(lt.read_doc(doc).strip())


def content(doc: Path) -> str | None:
    """The digest of the document and the skeleton as a reviewer reads them, or None without a skeleton."""
    sk_path = paths(doc)[1]
    return lt.digest(doc, lt.load_skeleton(sk_path)) if sk_path.is_file() and doc.is_file() else None


def skeleton_first(job: dict) -> bool:
    return not job.get("adopted") and not job.get("text_before_skeleton")


def gate(doc: Path, job: dict) -> list[tuple[str, str]]:
    """The failures that keep the job in its current stage."""
    spec, stage = spec_of(job), job["stage"]
    _, sk_path, _ = paths(doc)
    if stage == "intake":
        return lt.check_inputs(spec, job["inputs"])
    if not sk_path.is_file():
        return [("G1", f"No skeleton file: {sk_path.name}. Write the skeleton before the prose.")]
    sk = lt.load_skeleton(sk_path)
    fails = lt.check_inputs(spec, job["inputs"]) + lt.check_skeleton(sk) + lt.check_task(sk, spec)
    deck = spec.get("output") == "deck"
    if deck:
        fails += lt.check_slides(sk)
    if stage == "skeleton":
        if has_text(doc) and not job.get("adopted"):
            fails.append(("O1", f"{doc.name} already has text, but the skeleton has not passed. Move the text away, pass the skeleton, "
                                f"then write from it. The stamp will record skeleton_first: false, because the text came first."))
        return fails
    if not has_text(doc):
        return fails + [("G1", f"{doc.name} is empty. Write it from the skeleton.")]
    text = lt.read_doc(doc)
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


def finding_key(f: dict) -> tuple[str, str]:
    return str(f.get("rule") or ""), lt.norm(str(f.get("quote") or ""))


def recorded_findings(doc: Path, job: dict) -> list[dict]:
    """Every finding a review round kept, once each. A later round does not close an earlier round's finding."""
    seen, out = set(), []
    for r in job["reviews"]:
        found = r.get("findings")
        if found is None:
            # A review recorded before the job kept its findings stored only counts; the findings file is all there is.
            f_path = paths(doc)[2]
            found = lt.check_findings(lt.load_findings(f_path), lt.read_doc(doc))[0] if f_path.is_file() else []
        for f in found:
            if finding_key(f) not in seen:
                seen.add(finding_key(f))
                out.append(f)
    return out


def take_reasons(doc: Path, job: dict) -> bool:
    """Copy each resolved reason from the findings file into the finding the job holds, so that a later round, which
    overwrites the file, does not lose it. True when the job changed."""
    f_path = paths(doc)[2]
    if not f_path.is_file():
        return False
    reasons = {finding_key(f): f["resolved"] for f in lt.load_findings(f_path) if lt.is_resolved(f)}
    changed = False
    for r in job["reviews"]:
        for f in r.get("findings") or []:
            reason = reasons.get(finding_key(f))
            if reason and f.get("resolved") != reason:
                f["resolved"] = reason
                changed = True
    return changed


def open_findings(doc: Path, job: dict) -> list[dict]:
    """A kept finding closes only when its quoted words are gone from the document or it carries a resolved reason.
    The kept findings live in the job, so deleting or emptying the findings file closes nothing."""
    body = lt.norm(lt.read_doc(doc)) if doc.is_file() else ""
    reasons = {finding_key(f) for f in lt.load_findings(paths(doc)[2]) if lt.is_resolved(f)} if paths(doc)[2].is_file() else set()
    return [f for f in recorded_findings(doc, job)
            if finding_key(f)[1] in body and not lt.is_resolved(f) and finding_key(f) not in reasons]


CLOSE = ("A finding closes when its quoted words are no longer in the document. If you dealt with it and the quoted words stay "
         "(you added text elsewhere, or the quote is the question itself), add 'resolved': '<what you changed, or why the finding is wrong>' "
         "to it in the findings file (add the finding back if the file no longer holds it). The reason must be "
         + lt.RESOLVED_HOW + ". Deleting a finding or the file closes nothing.")


def list_open(found: list[dict]) -> list[str]:
    return [f"  open [{f.get('rule')}] {str(f.get('quote'))[:90]!r}" for f in found]


def hand_out(doc: Path, job: dict) -> None:
    """Record the text the review task is handed out for, so that review refuses findings about any other text."""
    if job["stage"] != "review" or review_rounds(doc, job) >= MAX_REVIEWS:
        return
    target = content(doc)
    if target and job.get("review_target") != target:
        job["review_target"] = target
        save_job(doc, job)


def guidance(doc: Path, job: dict) -> str:
    spec, stage = spec_of(job), job["stage"]
    d = sh(doc)
    job_path, sk_path, findings_path = paths(doc)
    head = f"STAGE {stage} ({STAGES.index(stage) + 1} of {len(STAGES)}) - task {spec['task']} - {doc.name}\n"
    thinking = ", ".join(sh(ROOT / "skills" / s / "SKILL.md") for s in spec.get("thinking", []))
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
        lines += ["", f"Record each one: {ME} answer {d} <id> --source user|document|assumed --value=\"...\"", f"Then: {ME} check {d}"]
        return "\n".join(lines)
    if stage == "skeleton":
        return "\n".join([head, f"Write the reasoning skeleton to {sh(sk_path)}. Write no prose yet: {doc.name} must stay empty until this passes.",
                          "Fill this in. Where a value shows choices (a|b), pick one. Leave out the keys marked 'only for' a case that is not yours.",
                          ("This task uses the explain form: options, criteria and matrix are required." if spec["form"] == "explain" else
                           "This task uses the parallel form: there are no options, criteria or matrix." if spec["form"] == "parallel" else
                           "Form: use explain (options, criteria, matrix) for a which question or whenever you compare options; otherwise parallel, "
                           "and leave out options, criteria, matrix, choice and because."),
                          "An item is a fact with a source, a judgment with a criterion, or an unknown with find (how it could be found out).",
                          template(spec),
                          f"Read the task guide: {sh(spec['guide'])}",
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
                          f"Shape and common failures: {sh(spec['guide'])}", f"Then: {ME} check {d}"])
    if stage == "review":
        reviews, rounds = job["reviews"], review_rounds(doc, job)
        lines = [head]
        task = [f"give it two paths only: {sh(doc.resolve())} and {sh(sk_path.resolve())}. Do not review your own text.",
                f"Save its JSON array as {sh(findings_path)}, then run: {ME} review {d}",
                "The review counts for the text it was handed out for. If you edit the document or the skeleton before you run review,",
                "the engine refuses the findings: get a fresh review of the current text, or re-run next."]
        if not reviews and rounds >= MAX_REVIEWS:
            lines += [f"This document already had {rounds} review rounds in earlier jobs (the log counts them across jobs), and a third is refused.",
                      "This job has no review of its own, so it cannot be stamped. Report the document as a draft and say why."]
        elif not reviews:
            lines += ["Get an independent review. Spawn the logic-adversary agent (" + sh(ROOT / "agents/logic-adversary.md") + ")",
                      "(agent type logicstack:logic-adversary in Claude Code) and " + task[0], *task[1:]]
        else:
            found = open_findings(doc, job)
            current = reviews[-1].get("target") == content(doc)
            lines += [f"Review rounds so far: {rounds}. Open findings: {len(found)}. The last review read "
                      + ("this text." if current else "an earlier text (the document or the skeleton changed since)."),
                      *list_open(found), "Deal with each finding in the document. " + CLOSE,
                      f"Then stamp: {ME} stamp {d}",
                      "The stamp records reviewed: before-edit when you edited after the review. That is the normal case: report it as it is."]
            if rounds < MAX_REVIEWS:
                lines += ["Do not start another review on your own. One more round is accepted (two in total) only when the person asked",
                          f"for a review of the final text. For it, first run {ME} next {d} so that the engine hands out the current text,",
                          "then spawn the reviewer again and " + task[0], *task[1:]]
            else:
                lines += [f"No further review round is accepted ({MAX_REVIEWS} in total)."]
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
        raise Refused(f"{job_path.name} already exists. Continue it: {ME} next {sh(doc)}")
    text = has_text(doc)
    if text and not a.adopt:
        raise Refused(f"{doc.name} already has text. A job starts before the prose. To bring an existing document under the gate, "
                      f"add --adopt; the stamp will then record skeleton_first: false.")
    if a.adopt and not text:
        raise Refused(f"--adopt brings a document that already has text under the gate, and {doc.name} has none. Start without --adopt.")
    earlier = history(doc)
    doc.parent.mkdir(parents=True, exist_ok=True)
    job = {"task": a.task, "stage": "intake", "adopted": bool(a.adopt), "inputs": {}, "reviews": []}
    notes = []
    if not a.adopt and had_text(earlier):
        job["text_before_skeleton"] = True
        notes.append(f"An earlier job for {doc.name} had text, so this job's stamp will record skeleton_first: false.")
    used = sum(1 for r in earlier if r["event"] == "review")
    if used:
        notes.append(f"Earlier jobs for {doc.name} used {min(used, MAX_REVIEWS)} of the {MAX_REVIEWS} review rounds; restarting does not reset them.")
    save_job(doc, job)
    record(doc, "start", task=a.task, adopted=bool(a.adopt), text=text)
    print("\n".join(notes + [guidance(doc, job)]))
    return 0


def cmd_next(a) -> int:
    doc = Path(a.doc)
    job = load_job(doc)
    if take_reasons(doc, job):
        save_job(doc, job)
    hand_out(doc, job)
    print(guidance(doc, job))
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
    try:
        a.value.encode("utf-8")
    except UnicodeEncodeError:
        raise lt.BadInput(f"The value for {a.id} holds characters that are not text (often a console that is not UTF-8). "
                          f"Pass it again as UTF-8.") from None
    job["inputs"][a.id] = {"value": a.value.strip(), "source": a.source}
    save_job(doc, job)
    record(doc, "answer", id=a.id, source=a.source)
    left = [i for i in ids if i not in job["inputs"]]
    print(f"Recorded {a.id} ({a.source}). " + (f"Still open: {', '.join(left)}" if left else f"All inputs answered. Run: {ME} check {sh(doc)}"))
    return 0


def refuse_unless(job: dict, cmd: str, doc: Path) -> None:
    if job["stage"] not in ACCEPTS[cmd]:
        raise Refused(f"`{cmd}` is not accepted in stage {job['stage']} (accepted in: {', '.join(s for s in STAGES if s in ACCEPTS[cmd])}). "
                      f"See what this stage needs: {ME} next {sh(doc)}")


def stamp_problem(doc: Path) -> tuple[str, str]:
    """The kind of stamp the document carries (lt_check.stamp_kind), and what to do when it is not a valid engine stamp."""
    job_path, sk_path, _ = paths(doc)
    if not sk_path.is_file():
        if not job_path.is_file():
            return "none", (f"No job and no stamp. Bring it under the engine: {ME} start <task> {sh(doc)}"
                            + (" --adopt" if has_text(doc) else "") + f"  (tasks: {', '.join(specs())})")
        return "none", f"No skeleton file: {sk_path.name}, so there is no stamp. Continue the job: {ME} next {sh(doc)}"
    kind = lt.stamp_kind(doc, lt.load_skeleton(sk_path))
    return kind, {
        "engine": "",
        "standalone": f"The stamp was written by lt_check stamp, not by the engine: no job, intake or review is recorded. "
                      f"To bring the document under the engine: {ME} start <task> {sh(doc)} --adopt",
        "old": f"The stamp is in an old format and was not written by the engine: no job, intake or review is recorded. "
               f"To bring the document under the engine: {ME} start <task> {sh(doc)} --adopt",
        "old-engine": f"The engine stamp is in the old format, whose claims are outside the hash. Rewrite it once: {ME} migrate {sh(doc)}",
    }.get(kind, f"No stamp, or the document, the skeleton or a claim of the stamp changed after it was written. Run: {ME} check {sh(doc)}")


def reopen(doc: Path, job: dict, why: str) -> int:
    job["stage"] = "review"
    save_job(doc, job)
    record(doc, "reopen")
    print(f"{why} The stamp is void and the job is back in stage review. When your edit is finished, stamp again: {ME} stamp {sh(doc)}")
    return 1


def cmd_check(a) -> int:
    doc = Path(a.doc)
    job = load_job(doc)
    if job["stage"] == "stamped":
        kind, why = stamp_problem(doc)
        problem = job_problem(doc, job, lt.load_skeleton(paths(doc)[1])) if kind == "engine" else ""
        if kind == "engine" and not problem:
            print("PASS (stamped)")
            return 0
        if problem:
            return reopen(doc, job, problem)
        if kind == "old-engine":
            print(why, file=sys.stderr)
            return 1
        return reopen(doc, job, "The document, the skeleton or the stamp changed after the stamp, or the skeleton is gone.")
    text = has_text(doc)
    if job["stage"] in ("intake", "skeleton") and text and not job.get("adopted") and not job.get("text_before_skeleton"):
        job["text_before_skeleton"] = True
        save_job(doc, job)
    fails = gate(doc, job)
    record(doc, "check", stage=job["stage"], ok=not fails, rules=sorted({r for r, _ in fails}), text=text)
    if fails:
        return lt.report(fails)
    if job["stage"] != "review":
        job["stage"] = STAGES[STAGES.index(job["stage"]) + 1]
        save_job(doc, job)
        hand_out(doc, job)
    print("PASS\n" + guidance(doc, job))
    return 0


def cmd_review(a) -> int:
    doc = Path(a.doc)
    job = load_job(doc)
    refuse_unless(job, "review", doc)
    rounds = review_rounds(doc, job)
    if rounds >= MAX_REVIEWS:
        lt.report([("F3", f"This document already had {rounds} review rounds (the log counts them across jobs, so dropping or restarting "
                          f"a job does not reset them). Reviews of a text that keeps changing do not converge. "
                          f"Fix or resolve what is open and stamp: {ME} stamp {sh(doc)}")])
        return 1
    _, sk_path, own_findings = paths(doc)
    if not sk_path.is_file():
        raise Refused(f"No skeleton file: {sk_path.name}. The reviewer reads the document and the skeleton.")
    now = content(doc)
    if now is None or job.get("review_target") != now:
        raise Refused("The document or the skeleton changed after the review task was handed out, so these findings may be about a "
                      f"text that no longer exists. Get a fresh review of the current text, or re-run next: {ME} next {sh(doc)}")
    findings_path = Path(a.findings) if a.findings else own_findings
    if not findings_path.is_file():
        raise Refused(f"No findings file: {findings_path.as_posix()}. Save the reviewer's JSON array there (an empty array is a valid review).")
    findings = lt.load_findings(findings_path)
    take_reasons(doc, job)
    if findings_path.resolve() != own_findings.resolve():
        write_json(own_findings, findings, indent=1)
    kept, dropped = lt.check_findings(findings, lt.read_doc(doc))
    job["reviews"].append({"round": rounds + 1, "target": now, "findings": kept, "dropped": len(dropped)})
    save_job(doc, job)
    record(doc, "review", ok=True, round=rounds + 1, kept=len(kept), dropped=len(dropped), findings=findings_hash(kept))
    print(json.dumps({"round": rounds + 1, "kept": kept, "dropped": len(dropped)}, ensure_ascii=False, indent=1))
    print(guidance(doc, job))
    return 0


def cmd_stamp(a) -> int:
    doc = Path(a.doc)
    job = load_job(doc)
    refuse_unless(job, "stamp", doc)
    _, sk_path, _ = paths(doc)
    if take_reasons(doc, job):
        save_job(doc, job)
    fails = gate(doc, job)
    rounds = review_rounds(doc, job)
    if not job["reviews"]:
        fails.append(("F1", "No independent review is recorded in this job. " + (
            f"This document already used its {MAX_REVIEWS} review rounds in earlier jobs, so this job cannot be stamped: report it as a draft."
            if rounds >= MAX_REVIEWS else f"Run: {ME} next {sh(doc)}")))
    else:
        found = open_findings(doc, job)
        if found:
            fails.append(("F1", f"{len(found)} review finding(s) are open." + NL + NL.join(list_open(found)) + NL + CLOSE))
    disagree = log_disagrees(doc, job)
    if disagree:
        fails.append(("F1", disagree))
    if fails:
        record(doc, "stamp", ok=False, rules=sorted({r for r, _ in fails}))
        return lt.report(fails)
    sk = lt.load_skeleton(sk_path)
    reviewed = "current" if job["reviews"][-1].get("target") == lt.digest(doc, sk) else "before-edit"
    assumed = sorted(k for k, v in job["inputs"].items() if v["source"] == "assumed")
    claims = {"format": lt.STAMP_FORMAT, "engine": True, "task": job["task"], "reviewed": reviewed, "review_rounds": rounds,
              "skeleton_first": skeleton_first(job), "assumed_inputs": assumed, "rules": len(lt.RULES)}
    write_json(sk_path, lt.write_stamp(doc, sk, claims))
    job["stage"] = "stamped"
    save_job(doc, job)
    record(doc, "stamp", ok=True, reviewed=reviewed, rounds=rounds, assumed=len(assumed))
    print(f"PASS (stamp written) task={job['task']} reviewed={reviewed} review_rounds={rounds} "
          f"skeleton_first={skeleton_first(job)} assumed_inputs={assumed or 'none'}")
    print(f"The stamp is stored in {sk_path.name}. Any later edit to the document, the skeleton or the stamp voids it.")
    return 0


def cmd_migrate(a) -> int:
    doc = Path(a.doc)
    job_path, sk_path, f_path = paths(doc)
    adopt = (f"migrate carries over only a stamp the earlier engine wrote for a job it ran to the end. To bring {doc.name} under "
             f"the engine, delete {sh(job_path)} if it is there, then run: {ME} start <task> {sh(doc)} --adopt")
    if not job_path.is_file():
        raise Refused(f"No job file for {doc.name}, so nothing shows the engine wrote its stamp. " + adopt)
    job = load_job(doc)
    if job["stage"] != "stamped":
        raise Refused(f"The job for {doc.name} is in stage {job['stage']}, not stamped. Continue it: {ME} next {sh(doc)}  Or: " + adopt)
    if not sk_path.is_file():
        raise Refused(f"No skeleton file: {sk_path.name}, so there is no stamp to migrate.")
    sk = lt.load_skeleton(sk_path)
    kind = lt.stamp_kind(doc, sk)
    if kind != "old-engine":
        raise Refused({"engine": f"The stamp of {doc.name} is already in the current format.",
                       "changed": f"The old stamp no longer matches {doc.name} and its skeleton, so there is nothing true to carry over. "
                                  f"Run check (it reopens the job), then stamp: {ME} check {sh(doc)}"}.get(
            kind, f"{doc.name} has no old-format engine stamp to migrate. " + adopt))
    # The job file and the stamp are plain files. What the engine alone writes is the log, so the log must show that the
    # engine stamped this document after it last started a job for it.
    if not job["reviews"]:
        raise Refused(f"The job for {doc.name} has no review record, so no review backs the stamp. " + adopt)
    if lt.check_inputs(spec_of(job), job["inputs"]):
        raise Refused(f"The job for {doc.name} holds inputs that do not pass intake, so the stamp was not written by a job that "
                      f"passed it. " + adopt)
    events = since_last_start(doc)
    if not any(r["event"] == "stamp" and r.get("ok") is True for r in events or []):
        raise Refused(f"The event log ({log_of(doc)[0].as_posix()}) holds no ok stamp event for {doc.name} after its last start, "
                      f"so nothing shows the engine wrote this stamp. " + adopt)
    reviews, old = job["reviews"], sk["stamp"]
    # The old engine computed every claim from the job and the files. Recompute them, so that a claim edited by hand
    # is not carried into a stamp whose hash would now vouch for it.
    expect = {"task": job["task"], "reviewed": "current" if reviews and reviews[-1].get("doc") == lt.fingerprint(doc) else "before-edit",
              "review_rounds": len(reviews), "skeleton_first": not job.get("adopted"),
              "assumed_inputs": sorted(k for k, v in job["inputs"].items() if v["source"] == "assumed")}
    wrong = sorted(k for k, v in expect.items() if old.get(k) != v)
    if not reviews or wrong:
        raise Refused(f"The old stamp's claims ({', '.join(wrong) or 'review_rounds'}) do not match what {paths(doc)[0].name} records, "
                      f"so they cannot be carried into a stamp that vouches for them. Run check, then stamp again.")
    last = reviews[-1]
    if "findings" not in last:
        found = [f for f in lt.load_findings(f_path) if lt.well_formed(f)] if f_path.is_file() else []
        if len(found) < last.get("kept", 0):
            raise Refused(f"{f_path.name} holds {len(found)} findings, but the review kept {last.get('kept')}. "
                          f"The job's findings cannot be rebuilt, so the stamp is not migrated.")
        last["findings"] = found
    claims = {"format": lt.STAMP_FORMAT, "engine": True, **expect, "rules": old.get("rules"), "migrated": True}
    write_json(sk_path, lt.write_stamp(doc, sk, claims))
    save_job(doc, job)
    record(doc, "migrate", rules=old.get("rules"))
    print(f"PASS (stamp migrated) task={job['task']} reviewed={expect['reviewed']} review_rounds={len(reviews)} "
          f"skeleton_first={expect['skeleton_first']} assumed_inputs={expect['assumed_inputs'] or 'none'} migrated=true")
    return 0


def cmd_drop(a) -> int:
    doc = Path(a.doc)
    job = load_job(doc)
    was = job["stage"]
    job["stage"] = "dropped"
    save_job(doc, job)
    sk_path = paths(doc)[1]
    if sk_path.is_file():
        try:
            sk = lt.read_json(sk_path, "skeleton")
        except lt.BadInput:
            sk = None  # an unreadable skeleton carries no valid stamp, so there is nothing to remove
        if isinstance(sk, dict) and "stamp" in sk:
            sk.pop("stamp")
            write_json(sk_path, sk)
    record(doc, "drop", stage=was)
    print(f"Dropped the job for {doc.name} (it was in stage {was}). The files stay, without a stamp: the document is a draft.")
    return 0


def unverified(doc: Path) -> str:
    """Why the document is not done, or "" when an engine stamp matches it and its job, if any, is stamped.
    verify and the Stop hook both ask this, so the two cannot disagree."""
    kind, why = stamp_problem(doc)
    job_path, sk_path, _ = paths(doc)
    if kind == "engine" and job_path.is_file():
        job = read_job(job_path)
        if job["stage"] != "stamped":
            return f"The stamp matches, but the job for {doc.name} is in stage {job['stage']}, not stamped. See: {ME} next {sh(doc)}"
        problem = job_problem(doc, job, lt.load_skeleton(sk_path))
        if problem:
            return f"{problem} Run: {ME} check {sh(doc)}"
    return "" if kind == "engine" else why


def cmd_verify(a) -> int:
    why = unverified(Path(a.doc))
    if why:
        return lt.report([("G1", why)])
    print("PASS (stamped)")
    return 0


def jobs_under(folder: Path) -> list[tuple[Path, dict]]:
    out = []
    for f in sorted(folder.rglob("*.job.json")):
        if not SKIP & set(f.relative_to(folder).parts):
            out.append((f, read_job(f)))
    return out


def cmd_status(a) -> int:
    folder = Path(a.dir)
    found = jobs_under(folder)
    print(f"jobs={len(found)} under {folder.as_posix()}")
    for f, job in found:
        print(f"  {job['stage']:<9} {job['task']:<16} {f.relative_to(folder).as_posix()[:-len('.job.json')]}.md")
    return 0


def cmd_log(a) -> int:
    folder = Path(a.dir).resolve()
    # A document with no project root above it keeps its log in its own folder, so read those below the folder too.
    logs = [project_root(folder) / ".logicstack" / "log.jsonl"]
    for f in sorted(folder.rglob("log.jsonl")):
        if f.parent.name == ".logicstack" and not SKIP & set(f.relative_to(folder).parts) and f not in logs:
            logs.append(f)
    rows = [(log, r) for log in logs for r in read_log(log)]
    state: dict[tuple, str] = {}
    for log, r in rows:
        key = (log, r["job"])
        if r["event"] == "start":
            state[key] = "open"
        elif key not in state:
            continue
        elif r["event"] in ("stamp", "migrate") and r.get("ok", True):
            state[key] = "stamped"
        elif r["event"] == "reopen":
            state[key] = "open"
        elif r["event"] == "drop":
            state[key] = "dropped"
    failed: dict[str, int] = {}
    for _, r in rows:
        if r["event"] == "check" and not r.get("ok") and isinstance(r.get("rules"), list):
            for rule in map(str, r["rules"]):
                failed[rule] = failed.get(rule, 0) + 1
    # A corrected answer replaces the earlier one: count the latest answer per input per document.
    answers = list({(log, r["job"], r.get("id")): r for log, r in rows if r["event"] == "answer"}.values())
    by_source = {s: len([r for r in answers if r.get("source") == s]) for s in sorted(lt.SOURCES)}
    started = len(state)
    count = lambda s: len([v for v in state.values() if v == s])
    print(f"log: {', '.join(l.as_posix() for l in logs if l.is_file()) or logs[0].as_posix()} ({len(rows)} events)")
    print(f"jobs started: {started}")
    print(f"jobs stamped: {count('stamped')} of {started} started")
    print(f"jobs dropped: {count('dropped')} of {started} started")
    print(f"jobs still open: {count('open')} of {started} started")
    print(f"intake answers: {len(answers)} (" + ", ".join(f"{k} {v}" for k, v in by_source.items()) + ")")
    print(f"reviews: {len([r for _, r in rows if r['event'] == 'review'])}")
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
    for name in ("next", "check", "stamp", "verify", "drop", "migrate"):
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
    except lt.BadInput as e:
        print(f"logicstack: {e}", file=sys.stderr)
        return 2
    except OSError as e:
        print(f"logicstack: {type(e).__name__}: {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
