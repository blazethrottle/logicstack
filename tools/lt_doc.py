#!/usr/bin/env python3
"""Document assembler: lays a reasoning skeleton and a fragments file out as one markdown document, in one fixed layout.

The skeleton holds the question, the conclusion, the grounds, the evaluation, the steps, the risks and what is unverified,
and the assembler copies its words as they are. The fragments file holds only what the skeleton does not: a title, the
ask, one takeaway sentence per group, and where the evaluation and the steps go. Problems are reported together, and
nothing is laid out while one is left: those in the skeleton first and on their own, because the fragments are read
against a skeleton that passes. The same skeleton and fragments give the same bytes on every run.

  python lt_doc.py <doc.logic.json> <doc.fragments.json>   print the document, or the problems (exit 1)
  python lt_doc.py --template <doc.logic.json>             print a fragments file to start from

The fragments file (a key it does not name is refused):
{
  "title": "the subject in a few words, not the conclusion",
  "ask": "what the reader is asked for, and by when (required when the skeleton expects decide, act or feedback)",
  "groups": {"<every group title, exactly as in the skeleton>": {
      "takeaway": "one sentence: what the group shows",
      "close": "optional: one sentence that ties the group to the conclusion",
      "parts": [{"label": "a topic", "items": [0, 1]}, {"label": "another topic", "items": [2]}],
               optional: the group's items under labels, by index; required when a group has more than 5 items of one kind
      "steps": [0, 3], "steps_takeaway": "one sentence"
               optional: the method steps this group shows, by index, in a table
  }},
  "evaluation": {"takeaway": "one sentence", "change_condition": "what would change the recommendation",
                 "in" or "after": "<the group title it goes in, or follows>"},     only when the skeleton has a matrix
  "method": {"takeaway": "one sentence"},           only when some method steps are shown in no group: they follow the groups
  "risks": [{"label": "...", "items": [0, 1]}, ...],  optional, like parts: the skeleton's risks under labels; required for more than 5
  "unverified": [{"label": "...", "items": [0]}, ...] the same for the skeleton's unverified list
}

Exit code 0 = laid out, 1 = a problem in the skeleton or the fragments, 2 = unreadable input. Standard library only.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import lt_check as lt  # noqa: E402

LIST_MAX = 5  # D7: a flat list holds at most this many items
KINDS = ("fact", "judgment", "unknown")
ASKS = ("decide", "act", "feedback")  # a document that expects one of these says what it asks for
KEYS = ("title", "ask", "groups", "evaluation", "method", "risks", "unverified")
GROUP_KEYS = ("takeaway", "close", "parts", "steps", "steps_takeaway")
EVAL_KEYS = ("takeaway", "change_condition", "in", "after")
LABELS = {
    "en": {"question": "Question", "questions": "Questions", "recommendation": "Recommendation", "conclusion": "Conclusion",
           "ask": "I need", "note": "Note", "notes": "Notes", "fact": "Facts", "judgment": "Judgments", "unknown": "Unknowns",
           "source": "source", "rests": "rests on", "find": "how to find out", "evaluation": "Criteria and evaluation",
           "criteria": "Criteria", "takeaway": "Takeaway:", "option": "Option", "recommended": "(recommended)",
           "cells": "(Each cell is a judgment.)", "change": "What would change the recommendation", "steps": "Steps",
           "who": "Who", "what": "What", "by": "By", "risk": "Risk", "risks": "Risks", "if_not": "If nothing is done",
           "unverified": "Unverified", "closing": ("risks", "if nothing is done", "what is unverified"), "join": ", "},
    "ko": {"question": "질문", "questions": "질문", "recommendation": "추천", "conclusion": "결론",
           "ask": "필요한 것", "note": "참고", "notes": "참고", "fact": "사실", "judgment": "판단", "unknown": "아직 모르는 것",
           "source": "출처", "rests": "판단 근거", "find": "확인 방법", "evaluation": "기준과 평가",
           "criteria": "기준", "takeaway": "이 표로 알 수 있는 것:", "option": "선택지", "recommended": "(추천)",
           "cells": "(표의 각 칸은 판단)", "change": "추천을 바꿀 조건", "steps": "실행 방법",
           "who": "누가", "what": "무엇을", "by": "언제까지", "risk": "위험", "risks": "위험", "if_not": "하지 않으면",
           "unverified": "미확인", "closing": ("위험", "하지 않으면", "미확인"), "join": " · "},
}
PLACEHOLDER = re.compile(r"^\s*<[^<>]*>\s*$")
# A sentence ends at . ! ? or 。 followed by a space and a capital, a digit, Hangul or an opening mark. A decimal point (2.5)
# has no space after it, a lower-case word after a full stop (vs. the) does not start a sentence, and these abbreviations
# are read as no full stop at all.
SENTENCE_END = re.compile(r"[.!?。]\s+(?=[A-Z0-9가-힣\"“‘'(])")
ABBREVIATION = re.compile(r"(?<![A-Za-z])(?:e\.g|i\.e|vs|etc|cf|approx|U\.S|U\.K|E\.U)\.")
WORD = re.compile(r"[0-9a-z가-힣]+")


class Unusable(Exception):
    """The skeleton and the fragments cannot be laid out. The message lists every problem, one per line."""


def language(sk: dict) -> str:
    """ko when the document's own words (its questions and conclusion) hold Hangul, otherwise en. A skeleton written
    outside the engine has no purpose, so the purpose is not read."""
    words = [q.get("text", "") for q in sk.get("questions") or [] if isinstance(q, dict)]
    words.append((sk.get("conclusion") or {}).get("text", ""))
    return "ko" if re.search(r"[가-힣]", " ".join(str(w) for w in words)) else "en"


def text_ok(value, limit: int) -> bool:
    """One line of text: no line break or carriage return inside it, at most limit characters."""
    return (isinstance(value, str) and bool(value.strip()) and not any(c in value.strip() for c in "\r\n")
            and len(value.strip()) <= limit)


def one_sentence(value) -> bool:
    return text_ok(value, 240) and not SENTENCE_END.search(ABBREVIATION.sub("", value.strip()))


def flat(text) -> str:
    """Text as one line: every run of whitespace, line breaks included, becomes one space."""
    return " ".join(str(text).split())


def repeats(a: str, b: str) -> bool:
    """Whether one heading says the other: the words of one appear, in order and side by side, in the other."""
    x, y = WORD.findall(a.lower()), WORD.findall(b.lower())
    if not x or not y:
        return False
    short, long = (x, y) if len(x) <= len(y) else (y, x)
    return any(long[i:i + len(short)] == short for i in range(len(long) - len(short) + 1))


def is_index_list(value) -> bool:
    return isinstance(value, list) and bool(value) and all(isinstance(i, int) and not isinstance(i, bool) for i in value)


def strings(value, where: str = ""):
    """Every text value of the fragments file, with where it is."""
    if isinstance(value, str):
        yield where, value
    elif isinstance(value, dict):
        for k, v in value.items():
            yield from strings(v, f"{where}[{k!r}]" if where else str(k))
    elif isinstance(value, list):
        for i, v in enumerate(value):
            yield from strings(v, f"{where}[{i}]")


def closing_heading(sk: dict, L: dict) -> str:
    present = [bool(sk.get("risks")), bool(str(sk.get("if_not") or "").strip()), bool(sk.get("unverified"))]
    heading = L["join"].join(name for name, here in zip(L["closing"], present) if here)
    return heading[:1].upper() + heading[1:]


def layout_shape(sk: dict) -> list[str]:
    """What check_skeleton does not require but the layout prints: the text of every item, the names of the options and
    the criteria, every cell of a matrix and nothing beyond them, the steps, and the lists the closing section shows."""
    out = []
    has = lambda v: isinstance(v, str) and bool(v.strip())  # noqa: E731
    for g in sk["groups"]:
        out += [f"skeleton: item {j} of the group {g['title']!r} has no text." for j, it in enumerate(g["items"]) if not has(it.get("text"))]
    criteria, options, matrix = sk.get("criteria") or [], sk.get("options") or [], sk.get("matrix") or {}
    for key, rows, fields in (("criteria", criteria, ("id", "name") + (("why",) if matrix else ())),
                              ("options", options if matrix else [], ("id", "name"))):
        for i, x in enumerate(rows):
            missing = [f for f in fields if not has(x.get(f))]
            if missing:
                out.append(f"skeleton: {key}[{i}] needs {' and '.join(missing)} as text.")
        ids = [x.get("id") for x in rows]
        if len(set(ids)) != len(ids):
            out.append(f"skeleton: two of the {key} share an id.")
    if matrix:
        if not criteria or not options:
            out.append("skeleton: a matrix needs the options and the criteria it evaluates.")
        elif len(criteria) > LIST_MAX:
            out.append(f"skeleton: {len(criteria)} criteria, and the list of criteria holds at most {LIST_MAX}.")
        crit_ids, opt_ids = [c.get("id") for c in criteria], [o.get("id") for o in options]
        out += [f"skeleton: matrix row {o!r} is not an option." for o in matrix if o not in opt_ids]
        for o in opt_ids:
            row = matrix.get(o) or {}
            out += [f"skeleton: matrix.{o} has a cell for {c!r}, which is not a criterion." for c in row if c not in crit_ids]
            out += [f"skeleton: matrix.{o}.{c} must be text." for c in crit_ids if not has(row.get(c))]
    method = sk.get("method")
    if method is not None and not (isinstance(method, list) and all(
            isinstance(m, dict) and all(isinstance(m.get(k), str) and m[k].strip() for k in ("who", "what", "by")) for m in method)):
        out.append("skeleton: method must be a list of steps, each {who, what, by} as text.")
    for key in ("risks", "unverified", "shared_context"):
        items = sk.get(key)
        if items is not None and not (isinstance(items, list) and all(isinstance(x, str) and x.strip() for x in items)):
            out.append(f"skeleton: {key} must be a list of text.")
    if sk.get("if_not") is not None and not isinstance(sk.get("if_not"), str):
        out.append("skeleton: if_not must be text.")
    return out


def parts_problems(group: dict, parts, where: str) -> list[str]:
    items = group["items"]
    if parts is None:
        out = []
        for kind in KINDS:
            n = sum(1 for it in items if it.get("kind") == kind)
            if n > LIST_MAX:
                out.append(f"{where}: the group has {n} items of kind {kind}, and a list holds at most {LIST_MAX}. Put its items "
                           f"under labels by topic: \"parts\": [{{\"label\": \"...\", \"items\": [0, 1, 2]}}, ...] (indexes into "
                           "the group's items, from 0).")
        return out
    return split_problems(len(items), parts, f"{where}.parts", "the group")


def split_problems(count: int, parts, where: str, whole_name: str) -> list[str]:
    """A list of count items put under labels: at least 2 parts {label, items}, each item in exactly one, at most 5 a part."""
    if not isinstance(parts, list) or len(parts) < 2:
        return [f"{where} must list at least 2 parts, each {{\"label\": \"...\", \"items\": [...]}}."]
    out, seen, labels, whole = [], {}, set(), True
    for n, p in enumerate(parts):
        pw = f"{where}[{n}]"
        if not isinstance(p, dict) or set(p) != {"label", "items"}:
            out.append(f"{pw} must be {{\"label\": \"...\", \"items\": [...]}} and nothing else.")
            whole = False
            continue
        if not text_ok(p["label"], 80):
            out.append(f"{pw}.label must be one line of text, at most 80 characters.")
        elif lt.norm(p["label"]) in labels:
            out.append(f"{pw}.label repeats the label of another part.")
        else:
            labels.add(lt.norm(p["label"]))
        if not is_index_list(p["items"]):
            out.append(f"{pw}.items must be a non-empty list of item indexes.")
            whole = False
            continue
        if len(p["items"]) > LIST_MAX:
            out.append(f"{pw} holds {len(p['items'])} items, and a list holds at most {LIST_MAX}.")
        for i in p["items"]:
            if not 0 <= i < count:
                out.append(f"{pw}.items: {i} is not an item of {whole_name} (0 to {count - 1}).")
            elif i in seen:
                out.append(f"{pw}.items: item {i} is already in part {seen[i]}. Put each item in one part.")
            else:
                seen[i] = n
    missing = [i for i in range(count) if i not in seen]
    if whole and missing:
        out.append(f"{where} leave out item(s) {missing}: every item of {whole_name} goes in one part.")
    return out


def problems(sk: dict, frag) -> list[str]:
    """Everything that keeps the skeleton and the fragments from being laid out, or [] when nothing does."""
    shape = lt.skeleton_shape(sk) if isinstance(sk, dict) else "the skeleton must be a JSON object {...}"
    if shape:
        return [f"skeleton: {shape}."]
    found = [f"skeleton {rule}: {msg}" for rule, msg in lt.check_skeleton(sk)]
    found = found or layout_shape(sk)
    if found:
        return found
    if len(sk.get("shared_context") or []) > LIST_MAX:
        found.append(f"skeleton: shared_context holds {len(sk['shared_context'])} items, and a list holds at most {LIST_MAX}. Merge some.")
    if not isinstance(frag, dict):
        return found + ["The fragments file must be a JSON object {...}."]
    out = found + [f"Unknown key {k!r}: a fragments file holds only {', '.join(KEYS)}. Anything else the reader needs belongs in "
                   "the skeleton." for k in frag if k not in KEYS]
    out += [f"{where} still holds a template placeholder ({v.strip()}). Replace it, or remove the key if it is optional."
            for where, v in strings(frag) if PLACEHOLDER.match(v)]
    title = frag.get("title")
    if not text_ok(title, 120):
        out.append("title must be one line of text, at most 120 characters: the subject of the document.")
    else:
        if lt.norm(sk["conclusion"]["text"]) in lt.norm(title):
            out.append("title repeats the conclusion. The title names the subject; the conclusion line under it gives the answer.")
        out += [f"title is the same as the group title {g['title']!r}. Name the subject of the whole document."
                for g in sk["groups"] if lt.norm(g["title"]) == lt.norm(title)]
    ask = frag.get("ask")
    if ask is None:
        if sk.get("expected_response") in ASKS:
            out.append(f"ask is missing. This document expects the response {sk['expected_response']!r}: say what you need from "
                       "the reader, and by when.")
    elif not text_ok(ask, 400):
        out.append("ask must be one paragraph of text: no line break, at most 400 characters.")

    groups, method = sk["groups"], sk.get("method") or []
    titles = [g["title"] for g in groups]
    out += [f"Two groups of the skeleton have the same title, {t!r}: each heading must say something of its own."
            for n, t in enumerate(titles) if any(lt.norm(t) == lt.norm(u) for u in titles[:n])]
    entries = frag.get("groups")
    if not isinstance(entries, dict):
        out.append("groups must be an object with one entry per group title of the skeleton: {\"<title>\": {\"takeaway\": \"...\"}}.")
        entries = {}
    out += [f"groups has an entry for {k!r}, which is not a group title of the skeleton. The titles: {titles}."
            for k in entries if k not in titles]
    claimed: dict[int, str] = {}
    for g in groups:
        where = f"groups[{g['title']!r}]"
        e = entries.get(g["title"])
        if not isinstance(e, dict):
            out.append(f"{where} is missing. Every group needs an entry with its takeaway.")
            continue
        out += [f"{where}: unknown key {k!r}. The keys: {', '.join(GROUP_KEYS)}." for k in e if k not in GROUP_KEYS]
        if not one_sentence(e.get("takeaway")):
            out.append(f"{where}.takeaway must be one sentence (at most 240 characters): what the group shows.")
        if "close" in e and not one_sentence(e["close"]):
            out.append(f"{where}.close must be one sentence (at most 240 characters).")
        out += parts_problems(g, e.get("parts"), where)
        if "steps" in e:
            if not is_index_list(e["steps"]):
                out.append(f"{where}.steps must be a non-empty list of step indexes into the skeleton's method.")
            else:
                for i in e["steps"]:
                    if not 0 <= i < len(method):
                        out.append(f"{where}.steps: {i} is not a step of the skeleton's method"
                                   + (f" (0 to {len(method) - 1})." if method else ": it has no method."))
                    elif i in claimed:
                        out.append(f"{where}.steps: step {i} is already shown in groups[{claimed[i]!r}]. Show each step once.")
                    else:
                        claimed[i] = g["title"]
            if not one_sentence(e.get("steps_takeaway")):
                out.append(f"{where}.steps_takeaway must be one sentence: what the step table of this group shows.")
        elif "steps_takeaway" in e:
            out.append(f"{where}.steps_takeaway is given, but the group shows no steps.")

    ev = frag.get("evaluation")
    if sk.get("matrix"):
        if not isinstance(ev, dict):
            out.append("evaluation is missing. The skeleton has a matrix: give its takeaway, its change_condition, and in (the group "
                       "it goes in) or after (the group it follows).")
            ev = {}
        out += [f"evaluation: unknown key {k!r}. The keys: {', '.join(EVAL_KEYS)}." for k in ev if k not in EVAL_KEYS]
        if not one_sentence(ev.get("takeaway")):
            out.append("evaluation.takeaway must be one sentence (at most 240 characters): what the option table shows.")
        if not text_ok(ev.get("change_condition"), 400):
            out.append("evaluation.change_condition must be one paragraph (no line break, at most 400 characters): what would "
                       "change the recommendation.")
        place = [k for k in ("in", "after") if k in ev]
        if len(place) != 1:
            out.append("evaluation needs exactly one of in (the group it goes in) or after (the group it follows), so that it "
                       "comes after the facts it rests on and before the steps.")
        elif ev[place[0]] not in titles:
            out.append(f"evaluation.{place[0]} must be a group title of the skeleton, not {ev[place[0]]!r}. The titles: {titles}.")
    elif ev is not None:
        out.append("evaluation is given, but the skeleton has no matrix to lay out.")
        ev = {}

    rest = [i for i in range(len(method)) if i not in claimed]
    mfr = frag.get("method")
    if rest:
        if not isinstance(mfr, dict) or set(mfr) != {"takeaway"} or not one_sentence(mfr["takeaway"]):
            out.append(f"method must be {{\"takeaway\": \"one sentence\"}}: {len(rest)} step(s) are shown in no group, so they go in "
                       "a table after the groups, and the takeaway says what that table shows.")
    elif mfr is not None:
        out.append("method is given, but every step of the skeleton is shown in a group" if method else
                   "method is given, but the skeleton has no method.")

    for key in ("risks", "unverified"):
        items, split = sk.get(key) or [], frag.get(key)
        if split is None:
            if len(items) > LIST_MAX:
                out.append(f"The skeleton's {key} holds {len(items)} items, and a list holds at most {LIST_MAX}. Put them under labels "
                           f"in the fragments file, \"{key}\": [{{\"label\": \"...\", \"items\": [0, 1]}}, ...], or merge some in "
                           "the skeleton.")
        elif not items:
            out.append(f"{key} is given, but the skeleton has no {key} to put under labels.")
        else:
            out += split_problems(len(items), split, key, f"the skeleton's {key}")

    L = LABELS[language(sk)]
    added = [(L["evaluation"], "put the evaluation in that group (evaluation.in)")] if isinstance(ev, dict) and "after" in ev else []
    if rest:
        added.append((L["steps"], "show the steps in that group (steps)"))
    if closing_heading(sk, L):
        added.append((closing_heading(sk, L), "rename the group in the skeleton and the document"))
    for heading, fix in added:
        for t in titles:
            if repeats(heading, t):
                out.append(f"The heading {heading!r} the assembler adds would repeat the group {t!r}: {fix}.")
    return out


def cell(text) -> str:
    return " ".join(str(text).split()).replace("|", "\\|")


def table(head: list[str], rows: list[list[str]], bold: int | None = None) -> list[str]:
    def row(cells, strong=False):
        return "| " + " | ".join(f"**{cell(c)}**" if strong else cell(c) for c in cells) + " |"
    return [row(head), "|" + "---|" * len(head)] + [row(r, n == bold) for n, r in enumerate(rows)]


def with_note(text: str, note: str) -> str:
    text, note = flat(text), flat(note)
    return f"{text[:-1]} ({note})." if text.endswith(".") else f"{text} ({note})"


def item_line(it: dict, L: dict, names: dict) -> str:
    kind = it["kind"]
    if kind == "fact":
        note = f"{L['source']}: {it['source']}"
    elif kind == "judgment":
        ids = [x.strip() for x in it["criterion"].split(",")]
        basis = ", ".join(names[x] for x in ids) if all(x in names for x in ids) else it["criterion"]
        note = f"{L['rests']}: {basis}"
    else:
        note = f"{L['find']}: {it['find']}"
    return "- " + with_note(it["text"], note)


def labelled(one: str, many: str, items: list[str], parts=None) -> list[str]:
    """One item on the label's line, several as a list under it, or under the labels of the parts they are split into."""
    if parts:
        out = []
        for p in parts:
            out += [f"**{many}: {flat(p['label'])}**", ""] + [f"- {flat(items[i])}" for i in p["items"]] + [""]
        return out
    if len(items) == 1:
        return [f"**{one}**: {flat(items[0])}", ""]
    return [f"**{many}**", ""] + [f"- {flat(x)}" for x in items] + [""]


def items_block(group: dict, parts, L: dict, names: dict) -> list[str]:
    items = group["items"]
    if parts:
        out = []
        for p in parts:
            out += [f"**{flat(p['label'])}**", ""] + [item_line(items[i], L, names) for i in p["items"]] + [""]
        return out
    kinds = [k for k in KINDS if any(it["kind"] == k for it in items)]
    if len(kinds) == 1:
        return [item_line(it, L, names) for it in items] + [""]
    out = []
    for k in kinds:
        out += [f"**{L[k]}**", ""] + [item_line(it, L, names) for it in items if it["kind"] == k] + [""]
    return out


def evaluation_block(sk: dict, ev: dict, L: dict) -> list[str]:
    crit = sk["criteria"]
    out = [f"**{L['criteria']}**", ""] + [f"- **{flat(c['name'])}**: {flat(c['why'])}" for c in crit] + [""]
    out += [f"{L['takeaway']} {flat(ev['takeaway'])}", ""]
    chosen = sk["conclusion"].get("choice")
    rows, bold = [], None
    for n, o in enumerate(sk["options"]):
        name = f"{flat(o['name'])} {L['recommended']}" if o["id"] == chosen else o["name"]
        rows.append([name] + [sk["matrix"][o["id"]][c["id"]] for c in crit])
        bold = n if o["id"] == chosen else bold
    out += table([L["option"]] + [c["name"] for c in crit], rows, bold) + ["", L["cells"], ""]
    return out + [f"**{L['change']}**: {flat(ev['change_condition'])}", ""]


def steps_block(steps: list[dict], takeaway: str, L: dict) -> list[str]:
    return [f"{L['takeaway']} {flat(takeaway)}", ""] + table([L["who"], L["what"], L["by"]],
                                                                [[s["who"], s["what"], s["by"]] for s in steps]) + [""]


def assemble(sk: dict, frag) -> str:
    """The document, or Unusable with every problem."""
    found = problems(sk, frag)
    if found:
        raise Unusable("\n".join(found))
    L = LABELS[language(sk)]
    names = {c["id"]: flat(c["name"]) for c in sk.get("criteria") or []}
    out = [f"# {flat(frag['title'])}", ""]
    qs = [flat(q["text"]) for q in sk["questions"]]
    out += ([f"**{L['question']}**: {qs[0]}", ""] if len(qs) == 1 else
            [f"**{L['questions']}**", ""] + [f"{n}. {q}" for n, q in enumerate(qs, 1)] + [""])
    label = L["recommendation"] if sk["conclusion"].get("choice") else L["conclusion"]
    out += [f"**{label}**: {flat(sk['conclusion']['text'])}", ""]
    if frag.get("ask"):
        out += [f"**{L['ask']}**: {flat(frag['ask'])}", ""]
    if sk.get("shared_context"):
        out += labelled(L["note"], L["notes"], sk["shared_context"])

    ev = frag.get("evaluation") or {}
    method = sk.get("method") or []
    shown: set[int] = set()
    for g in sk["groups"]:
        e = frag["groups"][g["title"]]
        out += [f"## {flat(g['title'])}", "", flat(e["takeaway"]), ""]
        if ev.get("in") == g["title"]:
            out += evaluation_block(sk, ev, L)
        out += items_block(g, e.get("parts"), L, names)
        if e.get("steps"):
            shown.update(e["steps"])
            out += steps_block([method[i] for i in e["steps"]], e["steps_takeaway"], L)
        if e.get("close"):
            out += [flat(e["close"]), ""]
        if ev.get("after") == g["title"]:
            out += [f"## {L['evaluation']}", ""] + evaluation_block(sk, ev, L)
    rest = [s for i, s in enumerate(method) if i not in shown]
    if rest:
        out += [f"## {L['steps']}", ""] + steps_block(rest, frag["method"]["takeaway"], L)

    heading = closing_heading(sk, L)
    if heading:
        out += [f"## {heading}", ""]
        if sk.get("risks"):
            out += labelled(L["risk"], L["risks"], sk["risks"], frag.get("risks"))
        if str(sk.get("if_not") or "").strip():
            out += [f"**{L['if_not']}**: {flat(sk['if_not'])}", ""]
        if sk.get("unverified"):
            out += labelled(L["unverified"], L["unverified"], sk["unverified"], frag.get("unverified"))
    return "\n".join(out).rstrip("\n") + "\n"


def template(sk: dict) -> dict:
    """A fragments file to start from: every group title of the skeleton, and a placeholder wherever the writer decides.
    assemble refuses a placeholder left in place."""
    t = {"title": "<the subject in a few words, not the conclusion>",
         "ask": ("<what you need from the reader, and by when>" if sk.get("expected_response") in ASKS else
                 "<optional: what you need from the reader, and by when; remove this key if nothing>"),
         "groups": {}}
    for g in sk.get("groups") or []:
        if not isinstance(g, dict):
            continue
        items = g.get("items") or []
        entry = {"takeaway": "<one sentence: what this group shows>"}
        if any(sum(1 for it in items if isinstance(it, dict) and it.get("kind") == k) > LIST_MAX for k in KINDS):
            half = (len(items) + 1) // 2
            entry["parts"] = [{"label": "<a topic>", "items": list(range(half))},
                              {"label": "<another topic>", "items": list(range(half, len(items)))}]
        t["groups"][str(g.get("title", ""))] = entry
    if sk.get("matrix"):
        ev = {"takeaway": "<one sentence: what the option table shows>",
              "change_condition": "<what would change the recommendation>"}
        host = next((g["title"] for g in sk.get("groups") or [] if isinstance(g, dict) and isinstance(g.get("title"), str)
                     and any(w in g["title"].lower() for w in ("evaluat", "criteri", "평가", "기준"))), None)
        if host:
            ev["in"] = host
        else:
            ev["after"] = "<the title of the group the evaluation follows: the last one that lays out the facts>"
        t["evaluation"] = ev
    for key in ("risks", "unverified"):
        items = sk.get(key) if isinstance(sk.get(key), list) else []
        if len(items) > LIST_MAX:
            half = (len(items) + 1) // 2
            t[key] = [{"label": "<a topic>", "items": list(range(half))},
                      {"label": "<another topic>", "items": list(range(half, len(items)))}]
    if sk.get("method"):
        t["method"] = {"takeaway": "<one sentence: what the table of steps no group shows says; remove this key if every step "
                                   "is shown in a group>"}
    return t


def template_text(sk: dict) -> str:
    """The template as JSON to paste, with each list of indexes on one line."""
    text = json.dumps(template(sk), ensure_ascii=False, indent=1)
    return re.sub(r"\[\s+(\d+(?:,\s+\d+)*)\s+\]", lambda m: "[" + ", ".join(m.group(1).replace(",", " ").split()) + "]", text)


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8")
        except Exception:
            pass
    args = sys.argv[1:] if argv is None else argv
    try:
        if len(args) == 2 and args[0] == "--template":
            print(template_text(lt.load_skeleton(Path(args[1]))))
            return 0
        if len(args) != 2 or args[0].startswith("-"):
            print(__doc__.split("\n\n")[1], file=sys.stderr)
            return 2
        sk = lt.load_skeleton(Path(args[0]))
        frag = lt.read_json(Path(args[1]), "fragments file")
        text = assemble(sk, frag)
        # The document's bytes, LF line endings included: a text-mode stdout would turn them into CRLF on Windows.
        if hasattr(sys.stdout, "buffer"):
            sys.stdout.flush()
            sys.stdout.buffer.write(text.encode("utf-8"))
        else:
            sys.stdout.write(text)
        return 0
    except Unusable as e:
        print(f"lt_doc: cannot lay out the document:\n{e}", file=sys.stderr)
        return 1
    except lt.BadInput as e:
        print(f"lt_doc: {e}", file=sys.stderr)
        return 2
    except OSError as e:
        print(f"lt_doc: {type(e).__name__}: {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
