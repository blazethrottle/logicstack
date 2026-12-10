#!/usr/bin/env python3
"""Harness hook entry for logicstack. hooks/run.sh starts it with the Python it finds.

Works with Claude Code, Grok (AskQuestion / UserPromptSubmit), and Grok Build (beforeSubmitPrompt via prompt-confirm).
Grok Build's AskQuestion tool does not fire tool hooks, so purpose confirmation there uses the person's next prompt.
On-disk and in payloads the product still uses cursor paths and cursor_version; is_cursor() keeps that detection name.

session-start : tell the agent that deliverables go through the engine and what the hooks cannot see, and list the tasks.
pre-write     : before Write/Edit/MultiEdit of a markdown file inside a deliverables folder, refuse it unless a job exists,
                was not dropped, the person confirmed its purpose, and its skeleton has passed (or the job adopted the file). Deliverables folders are listed in a .logicstack.json in a
                folder above the file: {"deliverables": ["reports", "docs/decisions"]}. Every such config counts. A config
                that cannot be read refuses markdown writes below it with exit 2 and says what is wrong.
post-edit     : after Write/Edit of a document that has a skeleton beside it, run the document rules. On failure, or when
                the checker cannot read the files, exit 2, so the message goes back to the agent.
card-answer   : after AskUserQuestion or AskQuestion, record the person's answer to a purpose card (header `purpose`)
                through the engine's answer_purpose_card (channel card). Then record each answer whose header is the id of
                an input that exactly one open job has, when that job's purpose was confirmed before this card and the job
                still waits for the input (no value yet, or only an assumed one). An input the spec marks by: card (a
                deck's exposure and hidden) is recorded in process (answer_card_input), and a later card answer replaces an
                earlier one. The added card and the exposed card are recorded in process too. It looks for jobs in the
                project that holds the working directory, like stop; outside a project, only in the working directory itself.
prompt-confirm: after the person submits a chat prompt (UserPromptSubmit / beforeSubmitPrompt), if the text answers the
                purpose question (a label, or the person's own words for one: logicstack.answer_kind) and exactly one open job waits for a purpose confirmation, record it (channel
                prompt). Unrelated prompts are ignored.
stop          : before the agent ends its turn, check the project that holds the working directory (the nearest folder at
                or above it with a .logicstack.json or a .git; with neither, nothing is checked): every job must be
                stamped, and every document beside a skeleton or inside a deliverables folder must carry a valid engine stamp
                (logicstack.py verify). A job that waits in intake while its document has no text (for its purpose or its
                inputs), or was dropped, does not count. Exit 2 blocks the stop once. When the harness reports a stop hook is already active, the list goes to
                the user as a message and the turn ends, so a failing gate can never trap a session. While a subagent runs
                in the background (often the reviewer) the session is paused, not done, so nothing blocks.

Only Write, Edit and MultiEdit reach pre-write and post-edit. A file written by a shell command or a connector is seen only
at the end of the turn, and only inside a deliverables folder or beside a job or a skeleton. See docs/PROCESS.md.
"""
from __future__ import annotations

import contextlib
import io
import json
import os
import re
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
TOOLS = HERE.parent / "tools"
sys.path.insert(0, str(TOOLS))
import logicstack as ls  # noqa: E402
import lt_check as lt  # noqa: E402

CHECK = [sys.executable, str(TOOLS / "lt_check.py")]
ENGINE = [sys.executable, str(TOOLS / "logicstack.py")]
ENGINE_TEXT = ls.ME
CONFIG = ".logicstack.json"
sh = ls.sh


def run(cmd, *args):
    r = subprocess.run(cmd + list(args), capture_output=True, text=True, encoding="utf-8")
    return r.returncode, (r.stderr or r.stdout).strip()


def key(path: Path) -> str:
    """One spelling per file: links, junctions and short names resolved, and case folded where the file system folds it."""
    return os.path.normcase(os.path.realpath(path))


def inside(path: Path, folder: Path) -> bool:
    p, f = key(path), key(folder)
    return p == f or p.startswith(f.rstrip(os.sep) + os.sep)


def is_md(path: Path) -> bool:
    return path.suffix.lower() == ".md"


def sibling(path: Path, old: str, new: str) -> Path:
    return path.with_name(path.name[: -len(old)] + new)


def name(root: Path, path: Path) -> str:
    try:
        return path.relative_to(root).as_posix()
    except ValueError:
        return path.as_posix()


def walk(root: Path):
    """Every file under the root. The folders the engine skips (.claude with its plugin cache, .git, node_modules, build
    output) and virtual environments are not entered at all, so a large one costs nothing."""
    for d, dirs, files in os.walk(root):
        dirs[:] = [x for x in dirs if x not in ls.SKIP and not (Path(d) / x / "pyvenv.cfg").is_file()]
        for f in files:
            yield Path(d) / f


def has_text(doc: Path) -> bool:
    try:
        return ls.has_text(doc)
    except (lt.BadInput, OSError):
        return True  # text that cannot be read is still text, and it carries no stamp


def deliverables(cfg: Path) -> list[Path]:
    """The deliverables folders a config names. A config that cannot be read raises lt.BadInput naming it and the fault."""
    data = lt.read_json(cfg, "logicstack config")
    where = cfg.as_posix()
    if not isinstance(data, dict):
        raise lt.BadInput(f'{where}: the config must be a JSON object such as {{"deliverables": ["reports"]}}, not {lt._kind(data)}.')
    folders = data.get("deliverables", [])
    if not isinstance(folders, list):
        raise lt.BadInput(f'{where}: deliverables must be a list of folder names such as ["reports"], not {lt._kind(folders)}.')
    for i, f in enumerate(folders):
        if not isinstance(f, str) or not f.strip():
            raise lt.BadInput(f"{where}: deliverables[{i}] must be a folder name, not {lt._kind(f) if not isinstance(f, str) else 'empty text'}.")
    return [cfg.parent / f for f in folders]


def ignored(cfg: Path) -> list[Path]:
    """The folders a config tells the Stop hook to leave out (test fixtures, templates). A config that cannot be read raises
    lt.BadInput naming it and the fault."""
    data = lt.read_json(cfg, "logicstack config")
    folders = data.get("ignore", []) if isinstance(data, dict) else []
    if not isinstance(folders, list) or not all(isinstance(f, str) and f.strip() for f in folders):
        raise lt.BadInput(f'{cfg.as_posix()}: ignore must be a list of folder names such as ["tests/fixtures"].')
    out = []
    for f in folders:
        folder = Path(os.path.realpath(cfg.parent / f))
        if Path(f).is_absolute() or ".." in Path(f).parts or not inside(folder, Path(os.path.realpath(cfg.parent))) \
                or folder == Path(os.path.realpath(cfg.parent)):
            raise lt.BadInput(f"{cfg.as_posix()}: ignore entry {f!r} must be a folder below the config's own folder.")
        out.append(folder)
    return out


def configs_above(path: Path) -> list[Path]:
    """Every config in a folder above the path, both as the path is written and with its links resolved."""
    out, seen = [], set()
    for start in (Path(os.path.abspath(path)), Path(os.path.realpath(path))):
        for d in start.parents:
            if key(d) not in seen and (d / CONFIG).is_file():
                out.append(d / CONFIG)
            seen.add(key(d))
    return out


def in_deliverables(path: Path) -> bool:
    """True when a config above the path names a folder that holds it. Every config counts, so a config in a subfolder
    does not hide the folders that a config above it names."""
    return any(inside(path, folder) for cfg in configs_above(path) for folder in deliverables(cfg))


def project_of(cwd: Path) -> Path | None:
    """The project that holds the working directory: the nearest folder at or above it with a .logicstack.json or a .git
    (the agent may have run cd into a subfolder). None when there is none, such as a home folder."""
    for d in [cwd, *cwd.parents]:
        if (d / CONFIG).is_file() or (d / ".git").exists():
            return d
    return None


def root_of(data: dict) -> Path | None:
    return project_of(Path(os.path.realpath(data.get("cwd") or ".")))


def read_jobs(files) -> list[tuple[Path, dict | None, str]]:
    """Each job file with its job, or with what keeps it from being read. A JSON file whose task is not a logicstack task
    or whose stage is not a logicstack stage belongs to another tool that uses the same suffix, and is left out."""
    out = []
    for f in files:
        try:
            raw = lt.read_json(f, "job file")
        except (lt.BadInput, OSError) as e:
            out.append((f, None, str(e)))
            continue
        if not (isinstance(raw, dict) and isinstance(raw.get("task"), str) and raw["task"] in ls.specs()
                and raw.get("stage") in ls.STAGES + ["dropped"]):
            continue
        problem = ls.job_shape(raw)
        out.append((f, None, f"{f.as_posix()}: {problem}.") if problem else (f, raw, ""))
    return out


def session_start() -> int:
    tasks = [f"{task} ({spec.get('title')})" for task, spec in ls.specs().items()]
    text = (
        "logicstack is installed. When the person asks for something they will read and act on "
        "(a report, a decision request, an analysis, a strategy, a plan, research notes, a deck), do not start writing. "
        f"Open a job first: `{ENGINE_TEXT} start <task> <path/to/document.md>`. "
        "Work starts by confirming the purpose with the person on a person channel: register the four parts you draft from "
        "the conversation (why, for what, what to achieve, the end state), then ask the card `next` prints (AskUserQuestion "
        "or AskQuestion). The card-answer hook, the person's next chat message that says the confirm label, in their own words too, "
        "(prompt-confirm), or the person running confirm-purpose in a terminal records the confirmation; a non-interactive "
        "agent command cannot. Nothing is written before the person confirms it. Then do what `next` says and run `check` "
        "until the engine stamps the document. "
        "The gates check whether the document serves that purpose; passing them is not the goal. "
        "The engine refuses a step whose earlier step has not passed. "
        "Write the deliverable as a local markdown file with Write or Edit, because the hooks see only those tools: a file "
        "written by a shell command, a connector or an artifact skips the write gate, and the end of the turn catches it only "
        "inside a deliverables folder named in .logicstack.json. When the work must also go to a connector (a docs or drive "
        "tool) or an artifact, send only the text the engine stamped, after it is stamped. The stamp covers the local file, not a copy. "
        f"Tasks: {', '.join(tasks)}. "
        "A one-line answer, a typo fix, a lookup or a reply that stays in the chat needs no job. "
        "The person can also start a task by name with /logicstack:<skill>."
    )
    print(json.dumps({"hookSpecificOutput": {"hookEventName": "SessionStart", "additionalContext": text}}))
    return 0


def target(data: dict) -> Path | None:
    raw = str((data.get("tool_input") or {}).get("file_path") or "")
    if not raw:
        return None
    path = Path(raw)
    return path if path.is_absolute() else Path(data.get("cwd") or ".") / path


def deny(reason: str) -> int:
    print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                                             "permissionDecisionReason": reason}}))
    return 0


def pre_write(data: dict) -> int:
    path = target(data)
    if path is None or not is_md(path):
        return 0
    try:
        if not in_deliverables(path):
            return 0
    except (lt.BadInput, OSError) as e:
        print(f"logicstack: {e} Markdown writes below that config are refused until it is fixed.", file=sys.stderr)
        return 2
    job_path = path.with_suffix(".job.json")
    try:
        job = ls.read_job(job_path) if job_path.is_file() else None
    except (lt.BadInput, OSError) as e:
        print(f"logicstack: {e} Writes to {path.name} are refused until that job file is fixed.", file=sys.stderr)
        return 2
    if job is None:
        return deny(f"logicstack: {path.name} is in a deliverables folder and has no job. Open one before writing: "
                    f"{ENGINE_TEXT} start <task> {sh(path)}  (list the tasks: {ENGINE_TEXT} tasks)")
    if job["stage"] == "dropped":
        return deny(f"logicstack: the job for {path.name} was dropped, and a dropped job does not reopen the write gate. "
                    f"To write it again, open a new job: delete {sh(job_path)}, then run {ENGINE_TEXT} start <task> {sh(path)}"
                    + (" --adopt" if has_text(path) else ""))
    if not ls.confirmed(job):
        return deny(f"logicstack: the purpose of the job for {path.name} is not confirmed yet. Nothing is written before the "
                    f"person confirms it on a card. Run: {ENGINE_TEXT} next {sh(path)}")
    if job["stage"] in ("intake", "skeleton") and not job.get("adopted"):
        return deny(f"logicstack: the job for {path.name} is in stage {job['stage']}. The skeleton must pass before the prose. "
                    f"Run: {ENGINE_TEXT} next {sh(path)}")
    return 0


def post_edit(data: dict) -> int:
    path = target(data)
    if path is None:
        return 0
    doc = sibling(path, ".logic.json", ".md") if path.name.endswith(".logic.json") else path
    if not is_md(doc) or not doc.is_file() or not doc.with_suffix(".logic.json").is_file() or not has_text(doc):
        return 0
    code, out = run(CHECK, "doc", str(doc))
    if code == 1:
        print(f"logicstack: {doc.name} and its skeleton do not pass the gate together. If you are part-way through changing both, "
              f"finish the other file. Otherwise fix these before you continue.\n{out}", file=sys.stderr)
        return 2
    if code != 0:
        print(f"logicstack: the checker could not read {doc.name} or its skeleton, so the document rules did not run. "
              f"Fix this first.\n{out}", file=sys.stderr)
        return 2
    return 0


def job_files(data: dict) -> tuple[Path, list[Path]]:
    """The folder a card answer may belong to, and the job files in it: every one in the project that holds the working
    directory, as the Stop hook sees them; outside a project only those in the working directory itself, not below it,
    because a home folder holds other work."""
    root = root_of(data)
    if root is not None:
        return root, [f for f in walk(root) if f.name.endswith(".job.json")]
    cwd = Path(os.path.realpath(data.get("cwd") or "."))
    return cwd, sorted(f for f in cwd.glob("*.job.json") if f.is_file())


def near_card_header(header: str) -> bool:
    """A header that is not the purpose card's but is meant to be: it differs only by case or spaces, or is the Korean word."""
    folded = "".join(header.split())
    return header != ls.CARD_HEADER and (folded.lower() == ls.CARD_HEADER or folded == "목적")


def card_only_answer(root: Path, card_jobs: list, header: str, question: str, value: str) -> str:
    """Record the person's answer to an input only they answer, on a card (a deck's exposure and hidden), into the one job
    it belongs to, and say what happened. The job is the only open job that has the input; else the one whose document the
    question names; else the one whose purpose was confirmed before this card and that still lacks the input. Only when
    exactly one open job has the input does a card replace an answer it already holds: that is the person's correction."""
    docs = {f: sibling(f, ".job.json", ".md") for f, _ in card_jobs}
    named = [(f, job) for f, job in card_jobs
             if re.search(rf"(?<![\w.-]){re.escape(docs[f].name)}(?![\w.-])", question)]
    lacking = [(f, job) for f, job in card_jobs if ls.confirmed(job) and header not in job["inputs"]
               and lt.applies(ls.card_only(ls.specs()[job["task"]])[header], job["inputs"], ls.specs()[job["task"]].get("version", 1))]
    target = card_jobs if len(card_jobs) == 1 else named if len(named) == 1 else lacking if len(lacking) == 1 else []
    if not target:
        listed = ", ".join(name(root, d) for d in docs.values())
        return (f"{header}: nothing recorded, because more than one open slides job has this input ({listed}) and the card does not "
                f"tell which one it is for. Ask again with the document's file name in the question (for example "
                f"{docs[card_jobs[0][0]].name!r}), or finish or drop the other job first. No command records this answer.")
    f, job = target[0]
    if not ls.confirmed(job):
        return (f"{header}: nothing recorded for {name(root, docs[f])}, because its purpose was not confirmed before this card. "
                f"The person confirms the purpose first, on its own card; ask for the inputs after that: {ENGINE_TEXT} next {sh(docs[f])}")
    try:
        return f"{name(root, docs[f])}: {ls.answer_card_input(docs[f], header, value)}"
    except (ls.Refused, lt.BadInput, OSError) as e:
        return f"could not record {header} for {name(root, docs[f])}: {e}"


def card_payload(data: dict) -> tuple[list, dict]:
    """Questions and answers from AskUserQuestion / AskQuestion tool shapes across harnesses."""
    response = data.get("tool_response") if isinstance(data.get("tool_response"), dict) else {}
    tool_input = data.get("tool_input") if isinstance(data.get("tool_input"), dict) else {}
    questions = response.get("questions") or tool_input.get("questions") or data.get("questions") or []
    answers = response.get("answers") or tool_input.get("answers") or data.get("answers") or {}
    if isinstance(answers, list) and isinstance(questions, list):
        # Some harnesses return [{question, answer}] instead of a map keyed by question text.
        mapped = {}
        for item in answers:
            if isinstance(item, dict) and "question" in item and "answer" in item:
                mapped[str(item["question"])] = item["answer"]
        if mapped:
            answers = mapped
    return questions if isinstance(questions, list) else [], answers if isinstance(answers, dict) else {}


def card_answer(data: dict) -> int:
    """Answers arrive keyed by the question text. A question whose header is `purpose` is the purpose card: the engine
    records it (answer_purpose_card, channel card). The header of any other question carries an input id. Such an answer
    goes to the only open job that has that input, when the job's purpose was confirmed before this card and the job still
    waits for the input. When several jobs have it, the hook cannot know which job asked, so it records nothing and says so."""
    questions, answers = card_payload(data)
    if not questions or not answers:
        return 0
    root, files = job_files(data)
    specs = ls.specs()
    # Read once, before the purpose card is recorded: an input asked on the same card as the purpose was asked before the
    # purpose was confirmed, so it is not recorded.
    found = [(f, job) for f, job, _ in read_jobs(files) if job]
    jobs = [(f, job) for f, job in found if job["stage"] in ls.ACCEPTS["answer"]]
    record = f"{ENGINE_TEXT} answer <doc> {{}} --source user --value=\"<the answer>\""
    names = lambda docs: ", ".join(name(root, d) for d in docs)
    notes = []
    for q in questions:
        if not isinstance(q, dict) or str(q.get("header", "")) != ls.CARD_HEADER:
            continue
        value = answers.get(q.get("question"))
        if isinstance(value, str) and value.strip():
            docs = [sibling(f, ".job.json", ".md") for f, _ in found]
            notes.append(ls.answer_purpose_card(docs, str(q.get("question") or ""), value, root))
    for q in questions:
        if not isinstance(q, dict) or str(q.get("header", "")) == ls.CARD_HEADER:
            continue
        header, value = str(q.get("header", "")), answers.get(q.get("question"))
        if not header or not isinstance(value, str) or not value.strip():
            continue
        if header == ls.ADDED_HEADER:
            # The person's approval of a slide the source deck lacks: only this records it. Jobs are read again inside.
            notes.append(ls.answer_added_card([sibling(f, ".job.json", ".md") for f, _ in found], str(q.get("question") or ""), value, root))
            continue
        if header == ls.EXPOSED_HEADER:
            # The person's keep of a shown line an exposed finding quotes (F7): only this records it. Jobs are read again inside.
            notes.append(ls.answer_exposed_card([sibling(f, ".job.json", ".md") for f, _ in found], str(q.get("question") or ""), value, root))
            continue
        if near_card_header(header):
            # A purpose card under another header confirms nothing; say so, or the agent takes the answer as recorded.
            shown = [sibling(f, ".job.json", ".md") for f, job in found if job["stage"] != "dropped" and ls.proposal(job)
                     and not ls.confirmed(job) and ls.shows(str(q.get("question") or ""), ls.proposal(job))]
            if shown:
                notes.append(f"purpose: nothing recorded for {names(shown)}, because the card's header was {header!r}. The purpose card's "
                             f"header must be exactly `{ls.CARD_HEADER}`. Ask again with the card that {ENGINE_TEXT} next {sh(shown[0])} prints.")
                continue
        card_jobs = [(f, job) for f, job in jobs if header in ls.card_only(specs[job["task"]])]
        if card_jobs:
            # Read these jobs again: an earlier question of the same card (exposure) may have just changed what a later
            # one (hidden) applies to.
            fresh = [(f, job) for f, job, _ in read_jobs(f for f, _ in card_jobs) if job and job["stage"] in ls.ACCEPTS["answer"]]
            notes.append(card_only_answer(root, fresh or card_jobs, header, str(q.get("question") or ""), value))
            continue
        waiting, holding, unconfirmed = [], [], []
        for f, job in jobs:
            if header in [i["id"] for i in specs[job["task"]]["inputs"]]:
                got = job["inputs"].get(header)
                doc = sibling(f, ".job.json", ".md")
                (holding if got and got["source"] != "assumed" else waiting).append(doc)
                if not ls.confirmed(job):
                    unconfirmed.append(doc)
        if len(waiting) == 1 and not holding and unconfirmed:
            notes.append(f"{header}: nothing recorded for {names(waiting)}, because its purpose was not confirmed before this card. "
                         f"The person confirms the purpose first, on its own card; ask for the inputs after that: {ENGINE_TEXT} next {sh(waiting[0])}")
        elif len(waiting) == 1 and not holding:
            # one argument, so that an answer starting with '-' is not read as an option
            code, out = run(ENGINE, "answer", str(waiting[0]), header, "--source", "user", "--value=" + value)
            notes.append(f"{names(waiting)}: {out}" if code == 0 else f"could not record {header} for {names(waiting)}: {out}")
        elif len(waiting + holding) > 1:
            # The question may confirm an answer one job already holds while another job still lacks it, so the hook
            # cannot tell which job asked.
            notes.append(f"{header}: nothing recorded, because more than one open job has this input "
                         f"({names(waiting + holding)}). Record it for the job that asked: {record.format(header)}")
        elif holding:
            notes.append(f"{header}: nothing recorded, because {names(holding)} already holds an answer from the person or a "
                         f"document. If this answer changes it, record it: {record.format(header)}")
    if notes:
        print(json.dumps({"hookSpecificOutput": {"hookEventName": "PostToolUse",
                                                 "additionalContext": "logicstack, the person's answers: " + " | ".join(notes)}},
                         ensure_ascii=False))
    return 0


def verdict(doc: Path) -> str:
    """What keeps the document from being done, or "": the engine's own verify, run in this process, and for a stamped
    deck for people outside, a slide file beside it that has not passed the deck check against its stamp."""
    try:
        return ls.unverified(doc) or ls.deck_pending(doc)
    except (lt.BadInput, OSError) as e:
        return str(e)


def unstamped(root: Path) -> dict[str, str]:
    """Every deliverable under the root that is not done, with what to do about it."""
    files = list(walk(root))
    bad: dict[str, tuple[Path, str]] = {}
    configs = [f for f in files if f.name == CONFIG] + [d / CONFIG for d in root.parents if (d / CONFIG).is_file()]
    left_out = []
    for cfg in configs:
        try:
            left_out += ignored(cfg)
        except (lt.BadInput, OSError) as e:
            bad[key(cfg)] = (cfg, f"{e} Until it is fixed, every folder is checked.")
    # an ignored folder hides jobs and skeletons only: the deliverables folders are walked below whatever it says
    files = [f for f in files if not any(inside(f, folder) for folder in left_out)]
    parked: set[str] = set()
    docs: dict[str, Path] = {}
    for f, job, problem in read_jobs(f for f in files if f.name.endswith(".job.json")):
        doc = sibling(f, ".job.json", ".md")
        if problem:
            bad[key(doc)] = (f, f"{problem} Fix that job file, then continue it: {ENGINE_TEXT} next {sh(doc)}")
        elif job["stage"] == "dropped" or (job["stage"] == "intake" and not has_text(doc)):
            parked.add(key(doc))
        elif job["stage"] != "stamped":
            bad[key(doc)] = (doc, f"its job is in stage {job['stage']}. Continue it: {ENGINE_TEXT} next {sh(doc)}")
        else:
            docs[key(doc)] = doc
    for f in files:
        if f.name.endswith(".logic.json") and sibling(f, ".logic.json", ".md").is_file():
            docs.setdefault(key(sibling(f, ".logic.json", ".md")), sibling(f, ".logic.json", ".md"))
    for cfg in configs:  # from the whole walk: an ignored folder cannot hide a config that names deliverables
        try:
            folders = deliverables(cfg)
        except (lt.BadInput, OSError) as e:
            bad[key(cfg)] = (cfg, f"{e} Until it is fixed, the hooks cannot tell which folders hold deliverables.")
            continue
        for folder in folders:
            for f in (walk(folder) if folder.is_dir() else ()):
                if is_md(f):
                    docs.setdefault(key(f), f)
    for k, doc in docs.items():
        if k not in parked and k not in bad:
            why = verdict(doc)
            if why:
                bad[k] = (doc, why)
    return {name(root, path): why for path, why in bad.values()}


def prompt_text(data: dict) -> str:
    """The person's submitted prompt from UserPromptSubmit / beforeSubmitPrompt shapes."""
    for key in ("prompt", "user_prompt", "message", "content", "text"):
        value = data.get(key)
        if isinstance(value, str) and value.strip():
            return value
    for nest in ("input", "request", "hook_event_json", "payload"):
        block = data.get(nest)
        if isinstance(block, dict):
            for key in ("prompt", "user_prompt", "message", "content", "text"):
                value = block.get(key)
                if isinstance(value, str) and value.strip():
                    return value
    return ""


def prompt_confirm(data: dict) -> int:
    """When the person submits a confirm / not-quite label and exactly one job waits, record channel prompt."""
    text = prompt_text(data)
    if not text.strip():
        return 0
    root, files = job_files(data)
    docs = [sibling(f, ".job.json", ".md") for f in files]
    note = ls.prompt_confirm_purpose(docs, text, root=root)
    if not note:
        return 0
    event = data.get("hook_event_name") or data.get("hookEventName") or "UserPromptSubmit"
    print(json.dumps({"hookSpecificOutput": {"hookEventName": event,
                                             "additionalContext": "logicstack, the person's answers: " + note}},
                     ensure_ascii=False))
    return 0


def stop(data: dict) -> int:
    tasks = data.get("background_tasks")
    if isinstance(tasks, list) and any(isinstance(t, dict) and t.get("type") == "subagent" for t in tasks):
        return 0
    root = root_of(data)
    if root is None:
        return 0  # no project: walking a home folder would take long and find other tools' copies, not this work
    bad = unstamped(root)
    if not bad:
        return 0
    text = ("logicstack: these deliverables are not done (no valid engine stamp, or a slide file that has not passed), so they "
            "are drafts:\n"
            + "\n".join(f"- {n}: {why}" for n, why in sorted(bad.items()))
            + "\nDo not report them as done. Deal with each as its line says, or tell the user which gate did not pass and why. "
              "If another session is working on one of them, leave it and say so.")
    if data.get("stop_hook_active"):
        # exit 0 with JSON on stdout: stderr of a hook that exits 0 reaches no one
        print(json.dumps({"systemMessage": text}, ensure_ascii=False))
        return 0
    print(text, file=sys.stderr)
    return 2


def is_cursor(data: dict) -> bool:
    """Grok Build sends cursor_version with every hook (field name kept); Claude Code and Grok do not."""
    return isinstance(data, dict) and "cursor_version" in data


def for_cursor(mode: str, data: dict, code: int, out: str, err: str) -> tuple[int, str]:
    """Grok Build reads a different JSON per event and ignores what Claude Code reads: additional_context instead of
    hookSpecificOutput, permission for preToolUse (where output that fits no schema blocks the tool), continue for
    beforeSubmitPrompt, and followup_message for stop, which cannot hold the turn open the way exit 2 does in Claude Code."""
    try:
        said = json.loads(out) if out.strip() else {}
    except json.JSONDecodeError:
        said = {}
    hso = said.get("hookSpecificOutput") if isinstance(said, dict) else None
    context = (hso or {}).get("additionalContext", "")
    if mode == "pre-write":
        reason = (hso or {}).get("permissionDecisionReason") or (err.strip() if code == 2 else "")
        if (hso or {}).get("permissionDecision") == "deny" or code == 2:
            return 0, json.dumps({"permission": "deny", "user_message": reason, "agent_message": reason}, ensure_ascii=False)
        return 0, json.dumps({"permission": "allow"})
    if mode == "prompt-confirm":
        return 0, json.dumps({"continue": True})
    if mode == "stop":
        loops = data.get("loop_count")
        if code == 2 and not (isinstance(loops, int) and loops > 0):
            return 0, json.dumps({"followup_message": err.strip()}, ensure_ascii=False)
        return 0, "{}"
    text = context or (err.strip() if code == 2 else "")
    return 0, json.dumps({"additional_context": text}, ensure_ascii=False) if text else "{}"


def run_mode(mode: str, data: dict) -> int:
    if mode == "session-start":
        return session_start()
    modes = {"pre-write": pre_write, "post-edit": post_edit, "card-answer": card_answer,
             "prompt-confirm": prompt_confirm, "stop": stop}
    return modes[mode](data) if mode in modes else 0


def main():
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8")
        except Exception:
            pass
    mode = sys.argv[1] if len(sys.argv) > 1 else ""
    try:
        # the harness sends UTF-8 whatever the console code page is; a terminal sends nothing
        data = {} if sys.stdin.isatty() else json.loads(sys.stdin.buffer.read().decode("utf-8"))
    except Exception:
        data = {}
    if not isinstance(data, dict):
        data = {}
    if not is_cursor(data):
        return run_mode(mode, data)
    roots = data.get("workspace_roots")
    if not data.get("cwd") and isinstance(roots, list) and roots and isinstance(roots[0], str):
        data["cwd"] = roots[0]  # Cursor names the workspace instead of a working directory
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = run_mode(mode, data)
    code, text = for_cursor(mode, data, code, out.getvalue(), err.getvalue())
    if mode == "session-start" and data.get("cwd"):
        said = json.loads(text)
        said["additional_context"] = (said.get("additional_context", "") + f" This workspace is {data['cwd']}. Give the engine "
                                      "an absolute path under it: the shell keeps a cd from earlier in the session, and a "
                                      "relative path would open the job in another project.")
        text = json.dumps(said, ensure_ascii=False)
    print(text)
    return code


if __name__ == "__main__":
    sys.exit(main())
