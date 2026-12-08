#!/usr/bin/env python3
"""logicstack gate: machine checks for a reasoning skeleton and the document written from it.

Standard library only. Every rule lives in RULES below. tests/test_rules.py fails when a rule has no
mutation that proves it fires, so a rule cannot exist as prose alone.

  skeleton <file.logic.json>                      check the skeleton (S rules)
  doc <file.md> [--skeleton F]                    check the document against its skeleton (S and D rules)
  findings <findings.json> --doc <file.md>        keep only review findings whose quote is really in the document
  stamp <file.md> [--skeleton F] [--findings F]   write a standalone stamp for a harness without the engine. It records
                                                  that the S and D rules passed, and nothing else: no job, intake or review.
                                                  logicstack.py verify refuses it; only the engine writes an engine stamp.
  verify <file.md> [--skeleton F]                 fail unless the stamp matches the current document, skeleton and claims
  rules                                           print the rule table (rule, what enforces it, what it requires)

Exit code 0 = pass, 1 = rule failures, 2 = usage error or unreadable input.
A line may carry a waiver: <!-- lt-allow: D4 reason text -->. A waiver without a reason is itself a failure (W1).
Word lists cover English and Korean. Add a language by extending VAGUE, CHANGE, SEQ, TAKEAWAY, NUM and COUNT_NOUNS, and
for slide titles TOPIC and VERB. Terms match whole words, so a term inside a longer word does not fire.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import posixpath
import re
import sys
import unicodedata
import xml.etree.ElementTree as ET
import zipfile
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
    "S15": ("type", "The skeleton carries the purpose in four parts (why, for, achieve, state), equal to the purpose the person confirmed"),
    "T1": ("type", "The question type, the expected response and the form fit the task's spec"),
    "L1": ("lint", "A slide title (an external deck: the slide's hidden point) states its point as a sentence, not a topic label such as 'Market overview'"),
    "L2": ("type", "Each slide names the group it proves and its evidence, and a slide that carries a number names its source"),
    "L3": ("lint", "The storyline document lists the skeleton's slide titles (an external deck: the shown headlines) as numbered items, in the same order"),
    "E1": ("type", "A deck's exposure, and for an external deck what must stay hidden, are the person's own answers on a card; "
                   "exposure is one of the exposure card's two fixed labels (External or Internal, 외부 or 내부), never text the person typed"),
    "E2": ("type", "An external deck's skeleton keeps two layers: each slide's hidden point (no title) and its shown headline and body, "
                   "every word the audience sees; and a hidden list that carries the person's hidden answer and the goal word for word"),
    "E3": ("lint", "A shown headline is short. Provisional limit, set in the slides spec: 30 characters without spaces when it holds "
                   "Hangul, otherwise 12 words"),
    "E4": ("lint", "No shown line has a Korean polite or written sentence ending (입니다, 습니다, 합니다, 됩니다, 드립니다, 십시오, 세요, "
                   "해요, 예요, 이에요 and their variants), at its end or before a connective or more text (입니다만, 합니다. ...), "
                   "with zero-width characters dropped; a proper name listed in names is exempt; a line that ends in a noun or a phrase passes, "
                   "and so do a plain ending (아니다) and the connective -니까 (원하니까)"),
    "E5": ("lint", "A slide shows little. Provisional limit, set in the slides spec: headline, body and the one table's cells together "
                   "120 characters without spaces when they hold Hangul, otherwise 40 words, and at most 4 body lines (table rows are not "
                   "body lines)"),
    "E6": ("lint", "No shown line shows a hidden literal or a run of a hidden sentence: two content words in a row in English or "
                   "when one holds a number or a Latin letter, or in Korean a run of 2 or more content words and 4 or more syllables "
                   "compared without spaces and particles. A run made "
                   "only of the purpose's for words, the names and section labels does not count. A cheap net: the independent "
                   "reviewer does the real check"),
    "E7": ("type", "An external deck declares the source deck's slide count (or null when the material names none: then nothing is "
                   "compared). With a source deck, every slide declares in from the pages its content comes from, within the source deck, "
                   "or new; a new slide needs the person's approval on the added card, which only the card-answer hook records, tied to "
                   "that slide's shown words and to the log. A source_file the skeleton names must be there"),
    "E8": ("lint", "An external deck's storyline says in its first three lines that it is for the presenter only, lists every hidden item "
                   "before the first slide, and keeps under each numbered headline that slide's shown body lines and its point on a line "
                   "marked hidden"),
    "D1": ("lint", "The conclusion sentence is in the first 12 lines"),
    "D2": ("lint", "Every group title appears as a heading"),
    "D3": ("lint", "No vague conditions (as needed, as appropriate, depending on the situation)"),
    "D4": ("lint", "A sentence that claims a change carries a number (improved, increased, reduced)"),
    "D5": ("lint", "The document is not a chronological work log (3+ sentences opening with first / then / next)"),
    "D6": ("lint", "A table or code block is preceded by a takeaway line"),
    "D7": ("lint", "No flat list has more than 5 items"),
    "D8": ("lint", "A stated count ('three reasons') matches the table or list that follows it"),
    "W1": ("lint", "A waiver carries a reason"),
    "E9": ("gate", "The deck file of an external deck shows only its stamped shown layer: the same number of slides, every stamped "
                   "headline, no other text (page numbers and the declared footer aside), no speaker notes and no comments; E4 and E6 "
                   "also read its alt text and its title, subject, keywords and description. The check is kept per file hash and "
                   "against the log, and the turn does not end while a slide file beside a stamped external deck has not passed"),
    "F1": ("review", "A review finding survives only with a rule, a reason and an exact quote from the document of at least 8 letters "
                     "or digits (spaces and punctuation aside); on an external deck a quote that is one whole shown line survives at any "
                     "length. review prints each finding it drops, with why"),
    "F2": ("gate", "A stamp calls the review current only when neither the document nor the skeleton changed after the last review"),
    "F3": ("gate", "A document takes at most two review rounds (three for a deck for people outside), counted across all its jobs; reviews made before a newly confirmed purpose do not count in that job"),
    "F4": ("review", "On a job with a confirmed purpose, a missing finding survives only when its purpose_part quotes words (at least two "
                     "words or 10 letters) of the purpose's achieve or state part that cannot be reached without what it asks to add"),
    "F5": ("gate", "The review of an external deck records what the reviewer inferred from the shown copy alone, before reading the rest: "
                   "what the presenter wants and plans"),
    "F6": ("gate", "An external deck is stamped only with shown copy a review read: each review records the shown layer, and the stamped "
                   "one differs from the last review's only by deleted lines or slides. Hidden-layer and storyline edits stay reviewed: "
                   "before-edit"),
    "F7": ("gate", "On an external deck an exposed finding whose quote is still on a shown line closes only when the line changes or "
                   "the person keeps it on the exposed card, which shows the line and the hidden items word for word and which only the "
                   "card-answer hook records, tied to that line and those items and to the log; a resolved reason does not close it. "
                   "The stamp records exposed_kept, and verify and next name each kept line"),
    "O1": ("gate", "The skeleton passes before the document has text, unless the job records that it adopted an existing one"),
    "O2": ("gate", "The person confirmed the purpose on a card before the skeleton: no job passes intake without it"),
    "G1": ("gate", "Done means an engine stamp whose hash covers the current document, the skeleton and every claim of the stamp, with its job stamped"),
}
STAMP_FORMAT = 2
# The purpose of a job, in the four parts the person confirms. The skeleton carries them under "purpose".
PURPOSE_PARTS = ("why", "for", "achieve", "state")

# The word lists match whole words only (see as_word), so a term inside a longer word does not fire. A longer word that
# starts with a vague term but is not vague goes in NOT_VAGUE.
VAGUE = ["as needed", "as appropriate", "if necessary", "where applicable", "depending on the situation", "when appropriate",
         "상황에 따라", "경우에 따라", "적절히", "적절한", "필요시", "필요 시", "필요하면", "필요에 따라", "가급적", "최대한", "등등"]
NOT_VAGUE = ["최대한도"]
# CHANGE holds regular expressions, matched on lower-cased text. Each matches a claim that something moved, not a noun or
# a goal: Korean 개선 counts in 개선됐다 but not in 개선안, English dropped counts in "the rate dropped" but not in
# "dropped the idea", and faster counts in "loads faster" but not in "a faster step".
CHANGE = [r"\b(?:improved|increased|decreased|reduced|grew)\b",
          r"\bdropped\b(?!\s+(?:the|a|an|this|that|these|those|it|them|our|their|its|his|her|my|your)\b)",
          r"\b(?:faster|slower)\b(?=\s*(?:than\b|[.,;:!?)]|$))",
          r"\b(?:is|are|was|were|got|gets|became|becomes|now)\s+(?:\w+\s+)?(?:faster|slower)\b",
          # Korean: a change noun followed by an ending that says it happened or is happening. Past, passive,
          # adnominal (증가한, 개선된), nominal (증가함, 절감됨) and trend (증가세) forms count for every noun; a
          # one-syllable ending must touch the noun and end the word, so 절감 한계 and 개선안 do not fire. Goals and
          # conditions (개선해야, 개선하기, 절감하고자, 증가하면, 개선될) do not count.
          r"(?:개선|향상|증가|감소|단축|절감|상승|하락|확대|축소|감축|급증|급감|악화)"
          r"(?:\s?(?:했|하였|됐|되었|됩니다|시켰)|(?:되어|돼)(?!야)|되고|되며|세|(?:된|됨|함|시킨|한)(?![가-힣])|된다)",
          # The nouns that are changes in themselves also claim one in the present: 증가합니다, 감소하고, 감소해. A noun
          # that names an action (개선, 절감) in the present is a plan ("배송 시간을 단축합니다"), not a claim.
          r"(?:향상|증가|감소|상승|하락|급증|급감|악화)(?:합니다|한다|하고(?!자)|하며|하여|해(?:서)?(?![가-힣]))",
          r"늘었|줄었|늘어났|줄어들었|빨라졌|느려졌|떨어졌|올랐|높아졌|낮아졌|(?<![가-힣])(?:늘|줄)고 있"]
# An amount in words. Digits count too, except inside a label such as Q3, v2 or FY24, and a number word from NUM
# followed by 배, times or fold counts (see has_amount).
AMOUNT_WORDS = [r"\b(?:twice|half|halved|doubled|tripled)\b", r"절반"]
# SEQ holds regular expressions, matched on the lower-cased start of a line: a sequence word followed by a comma, by
# "I", or (Korean) by a space, so that "First issue", "Then it" and 우선순위 are not work-log openers.
SEQ = [r"(?:first|then|next|finally)(?:,|\s+i\b)", r"after that\b",
       r"(?:먼저|우선|그다음|그 다음|그 후|그런 다음|이어서|이후|마지막으로)(?=[\s,]|$)"]
TAKEAWAY = ["takeaway", "what this shows", "알 수 있는 것"]
# D8 reads a stated count. A number word must be in NUM, and the noun it counts in COUNT_NOUNS (Korean counts with 가지).
NUM = {"two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10,
       "두": 2, "세": 3, "네": 4, "다섯": 5, "여섯": 6, "일곱": 7, "여덟": 8, "아홉": 9, "열": 10}
COUNT_NOUNS = ["reasons", "points", "criteria", "options", "steps", "things", "items", "factors", "risks", "questions", "groups", "parts"]


def count_pattern() -> re.Pattern:
    """Built from NUM and COUNT_NOUNS, so that every number word the pattern can match has a value."""
    nums = "|".join(re.escape(w) for w in sorted(NUM, key=len, reverse=True))
    nouns = "|".join(re.escape(w) for w in COUNT_NOUNS)
    # 가지 followed by 고, 며, 러 or 게 is the verb to have (모두 가지고), not the counter.
    return re.compile(rf"\b(\d+|{nums})\s+(?:{nouns})\b|(?<![가-힣])(\d+|{nums})\s*가지(?![고며러게])", re.I)


COUNT = count_pattern()
WAIVER = re.compile(r"<!--\s*lt-allow:\s*([A-Z]\d+)\s*(.*?)\s*-->")
ITEM = re.compile(r"^(\s*)([-*]|\d+[.)])\s+\S")
# A slide title that ends in one of these names a topic instead of stating a point. Korean action nouns that end a
# terse sentence (검토, 정리) are left out.
TOPIC = {"overview", "summary", "analysis", "update", "updates", "review", "landscape", "background", "introduction",
         "agenda", "results", "findings", "status", "recap", "outlook", "highlights", "details", "next steps", "risks",
         "개요", "현황", "분석", "요약", "배경", "소개", "결과", "동향", "안건", "목차"}
# A predicate: an auxiliary or a common verb after the first word, a word in -ed after the first word, an auxiliary that
# opens a question, or a Korean sentence ending. The first word is skipped because "Needs analysis" is a noun phrase.
VERB = re.compile(r"^(?:is|are|was|were|does|do|did|can|should|will|must|has|have)\s"
                  r"|\s(?:is|are|was|were|be|been|has|have|had|will|would|can|cannot|could|should|must|may|might|does|do|did|"
                  r"needs|makes|shows|drives|explains|requires|means|matters|depends|leads|beats|wins|loses|costs|takes|keeps|"
                  r"grows|falls|rises)\b|\s(?!(?:need|speed|feed|seed|deed|greed|breed)\b)\w+ed\b|(?:다|요|음|함|됨|임)$")


def as_word(term: str) -> str:
    """A list term as a regular expression that does not match inside a longer word of the same script."""
    latin = term[0].isascii()
    left = r"(?<![a-z])" if latin else r"(?<![가-힣])"
    right = r"(?![a-z])" if term[-1].isascii() and term[-1].isalpha() else ""
    return left + re.escape(term) + right


VAGUE_RE = re.compile("|".join(as_word(t) for t in sorted(VAGUE, key=len, reverse=True)))
NOT_VAGUE_RE = re.compile("|".join(re.escape(t) for t in NOT_VAGUE) or r"(?!)")
CHANGE_RE = re.compile("|".join(f"(?:{c})" for c in CHANGE))
SEQ_RE = re.compile("|".join(f"(?:{s})" for s in SEQ))


def has_amount(sentence: str) -> bool:
    """A number that can say how much: a digit outside labels such as q3, v2.1 or fy24, or an amount in words."""
    nums = "|".join(re.escape(w) for w in sorted(NUM, key=len, reverse=True))
    times = rf"(?<!\w)(?:{nums})\s?(?:배|times\b|-?fold\b)"
    return bool(re.search(r"(?<![a-z\d.])\d", sentence) or re.search("|".join(AMOUNT_WORDS + [times]), sentence))


def topic_label(title: str) -> bool:
    """L1: a trailing colon; a Korean title that ends in a topic word; an English title of up to three words that ends
    in one with no verb; or a verbless title of one or two words in any script ("Pricing", "가격 문제", "매출 감소").
    No verb list covers real English titles, so a longer English title is taken as a sentence ("Customers want a
    weekly update"), and so is a longer Korean one ("3월까지 가격 정책 검토")."""
    low = title.strip().lower()
    if not low or low.endswith(":"):
        return True
    low = low.rstrip(".!? ")
    words = low.split()
    latin_only = not re.search(r"[가-힣]", low)
    if any(low == t or low.endswith(" " + t) for t in TOPIC):
        # Korean puts the verb last, so a title that ends in 현황 has none, and 개요 must not read as the ending 요.
        if not latin_only or (len(words) <= 3 and not VERB.search(low)):
            return True
    if VERB.search(low):
        return False
    return len(words) < 3


class BadInput(ValueError):
    """A file that cannot be read as the shape the tools need. The message names the file and what is wrong (exit code 2)."""


def read_text(path: Path, what: str) -> str:
    data = path.read_bytes()
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError as e:
        raise BadInput(f"{path.as_posix()}: the {what} is not UTF-8 text (byte {e.start} cannot be read). Save it as UTF-8.") from None


def read_json(path: Path, what: str):
    if path.read_bytes().startswith(b"\xef\xbb\xbf"):
        raise BadInput(f"{path.as_posix()}: the {what} starts with a byte order mark (BOM). Save it as UTF-8 without a BOM.")
    try:
        return json.loads(read_text(path, what))
    except json.JSONDecodeError as e:
        raise BadInput(f"{path.as_posix()}: the {what} is not valid JSON (line {e.lineno}, column {e.colno}: {e.msg}).") from None


def _kind(value) -> str:
    return {dict: "an object", list: "a list", str: "text", bool: "true/false", type(None): "null"}.get(type(value), "a number")


def skeleton_shape(sk) -> str | None:
    """What makes a skeleton unreadable to the rules, or None. The rules assume these types; any other shape is refused here."""
    if not isinstance(sk, dict):
        return f"the skeleton must be a JSON object {{...}}, not {_kind(sk)}"

    def bad(where: str, value, want: str) -> str:
        return f"{where} must be {want}, not {_kind(value)}"

    def text(obj: dict, keys, where: str, null_ok: bool = True) -> str | None:
        for k in keys:
            if k in obj and not isinstance(obj[k], str) and not (null_ok and obj[k] is None):
                return bad(f"{where}.{k}" if where else k, obj[k], "text")
        return None

    def ident(obj: dict, where: str) -> str | None:
        # JSON object keys are always text, so an id of any other type could never name a matrix row or column.
        if obj.get("id") is not None and not isinstance(obj["id"], str):
            return bad(f"{where}.id", obj["id"], "text")
        return None

    def objects(key: str) -> tuple[list, str | None]:
        value = sk.get(key)
        if value is None:
            return [], None
        if not isinstance(value, list):
            return [], bad(key, value, "a list [...]")
        for i, x in enumerate(value):
            if not isinstance(x, dict):
                return [], bad(f"{key}[{i}]", x, "an object {...}")
        return value, None

    problem = text(sk, ("expected_response", "form", "if_not"), "")
    if problem:
        return problem
    for key in ("conclusion", "matrix", "purpose"):
        if sk.get(key) is not None and not isinstance(sk[key], dict):
            return bad(key, sk[key], "an object {...}")
    problem = text(sk.get("purpose") or {}, PURPOSE_PARTS, "purpose")
    if problem:
        return problem
    concl = sk.get("conclusion") or {}
    because = concl.get("because")
    problem = text(concl, ("text",), "conclusion", null_ok=False)
    if not problem and because is not None and (not isinstance(because, list) or not all(isinstance(b, str) for b in because)):
        problem = bad("conclusion.because", because, "a list of criterion ids")
    if problem:
        return problem
    for o, row in (sk.get("matrix") or {}).items():
        if row is not None and not isinstance(row, dict):
            return bad(f"matrix.{o}", row, "an object {criterion id: evaluation}")
    questions = sk.get("questions")
    if questions is not None and not isinstance(questions, list):
        return bad("questions", questions, "a list [...]")
    for i, q in enumerate(questions or []):
        problem = isinstance(q, dict) and text(q, ("text", "type"), f"questions[{i}]")
        if problem:
            return problem
    for key, fields in (("options", ("name",)), ("criteria", ("name", "why")), ("slides", ()), ("groups", ("basis",))):
        items, problem = objects(key)
        for i, x in enumerate(items):
            problem = problem or text(x, fields, f"{key}[{i}]") or (key in ("options", "criteria") and ident(x, f"{key}[{i}]")) or None
        if problem:
            return problem
    # The two layers of a deck for people outside (E2). Their content is the rules' business; only a shape the rules
    # cannot read is refused here.
    problem = text(sk, ("footer", "exposure", "source_file"), "")
    if problem:
        return problem
    for i, s in enumerate(objects("slides")[0]):
        shown = s.get("shown")
        if shown is None:
            continue
        if not isinstance(shown, dict):
            return bad(f"slides[{i}].shown", shown, "an object {headline, body}")
        problem = text(shown, ("headline",), f"slides[{i}].shown")
        if problem:
            return problem
        body = shown.get("body")
        if body is not None and (not isinstance(body, list) or not all(isinstance(b, str) for b in body)):
            return bad(f"slides[{i}].shown.body", body, "a list of the lines the audience sees, as text")
        table = shown.get("table")
        if table is not None and (not isinstance(table, list)
                                  or not all(isinstance(r, list) and all(isinstance(c, str) for c in r) for r in table)):
            return bad(f"slides[{i}].shown.table", table, "a list of rows, each a list of the cells' text")
    for key in ("hidden", "names"):
        if sk.get(key) is not None and not isinstance(sk[key], list):
            return bad(key, sk[key], "a list [...]")
    for i, h in enumerate(sk.get("hidden") or []):
        if not isinstance(h, str) and not (isinstance(h, dict) and isinstance(h.get("literal"), str)):
            return bad(f"hidden[{i}]", h, "a sentence (text) or {\"literal\": text}")
    for i, n in enumerate(sk.get("names") or []):
        if not isinstance(n, str):
            return bad(f"names[{i}]", n, "text")
    for i, g in enumerate(objects("groups")[0]):
        where = f"groups[{i}]"
        problem = text(g, ("title",), where, null_ok=False)
        if problem:
            return problem
        items = g.get("items")
        if items is None:
            continue
        if not isinstance(items, list):
            return bad(f"{where}.items", items, "a list [...]")
        for j, it in enumerate(items):
            if not isinstance(it, dict):
                return bad(f"{where}.items[{j}]", it, "an object {...}")
            problem = text(it, ("text", "source", "criterion", "find"), f"{where}.items[{j}]")
            if problem:
                return problem
    return None


def load_skeleton(path: Path) -> dict:
    sk = read_json(path, "skeleton")
    problem = skeleton_shape(sk)
    if problem:
        raise BadInput(f"{path.as_posix()}: {problem}.")
    return sk


def load_findings(path: Path) -> list:
    findings = read_json(path, "findings file")
    if not isinstance(findings, list):
        raise BadInput(f"{path.as_posix()}: the findings file must be a JSON array [...] of findings, not {_kind(findings)}.")
    for i, f in enumerate(findings):
        if not isinstance(f, dict):
            raise BadInput(f"{path.as_posix()}: finding {i} must be an object {{rule, quote, why}}, not {_kind(f)}.")
        for k in ("rule", "quote", "why", "purpose_part", "wants", "plans"):
            if f.get(k) is not None and not isinstance(f[k], str):
                raise BadInput(f"{path.as_posix()}: finding {i}: {k} must be text, not {_kind(f[k])}.")
    return findings


def read_doc(path: Path) -> str:
    text = read_text(path, "document")
    return text[1:] if text.startswith("﻿") else text


def doc_bytes(path: Path) -> bytes:
    """The document as the hashes see it: line endings and a byte order mark are how an editor saved it, not its text."""
    data = path.read_bytes()
    return (data[3:] if data.startswith(b"\xef\xbb\xbf") else data).replace(b"\r\n", b"\n")


def norm(text: str) -> str:
    """The text as a quote is matched: no whitespace, markup or punctuation, and no invisible format characters (Unicode
    category Cf, such as a zero-width space or joiner), so that one inserted into a quoted sentence does not hide it."""
    text = "".join(ch for ch in text if unicodedata.category(ch) != "Cf")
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
# A deck's exposure is recorded only as one of the exposure card's two fixed labels (logicstack.EXPOSURE_LABELS), which
# start with these words. An answer an earlier engine recorded from free text stays readable from its first word,
# followed by a space, punctuation or the end; any other stored answer (외부용, outside) is unreadable and fails intake.
EXPOSURE = {"external": "external", "internal": "internal", "외부": "external", "내부": "internal"}
EXPOSURE_RE = re.compile(r"^\s*(external|internal|외부|내부)(?![a-z가-힣])", re.I)


def exposure_of(inputs) -> str | None:
    """external, internal, or None when the exposure answer is missing or does not start with one of the EXPOSURE words."""
    got = (inputs or {}).get("exposure") if isinstance(inputs, dict) else None
    m = EXPOSURE_RE.match(str(got.get("value", ""))) if isinstance(got, dict) else None
    return EXPOSURE[m.group(1).lower()] if m else None


def applies(item: dict, inputs: dict, version: int) -> bool:
    """Whether a spec input is asked of this job: it exists in the spec version the job is judged by (since), and its
    condition holds (when: external is asked only for an external deck)."""
    return item.get("since", 1) <= version and (not item.get("when") or exposure_of(inputs) == item["when"])


def check_inputs(spec: dict, inputs: dict, version: int | None = None) -> list[tuple[str, str]]:
    """S13: the task spec lists what the work needs from the person. Each required input is answered, with its source.
    E1: an input the spec marks by: card counts only as the person's answer on a card, and exposure must be readable.
    version is the spec version the job is judged by: the current one, or for a stamped job the one its stamp records."""
    version = spec.get("version", 1) if version is None else version
    out = []
    for item in spec.get("inputs") or []:
        if not applies(item, inputs, version):
            continue
        got = inputs.get(item["id"]) or {}
        if not item.get("required", True) and not got:
            continue
        if not str(got.get("value", "")).strip():
            out.append(("S13", f"Input {item['id']!r} is empty: {item['ask']} "
                        + ("Only the person answers it, on a card." if item.get("by") == "card"
                           else "Fill it from the conversation or a document, or ask the person.")))
        elif got.get("source") not in SOURCES:
            out.append(("S13", f"Input {item['id']!r} needs a source: one of {sorted(SOURCES)}."))
        elif item.get("by") == "card" and (got.get("source") != "user" or got.get("by") != "card"):
            out.append(("E1", f"Input {item['id']!r} counts only as the person's own answer on a card (source {got.get('source')!r} "
                              f"does not). Ask it with AskUserQuestion, the header set to {item['id']!r}; the card-answer hook records it."))
        elif item["id"] == "exposure" and not exposure_of(inputs):
            out.append(("E1", f"The exposure answer {str(got.get('value'))[:60]!r} is not one of the exposure card's labels, so the "
                              "engine cannot tell which rules apply. Ask the card that next prints again, and let the person pick a label."))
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


def shown_parts(slide) -> tuple[str, list[str], list[list[str]]]:
    """The shown layer of one slide of an external deck, whatever shape the skeleton gives it: the headline, the body
    lines and the one table (rows of cells). Every other function reads the shown layer through this one."""
    shown = slide.get("shown") if isinstance(slide, dict) else None
    if not isinstance(shown, dict):
        return "", [], []
    head = shown.get("headline") if isinstance(shown.get("headline"), str) else ""
    body = [b for b in shown.get("body") if isinstance(b, str)] if isinstance(shown.get("body"), list) else []
    rows = shown.get("table") if isinstance(shown.get("table"), list) else []
    table = [[c for c in r if isinstance(c, str)] for r in rows if isinstance(r, list)]
    return head, body, table


def row_line(row: list[str]) -> str:
    """A table row as one line: its cells joined by ' | ', as the storyline and the shown command write it."""
    return " | ".join(c.strip() for c in row)


def shown_lines(slide) -> list[str]:
    """Every piece of text the audience sees on a slide of an external deck, one by one: the shown headline, the body
    lines, then each table cell. The rules that read words (E4, E6, L2) check each of them."""
    head, body, table = shown_parts(slide)
    return [x for x in [head, *body, *[c for r in table for c in r]] if x.strip()]


def layer_lines(slide) -> list[str]:
    """The lines of a slide as the audience reads them: the headline, the body lines, then each table row as one line.
    The shown command prints them, a review records them, and the storyline lists them."""
    head, body, table = shown_parts(slide)
    return [x for x in [head, *body, *[row_line(r) for r in table]] if x.strip()]


def hidden_items(sk: dict) -> tuple[list[str], list[str]]:
    """The hidden list of an external deck: its sentences (text items) and its literals ({literal: text} items)."""
    items = sk.get("hidden") if isinstance(sk.get("hidden"), list) else []
    return ([h for h in items if isinstance(h, str) and h.strip()],
            [h["literal"] for h in items if isinstance(h, dict) and isinstance(h.get("literal"), str) and h["literal"].strip()])


def check_slides(sk: dict, external: bool = False) -> list[tuple[str, str]]:
    """L1, L2: the deck is planned in the skeleton, one entry per slide. An external deck states each slide's point in
    point, the hidden layer, and its number check covers the shown layer too."""
    slides = sk.get("slides")
    key = "point" if external else "title"
    if not isinstance(slides, list) or not slides:
        return [("L2", f"A deck needs a slides list in the skeleton: [{{{key}, proves, evidence, source{', shown' if external else ''}}}].")]
    out = []
    anchors = {norm(g.get("title", "")) for g in sk.get("groups") or []} | {"question", "conclusion"}
    for n, s in enumerate(slides, 1):
        title, evidence = str(s.get(key, "")).strip(), str(s.get("evidence", "")).strip()
        if topic_label(title):
            out.append(("L1", f"Slide {n} {key} {title!r} names a topic. Write the point of the slide as a sentence."))
        if norm(str(s.get("proves", ""))) not in anchors:
            out.append(("L2", f"Slide {n}: proves must be a group title, 'question' or 'conclusion', not {s.get('proves')!r}."))
        if not evidence:
            out.append(("L2", f"Slide {n}: name the evidence, the one chart, table or few lines that prove the {key}."))
        shown = " ".join(shown_lines(s)) if external else ""
        if re.search(r"\d", title + evidence + shown) and not str(s.get("source", "")).strip():
            out.append(("L2", f"Slide {n} carries a number. Name its source."))
    return out


def check_layers(sk: dict, must_hide=()) -> list[tuple[str, str]]:
    """E2: an external deck keeps the hidden logic and the words the audience sees apart. must_hide holds (what, text)
    pairs the hidden list must carry word for word (the engine passes the person's hidden answer and the goal)."""
    out = []
    if sk.get("exposure") != "external":
        out.append(("E2", "The person answered that people outside will see this deck, so the skeleton says exposure: \"external\"."))
    sentences, literals = hidden_items(sk)
    if not sentences:
        out.append(("E2", "hidden must list, as sentences, what the audience must not learn: the person's hidden answer and the goal, "
                          "word for word, and anything else that must not show. Add {\"literal\": \"...\"} for a phrase or number that must never appear."))
    carried = norm("".join(sentences))
    for what, value in must_hide:
        if norm(value) and norm(value) not in carried:
            out.append(("E2", f"hidden does not carry the {what} word for word: {clip(value)!r}. Copy it in; you may split it into "
                              "sentences, in order."))
    for n, s in enumerate(sk.get("slides") if isinstance(sk.get("slides"), list) else [], 1):
        if not isinstance(s, dict):
            continue
        if "title" in s:
            out.append(("E2", f"Slide {n} has a title. In a deck for people outside, the slide's claim is point (hidden), and every word "
                              "the audience sees is in shown. Rename title to point and write shown."))
        shown = s.get("shown")
        head = shown.get("headline") if isinstance(shown, dict) else None
        body = shown.get("body") if isinstance(shown, dict) else None
        if not isinstance(head, str) or not head.strip():
            out.append(("E2", f"Slide {n} needs shown.headline: the words of the headline the audience sees."))
        if not isinstance(body, list) or not all(isinstance(b, str) and b.strip() for b in body):
            out.append(("E2", f"Slide {n}: shown.body is the list of every other line the audience sees on the slide, one line each; "
                              "[] when there is none. A table goes in shown.table, as rows of cells."))
        table = shown.get("table") if isinstance(shown, dict) else None
        if table is not None and (not isinstance(table, list) or not table
                                  or not all(isinstance(r, list) and any(isinstance(c, str) and c.strip() for c in r) for r in table)):
            out.append(("E2", f"Slide {n}: shown.table is the one table the slide shows, as rows of cells, each row with text; leave "
                              "it out when the slide has none."))
    return out


def clip(text, size: int = 80) -> str:
    text = flat(text)
    return text if len(text) <= size else text[:size - 3] + "..."


HANGUL = re.compile(r"[가-힣]")
# E4: a Korean sentence that ends in a polite or written form: the -ㅂ니다 family (입니다, 습니다, 합니다, 됩니다, 드립니다),
# its question (-ㅂ니까), the imperative and propositive (십시오, 하시오, 갑시다) and the -요 forms (세요, 해요, 예요, 이에요,
# 어요, 죠 ...). The ending must close the word: a noun that ends in 요 (필요, 중요, 수요, 주요, 개요) is not one of them.
# A form before a connective (입니다만, 습니다마는) is one too, wherever it stands in the line. 니다 and 니까 count only after
# a syllable that ends in ㅂ (합, 입, 습, 됩, 립): the plain ending 아니다 and the connective -니까 (원하니까, 바쁘니까) are not
# polite, and a good deck uses them.
B_FINAL = "".join(chr(0xAC00 + i * 28 + 17) for i in range(19 * 21))   # every Hangul syllable whose final is ㅂ
POLITE = re.compile(rf"(?:(?<=[{B_FINAL}])(?:니다|니까)(?:만|마는)?|시오|시다|세요|셔요|해요|예요|에요|아요|어요|여요|죠|지요|네요|군요|래요|대요"
                    r"|나요|까요|게요|걸요|데요|돼요|줘요|봐요|와요|워요|져요|려요)(?![가-힣])")
# E6 compares content words: function words are dropped, and a Korean word loses one verb ending and then one particle,
# so that 투자를 and 투자, 요청드립니다 and 요청 are one word. A one-syllable stem loses a particle too when the particle
# fits it (번을 -> 번, but 가을 and 사과 stay). Both sides are reduced the same way. Short words such as one, more, 한,
# 번, 더 stay: "one more meeting" is how an ask is worded.
STOP_EN = set("a an the and or but nor of to in on at by for with from into onto about as than then so if is are was were be "
              "been being am do does did have has had will would shall should can could may might must we our ours us you your "
              "yours they their them it its this that these those i my me he him his she her there here which who whom what not no".split())
STOP_KO = {"우리", "저희", "그리고", "그러나", "하지만", "또한", "및", "등", "위해", "위한", "통해", "대한", "대해", "함께", "이", "그", "저",
           "것", "수", "있", "없", "있다", "없다", "있는", "없는", "있어", "하다", "되다", "이다", "이것", "그것", "때문", "때문에"}
KO_ENDINGS = sorted(["드리겠습니다", "하겠습니다", "하였습니다", "했습니다", "됐습니다", "드립니다", "합니다", "됩니다", "입니다", "습니다",
                     "하세요", "드려요", "해요", "이에요", "예요", "하였다", "했다", "한다", "하다", "하는", "하고", "하여", "하며", "하면",
                     "하기", "해서", "하자", "할", "함", "해", "되었다", "됐다", "된다", "되다", "되는", "되고", "되어", "돼", "된", "됨",
                     "드린다", "드리는", "드려", "드림", "이다", "이며", "이고", "였다", "는다", "이라는", "라는"], key=len, reverse=True)
KO_PARTICLES = sorted(["에서는", "으로는", "에게서", "에서", "에게", "한테", "까지", "부터", "처럼", "보다", "으로", "이나", "에는", "과의",
                       "와의", "로는", "은", "는", "이", "가", "을", "를", "의", "에", "와", "과", "로", "도", "만", "께"], key=len, reverse=True)
# The particles that tell, by their form, whether the word before them ends in a consonant (True) or a vowel (False):
# only these are taken off a one-syllable stem, and only when they fit it.
FITTING = {"은": True, "을": True, "이": True, "과": True, "는": False, "를": False, "가": False, "와": False}
# Words that only label a part of a deck. A run made only of these, the names and the purpose's for words gives
# nothing away on its own ("다음 단계", "Next steps").
SECTION_WORDS = {"다음", "단계", "개요", "목차", "요약", "소개", "질문", "결론", "배경", "제안", "현황", "next", "step", "agenda",
                 "summary", "overview", "question", "introduction", "background", "proposal"}
WORD = re.compile(r"[0-9a-z가-힣]+")


def squash(text) -> str:
    """Text without whitespace, in compatibility form and lower case: how a literal or a deck file's text is compared."""
    return re.sub(r"\s+", "", unicodedata.normalize("NFKC", visible(text))).lower()


def content_words(text: str) -> list[str]:
    """The content words of a text, in order, each reduced as E6 compares them."""
    out = []
    for w in WORD.findall(unicodedata.normalize("NFKC", visible(text)).lower()):
        if HANGUL.search(w):
            for e in KO_ENDINGS:
                if w.endswith(e) and len(w) > len(e):
                    w = w[:-len(e)]
                    break
            for p in KO_PARTICLES:
                stem = w[:-len(p)]
                if w.endswith(p) and stem and (len(stem) >= 2 or (p in FITTING and has_final(stem[-1]) == FITTING[p])):
                    w = stem
                    break
            if w in STOP_KO:
                continue
        elif w in STOP_EN:
            continue
        elif len(w) > 3 and w.endswith("s") and not w.endswith("ss"):
            w = w[:-1]
        out.append(w)
    return out


def has_final(syllable: str) -> bool:
    """Whether a Hangul syllable ends in a consonant (has a final, 받침)."""
    return "가" <= syllable <= "힣" and (ord(syllable) - 0xAC00) % 28 != 0


def purpose_for(sk: dict) -> str:
    """The for part of the purpose the skeleton carries: whom the work serves. Its words alone give nothing away."""
    purpose = sk.get("purpose") if isinstance(sk.get("purpose"), dict) else {}
    return purpose.get("for") if isinstance(purpose.get("for"), str) else ""


def korean_run(line_words: list[str], hidden_words: list[str], free: set) -> str:
    """The first run of a hidden sentence's Korean content words that the shown line holds with its spaces removed (공동
    판매 and 공동판매 alike), or "": the run covers 2 or more content words on either side and 4 or more syllables, and it
    is not made only of free words (the purpose's for words, the names, section labels)."""
    cat, owner = "", []
    for k, w in enumerate(line_words):
        cat += w
        owner += [k] * len(w)
    for i in range(len(hidden_words)):
        run = ""
        for j in range(i, len(hidden_words)):
            run += hidden_words[j]
            if len(run) > len(cat):
                break
            if len(HANGUL.findall(run)) < 4:
                continue
            at = cat.find(run)
            while at >= 0:
                covered = sorted(set(owner[at:at + len(run)]))
                words = hidden_words[i:j + 1]
                if (max(len(words), len(covered)) >= 2 and not all(w in free for w in words)
                        and not all(line_words[k] in free for k in covered)):
                    return " ".join(words)
                at = cat.find(run, at + 1)
    return ""


def gives_away(line: str, sentences, literals, names=(), audience: str = "") -> str:
    """What a shown line gives away, or "": a hidden literal it contains, or a run it shares with a hidden sentence: two
    content words in a row of other scripts (English), or of which one holds a number or a Latin letter, or in Korean a
    run of 2 or more content words and 4 or more syllables compared without spaces (korean_run). A run made only of free words does not count: the proper names the
    audience may see (names), the words of the purpose's for part (audience) and section labels such as 다음 단계."""
    for lit in literals:
        if squash(lit) and squash(lit) in squash(line):
            return f"the hidden literal {lit!r}"
    free = {w for n in [*names, audience] if isinstance(n, str) for w in content_words(n)} | SECTION_WORDS
    words = content_words(line)
    # Two words in a row count when neither is Korean, or when one holds a number or a Latin letter (AI 구독, 투자 50억):
    # such a word is specific enough. A pair of Korean words goes through korean_run instead.
    pairs = [(a, b) for a, b in zip(words, words[1:])
             if (not HANGUL.search(a + b) or re.search(r"[0-9a-z]", a + b)) and not (a in free and b in free)]
    for s in sentences:
        sw = content_words(s)
        hit = next((p for p in pairs if p in set(zip(sw, sw[1:]))), None)
        if hit:
            return f"'{hit[0]} {hit[1]}' from the hidden sentence {clip(s, 60)!r}"
        run = korean_run(words, sw, free)
        if run:
            return f"'{run}' from the hidden sentence {clip(s, 60)!r}"
    return ""


def polite_ending(line: str, names=()) -> str:
    """The written polite form in a line, or "": at its end or before more text, with invisible characters dropped first
    (제안드립, a zero-width space, 니다 reads as 제안드립니다). A proper name the audience may see (names) is left out of the search, so a
    product called 다해요 does not count."""
    text = visible(line)
    for n in sorted((n for n in names if isinstance(n, str) and n.strip()), key=len, reverse=True):
        text = text.replace(visible(n).strip(), " ")
    m = POLITE.search(text)
    return m.group(0) if m else ""


def check_shown(sk: dict, limits: dict) -> list[tuple[str, str]]:
    """E3, E4, E5, E6: the words the audience sees on an external deck. limits are the provisional limits of the slides spec."""
    out = []
    sentences, literals = hidden_items(sk)
    names = sk.get("names") if isinstance(sk.get("names"), list) else []
    footer = sk.get("footer") if isinstance(sk.get("footer"), str) else ""
    for n, s in enumerate(sk.get("slides") if isinstance(sk.get("slides"), list) else [], 1):
        if not isinstance(s, dict) or not isinstance(s.get("shown"), dict):
            continue
        head, body, table = shown_parts(s)
        cells = [c for r in table for c in r]
        if HANGUL.search(head) and len(squash(head)) > limits["headline_chars"]:
            out.append(("E3", f"Slide {n}: the headline {clip(head, 60)!r} has {len(squash(head))} characters without spaces (provisional "
                              f"limit {limits['headline_chars']}). Land the message in the fewest words."))
        elif not HANGUL.search(head) and len(head.split()) > limits["headline_words"]:
            out.append(("E3", f"Slide {n}: the headline {clip(head, 60)!r} has {len(head.split())} words (provisional limit "
                              f"{limits['headline_words']}). Land the message in the fewest words."))
        everything = " ".join([head, *body, *cells])
        size, cap, unit = ((len(squash(everything)), limits["slide_chars"], "characters without spaces") if HANGUL.search(everything)
                           else (len(everything.split()), limits["slide_words"], "words"))
        if size > cap or len(body) > limits["body_lines"]:
            out.append(("E5", f"Slide {n} shows {size} {unit} in {len(body)} body line(s)"
                              + (f" and a table of {len(cells)} cells" if cells else "")
                              + f" (provisional limits {cap} and {limits['body_lines']} lines; a table's cells count toward the "
                              "characters, not the lines). Cut what explains instead of landing."))
        for line in [head, *body, *cells]:
            ending = polite_ending(line, names)
            if ending:
                out.append(("E4", f"Slide {n}: {clip(line, 60)!r} ends in the written polite form {ending!r}. End on a noun or a phrase."))
            leak = gives_away(line, sentences, literals, names, purpose_for(sk))
            if leak:
                out.append(("E6", f"Slide {n}: {clip(line, 60)!r} shows {leak}. Say it another way, or leave it out."))
    if footer and polite_ending(footer, names):
        out.append(("E4", f"The footer {clip(footer, 60)!r} ends in a written polite form. End on a noun or a phrase."))
    leak = gives_away(footer, sentences, literals, names, purpose_for(sk)) if footer else ""
    if leak:
        out.append(("E6", f"The footer {clip(footer, 60)!r} shows {leak}."))
    return out


OOXML = {"a": "http://schemas.openxmlformats.org/drawingml/2006/main",
         "p": "http://schemas.openxmlformats.org/presentationml/2006/main",
         "r": "http://schemas.openxmlformats.org/officeDocument/2006/relationships",
         "rel": "http://schemas.openxmlformats.org/package/2006/relationships"}
# A notes page holds a picture of the slide, its number and the header, footer and date as placeholders. None of them is a note.
NOT_NOTES = {"sldImg", "sldNum", "hdr", "ftr", "dt"}
PAGE = re.compile(r"\d{1,3}(?:\s*(?:/|of|-)\s*\d{1,3})?|-\s*\d{1,3}\s*-", re.I)


def _rels(z, part: str) -> dict[str, tuple[str, str]]:
    """The relationships of a package part: id -> (type, the target's part name)."""
    where = posixpath.join(posixpath.dirname(part), "_rels", posixpath.basename(part) + ".rels")
    if where not in z.namelist():
        return {}
    out = {}
    for r in ET.fromstring(z.read(where)).findall("rel:Relationship", OOXML):
        target = r.get("Target", "")
        if r.get("TargetMode") == "External":
            continue
        name = target.lstrip("/") if target.startswith("/") else posixpath.normpath(posixpath.join(posixpath.dirname(part), target))
        out[r.get("Id", "")] = (r.get("Type", ""), name)
    return out


def visible(text) -> str:
    """Text without invisible format characters (Unicode category Cf: zero-width space, joiners, U+FEFF), which split a
    word for the eye of a reader but not for a check."""
    return "".join(ch for ch in str(text or "") if unicodedata.category(ch) != "Cf")


def _paragraph(p, fields: bool = True) -> str:
    """The text of one paragraph: its runs joined (a word split across runs is one word), a line break as a space,
    invisible format characters dropped; a field (a slide number) only when asked."""
    parts = []
    for child in p:
        tag = child.tag.rsplit("}", 1)[-1]
        if tag == "r" or (tag == "fld" and fields):
            parts.append(child.findtext("a:t", "", OOXML))
        elif tag == "br":
            parts.append(" ")
    return visible("".join(parts)).strip()


def _comment_texts(root) -> list[str]:
    """The text of a comments part, legacy (p:cm/p:text) or modern (p188:cm with its replies, a:p paragraphs)."""
    out = [visible(e.text or "").strip() for e in root.iter() if e.tag.rsplit("}", 1)[-1] == "text"]
    out += [_paragraph(p, fields=False) for p in root.iter(f"{{{OOXML['a']}}}p")]
    return [x for x in out if x]


# The document properties a deck file carries. The checked ones can hold a sentence; the author-like ones are reported.
CHECKED_PROPS = ("title", "subject", "keywords", "description")
REPORTED_PROPS = ("creator", "lastModifiedBy", "Company", "Manager")


def read_props(path: Path) -> dict[str, str]:
    """The document properties of a .pptx (docProps/core.xml and app.xml), by their local names: title, subject,
    keywords, description, creator, lastModifiedBy, Company, Manager. Missing ones are left out."""
    out = {}
    try:
        with zipfile.ZipFile(path) as z:
            for part in ("docProps/core.xml", "docProps/app.xml"):
                if part not in z.namelist():
                    continue
                for e in ET.fromstring(z.read(part)):
                    name = e.tag.rsplit("}", 1)[-1]
                    if name in CHECKED_PROPS + REPORTED_PROPS and (e.text or "").strip():
                        out[name] = visible(e.text).strip()
    except (zipfile.BadZipFile, OSError, ET.ParseError) as e:
        raise BadInput(f"{path.as_posix()}: the document properties of the .pptx cannot be read ({e}).") from None
    return out


def read_pptx(path: Path) -> list[dict]:
    """Each slide of a .pptx in presentation order: {part, texts (one per paragraph), notes (the speaker notes'
    paragraphs), alt (the alt text and titles of its shapes and pictures), comments (the text of its comments)}.
    Standard library only. Text on the slide master and layouts, in charts, SmartArt and embedded objects, and the
    pixels of pictures, are not in the slide part and are not read."""
    try:
        z = zipfile.ZipFile(path)
    except (zipfile.BadZipFile, OSError) as e:
        raise BadInput(f"{path.as_posix()}: not a .pptx file (a .pptx is a zip package): {e}") from None
    try:
        with z:
            names = set(z.namelist())
            order = []
            if "ppt/presentation.xml" in names:
                rels = _rels(z, "ppt/presentation.xml")
                for sid in ET.fromstring(z.read("ppt/presentation.xml")).iterfind("p:sldIdLst/p:sldId", OOXML):
                    rid = sid.get(f"{{{OOXML['r']}}}id")
                    if rid in rels:
                        order.append(rels[rid][1])
            if not order:
                order = sorted((n for n in names if re.fullmatch(r"ppt/slides/slide\d+\.xml", n)),
                               key=lambda n: int(re.search(r"(\d+)\.xml$", n).group(1)))
            slides = []
            for part in order:
                if part not in names:
                    raise BadInput(f"{path.as_posix()}: the presentation lists {part}, which is not in the file.")
                tree = ET.fromstring(z.read(part))
                texts = [t for t in (_paragraph(p) for p in tree.iter(f"{{{OOXML['a']}}}p")) if t]
                alt = [visible(e.get(k)).strip() for e in tree.iter(f"{{{OOXML['p']}}}cNvPr") for k in ("descr", "title")
                       if visible(e.get(k)).strip()]
                notes, comments = [], []
                for kind, target in _rels(z, part).values():
                    if kind.endswith("/comments") and target in names:
                        comments += _comment_texts(ET.fromstring(z.read(target)))
                    if kind.endswith("/notesSlide") and target in names:
                        root = ET.fromstring(z.read(target))
                        for shape in [*root.iter(f"{{{OOXML['p']}}}sp"), *root.iter(f"{{{OOXML['p']}}}graphicFrame")]:
                            ph = shape.find("p:nvSpPr/p:nvPr/p:ph", OOXML)
                            if ph is not None and ph.get("type") in NOT_NOTES:
                                continue
                            notes += [t for t in (_paragraph(p, fields=False) for p in shape.iter(f"{{{OOXML['a']}}}p")) if t]
                slides.append({"part": part, "texts": texts, "notes": notes, "alt": alt, "comments": comments})
            return slides
    except (ET.ParseError, KeyError, zipfile.BadZipFile) as e:
        raise BadInput(f"{path.as_posix()}: a part of the .pptx cannot be read ({e}).") from None


def check_deck(slides: list[dict], sk: dict, props: dict | None = None) -> list[tuple[str, str]]:
    """E9, with E4 and E6 on every text found: the deck file of an external deck shows only its stamped shown layer, and
    carries no speaker notes and no comments. E4 and E6 also read the alt text of its shapes and the title, subject,
    keywords and description among its document properties (props)."""
    want = [s for s in sk.get("slides") or [] if isinstance(s, dict)]
    out = []
    if len(slides) != len(want):
        out.append(("E9", f"The file has {len(slides)} slides and the stamped deck {len(want)}. Send exactly the stamped slides."))
    footer = sk.get("footer") if isinstance(sk.get("footer"), str) else ""
    sentences, literals = hidden_items(sk)
    names = sk.get("names") if isinstance(sk.get("names"), list) else []
    for n, (got, s) in enumerate(zip(slides, want), 1):
        allowed = [squash(l) for l in shown_lines(s) + layer_lines(s)]
        head = shown_parts(s)[0]
        if squash(head) and squash(head) not in squash(" ".join(got["texts"])):
            out.append(("E9", f"Slide {n}: the stamped headline {clip(head, 60)!r} is not on the slide."))
        for t in got["texts"]:
            q = squash(t)
            if not (any(q in a for a in allowed) or (footer and q in squash(footer)) or PAGE.fullmatch(t.strip())):
                out.append(("E9", f"Slide {n} shows {clip(t, 60)!r}, which is not in its stamped shown layer. Take it off the slide, or "
                                  "change the skeleton and stamp again."))
        if got["notes"]:
            out.append(("E9", f"Slide {n} has speaker notes ({clip(' '.join(got['notes']), 50)!r}). The file itself is sent, so its notes "
                              "are shown: move the talk track to a separate file."))
        comments = [x for x in got.get("comments") or [] if isinstance(x, str)]
        if comments:
            out.append(("E9", f"Slide {n} has a comment ({clip(' '.join(comments), 50)!r}). The file itself is sent, so its comments are "
                              "read: delete them before the check."))
        alt = [x for x in got.get("alt") or [] if isinstance(x, str)]
        for where, texts in (("", got["texts"] + got["notes"] + comments), (" alt text", alt)):
            for t in texts:
                if polite_ending(t, names):
                    out.append(("E4", f"Slide {n} of the file{where}: {clip(t, 60)!r} ends in the written polite form {polite_ending(t, names)!r}."))
                leak = gives_away(t, sentences, literals, names, purpose_for(sk))
                if leak:
                    out.append(("E6", f"Slide {n} of the file{where}: {clip(t, 60)!r} shows {leak}."))
    for key in CHECKED_PROPS:
        value = (props or {}).get(key)
        if not isinstance(value, str) or not value.strip():
            continue
        if polite_ending(value, names):
            out.append(("E4", f"The file's {key} property {clip(value, 60)!r} ends in the written polite form {polite_ending(value, names)!r}."))
        leak = gives_away(value, sentences, literals, names, purpose_for(sk))
        if leak:
            out.append(("E6", f"The file's {key} property {clip(value, 60)!r} shows {leak}. The audience sees the file's properties."))
    return out


NEW = "new"


def source_count(sk: dict) -> int | None:
    """The page count of the source deck the material names, or None when the skeleton declares none or an unreadable one."""
    n = sk.get("source_slides")
    return n if isinstance(n, int) and not isinstance(n, bool) and n >= 1 else None


def shown_layer(sk: dict) -> dict:
    """Every word the audience of an external deck sees, in order and whitespace collapsed: each slide's lines (headline,
    body lines, table rows) and the footer. A review records it, so the stamp can tell copy a reviewer read from copy
    nobody read."""
    slides = sk.get("slides") if isinstance(sk.get("slides"), list) else []
    footer = sk.get("footer") if isinstance(sk.get("footer"), str) else ""
    return {"slides": [[flat(x) for x in layer_lines(s)] for s in slides if isinstance(s, dict)], "footer": flat(footer)}


def layer_hash(layer: dict) -> str:
    """A short hash of a recorded shown layer. The review event logs it, so that editing the job's record does not match."""
    return hashlib.sha256(json.dumps(layer, ensure_ascii=False, sort_keys=True).encode("utf-8")).hexdigest()[:16]


def _matched(read: dict, now: dict) -> tuple[list[list[str]], list[int | None]]:
    """The slides of read, and for each slide of now the read slide it is, in order, with some lines left out, or None
    when it is no such slide: copy the review that recorded read did not see."""
    old = [[x for x in s if isinstance(x, str)] for s in read.get("slides") or [] if isinstance(s, list)]
    match, at = [], 0
    for lines in now.get("slides") or []:
        i = next((k for k in range(at, len(old)) if _subsequence(lines, old[k])), None)
        match.append(i)
        at = at if i is None else i + 1
    return old, match


def unread_lines(read: dict, now: dict) -> list[str]:
    """The shown lines of now that the review which recorded read did not see, or [] when now is read with lines or
    slides deleted and nothing else: each slide of now is, in order, a slide of read with some lines left out."""
    old, match = _matched(read, now)
    seen = {x for s in old for x in s}
    out = []
    for lines, i in zip(now.get("slides") or [], match):
        if i is None:
            out += [x for x in lines if x not in seen] or [x for x in lines[:1]]
    if now.get("footer") and now.get("footer") != read.get("footer"):
        out.append(now["footer"])
    return out


def unread_slides(read, now: dict) -> list[int]:
    """The numbers of the slides of now whose shown copy the review which recorded read did not see (the slides that
    unread_lines draws from): every slide when read records no shown layer."""
    if not isinstance(read, dict) or not isinstance(read.get("slides"), list):
        return list(range(1, len(now.get("slides") or []) + 1))
    return [n for n, i in enumerate(_matched(read, now)[1], 1) if i is None]


def _subsequence(small: list, big: list) -> bool:
    it = iter(big)
    return all(x in it for x in small)


def slide_hash(slide) -> str:
    """A short hash of one slide's shown layer: its lines as the audience reads them, whitespace collapsed. The person's
    approval of a new slide holds this hash, so it approves those words and no others."""
    return hashlib.sha256(json.dumps([flat(x) for x in layer_lines(slide)], ensure_ascii=False).encode("utf-8")).hexdigest()[:16]


def new_slides(sk: dict) -> list[tuple[int, dict]]:
    """The slides marked new (from: "new") of a deck whose material names a source deck: content the source deck lacks."""
    slides = sk.get("slides") if isinstance(sk.get("slides"), list) else []
    if source_count(sk) is None:
        return []
    return [(n, s) for n, s in enumerate(slides, 1) if isinstance(s, dict) and s.get("from") == NEW]


def unapproved(sk: dict, approved=()) -> list[int]:
    """The numbers of the new slides whose shown words carry no approval of the person (approved: slide hashes)."""
    return [n for n, s in new_slides(sk) if slide_hash(s) not in set(approved)]


def check_added(sk: dict, approved=()) -> list[tuple[str, str]]:
    """E7: an external deck declares the source deck's page count, or null when the material names none (then nothing is
    compared). With a source deck, each slide declares in from the pages its content comes from, or new; a new slide
    needs the person's approval. approved holds the slide hashes the engine found approved on the added card and in the
    log; the checker alone has none."""
    if "source_slides" not in sk:
        return [("E7", "Declare source_slides: the number of slides in the source deck the material names, or null when it names none.")]
    n = sk.get("source_slides")
    out = []
    if n is not None and source_count(sk) is None:
        out.append(("E7", f"source_slides must be the number of slides in the source deck (1 or more), or null when there is none, not {n!r}."))
    if sk.get("added"):
        out.append(("E7", "added is not read: an approval written into the skeleton (approved_by) is the writer's word, not the person's. "
                          "Mark the slide from: \"new\" and ask the person on the added card that next prints."))
    n = source_count(sk)
    if n is None:
        return out
    for i, s in enumerate(sk.get("slides") if isinstance(sk.get("slides"), list) else [], 1):
        f = s.get("from") if isinstance(s, dict) else None
        if f == NEW:
            continue
        if not isinstance(f, list) or not f or not all(isinstance(x, int) and not isinstance(x, bool) and 1 <= x <= n for x in f):
            out.append(("E7", f"Slide {i}: from must list the pages of the {n}-slide source deck its content comes from, such as [3] or "
                              f"[3, 4], or be \"new\" for content the source deck lacks, not {clip(f, 40) if f is not None else 'missing'}."))
    for i in unapproved(sk, approved):
        out.append(("E7", f"Slide {i} is marked new: the source deck does not have its content. A first proposal draws a reaction, so a "
                          "new slide goes in only when the person approves it on the added card that next prints; otherwise take it out."))
    return out


def check_storyline(text: str, sk: dict, external: bool = False) -> list[tuple[str, str]]:
    """L3: the numbered items of the document are the slide titles, in order. For an external deck they are the shown
    headlines, which is what the audience sees."""
    slides = sk.get("slides") or []
    want = [norm(str((s.get("shown") or {}).get("headline", "") if isinstance(s.get("shown"), dict) else "")) if external
            else norm(str(s.get("title", ""))) for s in slides]
    got, at = [], []
    lines = body_lines(text)
    for i, (_, line, code) in enumerate(lines):
        m = re.match(r"^(\d+)[.)]\s+(.*)$", line) if not code else None
        if m:
            got.append(norm(WAIVER.sub("", m.group(2))))
            at.append(i)
    if got != want:
        what = "shown headlines" if external else "slide titles"
        first = next((i for i, (a, b) in enumerate(zip(got, want), 1) if a != b), min(len(got), len(want)) + 1)
        return [("L3", f"The document has {len(got)} numbered {what} and the skeleton has {len(want)}; they first differ at slide {first}. "
                       f"List every {what[:-1]} from the skeleton as a numbered item, in order, word for word.")]
    return check_presenter_storyline(lines, at, sk) if external else []


PRESENTER = re.compile(r"presenter only|for the presenter|발표자\s?(?:전용|만|용)", re.I)
HIDDEN_MARK = re.compile(r"^\s*(?:[-*]|\d+[.)])?\s*(?:hidden|숨김)", re.I)


def check_presenter_storyline(lines, at: list[int], sk: dict) -> list[tuple[str, str]]:
    """E8: the storyline of an external deck is the presenter's: it says so first, it lists what stays hidden before the
    slides, and under each numbered headline it keeps the slide's shown body lines and its point on a line marked hidden.
    at holds the index in lines of each numbered headline, one per slide (L3 has matched them)."""
    out = []
    first = [l for _, l, code in lines if l.strip() and not code][:3]
    if not any(PRESENTER.search(l) for l in first):
        out.append(("E8", "The storyline holds what stays hidden, so it is for the presenter only: say so in its first three lines "
                          "(for example 'For the presenter only' or '발표자 전용'), and never send it."))
    before = norm(" ".join(l for _, l, code in lines[:at[0] if at else len(lines)] if not code))
    sentences, literals = hidden_items(sk)
    for item in sentences + literals:
        if norm(item) not in before:
            out.append(("E8", f"The storyline does not list this hidden item before slide 1: {clip(item, 70)!r}. Put every item of hidden "
                              "in a section above the slides, so the presenter knows what must not show."))
    for n, (start, s) in enumerate(zip(at, sk.get("slides") or []), 1):
        end = next((i for i in at if i > start), len(lines))
        end = next((i for i in range(start + 1, end) if lines[i][1].lstrip().startswith("#") and not lines[i][2]), end)
        section = [l for _, l, code in lines[start + 1:end] if not code]
        _, body, table = shown_parts(s)
        for b in body + [row_line(r) for r in table]:
            if b.strip() and not any(norm(b) == norm(re.sub(r"^\s*(?:[-*]|\d+[.)])\s*", "", l)) for l in section):
                out.append(("E8", f"Slide {n}: the shown line {clip(b, 60)!r} is not a line under its numbered headline. List each shown "
                                  "body line, and each table row as 'a | b', under the headline, as it will appear."))
        point = norm(str(s.get("point", ""))) if isinstance(s, dict) else ""
        if point and not any(HIDDEN_MARK.match(l) and point in norm(l) for l in section):
            out.append(("E8", f"Slide {n}: its point is not under its numbered headline on a line marked hidden (for example "
                              "'- Hidden point: ...' or '- 숨김 논점: ...'), so the presenter cannot tell it from what the slide shows."))
    return out


def fingerprint(path: Path) -> str:
    return hashlib.sha256(doc_bytes(path)).hexdigest()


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
        if re.search(r"[:：]\s*\S", l[m.end():]):
            continue  # "two reasons: the budget and the editor" lists its items itself
        said = int(word) if word.isdigit() else NUM.get(word)
        if said is None:
            continue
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


def sentences(lines) -> list[tuple[list[int], str]]:
    """The prose sentences, lower-cased, each with the lines it spans. A hard-wrapped paragraph is joined first, so a
    sentence whose number sits on the next line is one sentence. Headings, tables, code, quotes and blank lines end a
    paragraph, and a list item starts one."""
    paras, cur = [], []
    for n, l, code in lines:
        s = l.strip()
        breaks = code or not s or s.startswith(("#", "|", ">"))
        if (breaks or ITEM.match(l)) and cur:
            paras.append(cur)
            cur = []
        if not breaks:
            cur.append((n, s.lower()))
    if cur:
        paras.append(cur)
    out = []
    for para in paras:
        joined, starts = "", []
        for n, s in para:
            starts.append((len(joined), n))
            joined += s + " "
        pos = 0
        for sent in re.split(r"(?<=[.!?。])\s+", joined.strip()):
            pos = joined.find(sent, pos)
            spans = [n for i, (at, n) in enumerate(starts)
                     if at < pos + len(sent) and (i + 1 == len(starts) or starts[i + 1][0] > pos)]
            out.append((spans, sent))
            pos += len(sent)
    return out


def vague_terms(text: str) -> list[str]:
    """The vague terms (VAGUE) in a text, once each, in the order they appear."""
    low = NOT_VAGUE_RE.sub(" ", text.lower())
    return list(dict.fromkeys(m.group(0) for m in VAGUE_RE.finditer(low)))


def flat(text) -> str:
    """Text with its whitespace collapsed: how a purpose part is compared, word for word."""
    return " ".join(str(text or "").split())


def check_purpose(sk: dict, confirmed: dict | None) -> list[tuple[str, str]]:
    """S15: the skeleton carries the purpose the person confirmed, all four parts, word for word (whitespace aside)."""
    got = sk.get("purpose")
    missing = [k for k in PURPOSE_PARTS if not isinstance(got, dict) or not flat(got.get(k))]
    if missing:
        return [("S15", "The skeleton needs a top-level purpose with four parts: why, for, achieve, state "
                        f"(missing: {', '.join(missing)}). Copy the confirmed purpose that next prints.")]
    differ = [k for k in PURPOSE_PARTS if confirmed and flat(got.get(k)) != flat(confirmed.get(k))]
    if differ:
        return [("S15", f"The skeleton's purpose differs from the purpose the person confirmed in: {', '.join(differ)}. Copy it word "
                        "for word. A different purpose is a new proposal and a new card, not an edit of the skeleton.")]
    return []


def check_doc(text: str, sk: dict | None) -> list[tuple[str, str]]:
    out: list[tuple[str, str]] = []
    waived: dict[int, set[str]] = {}
    for n, line, _ in body_lines(text):
        for rule, reason in WAIVER.findall(line):
            if not reason:
                out.append(("W1", f"line {n}: the waiver has no reason."))
            else:
                waived.setdefault(n, set()).add(rule)
    # The rules below read the text without its waivers: a waiver's reason is not prose.
    lines = [(n, WAIVER.sub("", l).rstrip() if not code else l, code) for n, l, code in body_lines(text)]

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
        low = NOT_VAGUE_RE.sub(" ", l.lower()).strip()
        for term in vague_terms(l):
            add("D3", n, f"Vague condition {term!r}. Replace it with a number or an observable condition.")
        if not low.startswith(("#", "|")) and SEQ_RE.match(re.sub(r"^[-*\d.\s)]+", "", low)):
            seq_hits.append(n)
    reported: set[int] = set()
    for spans, sent in sentences(lines):
        m = CHANGE_RE.search(sent)
        if m and not has_amount(sent) and spans[0] not in reported and not any("D4" in waived.get(k, set()) for k in spans):
            reported.add(spans[0])
            out.append(("D4", f"line {spans[0]}: A change is claimed without a number ({m.group(0)!r}). "
                              "Say what moved, from what to what, by how much."))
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


# A quote must have this many letters or digits once spaces and punctuation are left out (norm), so that it can be found
# again. On an external deck a quote that is one whole shown line is kept at any length: E3 and E5 push shown copy
# toward lines shorter than this, and a finding on one of them must not be lost.
QUOTE_MIN = 8
# What the shown command prints before a line: a headline's number (1. ) or the footer's label. A quote copied from its
# output with them is the same line.
SHOWN_FOOTER = "On every slide: "
SHOWN_PREFIX = re.compile(r"^\s*(?:\d{1,3}[.)]\s+|" + re.escape(SHOWN_FOOTER.strip()) + r"\s*)")


def well_formed(f: dict) -> bool:
    """A finding carries a rule, a reason and a quote long enough to find again."""
    return bool(f.get("rule")) and len(norm(str(f.get("quote") or ""))) >= QUOTE_MIN and bool((f.get("why") or "").strip())


def shown_set(sk: dict) -> set[str]:
    """Every whole line the audience of an external deck sees, as a quote is compared (norm): each headline, body line,
    table row and table cell, and the footer."""
    slides = sk.get("slides") if isinstance(sk.get("slides"), list) else []
    footer = sk.get("footer") if isinstance(sk.get("footer"), str) else ""
    return {norm(x) for x in [footer, *[y for s in slides for y in shown_lines(s) + layer_lines(s)]] if norm(x)}


def whole_line(quote, lines) -> bool:
    """Whether a quote is one whole shown line (lines: shown_set), copied as it is or as the shown command prints it."""
    quote = str(quote or "")
    return bool(lines) and (norm(quote) in lines or norm(SHOWN_PREFIX.sub("", quote, count=1)) in lines)


def quote_present(quote, body: str, lines=None) -> bool:
    """Whether a kept finding's quote is still there: one whole shown line of an external deck (lines), or words of at
    least QUOTE_MIN letters in the document (body, normalised). A short line that left the slide is gone, even where the
    same words stay in the storyline's hidden notes."""
    q = norm(str(quote or ""))
    return whole_line(quote, lines) or (len(q) >= QUOTE_MIN and q in body)


def drop_reason(f: dict, body: str, purpose: dict | None = None, lines=None) -> str:
    """Why a finding is dropped (F1, F4), or "" when it is kept. lines (shown_set) is given for an external deck only."""
    quote = str(f.get("quote") or "")
    q, whole = norm(quote), whole_line(quote, lines)
    shown = " and is not one whole shown line" if lines is not None else ""
    if not f.get("rule"):
        return "it names no rule"
    if not (f.get("why") or "").strip():
        return "it gives no reason in why"
    if not whole and len(q) < QUOTE_MIN:
        return f"its quote has {len(q)} letters or digits without spaces and punctuation, under {QUOTE_MIN}{shown}"
    if not whole and q not in body:
        return f"its quote is not in the document{shown}"
    if isinstance(purpose, dict) and not grounded(f, purpose):
        return ("it asks to add content, and its purpose_part does not quote words of the purpose's achieve or state part "
                "that cannot be reached without it (F4)")
    return ""


def grounded(f: dict, purpose: dict) -> bool:
    """F4: a missing finding asks to add content, so its purpose_part quotes the words of the confirmed purpose's achieve
    or state part that cannot be reached without it: what the person wants to reach, not why or for whom. Naming a part
    is not enough. Any other finding is grounded as it is."""
    if str(f.get("rule") or "").strip().lower() != "missing":
        return True
    part = f.get("purpose_part")
    return real_text(part) and any(norm(part) in norm(str(purpose.get(k) or "")) for k in ("achieve", "state"))


def check_findings(findings: list, text: str, purpose: dict | None = None, lines=None) -> tuple[list, list]:
    """The findings that survive: a rule, a reason and an exact quote (F1), and on a job with a confirmed purpose (the
    purpose given) a missing finding that quotes its achieve or state part (F4). On an external deck (lines: shown_set)
    a quote that is one whole shown line survives at any length. The rest are dropped, each as (finding, why)."""
    body = norm(text)
    kept, dropped = [], []
    for f in findings:
        why = drop_reason(f, body, purpose, lines)
        if why:
            dropped.append((f, why))
        else:
            kept.append(f)
    return kept, dropped


RESOLVED_HOW = ("a reason in words: at least two words or 10 letters, such as what you changed or why the finding is wrong. "
                "true, 'x', 'ok' or 'n/a' closes nothing")


def real_text(text) -> bool:
    """At least two words, or 10 letters or digits: true, "", "x", "ok" and "n/a" are not real text."""
    if not isinstance(text, str):
        return False
    words = [w for w in text.split() if re.search(r"\w", w)]
    return len(words) >= 2 or len(re.findall(r"\w", text)) >= 10


def is_resolved(f: dict) -> bool:
    """resolved closes a finding only as a real reason (real_text)."""
    return real_text(f.get("resolved"))


def digest(doc: Path, sk: dict) -> str:
    """The text a review reads: the document and the skeleton without its stamp."""
    body = {k: v for k, v in sk.items() if k != "stamp"}
    h = hashlib.sha256()
    h.update(doc_bytes(doc))
    h.update(json.dumps(body, ensure_ascii=False, sort_keys=True).encode())
    return h.hexdigest()


def stamp_hash(doc: Path, sk: dict) -> str:
    """The text and every field of the stamp except the hash itself, so that editing a claim voids the stamp."""
    claims = {k: v for k, v in (sk.get("stamp") or {}).items() if k != "sha256"}
    h = hashlib.sha256()
    h.update(digest(doc, sk).encode())
    h.update(json.dumps(claims, ensure_ascii=False, sort_keys=True).encode())
    return h.hexdigest()


def stamp_kind(doc: Path, sk: dict) -> str:
    """engine, standalone, old-engine (an old-format engine stamp that still matches), old, changed or none."""
    stamp = sk.get("stamp")
    if not isinstance(stamp, dict) or not stamp.get("sha256"):
        return "none"
    if stamp.get("format") != STAMP_FORMAT:
        if stamp.get("sha256") != digest(doc, sk):
            return "changed"
        return "old-engine" if stamp.get("task") else "old"
    if stamp.get("sha256") != stamp_hash(doc, sk):
        return "changed"
    return "engine" if stamp.get("engine") is True else "standalone"


def write_stamp(doc: Path, sk: dict, claims: dict) -> dict:
    """The skeleton with a stamp whose hash covers the claims."""
    sk["stamp"] = dict(claims)
    sk["stamp"] = {"sha256": stamp_hash(doc, sk), **claims}
    return sk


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
            return report(check_skeleton(load_skeleton(Path(a.file))))
        if a.cmd == "findings":
            kept, dropped = check_findings(load_findings(Path(a.file)), read_doc(Path(a.doc)))
            print(json.dumps({"kept": kept, "dropped": len(dropped)}, ensure_ascii=False, indent=1))
            return 1 if kept else 0
        doc = Path(a.file)
        sk_path = skeleton_for(doc, a.skeleton)
        if not sk_path.is_file():
            print(f"FAIL G1 [gate] No skeleton file: {sk_path}. Write the skeleton before the prose.", file=sys.stderr)
            return 1
        sk = load_skeleton(sk_path)
        if a.cmd == "doc":
            return report(check_skeleton(sk) + check_doc(read_doc(doc), sk))
        if a.cmd == "verify":
            kind = stamp_kind(doc, sk)
            if kind == "engine":
                print("PASS (engine stamp)")
                return 0
            if kind == "standalone":
                print("PASS (standalone stamp) - the rules passed for this text. This is not an engine stamp: no job, intake or review "
                      "is recorded, and logicstack.py verify refuses it.")
                return 0
            print("FAIL G1 [gate] " + {
                "old-engine": "The stamp is in the old format, whose claims are outside the hash. Rewrite it once: logicstack.py migrate <doc>.",
                "old": "The stamp is in the old format, whose claims are outside the hash. Stamp the document again.",
            }.get(kind, "No stamp, or the document, the skeleton or a claim of the stamp changed after it was written. "
                        "Stamp it again: logicstack.py stamp <doc> for an engine job."), file=sys.stderr)
            return 1
        if doc.with_suffix(".job.json").is_file():
            print(f"FAIL G1 [gate] {doc.name} has an engine job, and the engine stamps it: logicstack.py stamp <doc>.", file=sys.stderr)
            return 1
        text = read_doc(doc)
        fails = check_skeleton(sk) + check_doc(text, sk)
        if a.findings:
            kept, _ = check_findings(load_findings(Path(a.findings)), text)
            open_findings = len([f for f in kept if not is_resolved(f)])
            if open_findings:
                fails.append(("F1", f"{open_findings} review finding(s) are open. Fix them, or set resolved to {RESOLVED_HOW}."))
        if fails:
            return report(fails)
        write_stamp(doc, sk, {"format": STAMP_FORMAT, "engine": False, "rules": len(RULES)})
        sk_path.write_text(json.dumps(sk, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print("PASS (standalone stamp written) - this is not an engine stamp: no job, intake or review is recorded, and "
              "logicstack.py verify refuses it. To bring the document under the engine: logicstack.py start <task> <doc> --adopt")
        return 0
    except BadInput as e:
        print(f"lt_check: {e}", file=sys.stderr)
        return 2
    except OSError as e:
        print(f"lt_check: {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
