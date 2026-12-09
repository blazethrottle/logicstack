#!/usr/bin/env python3
"""logicstack engine: keeps the stage of each deliverable in a file and refuses a step whose earlier step has not passed.

A job is one document. Beside `report.md` live `report.job.json` (stage, purpose, intake answers, reviews and the findings
they kept), `report.logic.json` (the reasoning skeleton, and the stamp) and `report.findings.json` (the reviewer's output,
where the author writes resolved reasons).

Every job starts with its purpose. The agent registers a proposal in four parts; only the person confirms it. Confirmation
is recorded only through a person channel (hooks/gate.py card-answer or prompt-confirm, an interactive TTY confirm-purpose,
or adopt-purpose from an approved unattended work definition). A non-interactive agent command cannot confirm a purpose.

  tasks                                          list the task specs
  start <task> <doc.md> [--adopt]                open a job. The document must have no text yet (--adopt: it must have text)
  purpose <doc.md> --why= --for= --achieve= --state=
                                                 register the purpose as a proposal for the person to confirm
  confirm-purpose <doc.md>                       interactive TTY only: the person confirms the registered proposal
  adopt-purpose <doc.md> --from <file.json> --unattended
                                                 unattended only: adopt a purpose that already matches an approved work definition
  next <doc.md>                                  say what the current stage needs
  answer <doc.md> <id> --source S --value V      record one intake answer (S: user, document or assumed)
  assemble <doc.md>                              write the document from its skeleton and <doc>.fragments.json in one fixed
                                                 layout (tools/lt_doc.py), then run check. Not for a deck
  check <doc.md>                                 run the current stage's gate. On pass, move to the next stage
  review <doc.md> [findings.json]                record an independent review of the text the review task was handed out for
  stamp <doc.md>                                 stamp a reviewed document
  verify <doc.md>                                fail unless an engine stamp matches the current text and its job is stamped
  shown <doc.md>                                 print only what the audience of a deck for people outside will see
  build <doc.md> <file.pptx> [--pictures DIR]    assemble the slide file of a stamped deck from its stamp, then run deck on it
  deck <doc.md> <file.pptx>                      check the slide file of a stamped deck against its stamp (enforced for an external deck)
  pages <file.pptx>                              print the text of a .pptx page by page (a source deck, for the reviewer), or say why not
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
import re
import shlex
import shutil
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import lt_check as lt  # noqa: E402
import lt_doc  # noqa: E402
import lt_pptx  # noqa: E402

ROOT = HERE.parent
STAGES = ["intake", "skeleton", "draft", "review", "stamped"]
# command -> the stages that accept it. Every other pair is refused (tests/test_engine.py walks the whole table).
ACCEPTS = {
    "purpose": set(STAGES),
    "answer": {"intake", "skeleton", "draft", "review"},
    "assemble": {"draft", "review", "stamped"},
    "check": set(STAGES),
    "review": {"review"},
    "stamp": {"review"},
}
MAX_REVIEWS = 2
# A deck for people outside gets one more round, so that copy rewritten after a review can still be read by one (F6).
MAX_REVIEWS_EXTERNAL = 3
NL = chr(10)
SKIP = {".git", ".claude", "node_modules", ".venv", "venv", "dist", "build"}
PARTS = lt.PURPOSE_PARTS
PART_HELP = {"why": "why this work is being done",
             "for": "what it is done for: whom or what it serves",
             "achieve": "what the person wants to achieve through it",
             "state": "the state that must be reached, observable: someone could look and say yes or no"}
CARD_HEADER = "purpose"
# The two options of the purpose card, per language: the confirm label and the not-quite label. The hook takes either pair.
LABELS = {"ko": ("맞다", "다르다"), "en": ("Correct", "Not quite")}
CONFIRM = {pair[0] for pair in LABELS.values()}
NOT_QUITE = {pair[1] for pair in LABELS.values()}
# The person's own words that mean a label (owner's decision, 2026-12-09): compared with spaces and punctuation removed.
SAME_AS_CONFIRM = {"맞다", "맞아", "맞아요", "맞습니다", "맞음", "맞네", "맞네요", "맞죠", "맞지", "응", "웅", "ㅇㅇ", "네", "넵", "넹",
                   "예", "그래", "그래요", "그렇다", "그렇습니다", "좋아", "좋아요", "좋습니다", "오케이", "ok", "okay", "yes", "yep",
                   "yeah", "correct", "right", "thatsright", "confirmed"}
SAME_AS_NOT_QUITE = {"다르다", "달라", "달라요", "다릅니다", "아니", "아니야", "아니요", "아뇨", "아니다", "틀려", "틀렸어", "틀립니다",
                     "no", "nope", "notquite", "wrong"}
# Words after a yes that change what was proposed: such an answer is a correction, not a confirmation.
CHANGES = ("다르", "다른", "아니", "바꿔", "바꾸", "수정", "고쳐", "대신", "근데", "그런데", "하지만", "다만", "빼고", "말고", "말고는",
           " but ", "except", "change", "instead")
# How the person confirmed the purpose. Agents cannot invent a channel: each one is tied to a person input path.
PURPOSE_CHANNELS = frozenset({"card", "prompt", "tty", "work-definition"})
# The exposure card is closed: two fixed labels per language, each with its description. Only an exact label is recorded;
# text the person types records nothing, so no reading is guessed from it ("내부 검토 후 외부에 보낼 예정" starts with 내부).
EXPOSURE_LABELS = {"ko": (("외부", "우리 조직 밖의 사람(상대 회사, 고객, 투자자)이 이 덱을 본다"),
                          ("내부", "우리 조직 안의 사람만 이 덱을 본다")),
                   "en": (("External", "People outside your own organisation (another company, customers, investors) will see this deck"),
                          ("Internal", "Only people in your own organisation will see this deck"))}
EXPOSURE_READS = {label: reading for pair in EXPOSURE_LABELS.values() for (label, _), reading in zip(pair, ("external", "internal"))}
PLACEHOLDER = re.compile(r"^\s*<[^<>]*>\s*$")
# The added card: the person approves a slide whose content the source deck lacks. Its question shows the slide's shown
# words; only the approve label (the first of each pair) records an approval.
ADDED_HEADER = "added"
ADDED_LABELS = {"ko": ("넣는다", "뺀다"), "en": ("Add it", "Leave it out")}
ADDED_APPROVE = {pair[0] for pair in ADDED_LABELS.values()}
# The exposed card: the person decides whether a shown line an exposed finding quotes goes out as it is. Its question
# shows the line and the hidden item word for word; only the keep label (the first of each pair) records (F7).
EXPOSED_HEADER = "exposed"
EXPOSED_LABELS = {"ko": ("둔다", "고친다"), "en": ("Keep it", "Change it")}
EXPOSED_KEEP = {pair[0] for pair in EXPOSED_LABELS.values()}
GATES_ARE_NOT_THE_GOAL = "The gates check whether the document serves this purpose; passing them is not the goal."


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


def fragments_of(doc: Path) -> Path:
    """The fragments file assemble reads: the title, the ask and the takeaways, beside the document."""
    return doc.with_suffix(".fragments.json")


def sha_of(doc: Path) -> str:
    return hashlib.sha256(lt.doc_bytes(doc)).hexdigest()


def is_assembled(doc: Path, job: dict) -> bool:
    """Whether the document is still the text assemble last wrote. This only guards against overwriting a hand edit: the
    job file can be edited, so the stamp's assembled claim is proven by assembling again (assembled_now)."""
    return has_text(doc) and isinstance(job.get("assembled"), dict) and job["assembled"].get("sha256") == sha_of(doc)


def assembled_now(doc: Path, sk: dict, job: dict) -> bool:
    """Whether the document is, byte for byte, what the assembler makes now of its skeleton and fragments file. Only a job
    that ran assemble is asked. A claim that cannot be proven is not made, so whatever stops the proof (a fragments file
    that does not parse or lay out, or one the assembler fails on) leaves the claim out and never stops the stamp."""
    frag = fragments_of(doc)
    if "assembled" not in job or not frag.is_file() or not doc.is_file():
        return False
    try:
        return lt_doc.assemble(sk, lt.read_json(frag, "fragments file")).encode("utf-8") == lt.doc_bytes(doc)
    except Exception:  # noqa: BLE001 - see the docstring: the stamp goes ahead without the claim
        return False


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


def now() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%S")


def purpose_block(job: dict) -> dict:
    """The job's purpose: the proposal waiting for the person, the purpose they confirmed, and their corrections. A job
    file an earlier engine wrote has none."""
    p = job.get("purpose") or {}
    return {"proposal": p.get("proposal"), "confirmed": p.get("confirmed"), "corrections": list(p.get("corrections") or [])}


def proposal(job: dict) -> dict | None:
    return purpose_block(job)["proposal"]


def confirmed(job: dict) -> dict | None:
    return purpose_block(job)["confirmed"]


def parts_of(purpose: dict) -> dict:
    return {k: purpose[k] for k in PARTS}


def same_purpose(a: dict | None, b: dict | None) -> bool:
    return bool(a and b) and all(lt.flat(a.get(k)) == lt.flat(b.get(k)) for k in PARTS)


def purpose_hash(purpose: dict) -> str:
    """A short hash of the four parts (whitespace collapsed). The purpose-confirmed event logs it."""
    return hashlib.sha256(json.dumps([lt.flat(purpose.get(k)) for k in PARTS], ensure_ascii=False).encode("utf-8")).hexdigest()[:16]


def language(purpose: dict) -> str:
    return "ko" if re.search(r"[가-힣]", " ".join(str(purpose.get(k) or "") for k in PARTS)) else "en"


def purpose_card(purpose: dict) -> dict:
    """The AskUserQuestion card for a proposal: header purpose, a question that shows the four parts word for word and
    asks whether this is the purpose of the request, and the two labels in the proposal's language."""
    yes, no = LABELS[language(purpose)]
    if language(purpose) == "ko":
        names, ask = ("왜", "무엇을 위해", "이루려는 것", "도달할 상태"), "이것이 이 작업을 지시하신 목적인 것 같은데 맞습니까?"
        options = [{"label": yes, "description": "이 네 가지가 이 작업의 목적이다"},
                   {"label": no, "description": "다른 점이 있다. 이것을 고르거나 다른 점을 적어 주세요"}]
    else:
        names, ask = ("Why", "For", "To achieve", "End state"), "Is this the purpose of your request?"
        options = [{"label": yes, "description": "These four parts are the purpose of this work"},
                   {"label": no, "description": "Something is different: choose this, or type what is different"}]
    lines = [f"{MARKS[i]} {n}: {ended(lt.flat(purpose[k]))}" for i, (n, k) in enumerate(zip(names, PARTS))]
    return {"header": CARD_HEADER, "question": NL.join(lines) + NL + NL + "→ " + ask, "options": options, "multiSelect": False}


# A card's question may be shown on one line: the card UI does not always keep line breaks. So each part of a card
# carries a visible mark and ends a sentence, and quoted words sit in corner brackets, which read on one line as well.
MARKS = "①②③④⑤⑥⑦⑧⑨"


def ended(text: str) -> str:
    """The text with a full stop, unless it already ends a sentence."""
    t = text.rstrip()
    return t if not t or t[-1] in ".?!。" else t + "."


def quoted(text: str, lang: str) -> str:
    return f"「{text}」" if lang == "ko" else f"“{text}”"


def shows(question: str, purpose: dict) -> bool:
    """Whether a card's question shows every part of the purpose word for word, whitespace collapsed."""
    q = lt.flat(question)
    return all(lt.flat(purpose.get(k)) in q for k in PARTS)


def purpose_faults(parts: dict) -> list[str]:
    """What keeps a proposal from being registered: a part without real text, or a vague end state."""
    out = []
    for k in PARTS:
        v = parts.get(k)
        if v is None or not v.strip():
            out.append(f"--{k} is missing: {PART_HELP[k]}.")
        elif not lt.real_text(v):
            out.append(f"--{k} {v.strip()!r} is not real text: write at least two words or 10 letters ({PART_HELP[k]}).")
        else:
            try:
                v.encode("utf-8")
            except UnicodeEncodeError:
                out.append(f"--{k} holds characters that are not text (often a console that is not UTF-8). Pass it again as UTF-8.")
    vague = lt.vague_terms(parts.get("state") or "")
    if vague:
        out.append(f"--state uses the vague term(s) {', '.join(map(repr, vague))}: write a state someone could look at and say yes or no.")
    return out


def register_line(doc: Path) -> str:
    return f'{ME} purpose {sh(doc)} --why="..." --for="..." --achieve="..." --state="..."'


def answer_kind(text) -> str | None:
    """What a person's answer to a purpose question means: "confirm", "not_quite", "correction", or None when it is not an
    answer to the question at all. The first clause decides (맞아 / 맞습니다 / "맞아. 그리고 ..." confirm); a yes that goes on
    to change something (CHANGES) is a correction; a no (달라 / 아니요 / "아니 그건 다르다") is a not-quite."""
    said = lt.flat(text)
    if not said:
        return None
    if said in CONFIRM:
        return "confirm"
    if said in NOT_QUITE:
        return "not_quite"
    def key(part: str) -> str:
        return re.sub(r"[\s\W_]+", "", part).lower()
    first = re.split(r"[.,!?~。、\n]", said, maxsplit=1)[0]
    rest = said[len(first):]
    words = said.split()
    if key(first) in SAME_AS_NOT_QUITE or (words and key(words[0]) in SAME_AS_NOT_QUITE):
        return "not_quite"
    if key(first) in SAME_AS_CONFIRM:
        low = f" {rest.lower()} "
        return "correction" if any(w in low for w in CHANGES) else "confirm"
    return None


def purpose_disagrees(doc: Path, job: dict) -> str:
    """Why the confirmed purpose in the job file is not one the log shows the person confirming since the job started, or
    "". Only a person channel logs purpose-confirmed, so a confirmation written into the job file by hand does not match.
    With no start in the log (a fresh clone) there is nothing to compare."""
    conf, events = confirmed(job), since_last_start(doc)
    if not conf or events is None:
        return ""
    marks = [r for r in events if r["event"] in ("purpose-proposed", "purpose-confirmed", "purpose-corrected")]
    if marks and marks[-1]["event"] == "purpose-confirmed" and marks[-1].get("purpose") == purpose_hash(conf):
        return ""
    return (f"The job file holds a confirmed purpose for {doc.name} that the event log does not show the person confirming "
            f"since the job started. Only a person channel confirms a purpose. Register it and ask again: {register_line(doc)}")


def purpose_gate(doc: Path, job: dict) -> str:
    """Why the job has no purpose the person confirmed (O2), or ""."""
    if not confirmed(job):
        return (f"The person has not confirmed the purpose of {doc.name}. "
                + (f"A proposal is registered: ask the card that {ME} next {sh(doc)} prints, or confirm on a person channel."
                   if proposal(job) else f"Draft its four parts from the conversation and register them: {register_line(doc)}"))
    return purpose_disagrees(doc, job)


def _doc_label(d: Path, root: Path | None) -> str:
    try:
        return d.resolve().relative_to(root.resolve()).as_posix() if root else d.name
    except ValueError:
        return d.as_posix()


def pending_purpose_jobs(docs) -> list[tuple[Path, dict]]:
    """Open jobs that hold a registered proposal waiting for the person."""
    pending = []
    for d in docs:
        try:
            job = read_job(paths(d)[0])
        except (lt.BadInput, OSError):
            continue
        if job["stage"] != "dropped" and proposal(job) and not confirmed(job):
            pending.append((d, job))
    return pending


def confirm_purpose_from_person(docs, question: str, answer: str, *, channel: str, root: Path | None = None,
                                extra: dict | None = None) -> str:
    """Record the person's answer to a purpose proposal. channel is one of PURPOSE_CHANNELS. question must show the
    registered purpose word for word (card and tty synthesise it; prompt uses the printed card text). Agents must not
    call this from a forgeable one-line command: only hooks, TTY confirm-purpose, or adopt-purpose do."""
    if channel not in PURPOSE_CHANNELS:
        raise Refused(f"Unknown purpose channel {channel!r}. Allowed: {', '.join(sorted(PURPOSE_CHANNELS))}.")
    said = lt.flat(answer)
    pending = pending_purpose_jobs(docs)
    if not pending:
        return (f"purpose: nothing recorded, because no open job here has a registered purpose proposal waiting for the person. "
                f"Register one first ({register_line(Path('<doc>'))}), then ask the person. The person answered: {said!r}.")
    if len(pending) > 1:
        return (f"purpose: nothing recorded, because more than one open job waits for a purpose confirmation "
                f"({', '.join(_doc_label(d, root) for d, _ in pending)}), so the answer cannot be tied to one. Ask about one job "
                f"at a time: drop or finish the others first. The person answered: {said!r}.")
    doc, job = pending[0]
    prop = proposal(job)
    if not shows(question, prop):
        return (f"purpose: nothing recorded for {_doc_label(doc, root)}, because the confirmation must show the registered "
                f"purpose word for word, and this one did not. Ask again with the card that {ME} next {sh(doc)} prints. "
                f"The person answered: {said!r}.")
    block = purpose_block(job)
    kind = answer_kind(said)
    if kind == "confirm":
        conf = {**parts_of(prop), "at": now(), "by": channel, "reviews_before": len(job["reviews"])}
        if extra:
            conf.update(extra)
        block.update(proposal=None, confirmed=conf)
        job["purpose"] = block
        save_job(doc, job)
        fields = {"purpose": purpose_hash(prop), "channel": channel}
        if extra and "definition" in extra:
            fields["definition"] = extra["definition"]
        record(doc, "purpose-confirmed", **fields)
        return f"purpose confirmed by the person for {_doc_label(doc, root)} (via {channel}). Continue: {ME} next {sh(doc)}"
    block["corrections"].append({"text": said, "at": now()})
    block["proposal"] = None
    job["purpose"] = block
    save_job(doc, job)
    record(doc, "purpose-corrected", channel=channel)
    return (f"purpose not confirmed for {_doc_label(doc, root)}: the person answered {said!r}, kept as a correction. Register a "
            "new proposal that takes the correction in"
            + (" (the person gave no detail: ask what is different first)" if kind == "not_quite" and len(said) <= 12 else "")
            + f", then ask again: {register_line(doc)}")


def answer_purpose_card(docs, question: str, answer: str, root: Path | None = None) -> str:
    """Record the person's answer to a purpose card (channel card). Used by the AskUserQuestion / AskQuestion hook."""
    return confirm_purpose_from_person(docs, question, answer, channel="card", root=root)


def prompt_confirm_purpose(docs, answer: str, root: Path | None = None) -> str:
    """Record a person's submitted prompt as a purpose answer when it answers the purpose question (answer_kind: the labels
    or the person's own words for them) and exactly one open job waits. Called in process by the prompt hook (hooks/gate.py prompt-confirm), the only caller: no engine
    command takes a typed prompt, because an agent could run it with any text. Returns "" when the prompt is unrelated."""
    said = lt.flat(answer)
    if answer_kind(said) is None:
        return ""
    pending = pending_purpose_jobs(docs)
    if not pending:
        return ""
    if len(pending) > 1:
        return (f"purpose: nothing recorded, because more than one open job waits for a purpose confirmation "
                f"({', '.join(_doc_label(d, root) for d, _ in pending)}). Confirm one job at a time.")
    doc, job = pending[0]
    prop = proposal(job)
    return confirm_purpose_from_person([doc], purpose_card(prop)["question"], said, channel="prompt", root=root)


def card_only(spec: dict) -> dict[str, dict]:
    """The inputs only the person answers, on a card (by: card in the spec). No command records them."""
    return {i["id"]: i for i in spec.get("inputs") or [] if i.get("by") == "card"}


def value_hash(value) -> str:
    """A short hash of an answer (whitespace collapsed). The answer event of a card-only input logs it."""
    return hashlib.sha256(lt.flat(value).encode("utf-8")).hexdigest()[:16]


def answer_card_input(doc: Path, input_id: str, value: str) -> str:
    """Record the person's answer to a card-only input. Called in process by the card-answer hook, the only caller: the
    answer command refuses these inputs. A later card answer replaces an earlier one, so the person can correct it."""
    job = load_job(doc)
    if job["stage"] not in ACCEPTS["answer"] or not confirmed(job) or input_id not in card_only(spec_of(job)):
        return f"{input_id}: nothing recorded for {doc.name}: its job does not wait for this answer now. See: {ME} next {sh(doc)}"
    if input_id == "exposure" and value.strip() not in EXPOSURE_READS:
        return (f"exposure: nothing recorded for {doc.name}, because the answer {lt.clip(value, 60)!r} is not one of the card's two "
                f"labels ({' / '.join(EXPOSURE_READS)}). Typed text is not read: ask the card that {ME} next {sh(doc)} prints "
                "again, and let the person pick a label.")
    if PLACEHOLDER.match(value):
        return (f"{input_id}: nothing recorded for {doc.name}, because the answer {value.strip()!r} is a placeholder of the card, not "
                f"the person's words. Put likely answers from the conversation in the options, and ask again.")
    job["inputs"][input_id] = {"value": value.strip(), "source": "user", "by": "card", "at": now()}
    save_job(doc, job)
    fields = {"id": input_id, "source": "user", "by": "card", "value": value_hash(value)}
    if input_id == "exposure":
        fields["exposure"] = EXPOSURE_READS[value.strip()]
    record(doc, "answer", **fields)
    reading = f" It reads as {fields['exposure']}." if "exposure" in fields else ""
    return f"Recorded {input_id} (the person's card) for {doc.name}.{reading} Continue: {ME} next {sh(doc)}"


def intake_card(doc: Path, job: dict) -> dict | None:
    """The AskUserQuestion input for a deck's card-only inputs that are still open, or None: the exposure card with its
    two fixed labels and, when the deck may be external, the hidden card, in one call. The hidden answer is the person's
    own words, so its options are placeholders the agent replaces with likely answers from the conversation."""
    spec, inputs = spec_of(job), job["inputs"]
    cards = card_only(spec)
    if "exposure" not in cards or not confirmed(job):
        return None
    lang = language(confirmed(job))
    reading = lt.exposure_of(inputs)
    questions = []
    if not reading:
        if lang == "ko":
            ask = f"{doc.name}: 우리 조직 밖의 사람(상대 회사, 고객, 투자자)이 이 덱을 보게 됩니까?"
        else:
            ask = f"{doc.name}: Will people outside your own organisation (another company, customers, investors) see this deck?"
        questions.append({"header": "exposure", "question": ask, "multiSelect": False,
                          "options": [{"label": label, "description": text} for label, text in EXPOSURE_LABELS[lang]]})
    if "hidden" in cards and "hidden" not in inputs and reading in (None, "external"):
        if lang == "ko":
            ask = (f"{doc.name}: 밖의 사람이 본다면, 청중이 이 덱에서 알아채면 안 되는 것은 무엇입니까? 우리의 진짜 목적, 요청, 계획, 전략을 "
                   "고르거나 직접 적어 주세요.")
            options = [{"label": "<대화에서 뽑은 그럴듯한 답 1>", "description": "<그 답이 가리키는 것>"},
                       {"label": "<대화에서 뽑은 그럴듯한 답 2>", "description": "<그 답이 가리키는 것>"}]
        else:
            ask = (f"{doc.name}: If people outside see it, what must the audience not learn from this deck? Pick or type your real "
                   "aim, your ask, your plan and your strategy.")
            options = [{"label": "<a likely answer drawn from the conversation>", "description": "<what it covers>"},
                       {"label": "<another likely answer>", "description": "<what it covers>"}]
        questions.append({"header": "hidden", "question": ask, "multiSelect": False, "options": options})
    return {"questions": questions} if questions else None


def display(d: Path, root: Path | None) -> str:
    try:
        return d.resolve().relative_to(root.resolve()).as_posix() if root else d.name
    except ValueError:
        return d.as_posix()


def approved_added(doc: Path, job: dict) -> set[str]:
    """The slide hashes the person approved on the added card: recorded in the job by the hook and, when the log holds a
    start for the document, logged by it since then. An approval written into the job file by hand is not in the log."""
    recs = job.get("added") if isinstance(job.get("added"), list) else []
    hashes = {r["hash"] for r in recs if isinstance(r, dict) and r.get("by") == "card" and isinstance(r.get("hash"), str)}
    events = since_last_start(doc)
    if events is not None:
        hashes &= {r.get("slide") for r in events if r["event"] == "added-approved"}
    return hashes


def shows_slide(question: str, slide: dict) -> bool:
    """Whether a card's question shows every line of a slide's shown layer word for word, whitespace collapsed."""
    q = lt.flat(question)
    lines = lt.layer_lines(slide)
    return bool(lines) and all(lt.flat(x) in q for x in lines)


def added_question(doc: Path, n: int, slide: dict, lang: str) -> dict:
    """The added card for slide n: its shown words, word for word, and the two labels in the purpose's language."""
    yes, no = ADDED_LABELS[lang]
    lines = lt.layer_lines(slide)
    shown = NL.join(f"{MARKS[i] if i < len(MARKS) else '-'} {quoted(x, lang)}" for i, x in enumerate(lines)) if lines else f"{n}."
    if lang == "ko":
        ask = f"{doc.name}: {n}번 장은 원본 덱에 없는 내용입니다. 첫 제안에 이 장을 넣을까요?"
        options = [{"label": yes, "description": "이 장을 이 문구 그대로 넣는다"},
                   {"label": no, "description": "이 장을 빼고 원본 덱에 있는 내용만 보낸다"}]
    else:
        ask = f"{doc.name}: slide {n} shows content the source deck does not have. Add it to the first proposal?"
        options = [{"label": yes, "description": "Add this slide with these words"},
                   {"label": no, "description": "Leave it out and send only what the source deck has"}]
    return {"header": ADDED_HEADER, "question": ask + NL + NL + shown, "options": options, "multiSelect": False}


def added_cards(doc: Path, job: dict) -> list[dict]:
    """The added cards still to ask: one per slide marked new whose shown words the person has not approved."""
    sk_path = paths(doc)[1]
    if not is_external(job) or not confirmed(job) or not sk_path.is_file():
        return []
    try:
        sk = lt.load_skeleton(sk_path)
    except lt.BadInput:
        return []
    approved = approved_added(doc, job)
    return [added_question(doc, n, s, language(confirmed(job))) for n, s in lt.new_slides(sk) if lt.slide_hash(s) not in approved]


def added_block(doc: Path, job: dict) -> list[str]:
    """What next shows while a slide marked new waits for the person's approval: the exact cards to ask."""
    cards = added_cards(doc, job)
    if not cards:
        return []
    yes = ADDED_LABELS[language(confirmed(job))][0]
    out = [f"{len(cards)} slide(s) marked new wait for the person's approval (E7): the source deck does not have their content. Ask",
           "with AskUserQuestion, exactly this input (at most 4 questions per call). The card-answer hook records the approval;",
           f"only {yes!r} approves, and only these words: change the slide and the card is asked again."]
    for i in range(0, len(cards), 4):
        out.append(json.dumps({"questions": cards[i:i + 4]}, ensure_ascii=False, indent=1))
    return out + [""]


def answer_added_card(docs, question: str, answer: str, root: Path | None = None) -> str:
    """Record the person's answer to an added card. Called in process by the card-answer hook, the only caller: no
    command records an approval. The card belongs to the one open deck for people outside with a slide marked new whose
    shown words the question shows; with more than one, the document named in the question."""
    said = lt.flat(answer)
    found = []
    for d in docs:
        try:
            job = read_job(paths(d)[0])
            if job["stage"] not in ("skeleton", "draft", "review") or not is_external(job) or not paths(d)[1].is_file():
                continue
            sk = lt.load_skeleton(paths(d)[1])
        except (lt.BadInput, OSError):
            continue
        found += [(d, job, n, s) for n, s in lt.new_slides(sk) if shows_slide(question, s)]
    named = [x for x in found if re.search(rf"(?<![\w.-]){re.escape(x[0].name)}(?![\w.-])", question)]
    pick = found if len(found) == 1 else named if len(named) == 1 else []
    if not found:
        return ("added: nothing recorded, because no open deck for people outside has a slide marked new whose shown words this card "
                f"shows word for word. Ask the card that next prints. The person answered: {said!r}.")
    if not pick:
        return (f"added: nothing recorded, because the card fits more than one slide marked new "
                f"({', '.join(sorted({display(x[0], root) for x in found}))}). Ask the card that next prints. The person answered: {said!r}.")
    d, job, n, s = pick[0]
    h = lt.slide_hash(s)
    if said not in ADDED_APPROVE:
        record(d, "added-declined", slide=h)
        return (f"added: slide {n} of {display(d, root)} is not approved: the person answered {said!r}. Take it out, or, when its content "
                f"is in the source deck after all, set from to those pages. Then: {ME} check {sh(d)}")
    recs = [r for r in (job.get("added") if isinstance(job.get("added"), list) else []) if not (isinstance(r, dict) and r.get("hash") == h)]
    job["added"] = recs + [{"hash": h, "slide": n, "headline": lt.layer_lines(s)[0], "at": now(), "by": "card"}]
    save_job(d, job)
    record(d, "added-approved", slide=h)
    return (f"added: the person approved slide {n} of {display(d, root)} with the words the card showed. Changing them asks the card "
            f"again. Continue: {ME} check {sh(d)}")


def is_exposed(f: dict) -> bool:
    return str(f.get("rule") or "").strip().lower() == "exposed"


def exposed_hash(line: str, item: str) -> str:
    """A short hash of a shown line and one hidden item an exposed card shows with it. The person's keep holds one per
    item the card showed, so it keeps those words against those items and no others."""
    return hashlib.sha256(json.dumps([lt.flat(line), lt.flat(item)], ensure_ascii=False).encode("utf-8")).hexdigest()[:16]


def exposed_line(f: dict, sk: dict) -> tuple[int, str] | None:
    """The shown line of an external deck that holds an exposed finding's quote, with its slide number (0 for the footer),
    or None when no shown line holds it: the quote is one whole line, or words of at least QUOTE_MIN letters inside one."""
    quote = str(f.get("quote") or "")
    slides = sk.get("slides") if isinstance(sk.get("slides"), list) else []
    footer = sk.get("footer") if isinstance(sk.get("footer"), str) else ""
    lines = [(n, x) for n, s in enumerate(slides, 1) for x in lt.layer_lines(s) + lt.shown_lines(s)] + ([(0, footer)] if footer.strip() else [])
    q = lt.norm(quote)
    at = (next(((n, x) for n, x in lines if lt.whole_line(quote, {lt.norm(x)})), None)
          or next(((n, x) for n, x in lines if len(q) >= lt.QUOTE_MIN and q in lt.norm(x)), None))
    return (at[0], lt.flat(at[1])) if at else None


def exposed_items(f: dict, sk: dict) -> list[str]:
    """The hidden items an exposed card shows for a finding, word for word: those the finding names in hidden (an item
    that holds its words, or whose words it holds), or, when it names none of them, every item of the hidden list."""
    sentences, literals = lt.hidden_items(sk)
    every = [lt.flat(h) for h in sentences + literals]
    named = lt.norm(str(f.get("hidden") or ""))
    return [h for h in every if lt.real_text(f.get("hidden")) and (named in lt.norm(h) or lt.norm(h) in named)] or every


def approved_exposed(doc: Path, job: dict) -> set[str]:
    """The (line, hidden item) hashes the person kept on the exposed card: recorded in the job by the hook and, when the
    log holds a start for the document, logged by it since then. A keep written into the job file by hand is not in the log."""
    recs = job.get("exposed") if isinstance(job.get("exposed"), list) else []
    hashes = {r["hash"] for r in recs if isinstance(r, dict) and r.get("by") == "card" and isinstance(r.get("hash"), str)}
    events = since_last_start(doc)
    if events is not None:
        hashes &= {h for r in events if r["event"] == "exposed-kept" for h in (r.get("pairs") or []) if isinstance(h, str)}
    return hashes


def exposed_findings(doc: Path, job: dict, sk: dict) -> tuple[list, list]:
    """F7, for a deck for people outside: the exposed findings whose quote is still on a shown line, as (finding, slide,
    line), split into those that wait for the person's exposed card and those whose line the person kept on it against
    every hidden item the finding names."""
    if not is_external(job):
        return [], []
    approved = approved_exposed(doc, job)
    waiting, kept = [], []
    for f in recorded_findings(doc, job):
        at = exposed_line(f, sk) if is_exposed(f) else None
        if at:
            (kept if all(exposed_hash(at[1], h) in approved for h in exposed_items(f, sk)) else waiting).append((f, *at))
    return waiting, kept


def by_line(found: list, sk: dict) -> list[tuple[int, str, list[str], list[str]]]:
    """Exposed findings (finding, slide, line) grouped by shown line, in order: (slide, line, the hidden items the findings
    name, in the hidden list's order, and the quotes that are only part of the line). One card asks about one line."""
    groups: dict[tuple[int, str], tuple[list, list]] = {}
    for f, n, line in found:
        items, parts = groups.setdefault((n, line), ([], []))
        items += [h for h in exposed_items(f, sk) if h not in items]
        quote = lt.flat(f.get("quote"))
        if not lt.whole_line(quote, {lt.norm(line)}) and quote not in parts:
            parts.append(quote)
    sentences, literals = lt.hidden_items(sk)
    every = [lt.flat(h) for h in sentences + literals]
    return [(n, line, sorted(items, key=lambda h: every.index(h) if h in every else len(every)), parts)
            for (n, line), (items, parts) in groups.items()]


def slide_place(n: int, lang: str) -> str:
    """Where a shown line sits, for a card or a note: slide n, or the footer (n = 0)."""
    return ("바닥글" if n == 0 else f"{n}번 장") if lang == "ko" else ("the footer" if n == 0 else f"slide {n}")


def exposed_question(doc: Path, n: int, line: str, items: list[str], parts: list[str], lang: str) -> dict:
    """The exposed card for one shown line: the line and the hidden items word for word, and the two labels."""
    keep, change = EXPOSED_LABELS[lang]
    if lang == "ko":
        ask = f"{doc.name}: 검토자는 {slide_place(n, lang)}의 이 문구가 숨길 것을 드러낸다고 봤습니다. 이 문구를 그대로 보낼까요?"
        body = [f"① 문구: {quoted(line, lang)}", *[f"· 검토자가 짚은 부분: {quoted(q, lang)}" for q in parts],
                f"② 드러난다고 본 숨길 것: {' / '.join(quoted(h, lang) for h in items)}"]
        options = [{"label": keep, "description": "이 문구를 그대로 둔다. 상대가 이것을 알아채도 괜찮다"},
                   {"label": change, "description": "이 문구를 고친다. 고친 문구는 다시 검토를 받는다"}]
    else:
        ask = f"{doc.name}: the reviewer found that this line on {slide_place(n, lang)} gives away what must stay hidden. Send it as it is?"
        body = [f"① Line: {quoted(line, lang)}", *[f"· Quoted: {quoted(q, lang)}" for q in parts],
                f"② What it gives away: {' / '.join(quoted(h, lang) for h in items)}"]
        options = [{"label": keep, "description": "Keep the line as it is: the audience may learn this"},
                   {"label": change, "description": "Change the line; the new line gets a review"}]
    return {"header": EXPOSED_HEADER, "question": ask + NL + NL + NL.join(body), "options": options, "multiSelect": False}


def exposed_cards(doc: Path, job: dict, sk: dict) -> list[tuple[dict, int, str, list[str]]]:
    """The exposed cards still to ask, one per shown line an exposed finding waits on: (card, slide, line, items)."""
    lang = language(confirmed(job)) if confirmed(job) else "en"
    return [(exposed_question(doc, n, line, items, parts, lang), n, line, items)
            for n, line, items, parts in by_line(exposed_findings(doc, job, sk)[0], sk)]


def exposed_block(doc: Path, job: dict, sk: dict) -> list[str]:
    """What next shows while an exposed finding on a shown line waits for the person: the exact cards to ask."""
    cards = [c for c, _, _, _ in exposed_cards(doc, job, sk)]
    if not cards:
        return []
    keep = EXPOSED_LABELS[language(confirmed(job))][0]
    out = [f"{len(cards)} shown line(s) carry an exposed finding (F7): the reviewer found that the audience can infer a hidden item",
           "from them. A resolved reason does not close such a finding. Change the line so that it gives nothing away (the new",
           "copy then needs a review, F6), or let the person decide: ask with AskUserQuestion, exactly this input (at most 4",
           f"questions per call). Only {keep!r} keeps a line, and only these words; the card-answer hook records it, and the stamp,",
           "verify and next name it for the report."]
    for i in range(0, len(cards), 4):
        out.append(json.dumps({"questions": cards[i:i + 4]}, ensure_ascii=False, indent=1))
    return out + [""]


def answer_exposed_card(docs, question: str, answer: str, root: Path | None = None) -> str:
    """Record the person's answer to an exposed card. Called in process by the card-answer hook, the only caller: no
    command keeps an exposed line. The card must be, word for word, a card next prints for a line that waits."""
    said = lt.flat(answer)
    found = []
    for d in docs:
        try:
            job = read_job(paths(d)[0])
            if job["stage"] != "review" or not is_external(job) or not confirmed(job) or not paths(d)[1].is_file():
                continue
            sk = lt.load_skeleton(paths(d)[1])
        except (lt.BadInput, OSError):
            continue
        found += [(d, job, n, line, items) for card, n, line, items in exposed_cards(d, job, sk)
                  if lt.flat(card["question"]) == lt.flat(question)]
    if len(found) != 1:
        return ("exposed: nothing recorded, because " + ("no open deck for people outside has a shown line whose exposed card is this "
                                                         "one, word for word" if not found else "the card fits more than one shown line")
                + f". Ask the card that next prints. The person answered: {said!r}.")
    d, job, n, line, items = found[0]
    pairs = [exposed_hash(line, h) for h in items]
    if said not in EXPOSED_KEEP:
        record(d, "exposed-declined", pairs=pairs)
        return (f"exposed: {line!r} on {slide_place(n, 'en')} of {display(d, root)} is not kept: the person answered {said!r}. Change the line so "
                f"that it gives nothing away; the new copy then needs a review (F6). Then: {ME} check {sh(d)}")
    recs = [r for r in (job.get("exposed") if isinstance(job.get("exposed"), list) else []) if not (isinstance(r, dict) and r.get("hash") in pairs)]
    job["exposed"] = recs + [{"hash": exposed_hash(line, h), "slide": n, "line": line, "hidden": h, "at": now(), "by": "card"} for h in items]
    save_job(d, job)
    record(d, "exposed-kept", pairs=pairs)
    return (f"exposed: the person keeps {line!r} on {slide_place(n, 'en')} of {display(d, root)} as it is. The stamp records it (exposed_kept), "
            f"and verify and next name it for the report. Changing the line asks the card again. Continue: {ME} next {sh(d)}")


def kept_groups(doc: Path, job: dict, sk: dict) -> list[tuple[int, str, list[str], list[str]]]:
    """The shown lines of a deck for people outside that the person kept on the exposed card, grouped as by_line does."""
    return by_line(exposed_findings(doc, job, sk)[1], sk)


def kept_lines(doc: Path, job: dict, sk: dict) -> list[str]:
    """For a deck for people outside: each shown line the person kept on the exposed card, for the report."""
    kept = kept_groups(doc, job, sk)
    if not kept:
        return []
    return [f"Shown lines the person kept on the exposed card although the reviewer found that they give a hidden item away "
            f"(exposed_kept={len(kept)}). Name each in the report:",
            *[f"  - {slide_place(n, 'en')}: {line!r}, which the reviewer found gives away: {' / '.join(items)!r}" for n, line, items, _ in kept]]


def source_file_faults(doc: Path, sk: dict) -> list[tuple[str, str]]:
    """E7: a source_file the skeleton names is a file, relative to the document's folder, that the reviewer is handed."""
    f = sk.get("source_file")
    if f is None:
        return []
    where = source_path(doc, sk)
    if where is None or not where.is_file():
        return [("E7", f"source_file {f!r} is not a file (a path relative to {doc.name}'s folder, or absolute). Name the source deck the "
                       "reviewer reads to check each slide's from, or leave source_file out: then nobody checks it.")]
    return []


def source_note(doc: Path, job: dict) -> list[str]:
    """What next says about the source deck of a deck for people outside: that nothing is compared without one, and
    whether the reviewer can read it."""
    sk_path = paths(doc)[1]
    if not is_external(job) or not sk_path.is_file():
        return []
    try:
        sk = lt.load_skeleton(sk_path)
    except lt.BadInput:
        return []
    if "source_slides" in sk and sk.get("source_slides") is None:
        return ["No source deck is named (source_slides: null), so E7 compares nothing: no slide is checked against a source deck,",
                "by the engine or by the reviewer. Say so when you report.", ""]
    where = source_path(doc, sk)
    if lt.source_count(sk) and (where is None or not where.is_file()):
        return ["No readable source_file is named, so nobody checks that a slide's content is on the pages its from claims. Name the",
                "source deck in source_file, or say so when you report.", ""]
    return []


def source_path(doc: Path, sk: dict) -> Path | None:
    f = sk.get("source_file")
    if not isinstance(f, str) or not f.strip():
        return None
    path = Path(f.strip())
    return path if path.is_absolute() else doc.parent / path


def source_handover(doc: Path, sk: dict) -> list[str]:
    """The lines of a review task that hand the reviewer the source deck the skeleton names, with the command that prints
    a .pptx, or [] when no readable source_file is named."""
    source = source_path(doc, sk)
    if source is None or not source.is_file():
        return []
    return [f"Also give it the source deck the skeleton names: {sh(source.resolve())}."
            + (f" It prints that deck's pages with {ME} pages {sh(source.resolve())}." if source.suffix.lower() == ".pptx" else "")]


def changed_slides(doc: Path, job: dict, sk: dict) -> list[int]:
    """F-2: on a deck for people outside, the slides whose shown copy is not in the shown layer the last review recorded
    (the slides F6 finds unread), or [] for any other job and before a first review."""
    reviews = current_reviews(doc, job) if is_external(job) else []
    return lt.unread_slides(reviews[-1].get("shown"), lt.shown_layer(sk)) if reviews else []


def claimed_from(sk: dict, n: int) -> str:
    """What slide n says about where its content comes from, for a later review round."""
    slides = sk.get("slides") if isinstance(sk.get("slides"), list) else []
    f = slides[n - 1].get("from") if 0 < n <= len(slides) and isinstance(slides[n - 1], dict) else None
    if lt.source_count(sk) is None:
        return "no source deck is named"
    if f == lt.NEW:
        return "new, approved by the person on the added card"
    return f"source pages {', '.join(map(str, f))}" if isinstance(f, list) and f else "no source pages"


def changed_lines(doc: Path, job: dict, sk: dict, changed: list[int], to_reviewer: bool = False) -> list[str]:
    """What a later review round is told about the slides that changed since the last review: which they are, what each
    claims in from, that unsourced and off-stage apply to them, and the source deck. The review task tells the writer;
    shown --hidden tells the reviewer (to_reviewer)."""
    if not changed:
        return []
    listed = "; ".join(f"slide {n} ({claimed_from(sk, n)})" for n in changed)
    source = source_path(doc, sk)
    readable = source is not None and source.is_file()
    who = "also report" if to_reviewer else "the reviewer also reports"
    if not readable:
        src = [("No readable source_file is named" if lt.source_count(sk) is not None else "No source deck is named (source_slides: null)")
               + ", so nobody checks these slides against a source deck" + ("." if to_reviewer else ": say so when you report.")]
    elif to_reviewer:
        src = [f"The source deck: {sh(source.resolve())}."
               + (f" Print its pages with {ME} pages {sh(source.resolve())}." if source.suffix.lower() == ".pptx" else "")]
    else:
        src = source_handover(doc, sk)
    return [f"Slides that changed since the last review, so that no review read them: {listed}. On these slides {who}",
            "content that does not serve the confirmed purpose at this stage (off-stage) and, with the source deck, shown copy that is",
            "not on the pages its from claims (unsourced).", *src]


def card_inputs_disagree(doc: Path, job: dict, version: int) -> str:
    """Why a card-only answer in the job file is not one the log shows the person giving on a card since the job started,
    or "". Only the card-answer hook logs those answers, so one written into the job file by hand does not match. With no
    start in the log (a fresh clone) there is nothing to compare."""
    events = since_last_start(doc)
    if events is None:
        return ""
    for input_id, item in card_only(spec_of(job)).items():
        got = job["inputs"].get(input_id)
        if not got or not lt.applies(item, job["inputs"], version):
            continue
        marks = [r for r in events if r["event"] == "answer" and r.get("id") == input_id]
        if not marks or marks[-1].get("by") != "card" or marks[-1].get("value") != value_hash(got["value"]):
            return (f"The job file holds an answer for {input_id} that the event log does not show the person giving on a card since "
                    f"the job started. Only the card-answer hook records it: ask the card again (header {input_id!r}).")
    return ""


def input_faults(doc: Path, job: dict, version: int | None = None) -> list[tuple[str, str]]:
    """S13 and E1 for the job's inputs, judged by the spec version given (the current one by default)."""
    version = spec_of(job).get("version", 1) if version is None else version
    disagree = card_inputs_disagree(doc, job, version)
    return lt.check_inputs(spec_of(job), job["inputs"], version) + ([("E1", disagree)] if disagree else [])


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


def superseded(doc: Path, job: dict) -> int:
    """How many of the job's review records were recorded before the person confirmed its current purpose. They checked
    the text against an earlier purpose, so they do not back a stamp. The job file counts them when the card confirms;
    the log, when it holds a start for the document, counts the reviews since that start before the last confirmation,
    and the larger count holds, so that editing the job file alone does not bring them back. A purpose confirmed by an
    earlier engine has none."""
    conf = confirmed(job)
    if not conf:
        return 0
    count = conf.get("reviews_before") or 0
    events = since_last_start(doc)
    if events:
        marks = [i for i, r in enumerate(events) if r["event"] == "purpose-confirmed"]
        if marks:
            count = max(count, sum(1 for r in events[:marks[-1]] if r["event"] == "review" and r.get("ok", True)))
    return min(count, len(job["reviews"]))


def current_reviews(doc: Path, job: dict) -> list[dict]:
    """The reviews recorded since the person confirmed the current purpose: the only ones that back a stamp."""
    return job["reviews"][superseded(doc, job):]


def limit_rounds(doc: Path, job: dict) -> int:
    """The review rounds the round limit (F3) counts: every round of the document, less the rounds of this job that came
    before its current purpose. A new purpose needs a new review, so those rounds do not use up the limit."""
    return review_rounds(doc, job) - superseded(doc, job)


def max_reviews(job: dict) -> int:
    """The review rounds a document may take: two, and three for a deck for people outside (F3)."""
    return MAX_REVIEWS_EXTERNAL if is_external(job) else MAX_REVIEWS


def shown_problem(doc: Path, job: dict, sk: dict) -> str:
    """F6: why the shown copy of a deck for people outside is not copy a review read, or "". The last review since the
    current purpose records the shown layer it read; the copy now may differ from it only by deleted lines or slides."""
    reviews = current_reviews(doc, job)
    if not reviews:
        return ""
    read = reviews[-1].get("shown")
    if not isinstance(read, dict) or not isinstance(read.get("slides"), list):
        return (f"No review read the shown copy of {doc.name}: its last review recorded no shown layer, so nothing shows that a "
                f"reviewer read the words the audience will see. The stamp needs a review of the final shown copy: {ME} next {sh(doc)}")
    unread = lt.unread_lines(read, lt.shown_layer(sk))
    if not unread:
        return ""
    more = f" and {len(unread) - 1} more line(s)" if len(unread) > 1 else ""
    return (f"The shown copy of {doc.name} changed after the last review: {lt.clip(unread[0], 70)!r}{more} is not in the copy the "
            f"reviewer read, and only deleted lines or slides keep a review. The stamp needs a review of the final shown copy: "
            f"{ME} next {sh(doc)}")


def after_the_limit(doc: Path, job: dict) -> str:
    """What to do once the review rounds are used: stamp, unless no review of this job can back a stamp (no review of
    its own, or F6 on a deck for people outside), and then report the document as a draft."""
    sk_path = paths(doc)[1]
    if not current_reviews(doc, job):
        why = "This job has no review of its own, so it cannot be stamped."
    else:
        unread = shown_problem(doc, job, lt.load_skeleton(sk_path)) if is_external(job) and sk_path.is_file() else ""
        if not unread:
            return f"Fix or resolve what is open and stamp: {ME} stamp {sh(doc)}"
        why = f"{unread.split(': ' + ME)[0]}, and no round is left for it, so this job cannot be stamped (F6)."
    return f"{why} Report the document to the person as a draft and say why; do not stamp it some other way."


def purpose_changed(doc: Path) -> str:
    return (f"The purpose changed after the last review: the person confirmed a new purpose, and no review since has checked "
            f"{doc.name} against it. A new independent review is needed: {ME} next {sh(doc)}")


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
        if isinstance(ev.get("shown"), str) and (not isinstance(rec.get("shown"), dict) or lt.layer_hash(rec["shown"]) != ev["shown"]):
            return head + f"the shown copy review {n} read is not the one the log recorded." + tail
    return ""


def job_problem(doc: Path, job: dict, sk: dict) -> str:
    """Why a stamped job does not back its stamp, or "": it needs a review and inputs that pass intake (unless the stamp
    was migrated from a job the previous engine ran), and it must agree with the log."""
    stamp = sk.get("stamp") or {}
    if not stamp.get("migrated"):
        if not job["reviews"]:
            return f"The stamp matches, but the job for {doc.name} records no review, so the stamp is not backed by one."
        # A stamp is judged by the spec version it records, inside its hash: one written before an input existed (no
        # spec_version, so 1) is not asked for it. Any job that is not stamped is judged by the current spec.
        if input_faults(doc, job, stamp.get("spec_version", 1)):
            return f"The stamp matches, but the job for {doc.name} holds inputs that do not pass intake, so the stamp is not backed by them."
        if "exposure" in stamp and stamp["exposure"] != lt.exposure_of(job["inputs"]):
            return (f"The stamp of {doc.name} records exposure={stamp['exposure']}, but the person's answer in its job reads "
                    f"{lt.exposure_of(job['inputs'])}, so the stamp is not backed by it.")
        missing = lt.unapproved(sk, approved_added(doc, job)) if stamp.get("exposure") == "external" else []
        if missing:
            return (f"Slide {missing[0]} of {doc.name} is marked new, and its job holds no approval of its words from the person's added "
                    "card that the log confirms, so the stamp is not backed by one.")
        conf = confirmed(job)
        if not conf:
            return (f"The stamp matches, but the job for {doc.name} holds no purpose the person confirmed, so it does not count as "
                    f"stamped. Register the purpose and ask the card: {register_line(doc)}")
        channel = conf.get("by")
        if (stamp.get("purpose") not in PURPOSE_CHANNELS or stamp.get("purpose") != channel
                or stamp.get("purpose_confirmed") != conf.get("at")):
            return f"The stamp of {doc.name} does not record the purpose confirmation its job holds, so the stamp is not backed by it."
        if not current_reviews(doc, job):
            return "The stamp matches, but it is not backed by a review. " + purpose_changed(doc)
        if stamp.get("exposure") == "external":
            unread = shown_problem(doc, job, sk)
            if unread:
                return "The stamp matches, but it carries shown copy no review read (F6). " + unread
            # F7: a stamp written before the exposed card existed has no exposed_kept, and keeps none
            waiting = exposed_findings(doc, job, sk)[0]
            if waiting:
                return (f"The stamp matches, but {doc.name} shows {waiting[0][2]!r} on {slide_place(waiting[0][1], 'en')}, which an exposed "
                        "finding quotes, and the person did not keep it on the exposed card that the log confirms (F7). A resolved "
                        "reason does not close it.")
            kept = len(kept_groups(doc, job, sk))
            if stamp.get("exposed_kept", 0) != kept:
                return (f"The stamp of {doc.name} records exposed_kept={stamp.get('exposed_kept', 0)}, but its job holds {kept} shown "
                        "line(s) the person kept on the exposed card that the log confirms (F7), so the stamp is not backed by them.")
        fails = lt.check_purpose(sk, conf)
        if fails:
            return fails[0][1]
        problem = purpose_disagrees(doc, job)
        if problem:
            return problem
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
    if "assembled" in job and not (isinstance(job["assembled"], dict) and isinstance(job["assembled"].get("sha256"), str)):
        return "assembled must be an object {sha256}: the hash of the text assemble last wrote"
    purpose = job.get("purpose")
    if purpose is not None:
        if not isinstance(purpose, dict):
            return "purpose must be an object {proposal, confirmed, corrections}"
        for k in ("proposal", "confirmed"):
            v = purpose.get(k)
            if v is not None and not (isinstance(v, dict) and all(isinstance(v.get(x), str) for x in PARTS)):
                return f"purpose.{k} must be null or an object with the four parts {', '.join(PARTS)} as text"
        if purpose.get("confirmed") is not None and not isinstance(purpose["confirmed"].get("at"), str):
            return "purpose.confirmed must carry the time the person confirmed it, as text (at)"
        before = (purpose.get("confirmed") or {}).get("reviews_before", 0)
        if isinstance(before, bool) or not isinstance(before, int) or before < 0:
            return "purpose.confirmed.reviews_before must be the number of review records the job held when the person confirmed it"
        found = purpose.get("corrections", [])
        if not isinstance(found, list) or not all(isinstance(x, dict) and isinstance(x.get("text"), str) for x in found):
            return "purpose.corrections must be a list of {text, at}"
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
    purpose = purpose_gate(doc, job)
    if stage == "intake":
        return [("O2", purpose)] if purpose else input_faults(doc, job)
    if not sk_path.is_file():
        # The skeleton carries the confirmed purpose, so it cannot be written before the person confirms one.
        return [("O2", purpose)] if purpose else input_faults(doc, job) + [("G1", f"No skeleton file: {sk_path.name}. Write the skeleton before the prose.")]
    sk = lt.load_skeleton(sk_path)
    fails = ([("O2", purpose)] if purpose else []) + input_faults(doc, job) + lt.check_purpose(sk, confirmed(job))
    fails += lt.check_skeleton(sk) + lt.check_task(sk, spec)
    deck = spec.get("output") == "deck"
    external = is_external(job)
    if deck:
        fails += lt.check_slides(sk, external)
        if external:
            fails += (lt.check_layers(sk, must_hide(job)) + lt.check_shown(sk, spec["shown_limits"])
                      + lt.check_added(sk, approved_added(doc, job)) + source_file_faults(doc, sk))
        elif sk.get("exposure") not in (None, "internal"):
            fails.append(("E2", f"The skeleton says exposure: {sk.get('exposure')!r}, but the person's answer reads "
                                f"{lt.exposure_of(job['inputs']) or 'nothing yet'}. Only the person's answer sets it."))
    if stage == "skeleton":
        if has_text(doc) and not job.get("adopted"):
            fails.append(("O1", f"{doc.name} already has text, but the skeleton has not passed. Move the text away, pass the skeleton, "
                                f"then write from it. The stamp will record skeleton_first: false, because the text came first."))
        return fails
    if not has_text(doc):
        return fails + [("G1", f"{doc.name} is empty. Write it from the skeleton.")]
    text = lt.read_doc(doc)
    return fails + lt.check_doc(text, sk) + (lt.check_storyline(text, sk, external) if deck else [])


def is_external(job: dict) -> bool:
    """A deck for people outside: the task is a deck and the person's exposure answer reads external. Nothing else turns the
    external rules on or off: no flag, no skeleton field, no command."""
    return spec_of(job).get("output") == "deck" and lt.exposure_of(job["inputs"]) == "external"


def must_hide(job: dict) -> list[tuple[str, str]]:
    """What the hidden list of an external deck must carry word for word: the person's hidden answer and the goal."""
    return [(what, job["inputs"][k]["value"]) for what, k in (("person's hidden answer", "hidden"), ("goal input", "goal"))
            if k in job["inputs"]]


def template(spec: dict, purpose: dict, inputs: dict | None = None) -> str:
    """A skeleton to fill in, shaped for the task and carrying the confirmed purpose, so the agent does not have to look
    the format up."""
    qtypes = spec["question_types"]
    sk: dict = {"purpose": parts_of(purpose),
                "questions": [{"text": "<the question, one sentence ending in ?>", "type": "|".join(qtypes)}],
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
    if spec.get("output") == "deck" and lt.exposure_of(inputs or {}) == "external":
        inputs = inputs or {}
        sk["exposure"] = "external"
        sk["hidden"] = [inputs[k]["value"] for k in ("hidden", "goal") if k in inputs] + [
            "<any other sentence the audience must not learn>", {"literal": "<optional: a phrase or number that must never appear>"}]
        sk["names"] = ["<optional: proper names the audience may see (theirs, ours, the product): a run made only of these words "
                       "does not count as giving a hidden sentence away>"]
        sk["slides"] = [{"point": "<the point of the slide, as a sentence: hidden logic, never put on the slide>",
                         "proves": "<a group title, question or conclusion>", "evidence": "<the one chart, table or few lines>",
                         "source": "<needed when there is a number>",
                         "shown": {"headline": "<every word of the headline the audience sees: short, no polite ending>",
                                   "body": ["<each other line the audience sees; [] when none. One table, if any, goes in table: rows of cells>"]}}]
        sk["slides"][0] = {**{k: v for k, v in sk["slides"][0].items() if k != "shown"},
                           "from": "<the pages of the source deck this slide's content comes from, as a list such as [3], or \"new\" "
                                   "for content it lacks (the person approves a new slide on the added card); leave from out when "
                                   "source_slides is null>",
                           "shown": sk["slides"][0]["shown"]}
        sk["source_slides"] = "<the number of slides in the source deck the material names, or null when it names none>"
        sk["source_file"] = "<optional: the path of the source deck, so the reviewer can check each slide against the pages it claims>"
        sk["footer"] = "<optional: the footer text on every slide>"
    elif spec.get("output") == "deck":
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


def shown_now(doc: Path, job: dict) -> set[str] | None:
    """The whole shown lines of an external deck as they are now (lt.shown_set), or None for any other job."""
    sk_path = paths(doc)[1]
    return lt.shown_set(lt.load_skeleton(sk_path)) if is_external(job) and sk_path.is_file() else None


def open_findings(doc: Path, job: dict) -> list[dict]:
    """A kept finding closes only when its quoted words are gone (from the document, or on an external deck from the shown
    lines, lt.quote_present) or it carries a resolved reason. The kept findings live in the job, so deleting or emptying
    the findings file closes nothing."""
    body = lt.norm(lt.read_doc(doc)) if doc.is_file() else ""
    lines = shown_now(doc, job)
    # F7: an exposed finding whose line the audience still sees closes only by the person's exposed card, never by resolved
    waiting, kept = exposed_findings(doc, job, lt.load_skeleton(paths(doc)[1])) if lines is not None else ([], [])
    wait = {finding_key(f) for f, _, _ in waiting}
    card = wait | {finding_key(f) for f, _, _ in kept}
    reasons = {finding_key(f) for f in lt.load_findings(paths(doc)[2]) if lt.is_resolved(f)} if paths(doc)[2].is_file() else set()
    return [f for f in recorded_findings(doc, job)
            if finding_key(f) in wait or (finding_key(f) not in card and lt.quote_present(f.get("quote"), body, lines)
                                          and not lt.is_resolved(f) and finding_key(f) not in reasons)]


CLOSE = ("A finding closes when its quoted words are no longer in the document. If you dealt with it and the quoted words stay "
         "(you added text elsewhere, or the quote is the question itself), add 'resolved': '<what you changed, or why the finding is wrong>' "
         "to it in the findings file (add the finding back if the file no longer holds it). The reason must be "
         + lt.RESOLVED_HOW + ". Deleting a finding or the file closes nothing. On a deck for people outside, an exposed finding on a "
         "line the audience sees closes only when the line changes or the person keeps it on the exposed card next prints (F7).")


def list_open(found: list[dict]) -> list[str]:
    return [f"  open [{f.get('rule')}] {str(f.get('quote'))[:90]!r}" for f in found]


def hand_out(doc: Path, job: dict) -> None:
    """Record the text the review task is handed out for, so that review refuses findings about any other text."""
    if job["stage"] != "review" or limit_rounds(doc, job) >= max_reviews(job):
        return
    target = content(doc)
    if target and job.get("review_target") != target:
        job["review_target"] = target
        save_job(doc, job)


def purpose_step(doc: Path, job: dict) -> str:
    """What `next` shows until the person confirmed the purpose: how to register it, then the exact card to ask."""
    spec, stage = spec_of(job), job["stage"]
    d = sh(doc)
    lines = [f"STAGE {stage} ({STAGES.index(stage) + 1} of {len(STAGES)}) - task {spec['task']} - {doc.name}", "",
             "PURPOSE FIRST. Nothing in this job moves, and nothing is written, until the person confirms its purpose.", ""]
    corrections = purpose_block(job)["corrections"]
    if corrections:
        lines += ["The person corrected earlier proposals. Take the last correction in:",
                  *[f"  {c.get('at', '')}  {c['text']!r}" for c in corrections[-3:]], ""]
    prop = proposal(job)
    # The ask stays off a deck for people outside, so its end state must not need it. An internal deck may state its ask;
    # before the person answered exposure the note says when it applies.
    exposure = lt.exposure_of(job["inputs"]) if spec.get("output") == "deck" else "internal"
    deck = [] if exposure == "internal" else [
        ("This deck is for people outside. Its" if exposure == "external" else "If people outside your organisation will see this deck, its")
        + " end state must not need the deck to state the", "presenter's own ask (not 'the deck asks for a second meeting'): the "
        "ask is the presenter's to make in the room, and a deck for", "people outside hides it. Write the end state as what can be "
        "seen once the deck has done its work, such as the audience", "asking the next question."]
    if not prop:
        return NL.join(lines + [
            "Draft the four parts from what the person said, in their language. Leave none blank and add nothing they did not say:",
            "the draft is a proposal, and it becomes the purpose only when the person confirms it.",
            *[f"  {k:<8} {PART_HELP[k]}" for k in PARTS], *deck,
            f"Register it: {register_line(doc)}",
            f"Then: {ME} next {d}  (it prints the card to ask)"])
    card = purpose_card(prop)
    yes, no = card["options"][0]["label"], card["options"][1]["label"]
    return NL.join(lines + [
        "Registered proposal (not yet the purpose):", *[f"  {k:<8} {prop[k]}" for k in PARTS], "",
        *([*deck, ("If people outside will see it and this" if exposure != "external" else "If this")
           + " end state needs the deck to state the ask, register a new proposal before you ask the card.", ""] if deck else []),
        "Ask the person with AskUserQuestion or AskQuestion. Use exactly this card, as the only question of the call:",
        json.dumps(card, ensure_ascii=False, indent=1),
        f"A person channel records the answer: {yes!r} confirms this purpose. {no!r}, or anything the person types, is kept",
        "as a correction: register a new proposal that takes it in, and ask again. A card that does not show these four parts",
        "word for word confirms nothing.",
        "Confirmation channels: the card-answer hook (Claude Code AskUserQuestion / Grok AskQuestion), the person's next",
        f"chat message that says {yes!r} or {no!r} in their own words (prompt-confirm hook), or the person running",
        f"{ME} confirm-purpose {d} in an interactive terminal. Unattended bots may use adopt-purpose from an approved",
        "work definition. A non-interactive agent command cannot confirm a purpose, and the job stays here until one of",
        "those channels does.",
        f"After the answer: {ME} next {d}"])


def migrated_step(doc: Path, job: dict) -> str | None:
    """What `next` shows for a stamped job whose valid stamp was migrated from the earlier format, which recorded no
    purpose, or None for any other job. Registering a purpose removes the stamp, so it is the step before an edit only."""
    sk_path = paths(doc)[1]
    if job["stage"] != "stamped" or not sk_path.is_file() or not (lt.load_skeleton(sk_path).get("stamp") or {}).get("migrated"):
        return None
    if unverified(doc):
        return None
    return NL.join([f"STAGE stamped ({len(STAGES)} of {len(STAGES)}) - task {spec_of(job)['task']} - {doc.name}", "",
                    "Stamped. The stamp was migrated from the earlier format, which recorded no purpose for this document. verify passes:",
                    "report it as stamped (migrated, no purpose recorded), and leave it as it is while nothing needs to change.",
                    "Any edit voids the stamp. A purpose must be confirmed only before the next edit: then register one and ask the card",
                    f"that next prints: {register_line(doc)}",
                    "Registering removes the stamp and moves the job back to intake, so do it only when the document is about to change."])


def guidance(doc: Path, job: dict) -> str:
    conf = confirmed(job)
    if not conf:
        return migrated_step(doc, job) or purpose_step(doc, job)
    purpose = [f"{label:<9}{conf[k]}" for label, k in zip(("Why:", "For:", "Achieve:", "State:"), PARTS)]
    return NL.join(purpose + [GATES_ARE_NOT_THE_GOAL, "", stage_guidance(doc, job, conf)])


def assemble_block(doc: Path) -> list[str]:
    """The draft stage's first way to write a markdown document: a fragments file, then assemble."""
    try:
        start = ["Start from this. Replace every <...>: assemble refuses one left in place.",
                 lt_doc.template_text(lt.load_skeleton(paths(doc)[1]))]
    except (lt.BadInput, OSError) as e:
        start = [f"The template of the fragments file needs a readable skeleton, and this one is not: {e}"]
    return [f"A. Assemble it (the default): write {sh(fragments_of(doc))}, then run {ME} assemble {sh(doc)}. assemble lays the",
            "skeleton out in one fixed layout with its words as they are, adds what the fragments file gives, writes the document",
            "and runs check. The document holds nothing else, so anything the reader needs goes in the skeleton.",
            "- title names the subject; the conclusion line under it gives the answer, so the title does not repeat it.",
            "- ask says what you need from the reader, and by when. Each group gets one takeaway sentence: what it shows.",
            "- A list holds at most 5 items: put a group's items under labels by topic with parts (indexes into its items), and",
            "  the skeleton's risks or unverified list the same way under the top-level keys risks and unverified.",
            "- Steps (who does what by when) belong in the skeleton's method, which is laid out as a table; written into a group",
            "  they read as judgments. Show each step in the group whose subject it serves (steps, steps_takeaway), not in the",
            "  one whose dates hold its deadline. Steps no group shows follow the groups, with method.takeaway.",
            "- The evaluation goes in a group (evaluation.in) or right after one (evaluation.after): after the facts it rests on,",
            "  before the steps.",
            "- To change the wording, change the skeleton or the fragments file and assemble again. assemble refuses to overwrite a",
            "  hand edit, and the stamp claims assembled only when the document is exactly what assemble makes.",
            "- Do not count items in a takeaway or a close ('three points'): the layout splits a group's items by kind or by your",
            "  labels, and D8 compares a stated count with the list under it.",
            *start, ""]


def stage_guidance(doc: Path, job: dict, conf: dict) -> str:
    spec, stage = spec_of(job), job["stage"]
    d = sh(doc)
    job_path, sk_path, findings_path = paths(doc)
    head = f"STAGE {stage} ({STAGES.index(stage) + 1} of {len(STAGES)}) - task {spec['task']} - {doc.name}\n"
    thinking = ", ".join(sh(ROOT / "skills" / s / "SKILL.md") for s in spec.get("thinking", []))
    if stage == "intake":
        version, cards = spec.get("version", 1), card_only(spec)
        lines = [head]
        if cards:
            lines += [f"{', '.join(cards)}: the person's own answer only, on a card; never assume or guess these. The card-answer hook",
                      "records them and the answer command refuses them, so no guess and no document can fill them.", ""]
        lines += ["Fill each other input from the conversation and the documents first. Ask the person only for what is left,",
                  "in their language, in one message.",
                  "In Claude Code use AskUserQuestion: one question per open input, the header set to the input id, and 2 to 4 options that are",
                  "likely answers drawn from the context. The person can always choose Other and type their own.",
                  "If the person told you not to ask, or cannot be asked, record your best guess for such an input as assumed. It is",
                  "reported as unverified. The purpose is never assumed: it is the person's"
                  + (f", and neither {' nor '.join(cards)} is ever assumed." if cards else "."), ""]
        for item in spec["inputs"]:
            got = job["inputs"].get(item["id"])
            if not lt.applies(item, job["inputs"], version):
                lines.append(f"  [{item['id']}] not asked: only for an {item['when']} deck.")
                continue
            mark = f"answered ({got['source']}{', card' if got.get('by') == 'card' else ''})" if got else "OPEN"
            lines.append(f"  [{item['id']}] {mark}{' (the person, on a card only)' if item['id'] in cards else ''}: {item['ask']}  Why: {item['why']}")
        asked = intake_card(doc, job)
        if asked:
            lines += ["", "Ask the person with AskUserQuestion. Use exactly this input, as one call. In the hidden question, replace each",
                      "option in <...> with a likely answer drawn from the conversation; change nothing else:",
                      json.dumps(asked, ensure_ascii=False, indent=1),
                      f"Only an exact exposure label counts ({' / '.join(EXPOSURE_READS)}); text the person types records nothing, and",
                      "you ask again. hidden is the person's own words: the option they pick, or the text they type."]
        lines += ["", f"Record each one{' (not ' + ' or '.join(cards) + ')' if cards else ''}: {ME} answer {d} <id> "
                      "--source user|document|assumed --value=\"...\"", f"Then: {ME} check {d}"]
        return "\n".join(lines)
    if stage == "skeleton":
        return "\n".join([head, f"Write the reasoning skeleton to {sh(sk_path)}. Write no prose yet: {doc.name} must stay empty until this passes.",
                          "Fill this in. Where a value shows choices (a|b), pick one. Leave out the keys marked 'only for' a case that is not yours.",
                          ("This task uses the explain form: options, criteria and matrix are required." if spec["form"] == "explain" else
                           "This task uses the parallel form: there are no options, criteria or matrix." if spec["form"] == "parallel" else
                           "Form: use explain (options, criteria, matrix) for a which question or whenever you compare options; otherwise parallel, "
                           "and leave out options, criteria, matrix, choice and because."),
                          "An item is a fact with a source, a judgment with a criterion, or an unknown with find (how it could be found out).",
                          "purpose is the purpose the person confirmed: keep it word for word (S15).",
                          *(["The person answered that people outside will see this deck. Each slide has two layers: point, the hidden claim",
                             "that makes the argument, and shown, every word the audience will see on the slide (E2). hidden lists what the",
                             "audience must not learn; it starts with the person's hidden answer and the goal, word for word. Nothing in shown",
                             "may give a hidden item away (E6). Declare source_slides, and for each slide in from the source deck's pages its",
                             "content comes from, or new: a new slide goes in only when the person approves it on the added card (E7)."]
                            if is_external(job) else []),
                          *added_block(doc, job), *source_note(doc, job),
                          template(spec, conf, job["inputs"]),
                          f"Read the task guide: {sh(spec['guide'])}",
                          (f"Background, only if you need it: {thinking}" if thinking else ""),
                          f"Then: {ME} check {d}"])
    if stage == "draft":
        assemble = [] if spec.get("output") == "deck" else assemble_block(doc)
        return "\n".join([head, *added_block(doc, job), *source_note(doc, job), *assemble,
                          f"{'B. ' if assemble else ''}Write {d} from the skeleton{' by hand instead' if assemble else ''}.",
                          "- Copy conclusion.text word for word into the first 12 non-empty lines.",
                          "- Every group title appears in a heading. Other headings from the guide's shape are allowed around them.",
                          "- A takeaway line ('Takeaway: ...') sits within three lines above each table or code block.",
                          "- A sentence that claims a change carries a number. No flat list has more than 5 items.",
                          *(["This deck is for people outside, so the storyline is the presenter's and is never sent (E8):",
                             "- Its first three lines say it is for the presenter only ('For the presenter only' or '발표자 전용').",
                             "- A section above slide 1 lists every item of hidden, word for word.",
                             "- The numbered items are the shown headlines, in order (L3). Under each: the shown body lines as bullets,",
                             "  then the hidden part on lines marked hidden: '- Hidden point: <point>', evidence and source."]
                            if is_external(job) else []),
                          "If you later change the conclusion or a group title, change the skeleton and the document together.",
                          "In Claude Code a hook reruns these rules after every write. While you are mid-edit, finish the edit, then run check.",
                          f"Shape and common failures: {sh(spec['guide'])}", f"Then: {ME} check {d}"])
    if stage == "review":
        reviews, rounds, limit = current_reviews(doc, job), limit_rounds(doc, job), max_reviews(job)
        external = is_external(job)
        lines = [head, *added_block(doc, job), *source_note(doc, job)]
        sk = lt.load_skeleton(sk_path) if sk_path.is_file() else {}
        handed =["The review counts for the text it was handed out for. If you edit the document or the skeleton before you run review,",
                  "the engine refuses the findings: get a fresh review of the current text, or re-run next."]
        task = [f"give it the paths {sh(doc.resolve())} and {sh(sk_path.resolve())}, and besides them only what this task names below;",
                "nothing from the conversation. Do not review your own text.",
                f"Save its JSON array as {sh(findings_path)}, then run: {ME} review {d}",
                *(["This deck is for people outside. Also give the reviewer this command, which prints only what the audience sees:",
                   f"  {ME} shown {sh(doc.resolve())}",
                   "It runs it first and, before it opens either path, writes down what it believes the presenter wants and plans",
                   "({\"rule\": \"inferred\", \"wants\": ..., \"plans\": ...} in its array; review refuses an array without it, F5)."]
                  if external else []),
                *([*source_handover(doc, sk), "It reads the pages each slide claims in from and reports a slide whose shown copy is not",
                   "on them (unsourced)."] if external and source_handover(doc, sk) else []),
                *handed]
        # A later round on a deck for people outside reads the shown copy, so it costs little: the first round read the rest.
        # Slides whose shown copy no review read yet (added or rewritten since) also get the source deck and the purpose (F-2).
        changed = changed_slides(doc, job, sk) if external else []
        later = [f"give it only these commands{', and the source deck below' if changed and source_handover(doc, sk) else ''}, not the "
                 f"paths of the document or the skeleton. First {ME} shown {sh(doc.resolve())}:",
                 "from that alone it writes its inference ({\"rule\": \"inferred\", \"wants\": ..., \"plans\": ...}, F5). Only then",
                 f"{ME} shown {sh(doc.resolve())} --hidden, which prints the hidden list and the last round's inference"
                 + (", then the confirmed purpose and the slides that changed, each with what its from claims." if changed else "."),
                 "It reads nothing else, and reports shown lines that give a hidden item away (exposed), explain instead of landing",
                 "(wordy) or read as ungrammatical or machine-written (broken). Do not review your own text.",
                 *changed_lines(doc, job, sk, changed),
                 f"Save its JSON array as {sh(findings_path)}, then run: {ME} review {d}", *handed]
        if not reviews and rounds >= limit:
            lines += [f"This document already had {rounds} review rounds in earlier jobs (the log counts them across jobs), and the limit "
                      f"is {limit}.", "This job has no review of its own, so it cannot be stamped. Report the document as a draft and say why."]
        elif not reviews:
            if job["reviews"]:
                lines += [f"The purpose changed after the last review: the {len(job['reviews'])} review(s) this job recorded checked the text",
                          "against an earlier purpose, so they do not back a stamp. Run a new independent review against the purpose above."]
            lines += ["Get an independent review. Spawn the logic-adversary agent (" + sh(ROOT / "agents/logic-adversary.md") + ")",
                      "(agent type logicstack:logic-adversary in Claude Code) and " + task[0], *task[1:]]
        else:
            found = open_findings(doc, job)
            current = reviews[-1].get("target") == content(doc)
            unread = shown_problem(doc, job, sk) if external else ""
            lines += [f"Review rounds so far: {rounds} of {limit}" + (" since the person confirmed the current purpose" if superseded(doc, job) else "")
                      + f". Open findings: {len(found)}. The last review read "
                      + ("this text." if current else "an earlier text (the document or the skeleton changed since)."),
                      *list_open(found),
                      *([("This document was assembled: deal with each finding in the skeleton or the fragments file, then run "
                          f"{ME} assemble {d} again. " if is_assembled(doc, job) else "Deal with each finding in the document. ")
                         + CLOSE] if found else []),
                      *exposed_block(doc, job, sk),
                      *([f"From the shown copy alone the reviewer inferred that you want: {reviews[-1]['inferred']['wants']!r}",
                         f"and plan: {reviews[-1]['inferred']['plans']!r}. Compare it with hidden: what it got right, the slides give away.",
                         "A missing finding is answered by asking the person on the added card, never by adding a slide alone: a slide",
                         "whose content the source deck lacks is marked new, and the card next prints asks the person (E7)."]
                        if external and isinstance(reviews[-1].get("inferred"), dict) else [])]
            if unread and rounds < limit:
                lines += [f"F6: {unread.split(': ' + ME)[0]}.",
                          f"Get that review now, a later round ({rounds + 1} of {limit}). First run {ME} next {d} so that the engine hands",
                          "out the current text, then spawn the logic-adversary agent and " + later[0], *later[1:],
                          "Edits to the hidden layer or the storyline alone, and deleted shown lines, need no new review."]
            elif unread:
                lines += [f"All {limit} review rounds are used, and the shown copy changed after the last one, so this job cannot be stamped (F6).",
                          f"{unread.split(': ' + ME)[0]}.",
                          "Report it to the person as a draft: name the shown lines no review read and the findings still open, and let",
                          "the person decide. Do not stamp it some other way."]
            else:
                lines += [f"Then stamp: {ME} stamp {d}",
                          ("The stamp records reviewed: before-edit when the skeleton or the storyline changed after the review. For this deck"
                           " the shown copy is the one the review read; only hidden-layer or storyline edits and deleted lines came after it."
                           if external else
                           "The stamp records reviewed: before-edit when you edited after the review. That is the normal case: report it as it is.")]
                if rounds < limit:
                    lines += [f"Do not start another review on your own. One more round is accepted ({limit} in total) only when the person asked",
                              f"for a review of the final text. For it, first run {ME} next {d} so that the engine hands out the current text,",
                              "then spawn the reviewer again and " + (later if external else task)[0], *(later if external else task)[1:]]
                else:
                    lines += [f"No further review round is accepted ({limit} in total)."]
        return "\n".join(lines)
    sk = lt.load_skeleton(sk_path) if sk_path.is_file() else {}
    status = deck_status(doc, job, sk) if sk else ""
    kept = kept_lines(doc, job, sk) if sk else []
    return "\n".join([head, *([status, "This deck is for people outside: the storyline is the presenter's and is never sent. The job is",
                               "not finished until the deck file that will be sent passes the deck check.", ""] if status else []),
                      *([*kept, ""] if kept else []),
                      "Stamped. Report against the purpose above: what this document now makes possible, and what still has to",
                      "happen for the end state to be reached. Then report which gates ran, the stamp's reviewed value, and the assumed inputs.",
                      f"Any edit voids the stamp. After an edit run: {ME} check {d}",
                      *([f"This document was assembled: to change it, change the skeleton or the fragments file and run {ME} assemble {d}."]
                        if is_assembled(doc, job) else []),
                      f"If the purpose turns out to be wrong, register a new one ({ME} purpose {d} ...): it clears the confirmation",
                      "and moves the job back to intake."])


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
    job = {"task": a.task, "stage": "intake", "adopted": bool(a.adopt), "inputs": {}, "reviews": [], "started": now()}
    notes = []
    if not a.adopt and had_text(earlier):
        job["text_before_skeleton"] = True
        notes.append(f"An earlier job for {doc.name} had text, so this job's stamp will record skeleton_first: false.")
    used = sum(1 for r in earlier if r["event"] == "review")
    if used:
        notes.append(f"Earlier jobs for {doc.name} used {used} review round(s) of the {MAX_REVIEWS} a document takes ({MAX_REVIEWS_EXTERNAL} for a "
                     "deck for people outside); restarting does not reset them.")
    save_job(doc, job)
    record(doc, "start", task=a.task, adopted=bool(a.adopt), text=text)
    print("\n".join(notes + [guidance(doc, job)]))
    return 0


def cmd_purpose(a) -> int:
    """Register the four parts as a proposal. It never confirms: the person does, on the card, through the hook."""
    doc = Path(a.doc)
    job = load_job(doc)
    refuse_unless(job, "purpose", doc)
    parts = {"why": a.why, "for": a.for_, "achieve": a.achieve, "state": a.state}
    faults = purpose_faults(parts)
    if faults:
        raise Refused("The purpose is not registered. " + " ".join(faults) + f" Then: {register_line(doc)}")
    parts = {k: v.strip() for k, v in parts.items()}
    block, was = purpose_block(job), job["stage"]
    if same_purpose(block["confirmed"], parts):
        print(f"This is already the purpose the person confirmed for {doc.name}. Nothing changed.")
        print(guidance(doc, job))
        return 0
    reset = bool(block["confirmed"]) or was != "intake"
    notes = []
    if reset:
        notes.append(f"The job was in stage {was}" + (" with a confirmed purpose" if block["confirmed"] else "")
                     + ". A new proposal clears the confirmation and moves the job back to intake, because everything after "
                     "intake was built for the old purpose." + (" The stamp is removed." if was == "stamped" else ""))
        if has_text(doc) and not job.get("adopted"):
            notes.append(f"{doc.name} has text written for the old purpose, so the skeleton stage will ask you (O1) to move the file "
                         f"away before the skeleton for the new purpose passes: move it, pass the skeleton, then bring the text back. "
                         f"Stay in this job. Reviews made before the new purpose do not count against its review rounds here, but a "
                         f"dropped job loses that: a job started again (also with --adopt) counts every earlier review of {doc.name}, "
                         f"and a document that already used its rounds could then never be stamped.")
        job["stage"] = "intake"
        job.pop("review_target", None)
        sk_path = paths(doc)[1]
        if sk_path.is_file():
            try:
                sk = lt.read_json(sk_path, "skeleton")
            except lt.BadInput:
                sk = None
            if isinstance(sk, dict) and "stamp" in sk:
                sk.pop("stamp")
                write_json(sk_path, sk)
    block.update(proposal={**parts, "at": now()}, confirmed=None)
    job["purpose"] = block
    save_job(doc, job)
    record(doc, "purpose-proposed", reset=reset)
    print(NL.join(notes + ["Registered as a proposal. It is not the purpose until the person confirms it.", "",
                           guidance(doc, job)]))
    return 0


def cmd_confirm_purpose(a) -> int:
    """Interactive TTY only: the person confirms the registered proposal for one document."""
    if not sys.stdin.isatty() or not sys.stdout.isatty():
        raise Refused("confirm-purpose runs only in an interactive terminal (a real TTY). Pipe or agent shell input cannot "
                      "confirm a purpose. Use a card hook, a prompt-confirm hook, or have the person run this themselves.")
    doc = Path(a.doc)
    job = load_job(doc)
    prop = proposal(job)
    if confirmed(job):
        print(f"The purpose of {doc.name} is already confirmed. Continue: {ME} next {sh(doc)}")
        print(guidance(doc, job))
        return 0
    if not prop:
        raise Refused(f"No purpose proposal is registered for {doc.name}. Register one first: {register_line(doc)}")
    card = purpose_card(prop)
    yes, no = card["options"][0]["label"], card["options"][1]["label"]
    print("Registered proposal (not yet the purpose):")
    for k in PARTS:
        print(f"  {k:<8} {prop[k]}")
    print(f"\nConfirm this purpose? Type {yes!r} to confirm, or {no!r} (or other text) to correct.")
    try:
        answer = input("> ").strip()
    except EOFError as e:
        raise Refused("confirm-purpose got no answer from the terminal.") from e
    if not answer:
        raise Refused("confirm-purpose needs an answer. Nothing was recorded.")
    note = confirm_purpose_from_person([doc], card["question"], answer, channel="tty")
    print(note)
    if "confirmed by the person" in note:
        print(guidance(doc, load_job(doc)))
        return 0
    return 1


def work_definition_purpose(path: Path) -> tuple[dict, str]:
    """The four purpose parts from an approved work definition, and a short hash of that definition file."""
    data = lt.read_json(path, "work definition")
    if not isinstance(data, dict):
        raise lt.BadInput(f"{path}: a work definition must be a JSON object.")
    block = data.get("purpose") if isinstance(data.get("purpose"), dict) else data
    parts = {k: block.get(k) for k in PARTS}
    faults = purpose_faults(parts)
    if faults:
        raise Refused("The work definition has no usable purpose. " + " ".join(faults))
    parts = {k: str(parts[k]).strip() for k in PARTS}
    digest = hashlib.sha256(path.read_bytes()).hexdigest()[:16]
    return parts, digest


def cmd_adopt_purpose(a) -> int:
    """Unattended only: confirm a registered proposal that already matches an approved work definition."""
    if not a.unattended and os.environ.get("LOGICSTACK_UNATTENDED") != "1":
        raise Refused("adopt-purpose is for unattended runs that already hold a person-approved work definition. Pass "
                      "--unattended (or set LOGICSTACK_UNATTENDED=1), and never use it to skip a live person's confirmation.")
    doc = Path(a.doc)
    job = load_job(doc)
    prop = proposal(job)
    if confirmed(job):
        print(f"The purpose of {doc.name} is already confirmed. Continue: {ME} next {sh(doc)}")
        return 0
    if not prop:
        raise Refused(f"No purpose proposal is registered for {doc.name}. Register the work definition's purpose first: "
                      f"{register_line(doc)}")
    parts, digest = work_definition_purpose(Path(a.from_))
    if not same_purpose(prop, parts):
        raise Refused(f"The registered proposal for {doc.name} does not match the purpose in {a.from_} word for word. "
                      "Register the work definition's four parts, then adopt again.")
    note = confirm_purpose_from_person([doc], purpose_card(prop)["question"], LABELS["en"][0],
                                       channel="work-definition", extra={"definition": digest, "definition_file": Path(a.from_).name})
    print(note)
    return 0 if "confirmed by the person" in note else 1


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
    if not confirmed(job):
        raise Refused(f"The purpose of {doc.name} is not confirmed yet, so no input is recorded: the person confirms the purpose "
                      f"first, on a card. See: {ME} next {sh(doc)}")
    spec = spec_of(job)
    ids = [i["id"] for i in spec["inputs"]]
    if a.id not in ids:
        raise Refused(f"Task {job['task']!r} has no input {a.id!r}. Inputs: {', '.join(ids)}")
    if a.id in card_only(spec):
        raise Refused(f"{a.id} is the person's own answer, and only their answer on a card counts: ask it with the card that "
                      f"{ME} next {sh(doc)} prints. The card-answer hook records it; no command does.")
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
    left = [i["id"] for i in spec["inputs"] if i["id"] not in job["inputs"] and lt.applies(i, job["inputs"], spec.get("version", 1))]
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
    then = (f"When your edit is finished, run {ME} next {sh(doc)}: if the shown copy changed, the stamp needs a review of it first."
            if is_external(job) else f"When your edit is finished, stamp again: {ME} stamp {sh(doc)}")
    print(f"{why} The stamp is void and the job is back in stage review. {then}")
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


def cmd_assemble(a) -> int:
    """Write the document of a markdown job from its skeleton and fragments file (lt_doc), then run check on it, as build
    runs deck. In the stamped stage the new text voids the stamp, as any edit does, and check reopens the job."""
    doc = Path(a.doc)
    job = load_job(doc)
    if spec_of(job).get("output") == "deck":
        raise Refused(f"assemble writes the document of a markdown task, and {doc.name} is a {job['task']} job: write its storyline "
                      f"by hand, and after the stamp make the slide file with {ME} build {sh(doc)} <file.pptx>.")
    refuse_unless(job, "assemble", doc)
    frag = fragments_of(doc)
    if not frag.is_file():
        raise Refused(f"No fragments file: {frag.name}. Write it first; {ME} next {sh(doc)} prints one to start from in the draft stage.")
    if has_text(doc) and not is_assembled(doc, job):
        raise Refused(f"{doc.name} holds text that assemble did not write, or that was edited after it. assemble does not overwrite "
                      f"it: move what you want to keep into the skeleton or {frag.name}, empty {doc.name}, then assemble again.")
    sk = lt.load_skeleton(paths(doc)[1])
    try:
        data = lt_doc.assemble(sk, lt.read_json(frag, "fragments file")).encode("utf-8")
    except lt_doc.Unusable as e:
        raise Refused(f"assemble cannot lay out {doc.name}. Fix these in the skeleton or {frag.name}, then assemble again:{NL}{e}") from None
    tmp = doc.with_name(doc.name + ".tmp")
    tmp.write_bytes(data)
    os.replace(tmp, doc)
    job["assembled"] = {"sha256": hashlib.sha256(data).hexdigest()}
    save_job(doc, job)
    record(doc, "assemble", ok=True, sha256=job["assembled"]["sha256"][:16])
    print(f"Assembled {doc.name} from {paths(doc)[1].name} and {frag.name}.")
    return cmd_check(argparse.Namespace(doc=a.doc))


def cmd_review(a) -> int:
    doc = Path(a.doc)
    job = load_job(doc)
    refuse_unless(job, "review", doc)
    rounds, used = review_rounds(doc, job), limit_rounds(doc, job)
    if used >= max_reviews(job):
        lt.report([("F3", f"This document already had {used} review rounds" + (" for its current purpose" if superseded(doc, job) else "")
                          + " (the log counts them across jobs, so dropping or restarting "
                          f"a job does not reset them). Reviews of a text that keeps changing do not converge. " + after_the_limit(doc, job))])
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
    # An external deck's review opens with what the reviewer inferred from the shown copy alone (F5). It is not a finding.
    inferred = [f for f in findings if f.get("rule") == "inferred"]
    findings = [f for f in findings if f.get("rule") != "inferred"]
    external = is_external(job)
    layer = lt.shown_layer(lt.load_skeleton(sk_path)) if external else None
    if external and not (len(inferred) == 1 and lt.real_text(inferred[0].get("wants")) and lt.real_text(inferred[0].get("plans"))):
        lt.report([("F5", "This deck is for people outside, so its review opens with what the reviewer inferred from the shown copy "
                          f"alone ({ME} shown {sh(doc)}), before reading anything else: one object "
                          '{"rule": "inferred", "wants": "<what the presenter wants from the audience>", "plans": "<what the presenter '
                          'plans to do next>"} in the array. Ask the reviewer again with its brief; this review was not recorded.')])
        return 1
    kept, dropped = lt.check_findings(findings, lt.read_doc(doc), purpose=confirmed(job),
                                      lines=lt.shown_set(lt.load_skeleton(sk_path)) if external else None)
    review = {"round": rounds + 1, "target": now, "findings": kept, "dropped": len(dropped)}
    if external:
        review["inferred"] = {"wants": inferred[0]["wants"], "plans": inferred[0]["plans"]}
        review["shown"] = layer
    last = job["reviews"][-1] if job["reviews"] else {}
    if last.get("target") == now and isinstance(last.get("findings"), list) and findings_hash(last["findings"]) == findings_hash(kept):
        # The same review recorded again (the grocer example's round 3) would use up a round without a new reading. Another
        # wording of the inference on the same text with the same findings is no new reading either.
        raise Refused(f"This review equals the last recorded round, round {last.get('round', len(job['reviews']))}: the same text and the same "
                      "kept findings. It is not a new reading, so it is not recorded and "
                      f"uses no round ({rounds} of {max_reviews(job)} so far). Deal with what is open, then: {ME} next {sh(doc)}")
    take_reasons(doc, job)
    if findings_path.resolve() != own_findings.resolve():
        write_json(own_findings, inferred + findings, indent=1)
    job["reviews"].append(review)
    save_job(doc, job)
    record(doc, "review", ok=True, round=rounds + 1, kept=len(kept), dropped=len(dropped), findings=findings_hash(kept),
           **({"shown": lt.layer_hash(layer)} if external else {}))
    print(json.dumps({"round": rounds + 1, "kept": kept,
                      "dropped": [{"rule": f.get("rule"), "quote": f.get("quote"), "because": why} for f, why in dropped]},
                     ensure_ascii=False, indent=1))
    if dropped:
        print(f"{len(dropped)} finding(s) dropped: they do not count and are not in the job. If one names a real fault, deal with it "
              "anyway: a dropped finding is not proof that the text is right.")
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
            f"This document already used its {max_reviews(job)} review rounds in earlier jobs, so this job cannot be stamped: report it as a draft."
            if limit_rounds(doc, job) >= max_reviews(job) else f"Run: {ME} next {sh(doc)}")))
    elif not current_reviews(doc, job):
        fails.append(("F1", purpose_changed(doc)))
    else:
        waiting = exposed_findings(doc, job, lt.load_skeleton(sk_path))[0] if sk_path.is_file() else []
        wait = {finding_key(f) for f, _, _ in waiting}
        found = [f for f in open_findings(doc, job) if finding_key(f) not in wait]
        if found:
            fails.append(("F1", f"{len(found)} review finding(s) are open." + NL + NL.join(list_open(found)) + NL + CLOSE))
        if waiting:
            fails.append(("F7", f"{len(waiting)} exposed finding(s) quote a line the audience will see, and only the person closes them: a "
                                "resolved reason does not." + NL
                          + NL.join(f"  {slide_place(n, 'en')}: {line!r}" for n, line, _, _ in by_line(waiting, lt.load_skeleton(sk_path))) + NL
                          + f"Change the line so that it gives nothing away (the new copy then needs a review, F6), or ask the exposed "
                            f"card that {ME} next {sh(doc)} prints."))
        unread = shown_problem(doc, job, lt.load_skeleton(sk_path)) if is_external(job) else ""
        if unread:
            fails.append(("F6", unread + ("" if limit_rounds(doc, job) < max_reviews(job) else
                                          f" All {max_reviews(job)} review rounds are used, so this job cannot be stamped: report it to the "
                                          "person as a draft, with the shown lines no review read and the findings still open.")))
    disagree = log_disagrees(doc, job)
    if disagree:
        fails.append(("F1", disagree))
    if fails:
        record(doc, "stamp", ok=False, rules=sorted({r for r, _ in fails}))
        return lt.report(fails)
    sk = lt.load_skeleton(sk_path)
    reviewed = "current" if job["reviews"][-1].get("target") == lt.digest(doc, sk) else "before-edit"
    assumed = sorted(k for k, v in job["inputs"].items() if v["source"] == "assumed")
    spec = spec_of(job)
    channel = confirmed(job).get("by") or "card"
    claims = {"format": lt.STAMP_FORMAT, "engine": True, "task": job["task"], "reviewed": reviewed, "review_rounds": rounds,
              "skeleton_first": skeleton_first(job), "assumed_inputs": assumed, "rules": len(lt.RULES),
              "purpose": channel, "purpose_confirmed": confirmed(job)["at"], "spec_version": spec.get("version", 1)}
    exposure = lt.exposure_of(job["inputs"]) if spec.get("output") == "deck" else None
    if exposure:
        claims["exposure"] = exposure
    if exposure == "external":
        claims["exposed_kept"] = len(kept_groups(doc, job, sk))
    if assembled_now(doc, sk, job):
        claims["assembled"] = True
    write_json(sk_path, lt.write_stamp(doc, sk, claims))
    job["stage"] = "stamped"
    save_job(doc, job)
    record(doc, "stamp", ok=True, reviewed=reviewed, rounds=rounds, assumed=len(assumed), assembled="assembled" in claims)
    print(f"PASS (stamp written) task={job['task']} reviewed={reviewed} review_rounds={rounds} "
          f"skeleton_first={skeleton_first(job)} assumed_inputs={assumed or 'none'} purpose={channel}"
          + (f" exposure={exposure}" if exposure else "") + (f" exposed_kept={claims['exposed_kept']}" if "exposed_kept" in claims else "")
          + (" assembled=true" if "assembled" in claims else ""))
    print(NL.join([f"The stamp is stored in {sk_path.name}. Any later edit to the document, the skeleton or the stamp voids it.",
                   *kept_lines(doc, job, sk)]))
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
    if lt.check_inputs(spec_of(job), job["inputs"], version=1):   # the earlier engine knew only the first spec version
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
    claims = {"format": lt.STAMP_FORMAT, "engine": True, **expect, "rules": old.get("rules"), "migrated": True,
              "purpose": "none (migrated)"}
    write_json(sk_path, lt.write_stamp(doc, sk, claims))
    save_job(doc, job)
    record(doc, "migrate", rules=old.get("rules"))
    print(f"PASS (stamp migrated) task={job['task']} reviewed={expect['reviewed']} review_rounds={len(reviews)} "
          f"skeleton_first={expect['skeleton_first']} assumed_inputs={expect['assumed_inputs'] or 'none'} migrated=true "
          f"purpose=none (migrated)")
    return 0


def deck_records(job: dict) -> dict[str, dict]:
    """The deck checks the job holds, one per file hash. A job an earlier engine wrote holds a single record under deck."""
    out = {}
    old = job.get("deck")
    if isinstance(old, dict) and isinstance(old.get("sha256"), str):
        out[old["sha256"]] = old
    new = job.get("decks")
    if isinstance(new, dict):
        out.update({k: v for k, v in new.items() if isinstance(k, str) and isinstance(v, dict)})
    return out


def deck_logged(doc: Path, rec: dict) -> bool:
    """Whether the log shows the deck check a job record claims: a deck event since the job started with the same file
    hash, result and stamp. Only the deck command logs it, so a record written into the job file by hand does not match.
    With no start in the log (a fresh clone) there is nothing to compare."""
    events = since_last_start(doc)
    if events is None:
        return True
    file, stamp = str(rec.get("sha256"))[:16], str(rec.get("stamp"))[:16]
    return any(r["event"] == "deck" and r.get("file") == file and r.get("ok") == rec.get("ok") and r.get("stamp", stamp) == stamp
               for r in events)


def started_at(doc: Path, job: dict) -> float:
    """When the job started, in seconds since the epoch: from the job, else from the log's start; 0 when neither says."""
    events = history(doc)
    stamps = [job.get("started")] + [r.get("at") for r in reversed(events) if r["event"] == "start"][:1]
    for value in stamps:
        try:
            return time.mktime(time.strptime(str(value), "%Y-%m-%dT%H:%M:%S"))
        except (ValueError, OverflowError):
            continue
    return 0.0


def deck_files(doc: Path, sk: dict) -> list[Path]:
    """The slide files beside the document: every .pptx in its folder but the source deck the skeleton names and the
    lock files Office leaves while a file is open."""
    source = source_path(doc, sk)
    return sorted(f for f in doc.parent.glob("*") if f.is_file() and f.suffix.lower() == ".pptx" and not f.name.startswith("~$")
                  and not (source is not None and source.is_file() and os.path.samefile(f, source)))


def deck_pending(doc: Path) -> str:
    """Why a stamped deck for people outside is not finished, or "": a .pptx in the document's folder, changed after the
    job started, that has not passed the deck check against the current stamp (in the job and in the log). The Stop
    hook asks this, in process."""
    job_path, sk_path, _ = paths(doc)
    if not job_path.is_file() or not sk_path.is_file():
        return ""
    job = read_job(job_path)
    if job["stage"] != "stamped":
        return ""
    sk = lt.load_skeleton(sk_path)
    stamp = sk.get("stamp") or {}
    if stamp.get("exposure") != "external":
        return ""
    since = started_at(doc, job)
    passed = {h for h, r in deck_records(job).items() if r.get("ok") is True and r.get("stamp") == stamp.get("sha256") and deck_logged(doc, r)}
    waiting = [f.name for f in deck_files(doc, sk) if f.stat().st_mtime >= since and hashlib.sha256(f.read_bytes()).hexdigest() not in passed]
    if not waiting:
        return ""
    return (f"{doc.name} is stamped for people outside, and {', '.join(waiting)} beside it changed after the job started without "
            f"passing the deck check against this stamp. Check the file that will be sent: {ME} deck {sh(doc)} <file.pptx>, and move "
            "any other slide file out of the folder.")


def deck_status(doc: Path, job: dict, sk: dict) -> str:
    """For a stamped deck for people outside: every slide file checked against this stamp, each with its result (a pass
    on one file hides no failure of another), and the slide files beside it that still wait for the check."""
    stamp = sk.get("stamp") or {}
    if stamp.get("exposure") != "external":
        return ""
    recs = sorted((r for r in deck_records(job).values() if r.get("stamp") == stamp.get("sha256")), key=lambda r: str(r.get("at")))
    lines = []
    if not recs:
        lines.append(f"Deck file: not checked against this stamp. The job is not finished until the file that will be sent passes: "
                     f"{ME} deck {sh(doc)} <file.pptx>")
    else:
        lines.append("Deck files checked against this stamp:")
        for r in recs:
            head = f"  {r.get('file')} (sha256 {str(r.get('sha256'))[:16]})"
            if not deck_logged(doc, r):
                lines.append(f"{head}: the job's record does not match the deck checks in the log, so it does not count. Run deck again.")
            else:
                lines.append(f"{head} {'passed the check' if r.get('ok') else 'failed the check'}.")
        lines.append("Send exactly a file that passed: a file changed after its check is not covered."
                     if any(r.get("ok") for r in recs) else f"Fix the file and run: {ME} deck {sh(doc)} <file.pptx>")
    pending = deck_pending(doc) if job.get("stage") == "stamped" else ""
    return NL.join(lines + ([pending] if pending else []))


def cmd_deck(a) -> int:
    """Check the slide file of a stamped deck. For a deck for people outside it fails unless the file shows only the stamped
    shown layer and has no speaker notes (E9, with E4 and E6 on every text found); for an internal deck it only reports.
    The result and the file's hash go into the job and the log."""
    doc, deck = Path(a.doc), Path(a.file)
    job = load_job(doc)
    if spec_of(job).get("output") != "deck":
        raise Refused(f"deck checks the slide file of a slides job, and {doc.name} is a {job['task']} job.")
    why = unverified(doc)
    if why:
        raise Refused(f"deck checks a file against a valid stamp, and {doc.name} has none: {why}")
    if not deck.is_file():
        raise Refused(f"No file: {deck.as_posix()}")
    sk = lt.load_skeleton(paths(doc)[1])
    stamp = sk["stamp"]
    external = stamp.get("exposure") == "external"
    slides = lt.read_pptx(deck)
    props = lt.read_props(deck)
    digest = hashlib.sha256(deck.read_bytes()).hexdigest()
    fails = lt.check_deck(slides, sk, props) if external else []
    rec = {"file": deck.name, "sha256": digest, "stamp": stamp.get("sha256"), "ok": not fails, "slides": len(slides),
           "exposure": "external" if external else "internal", "at": now()}
    job["decks"] = {**deck_records(job), digest: rec}
    job.pop("deck", None)
    save_job(doc, job)
    record(doc, "deck", ok=not fails, file=digest[:16], stamp=str(stamp.get("sha256"))[:16], slides=len(slides), exposure=rec["exposure"])
    authors = [f"{k} {props[k]!r}" for k in lt.REPORTED_PROPS if props.get(k)]
    told = ("The file's properties name " + ", ".join(authors) + ": the audience can read them; change them if they should not.") if authors else ""
    if fails:
        lt.report(fails)
        print(NL.join(x for x in (told, f"The deck file is not ready to send. Fix it and run again: {ME} deck {sh(doc)} {sh(deck)}") if x),
              file=sys.stderr)
        return 1
    if external:
        print(f"PASS (deck file checked) {deck.name} sha256={digest[:16]}: {len(slides)} slides, only the stamped shown layer, no "
              "speaker notes or comments. Send exactly this file." + (NL + told if told else ""))
        return 0
    titles = [str(s.get("title") or s.get("point") or "") for s in sk.get("slides") or [] if isinstance(s, dict)]
    text = lt.squash(" ".join(t for s in slides for t in s["texts"]))
    absent = [t for t in titles if lt.squash(t) and lt.squash(t) not in text]
    print(NL.join([f"REPORT (internal deck: nothing is enforced) {deck.name} sha256={digest[:16]}",
                   f"  slides in the file: {len(slides)}, in the stamped storyline: {len(titles)}",
                   f"  stamped titles not found as written: {len(absent)}", *[f"    - {t[:90]}" for t in absent],
                   f"  slides with speaker notes: {sum(1 for s in slides if s['notes'])}"]))
    return 0


def cmd_build(a) -> int:
    """Assemble the slide file of a stamped deck from its stamp (lt_pptx: the shown layer of a deck for people outside, the
    titles of an internal one), with the pictures folder if one is given, then run the deck check on that file."""
    doc, out = Path(a.doc), Path(a.file)
    job = load_job(doc)
    if spec_of(job).get("output") != "deck":
        raise Refused(f"build assembles the slide file of a slides job, and {doc.name} is a {job['task']} job.")
    why = unverified(doc)
    if why:
        raise Refused(f"build assembles a slide file from a valid stamp, and {doc.name} has none: {why}")
    if out.suffix.lower() != ".pptx":
        raise Refused(f"{out.name}: build writes a .pptx file.")
    sk = lt.load_skeleton(paths(doc)[1])
    source = source_path(doc, sk)
    if out.exists() and source is not None and source.exists() and os.path.samefile(out, source):
        raise Refused(f"{out.name} is the source deck the skeleton names. Write the built deck to another file.")
    try:
        placed = lt_pptx.build(sk, out, Path(a.pictures) if a.pictures else None)
    except lt_pptx.Unusable as e:
        raise Refused(f"build cannot make the slide file: {e}") from None
    print(f"Built {out.name}: {len(lt_pptx.slides_of(sk))} slides from the stamp."
          + (f" Pictures on slides {', '.join(str(n) for n in sorted(placed))}: the deck check does not read the words inside a "
             "picture, so look at each one before the file is sent." if placed else ""))
    return cmd_deck(argparse.Namespace(doc=a.doc, file=a.file))


def cmd_shown(a) -> int:
    """Print the shown layer of a deck for people outside, and nothing else: every word the audience will see, slide by
    slide. The reviewer reads this before the skeleton and the storyline, which hold the hidden logic. With --hidden it
    prints instead what a later review round reads after it wrote its inference: the hidden list, the names, and what
    the last round inferred."""
    doc = Path(a.doc)
    sk_path = paths(doc)[1]
    if not sk_path.is_file():
        raise Refused(f"No skeleton file: {sk_path.name}, so there is no shown layer to print.")
    sk = lt.load_skeleton(sk_path)
    slides = sk.get("slides") if isinstance(sk.get("slides"), list) else []
    if not any(lt.shown_lines(s) for s in slides):
        raise Refused(f"The skeleton of {doc.name} has no shown layer: only a deck for people outside keeps one.")
    if getattr(a, "hidden", False):
        sentences, literals = lt.hidden_items(sk)
        names = [n for n in sk.get("names") or [] if isinstance(n, str)] if isinstance(sk.get("names"), list) else []
        job = read_job(paths(doc)[0]) if paths(doc)[0].is_file() else None
        last = next((r.get("inferred") for r in reversed(current_reviews(doc, job) if job else []) if isinstance(r.get("inferred"), dict)), None)
        # F-2: slides whose shown copy no review read yet are checked against the source deck and the purpose too
        changed = changed_slides(doc, job, sk) if job else []
        conf = confirmed(job) if job else None
        print(NL.join(["Hidden: what the audience must not learn from the shown copy.", *[f"- {s}" for s in sentences],
                       *[f"- never shown: {x}" for x in literals], "",
                       "Names the audience may see: " + (", ".join(names) or "none"), "",
                       *(["What the last round inferred from the shown copy alone:", f"- wants: {last.get('wants')}",
                          f"- plans: {last.get('plans')}"] if last else ["No earlier round inferred anything."]),
                       *(["", *changed_lines(doc, job, sk, changed, to_reviewer=True)] if changed else []),
                       *(["", "The confirmed purpose, which off-stage is judged by:",
                          *[f"- {k}: {conf[k]}" for k in PARTS]] if changed and conf else [])]))
        return 0
    lines = []
    for n, s in enumerate(slides, 1):
        head, body, table = lt.shown_parts(s)
        lines.append(f"{n}. {head}")
        lines += [f"   {b}" for b in body] + [f"   {lt.row_line(r)}" for r in table]
    if isinstance(sk.get("footer"), str) and sk["footer"].strip():
        lines.append(lt.SHOWN_FOOTER + sk["footer"])
    print(NL.join(lines))
    return 0


def cmd_pages(a) -> int:
    """Print the text of a .pptx page by page, for a reviewer who checks slides against the source deck they claim in from,
    or say why it cannot. It reads what deck reads (lt.read_pptx): each slide's paragraphs, speaker notes and alt text."""
    f = Path(a.file)
    if not f.is_file():
        raise Refused(f"No file: {f.as_posix()}")
    if f.suffix.lower() != ".pptx":
        raise Refused(f"{f.name} is not a .pptx file, and pages prints only the text of a .pptx. Read it with a tool that opens "
                      f"{f.suffix or 'such'} files, or save the source deck as .pptx and name that file.")
    slides = lt.read_pptx(f)
    out = [f"{f.name}: {len(slides)} page(s). Each page's paragraphs, then its speaker notes and the alt text of its shapes and pictures."]
    for n, s in enumerate(slides, 1):
        out.append(f"Page {n}:")
        out += [f"   {t}" for t in s["texts"]] or ["   (no text the engine can read on this page)"]
        out += [f"   notes: {t}" for t in s["notes"]] + [f"   alt text: {t}" for t in s["alt"]]
    out += ["Not read: text on the slide master and layouts, in charts, SmartArt and embedded objects, and text inside pictures. A",
            "page whose content sits there prints little or nothing: look at that page itself before you call a slide unsourced."]
    print(NL.join(out))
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
    elif kind == "engine":
        stamp = lt.load_skeleton(sk_path).get("stamp") or {}
        if stamp.get("purpose") not in PURPOSE_CHANNELS and not stamp.get("migrated"):
            return (f"The engine stamp of {doc.name} records no purpose the person confirmed, so it does not count. "
                    f"Bring the document under the engine: {ME} start <task> {sh(doc)} --adopt")
    elif job_path.is_file():
        # A new purpose removed the stamp and moved the job back to intake: the next step is the purpose card, not check.
        # A job file or a log that cannot be read leaves the message as it was: this only names the next step.
        try:
            job = read_job(job_path)
            purpose = purpose_gate(doc, job) if job["stage"] not in ("stamped", "dropped") else ""
        except (lt.BadInput, OSError):
            purpose = ""
        if purpose:
            return f"No valid stamp. {purpose}"
    return "" if kind == "engine" else why


def cmd_verify(a) -> int:
    doc = Path(a.doc)
    why = unverified(doc)
    if why:
        return lt.report([("G1", why)])
    print("PASS (stamped)")
    job_path, sk_path, _ = paths(doc)
    if job_path.is_file():
        job, sk = read_job(job_path), lt.load_skeleton(sk_path)
        status = NL.join([deck_status(doc, job, sk), *kept_lines(doc, job, sk)]).strip()
        if status:
            print(status)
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
    waiting: dict[tuple, bool] = {}
    for log, r in rows:
        key = (log, r["job"])
        if r["event"] == "start":
            state[key] = "open"
            waiting[key] = True
        elif key not in state:
            continue
        elif r["event"] == "purpose-confirmed":
            waiting[key] = False
        elif r["event"] == "purpose-proposed" and r.get("reset"):
            waiting[key] = True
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
    assembled = {(log, r["job"]) for log, r in rows if r["event"] == "assemble"} & set(state)
    last_stamp = {(log, r["job"]): r for log, r in rows if r["event"] in ("stamp", "migrate") and r.get("ok", True)}
    stamped_assembled = len([k for k, v in state.items() if v == "stamped" and last_stamp.get(k, {}).get("assembled") is True])
    corrected = len([r for _, r in rows if r["event"] == "purpose-corrected"])
    cards = corrected + len([r for _, r in rows if r["event"] == "purpose-confirmed"])
    print(f"log: {', '.join(l.as_posix() for l in logs if l.is_file()) or logs[0].as_posix()} ({len(rows)} events)")
    print(f"jobs started: {started}")
    print(f"jobs stamped: {count('stamped')} of {started} started")
    print(f"jobs dropped: {count('dropped')} of {started} started")
    print(f"jobs assembled: {len(assembled)} of {started} started")
    print(f"stamped as assembled: {stamped_assembled} of {count('stamped')} stamped")
    print(f"jobs still open: {count('open')} of {started} started")
    print(f"jobs waiting for a purpose confirmation: {len([k for k, v in state.items() if v == 'open' and waiting[k]])} of {started} started")
    print(f"purpose corrections by the person: {corrected} of {cards} purpose cards answered")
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
    for name in ("next", "check", "stamp", "verify", "drop", "migrate", "shown"):
        sub.add_parser(name).add_argument("doc")
    sub.choices["shown"].add_argument("--hidden", action="store_true",
                                      help="print the hidden list, the names and the last round's inference, for a later review round")
    p = sub.add_parser("purpose", help="register the purpose as a proposal; only a person channel makes it the purpose")
    p.add_argument("doc")
    for k in PARTS:
        p.add_argument(f"--{k}", dest="for_" if k == "for" else k, help=PART_HELP[k])
    p = sub.add_parser("confirm-purpose", help="interactive TTY only: the person confirms the registered purpose proposal")
    p.add_argument("doc")
    p = sub.add_parser("adopt-purpose", help="unattended only: adopt a purpose that matches an approved work definition")
    p.add_argument("doc")
    p.add_argument("--from", dest="from_", required=True, help="JSON work definition that already holds the four purpose parts")
    p.add_argument("--unattended", action="store_true", help="required unless LOGICSTACK_UNATTENDED=1 is set")
    p = sub.add_parser("answer"); p.add_argument("doc"); p.add_argument("id")
    p.add_argument("--source", required=True); p.add_argument("--value", required=True)
    p = sub.add_parser("review"); p.add_argument("doc"); p.add_argument("findings", nargs="?")
    sub.add_parser("assemble", help="write the document from its skeleton and <doc>.fragments.json in one fixed layout, then run "
                                    "check").add_argument("doc")
    p = sub.add_parser("deck"); p.add_argument("doc"); p.add_argument("file")
    p = sub.add_parser("build", help="assemble the slide file of a stamped deck from its stamp, then run the deck check on it")
    p.add_argument("doc"); p.add_argument("file")
    p.add_argument("--pictures", help="a folder of pictures named by slide number: 2.png puts a picture on slide 2")
    sub.add_parser("pages", help="print the text of a .pptx page by page, such as a source deck, or say why it cannot").add_argument("file")
    for name in ("status", "log"):
        sub.add_parser(name).add_argument("dir", nargs="?", default=".")
    a = ap.parse_args(argv)
    try:
        if a.cmd == "tasks":
            for task, spec in specs().items():
                print(f"{task:<16} {spec['description'].split('.')[0]}.")
            return 0
        return globals()["cmd_" + a.cmd.replace("-", "_")](a)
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
