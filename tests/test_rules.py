#!/usr/bin/env python3
"""Every rule must be proven to fire: one mutation of the passing example per rule.

A rule in RULES with no mutation here fails the run. That is the structural guarantee that a rule
cannot be added as text alone. Run: python tests/test_rules.py
"""
import copy
import json
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT / "tests"))
import lt_check as lt  # noqa: E402
import test_engine  # noqa: E402

SK = json.loads((ROOT / "examples/newsletter.logic.json").read_text(encoding="utf-8"))
SK.pop("stamp", None)
DOC = (ROOT / "examples/newsletter.md").read_text(encoding="utf-8")
NL = "\n"


def sk(mut):
    s = copy.deepcopy(SK)
    mut(s)
    return s


def many_items(s):
    s["groups"][0]["items"] = [{"text": f"fact {i}", "kind": "fact", "source": "x"} for i in range(9)]


SKELETON_MUTATIONS = {
    "S1": lambda s: s.update(questions=[]),
    "S2": lambda s: s.update(expected_response="fyi"),
    "S3": lambda s: s["conclusion"].update(choice="monthly"),   # answers a question nobody asked
    "S4": lambda s: s.update(form="parallel"),
    "S5": lambda s: s.update(groups=s["groups"][:1]),
    "S6": many_items,
    "S7": lambda s: s["groups"][1]["items"].append(dict(s["groups"][0]["items"][0])),
    "S8": lambda s: s["groups"][0]["items"][0].pop("source"),
    "S9": lambda s: s["matrix"]["weekly"].pop("quality"),       # only the favourite option is evaluated
    "S10": lambda s: s["conclusion"].update(because=[]),
    "S11": lambda s: s.update(if_not=""),
    "S12": lambda s: s.pop("unverified"),
}
CONCLUSION_LINE = "**Conclusion**: Start with a newsletter every two weeks. It wins on sustainability and quality." + NL
TAKEAWAY_LINE = "Takeaway: weekly wins on one criterion only, staying in touch." + NL
DOC_MUTATIONS = {
    "D1": [lambda d: d.replace(CONCLUSION_LINE, "") + NL + "Conclusion: Start with a newsletter every two weeks." + NL],
    "D2": [lambda d: d.replace("## How to run it", "## Next")],
    "D3": [lambda d: d + NL + "Switch to weekly as needed." + NL,
           lambda d: d + NL + "상황에 따라 매주로 바꾼다." + NL],
    "D4": [lambda d: d + NL + "The open rate improved a lot." + NL,
           lambda d: d + NL + "오픈율이 크게 개선됐다." + NL],
    "D5": [lambda d: d + NL + "First, I read the data." + NL * 2 + "Then, I built the table." + NL * 2 + "Finally, I picked one." + NL,
           lambda d: d + NL + "먼저 자료를 봤다." + NL * 2 + "그다음 표를 만들었다." + NL * 2 + "마지막으로 결론을 냈다." + NL],
    "D6": [lambda d: d.replace(TAKEAWAY_LINE, "")],
    "D7": [lambda d: d + NL + "".join(f"- item {i}" + NL for i in range(7))],
    "D8": [lambda d: d + NL + "There are four reasons." + NL * 2 + "- one" + NL + "- two" + NL,      # a plan once said three and listed five
           lambda d: d + NL + "이유는 네 가지다." + NL * 2 + "- 하나" + NL + "- 둘" + NL],
    "W1": [lambda d: d + NL + "Adjust as needed. <!-- lt-allow: D3 -->" + NL],
}


def main():
    bad = []
    if lt.check_skeleton(SK) or lt.check_doc(DOC, SK):
        bad.append("the baseline example does not pass")
    for rule, mut in SKELETON_MUTATIONS.items():
        hit = {r for r, _ in lt.check_skeleton(sk(mut))}
        if rule not in hit:
            bad.append(f"{rule}: did not fire on its mutation (fired: {sorted(hit)})")
    for rule, muts in DOC_MUTATIONS.items():
        for i, mut in enumerate(muts):
            hit = {r for r, _ in lt.check_doc(mut(DOC), SK)}
            if rule not in hit:
                bad.append(f"{rule}[{i}]: did not fire on its mutation (fired: {sorted(hit)})")
    # a waiver with a reason silences that line only
    if any(r == "D3" for r, _ in lt.check_doc(DOC + NL + "Adjust as needed. <!-- lt-allow: D3 quoting the customer -->" + NL, SK)):
        bad.append("a waiver with a reason did not work")
    # F1: a finding survives only with a real quote, a rule and a reason
    kept, dropped = lt.check_findings([
        {"rule": "overlap", "quote": "There are 800 subscribers", "why": "same fact in two groups"},
        {"rule": "overlap", "quote": "this sentence is not in the document at all", "why": "x"},
        {"rule": "gap", "quote": "One person writes every issue", "why": ""}], DOC)
    if len(kept) != 1 or len(dropped) != 2:
        bad.append("F1: a finding without proof survived")
    # G1: no stamp fails, a stamp passes, any later edit invalidates it
    with tempfile.TemporaryDirectory() as t:
        t = Path(t)
        (t / "n.md").write_text(DOC, encoding="utf-8")
        (t / "n.logic.json").write_text(json.dumps(SK, ensure_ascii=False), encoding="utf-8")
        if lt.main(["verify", str(t / "n.md")]) != 1:
            bad.append("G1: passed without a stamp")
        if lt.main(["stamp", str(t / "n.md")]) != 0 or lt.main(["verify", str(t / "n.md")]) != 0:
            bad.append("G1: stamping failed")
        (t / "n.md").write_text(DOC + NL + "One more sentence." + NL, encoding="utf-8")
        if lt.main(["verify", str(t / "n.md")]) != 1:
            bad.append("G1: the stamp survived an edit")
    engine_proven, engine_bad = test_engine.run()   # S13, T1, O1, F2 fire only through the engine's stages
    bad += engine_bad
    proven = set(SKELETON_MUTATIONS) | set(DOC_MUTATIONS) | {"F1", "G1"} | engine_proven
    for rule in lt.RULES:
        if rule not in proven:
            bad.append(f"{rule}: no test proves it fires")
    print(f"rules={len(lt.RULES)} proven={len(proven & set(lt.RULES))} failures={len(bad)}")
    for b in bad:
        print(" -", b)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
