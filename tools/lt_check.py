#!/usr/bin/env python3
"""logicstack gate: machine checks for a reasoning skeleton and the document written from it.

Standard library only. Every rule lives in RULES below. tests/test_rules.py fails when a rule has no
mutation that proves it fires, so a rule cannot exist as prose alone.

  skeleton <file.logic.json>                      check the skeleton (S rules)
  doc <file.md> [--skeleton F]                    check the document against its skeleton (S and D rules)
  findings <findings.json> --doc <file.md>        keep only review findings whose quote is really in the document
  stamp <file.md> [--skeleton F] [--findings F]   run every gate and record the document hash in the skeleton
  verify <file.md> [--skeleton F]                 fail unless the stamp matches the current document and skeleton
  rules                                           print the rule table (rule, what enforces it, what it requires)

Exit code 0 = pass, 1 = rule failures, 2 = usage error or unreadable input.
A line may carry a waiver: <!-- lt-allow: D4 reason text -->. A waiver without a reason is itself a failure (W1).
Word lists cover English and Korean. Add a language by extending VAGUE, CHANGE, SEQ, TAKEAWAY and COUNT.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

RESPONSES = {"understand", "feedback", "decide", "act"}
QTYPES = {"status", "whether", "which", "how", "what"}
FORMS = {"parallel", "explain"}

RULES = {
    # id: (what enforces it, what it requires)
    "S1": ("type", "There are one or two questions, each a single sentence"),
    "S2": ("type", "The expected response is one of understand / feedback / decide / act"),
    "S3": ("type", "The conclusion answers the kind of question asked (whether -> yes/no, which -> one of the options)"),
    "S4": ("type", "A which-question uses the explain form"),
    "S5": ("type", "There are 2 to 5 groups, each with a title and the basis it was split on"),
    "S6": ("lint", "No group holds more than 70% of the items (when there are 6 or more)"),
    "S7": ("lint", "The same item does not appear in two groups"),
    "S8": ("type", "Every item is a fact with a source, a judgment with a criterion, or an unknown with how it could be found"),
    "S9": ("type", "The explain form has 2+ options, 2 to 4 criteria each with a reason, and every option x criterion cell filled"),
    "S10": ("type", "An explain-form conclusion names the criteria it rests on"),
    "S11": ("type", "A document that asks for a decision or action states the risks and what happens if nothing is done"),
    "S12": ("type", "Unverified items are listed (an explicit empty list when there are none)"),
    "S13": ("type", "Every required input of the task is answered and carries its source (user, document or assumed)"),
    "S14": ("type", "A how-question lists the method: who does what by when"),
    "T1": ("type", "The question type, the expected response and the form fit the task's spec"),
    "L1": ("lint", "A slide title is a sentence of three or more words, not a topic label"),
    "L2": ("type", "Each slide names the group it proves and its evidence, and a slide that carries a number names its source"),
    "L3": ("lint", "The storyline document lists the skeleton's slide titles as numbered items, in the same order"),
    "D1": ("lint", "The conclusion sentence is in the first 12 lines"),
    "D2": ("lint", "Every group title appears as a heading"),
    "D3": ("lint", "No vague conditions (as needed, as appropriate, depending on the situation)"),
    "D4": ("lint", "A sentence that claims a change carries a number (improved, increased, reduced)"),
    "D5": ("lint", "The document is not a chronological work log (3+ sentences opening with first / then / next)"),
    "D6": ("lint", "A table or code block is preceded by a takeaway line"),
    "D7": ("lint", "No flat list has more than 5 items"),
    "D8": ("lint", "A stated count ('three reasons') matches the table or list that follows it"),
    "W1": ("lint", "A waiver carries a reason"),
    "F1": ("review", "A review finding survives only with an exact quote from the document, a rule and a reason"),
    "F2": ("gate", "A stamp calls the review current only when no edit followed the last review"),
    "F3": ("gate", "A job takes at most two review rounds"),
    "O1": ("gate", "The skeleton passes before the document exists, unless the job records that it adopted an existing one"),
    "G1": ("gate", "The stamp hash matches the current document and skeleton"),
}

VAGUE = ["as needed", "as appropriate", "if necessary", "where applicable", "depending on the situation", "when appropriate",
         "상황에 따라", "경우에 따라", "적절히", "적절한", "필요시", "필요 시", "필요하면", "필요에 따라", "가급적", "최대한", "등등"]
CHANGE = ["improved", "increased", "decreased", "reduced", "faster", "slower", "grew", "dropped",
          "개선", "향상", "증가", "감소", "늘었", "줄었", "빨라", "느려", "단축", "절감", "상승", "하락"]
SEQ = ["first,", "then,", "next,", "after that", "finally,", "first i", "then i", "next i",
       "먼저", "우선", "그다음", "그 다음", "그 후", "그런 다음", "이어서", "이후", "마지막으로"]
TAKEAWAY = ["takeaway", "what this shows", "알 수 있는 것"]
NUM = {"two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10,
       "두": 2, "세": 3, "네": 4, "다섯": 5, "여섯": 6, "일곱": 7, "여덟": 8, "아홉": 9, "열": 10}
COUNT = re.compile(
    r"\b(\d+|two|three|four|five|six|seven|eight|nine|ten)\s+"
    r"(?:reasons|points|criteria|options|steps|things|items|factors|risks|questions|groups|parts)\b"
    r"|(\d+|두|세|네|다섯|여섯|일곱|여덟|아홉|열)\s*가지", re.I)
WAIVER = re.compile(r"<!--\s*lt-allow:\s*([A-Z]\d+)\s*(.*?)\s*-->")
ITEM = re.compile(r"^(\s*)([-*]|\d+[.)])\s+\S")


def norm(text: str) -> str:
    return re.sub(r"[\s`*_~\"'“”‘’.,!?·:;()\[\]]+", "", text).lower()


def sentence_like(text: str) -> bool:
    return bool(text and text.strip()) and "\n" not in text.strip() and len(text.strip()) <= 240


def check_skeleton(sk: dict) -> list[tuple[str, str]]:
    out: list[tuple[str, str]] = []
    add = lambda rule, msg: out.append((rule, msg))

    qs = sk.get("questions")
    if not isinstance(qs, list) or not 1 <= len(qs) <= 2 or not all(isinstance(q, dict) and sentence_like(q.get("text", "")) for q in qs):
        add("S1", "questions must be 1 or 2 objects {text, type}. Write each question as one sentence: no line break, at most 240 characters.")
        return out
    if sk.get("expected_response") not in RESPONSES:
        add("S2", f"expected_response must be one of {sorted(RESPONSES)}.")
    form = sk.get("form")
    if form not in FORMS:
        add("S4", "form must be parallel or explain.")
    options = sk.get("options") or []
    option_ids = [o.get("id") for o in options if isinstance(o, dict)]
    concl = sk.get("conclusion") or {}
    if not sentence_like(concl.get("text", "")):
        add("S3", "Write conclusion.text as one sentence: no line break, at most 240 characters. Move detail into the groups.")
    for q in qs:
        qt = q.get("type")
        if qt not in QTYPES:
            add("S3", f"question.type must be one of {sorted(QTYPES)}: {q.get('text')!r}")
        elif qt == "whether" and concl.get("stance") not in ("yes", "no"):
            add("S3", "This is a whether-question. Answer it: set conclusion.stance to yes or no.")
        elif qt == "which":
            if concl.get("choice") not in option_ids or not option_ids:
                add("S3", "This is a which-question. conclusion.choice must be the id of one of the options.")
            if form == "parallel":
                add("S4", "A which-question needs form: explain (options -> criteria -> evaluation).")

    groups = sk.get("groups")
    if not isinstance(groups, list) or not 2 <= len(groups) <= 5:
        add("S5", "groups must number 2 to 5. With 6 or more, regroup under fewer headings.")
        groups = groups if isinstance(groups, list) else []
    seen: dict[str, str] = {}
    sizes = []
    for g in groups:
        title = (g.get("title") or "").strip()
        if not title or not (g.get("basis") or "").strip():
            add("S5", f"A group needs a title and a basis (what it was split on): {title or '(untitled)'}")
        items = g.get("items") or []
        sizes.append(len(items))
        if not items:
            add("S5", f"The group has no items: {title}")
        for it in items:
            text = (it.get("text") or "").strip()
            key = norm(text)
            if key and key in seen and seen[key] != title:
                add("S7", f"The same item is in two groups: {text!r} ({seen[key]} / {title}). Change the basis of the split.")
            seen.setdefault(key, title)
            kind = it.get("kind")
            if kind == "fact" and not (it.get("source") or "").strip():
                add("S8", f"A fact needs a source: {text!r}")
            elif kind == "judgment" and not (it.get("criterion") or "").strip():
                add("S8", f"A judgment needs a criterion: {text!r}")
            elif kind == "unknown" and not (it.get("find") or "").strip():
                add("S8", f"An unknown needs find, how it could be found out: {text!r}")
            elif kind not in ("fact", "judgment", "unknown"):
                add("S8", f"An item's kind must be fact, judgment or unknown: {text!r}")
    total = sum(sizes)
    if total >= 6 and sizes and max(sizes) / total > 0.7:
        add("S6", f"One group holds {max(sizes)} of {total} items. Split that group further.")

    if form == "explain":
        crit = sk.get("criteria") or []
        crit_ids = [c.get("id") for c in crit if isinstance(c, dict)]
        if len(option_ids) < 2:
            add("S9", "The explain form needs at least 2 options. Do not list only the one you prefer.")
        if not 2 <= len(crit) <= 4 or not all((c.get("why") or "").strip() for c in crit):
            add("S9", "criteria must number 2 to 4, each with a why (the reason this criterion matters).")
        matrix = sk.get("matrix") or {}
        for o in option_ids:
            for c in crit_ids:
                if not str((matrix.get(o) or {}).get(c, "")).strip():
                    add("S9", f"Empty cell: option {o} x criterion {c}. Evaluate every option on every criterion.")
        because = concl.get("because") or []
        if not because or not set(because) <= set(crit_ids):
            add("S10", "List in conclusion.because the ids of the criteria the conclusion rests on.")

    if any(q.get("type") == "how" for q in qs):
        method = sk.get("method")
        if not isinstance(method, list) or not method or not all(
                isinstance(m, dict) and all(str(m.get(k, "")).strip() for k in ("who", "what", "by")) for m in method):
            add("S14", "This is a how-question. Fill method with steps, each {who, what, by}: one owner, one action, one date or observable event.")

    if sk.get("expected_response") in ("decide", "act"):
        if not sk.get("risks") or not (sk.get("if_not") or "").strip():
            add("S11", "This document asks for a decision or action. Fill risks and if_not (what happens if nothing is done).")
    if not isinstance(sk.get("unverified"), list):
        add("S12", "Keep unverified as a list. Use [] when everything was verified.")
    return out


SOURCES = {"user", "document", "assumed"}


def check_inputs(spec: dict, inputs: dict) -> list[tuple[str, str]]:
    """S13: the task spec lists what the work needs from the person. Each required input is answered, with its source."""
    out = []
    for item in spec.get("inputs") or []:
        got = inputs.get(item["id"]) or {}
        if not item.get("required", True) and not got:
            continue
        if not str(got.get("value", "")).strip():
            out.append(("S13", f"Input {item['id']!r} is empty: {item['ask']} Fill it from the conversation or a document, or ask the person."))
        elif got.get("source") not in SOURCES:
            out.append(("S13", f"Input {item['id']!r} needs a source: one of {sorted(SOURCES)}."))
    return out


def check_task(sk: dict, spec: dict) -> list[tuple[str, str]]:
    """T1: a decision request that asks a status question, or a report that hides a choice, is the wrong task."""
    out = []
    types = spec.get("question_types") or sorted(QTYPES)
    for q in sk.get("questions") or []:
        if isinstance(q, dict) and q.get("type") in QTYPES and q.get("type") not in types:
            out.append(("T1", f"Task {spec['task']!r} answers {types} questions, not {q.get('type')!r}. Reframe the question or start the task that fits."))
    responses = spec.get("responses") or sorted(RESPONSES)
    if sk.get("expected_response") in RESPONSES and sk.get("expected_response") not in responses:
        out.append(("T1", f"Task {spec['task']!r} expects the response {responses}, not {sk.get('expected_response')!r}."))
    if spec.get("form") in FORMS and sk.get("form") in FORMS and sk.get("form") != spec["form"]:
        out.append(("T1", f"Task {spec['task']!r} uses form {spec['form']!r}, not {sk.get('form')!r}."))
    return out


def check_slides(sk: dict) -> list[tuple[str, str]]:
    """L1, L2: the deck is planned in the skeleton, one entry per slide."""
    slides = sk.get("slides")
    if not isinstance(slides, list) or not slides:
        return [("L2", "A deck needs a slides list in the skeleton: [{title, proves, evidence, source}].")]
    out = []
    anchors = {norm(g.get("title", "")) for g in sk.get("groups") or []} | {"question", "conclusion"}
    for n, s in enumerate(slides, 1):
        title, evidence = str(s.get("title", "")).strip(), str(s.get("evidence", "")).strip()
        if len(title.split()) < 3 or title.endswith(":"):
            out.append(("L1", f"Slide {n} title {title!r} names a topic. Write the point of the slide as a sentence."))
        if norm(str(s.get("proves", ""))) not in anchors:
            out.append(("L2", f"Slide {n}: proves must be a group title, 'question' or 'conclusion', not {s.get('proves')!r}."))
        if not evidence:
            out.append(("L2", f"Slide {n}: name the evidence, the one chart, table or few lines that prove the title."))
        if re.search(r"\d", title + evidence) and not str(s.get("source", "")).strip():
            out.append(("L2", f"Slide {n} carries a number. Name its source."))
    return out


def check_storyline(text: str, sk: dict) -> list[tuple[str, str]]:
    """L3: the numbered items of the document are the slide titles, in order."""
    want = [norm(str(s.get("title", ""))) for s in sk.get("slides") or []]
    got = []
    for _, line, code in body_lines(text):
        m = re.match(r"^(\d+)[.)]\s+(.*)$", line) if not code else None
        if m:
            got.append(norm(WAIVER.sub("", m.group(2))))
    if got != want:
        first = next((i for i, (a, b) in enumerate(zip(got, want), 1) if a != b), min(len(got), len(want)) + 1)
        return [("L3", f"The document has {len(got)} numbered slide titles and the skeleton has {len(want)}; they first differ at slide {first}. "
                       "List every slide title from the skeleton as a numbered item, in order, word for word.")]
    return []


def fingerprint(path: Path) -> str:
    return hashlib.sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def body_lines(text: str) -> list[tuple[int, str, bool]]:
    """(line number, text, in_code). Fence lines themselves count as code."""
    out, in_code = [], False
    for n, line in enumerate(text.splitlines(), 1):
        if line.strip().startswith("```"):
            in_code = not in_code
            out.append((n, line, True))
            continue
        out.append((n, line, in_code))
    return out


def opens_fence(lines, i) -> bool:
    return sum(1 for x in lines[:i] if x[1].strip().startswith("```")) % 2 == 0


def check_counts(lines) -> list[tuple[int, str]]:
    """D8: a stated count followed within 3 non-empty lines by a table or list of another size."""
    out = []
    rows = [(n, l) for n, l, code in lines if not code]
    for i, (n, l) in enumerate(rows):
        if l.lstrip().startswith(("|", "#")) or ITEM.match(l):
            continue  # a count inside a list item is not an announcement of the list below it
        m = COUNT.search(l)
        if not m:
            continue
        word = (m.group(1) or m.group(2)).lower()
        if word.isdigit() and m.group(0).lower().endswith("points"):
            continue  # "11 points" is a size, not a count of items
        said = NUM.get(word) or int(word)
        nxt = [(k, x) for k, x in enumerate(rows[i + 1:], i + 1) if x[1].strip()][:3]
        for k, (_, x) in nxt:
            if x.strip().startswith("|"):
                body = []
                for _, y in rows[k:]:
                    if not y.strip().startswith("|"):
                        break
                    body.append(y)
                got = len(body) - 2
                columns = len([c for c in body[0].strip().strip("|").split("|")])
                if said in (columns, columns - 1):
                    break  # "three criteria" may count the columns of an option x criterion table
            elif ITEM.match(x):
                got = 0
                for _, y in rows[k:]:
                    if y.strip() == "" or (y.startswith((" ", "\t")) and not ITEM.match(y)):
                        continue
                    if ITEM.match(y):
                        got += 0 if y.startswith((" ", "\t")) else 1
                    else:
                        break
            else:
                continue
            if got > 0 and got != said:
                out.append((n, f"The text says '{m.group(0)}' but the table or list after it has {got}. Make them agree."))
            break
    return out


def check_doc(text: str, sk: dict | None) -> list[tuple[str, str]]:
    out: list[tuple[str, str]] = []
    lines = body_lines(text)
    waived: dict[int, set[str]] = {}
    for n, line, _ in lines:
        for rule, reason in WAIVER.findall(line):
            if not reason:
                out.append(("W1", f"line {n}: the waiver has no reason."))
            else:
                waived.setdefault(n, set()).add(rule)

    def add(rule: str, n: int, msg: str) -> None:
        if rule not in waived.get(n, set()):
            out.append((rule, f"line {n}: {msg}"))

    prose = [(n, l) for n, l, code in lines if not code and not l.lstrip().startswith(">")]
    if sk:
        concl = norm((sk.get("conclusion") or {}).get("text", ""))
        head = norm(" ".join(l for _, l in [p for p in prose if p[1].strip()][:12]))
        if concl and concl not in head:
            out.append(("D1", "The skeleton's conclusion.text is not in the first 12 non-empty lines of the document, word for word. "
                        "If you changed one of the two, change the other to match."))
        headings = [norm(l.lstrip("#")) for _, l in prose if l.lstrip().startswith("#")]
        for g in sk.get("groups") or []:
            t = norm(g.get("title", ""))
            if t and not any(t in h for h in headings):
                out.append(("D2", f"No heading carries this group title: {g.get('title')!r}"))

    seq_hits = []
    for n, l in prose:
        low = WAIVER.sub("", l.lower()).strip()
        for term in VAGUE:
            if term in low:
                add("D3", n, f"Vague condition {term!r}. Replace it with a number or an observable condition.")
        if not low.startswith(("#", "|")):
            for sent in re.split(r"(?<=[.!?。])\s+", low):
                word = next((c for c in CHANGE if c in sent), None)
                if word and not re.search(r"\d", sent):
                    add("D4", n, f"A change is claimed without a number ({word!r}). Say what moved, from what to what, by how much.")
                    break
            first = re.sub(r"^[-*\d.\s)]+", "", low)
            if any(first.startswith(s) for s in SEQ):
                seq_hits.append(n)
    if len(seq_hits) >= 3:
        add("D5", seq_hits[0], f"{len(seq_hits)} sentences open with a sequence word (lines {seq_hits}). Write conclusion -> grounds, not a work log.")

    in_table = False
    for i, (n, l, code) in enumerate(lines):
        is_table_row = l.strip().startswith("|") and not code
        opens = (is_table_row and not in_table) or (l.strip().startswith("```") and opens_fence(lines, i))
        in_table = is_table_row
        if opens:
            before = [x[1].lower() for x in lines[max(0, i - 6):i] if x[1].strip()][-3:]
            if not any(t in b for b in before for t in TAKEAWAY):
                add("D6", n, "Put a takeaway line ('Takeaway: ...') within the three non-empty lines above this table or code block.")

    run, start, indent0 = 0, 0, None
    for n, l, code in lines + [(0, "<end>", False)]:
        m = None if code else ITEM.match(l)
        if m and (indent0 is None or len(m.group(1)) == indent0):
            if run == 0:
                start, indent0 = n, len(m.group(1))
            run += 1
        elif m:
            continue  # nested item: neither counts nor ends the list
        elif l.strip() == "" and run:
            continue
        else:
            if run > 5:
                add("D7", start, f"This list has {run} items. Group them into 5 or fewer and title each group.")
            run, indent0 = 0, None
    for n, msg in check_counts(lines):
        add("D8", n, msg)
    return out


def check_findings(findings: list, text: str) -> tuple[list, list]:
    body = norm(text)
    kept, dropped = [], []
    for f in findings:
        quote = norm(str(f.get("quote", "")))
        ok = f.get("rule") and len(quote) >= 8 and quote in body and (f.get("why") or "").strip()
        (kept if ok else dropped).append(f)
    return kept, dropped


def digest(doc: Path, sk_path: Path) -> str:
    sk = json.loads(sk_path.read_text(encoding="utf-8"))
    sk.pop("stamp", None)
    h = hashlib.sha256()
    h.update(doc.read_bytes().replace(b"\r\n", b"\n"))
    h.update(json.dumps(sk, ensure_ascii=False, sort_keys=True).encode())
    return h.hexdigest()


def skeleton_for(doc: Path, given: str | None) -> Path:
    return Path(given) if given else doc.with_suffix(".logic.json")


def report(fails: list[tuple[str, str]]) -> int:
    for rule, msg in fails:
        print(f"FAIL {rule} [{RULES[rule][0]}] {msg}", file=sys.stderr)
    if not fails:
        print("PASS")
    return 1 if fails else 0


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8")
        except Exception:
            pass
    ap = argparse.ArgumentParser(prog="lt_check")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("skeleton"); p.add_argument("file")
    for name in ("doc", "stamp", "verify"):
        p = sub.add_parser(name); p.add_argument("file"); p.add_argument("--skeleton")
        if name == "stamp":
            p.add_argument("--findings")
    p = sub.add_parser("findings"); p.add_argument("file"); p.add_argument("--doc", required=True)
    sub.add_parser("rules")
    a = ap.parse_args(argv)
    try:
        if a.cmd == "rules":
            print("| rule | enforced by | what it requires |\n|---|---|---|")
            for rid, (level, text) in RULES.items():
                print(f"| {rid} | {level} | {text} |")
            return 0
        if a.cmd == "skeleton":
            return report(check_skeleton(json.loads(Path(a.file).read_text(encoding="utf-8"))))
        if a.cmd == "findings":
            kept, dropped = check_findings(json.loads(Path(a.file).read_text(encoding="utf-8")), Path(a.doc).read_text(encoding="utf-8"))
            print(json.dumps({"kept": kept, "dropped": len(dropped)}, ensure_ascii=False, indent=1))
            return 1 if kept else 0
        doc = Path(a.file)
        sk_path = skeleton_for(doc, a.skeleton)
        if not sk_path.is_file():
            print(f"FAIL G1 [gate] No skeleton file: {sk_path}. Write the skeleton before the prose.", file=sys.stderr)
            return 1
        sk = json.loads(sk_path.read_text(encoding="utf-8"))
        if a.cmd == "doc":
            return report(check_skeleton(sk) + check_doc(doc.read_text(encoding="utf-8"), sk))
        if a.cmd == "verify":
            stamp = sk.get("stamp") or {}
            if stamp.get("sha256") != digest(doc, sk_path):
                print("FAIL G1 [gate] No stamp, or the document or skeleton changed after it. Pass lt_check stamp again.", file=sys.stderr)
                return 1
            print("PASS (stamped)")
            return 0
        fails = check_skeleton(sk) + check_doc(doc.read_text(encoding="utf-8"), sk)
        if a.findings:
            kept, _ = check_findings(json.loads(Path(a.findings).read_text(encoding="utf-8")), doc.read_text(encoding="utf-8"))
            open_findings = len([f for f in kept if not f.get("resolved")])
            if open_findings:
                fails.append(("F1", f"{open_findings} review finding(s) are open. Fix them, or set resolved with a reason."))
        if fails:
            return report(fails)
        sk["stamp"] = {"sha256": digest(doc, sk_path), "reviewed": bool(a.findings), "rules": len(RULES)}
        sk_path.write_text(json.dumps(sk, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print("PASS (stamp written)" + ("" if a.findings else " - stamped without an independent review (reviewed=false)"))
        return 0
    except (OSError, json.JSONDecodeError) as e:
        print(f"lt_check: {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
