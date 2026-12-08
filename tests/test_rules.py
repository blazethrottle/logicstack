#!/usr/bin/env python3
"""Every rule must be proven to fire: one mutation of the passing example per rule.

A rule in RULES with no mutation here fails the run. That is the structural guarantee that a rule
cannot be added as text alone. Run: python tests/test_rules.py
"""
import copy
import json
import re
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT / "tests"))
import lt_check as lt  # noqa: E402
import test_engine  # noqa: E402

SK = json.loads((ROOT / "tests/fixtures/newsletter.logic.json").read_text(encoding="utf-8"))
SK.pop("stamp", None)
DOC = (ROOT / "tests/fixtures/newsletter.md").read_text(encoding="utf-8")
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
# Report-style Korean claims a change in polite, connective, adnominal and nominal forms, not only in the past tense.
KO_CHANGE = ["매출이 증가합니다.", "비용이 감소합니다.", "증가한 매출이 이어진다.", "매출이 증가하고 있다.",
             "응답 시간이 개선되어 만족도가 올랐다.", "응답 시간이 개선되어 만족도가 높다.", "이익이 증가함.", "비용이 감소해 여유가 생겼다.", "처리 속도가 향상됩니다.",
             "매출 증가세가 이어진다.", "개선된 흐름이 보인다.", "시장이 확대됐다.", "오픈율이 떨어졌다.", "가격이 올랐다.",
             "참석 가능한 날이 줄고 있다.", "비용을 절감했다.", "처리 시간이 단축되었다.", "응답 시간이 개선됩니다.",
             # the passive nominal ending of a report line
             "운영 비용 절감됨.", "처리 시간 단축됨.", "응답 품질 개선됨.", "처리 속도 향상됨.", "신규 가입 증가됨."]
DOC_MUTATIONS = {
    "D1": [lambda d: d.replace(CONCLUSION_LINE, "") + NL + "Conclusion: Start with a newsletter every two weeks." + NL],
    "D2": [lambda d: d.replace("## How to run it", "## Next")],
    "D3": [lambda d: d + NL + "Switch to weekly as needed." + NL,
           lambda d: d + NL + "상황에 따라 매주로 바꾼다." + NL],
    "D4": [lambda d: d + NL + "The open rate improved a lot." + NL,
           lambda d: d + NL + "오픈율이 크게 개선됐다." + NL,
           lambda d: d + NL + "구독자가 늘었다." + NL,
           lambda d: d + NL + "Retention improved in Q3." + NL,                  # a quarter, a version or a year is not an amount
           lambda d: d + NL + "Engagement increased after the v2 template." + NL,
           lambda d: d + NL + "The open rate dropped after the redesign." + NL,
           lambda d: d + NL + "Pages load faster." + NL,
           lambda d: d + NL + "The open rate improved" + NL + "after the redesign." + NL,    # a hard-wrapped sentence is one sentence
           *[lambda d, s=s: d + NL + s + NL for s in KO_CHANGE]],
    "D5": [lambda d: d + NL + "First, I read the data." + NL * 2 + "Then, I built the table." + NL * 2 + "Finally, I picked one." + NL,
           lambda d: d + NL + "First I read the data." + NL * 2 + "Then I built the table." + NL * 2 + "Next I picked one." + NL,
           lambda d: d + NL + "먼저 자료를 봤다." + NL * 2 + "그다음 표를 만들었다." + NL * 2 + "마지막으로 결론을 냈다." + NL],
    "D6": [lambda d: d.replace(TAKEAWAY_LINE, "")],
    "D7": [lambda d: d + NL + "".join(f"- item {i}" + NL for i in range(7))],
    "D8": [lambda d: d + NL + "There are four reasons." + NL * 2 + "- one" + NL + "- two" + NL,      # a plan once said three and listed five
           lambda d: d + NL + "There are three reasons:" + NL * 2 + "- one" + NL + "- two" + NL,
           lambda d: d + NL + "이유는 네 가지다." + NL * 2 + "- 하나" + NL + "- 둘" + NL],
    "W1": [lambda d: d + NL + "Adjust as needed. <!-- lt-allow: D3 -->" + NL],
}
# Correct writing that a rule once blocked by matching part of a word. Each text, appended to the passing example, must not
# fire that rule. A rule that blocks correct writing is fixed, not waived again and again.
MUST_PASS = {
    "D3": ["고객 정보를 메일 본문에 넣는 것은 부적절한 처리다.",
           "법인카드 최대한도는 월 300만 원이다.",
           "Revenue rose to 5 percent. <!-- lt-allow: D8 count as appropriate here -->"],     # the waiver's reason is not prose
    "D4": ["개선안은 다음 주 월요일 회의에서 공유한다.",
           "판단 기준은 월 구독자 증가율이다.",
           "비용 절감 방안은 재무팀이 검토한다.",
           "가장 큰 위험은 오픈율 하락이다.",
           "구독자가 두 배로 늘었다.",
           "We dropped the podcast idea because nobody owns it.",
           "The editor needs a faster review step before each issue.",
           "The open rate improved" + NL + "from 31% to 38% after the redesign.",
           "The open rate improved" + NL + "after the redesign. <!-- lt-allow: D4 the export lost the numbers -->",
           # a goal, a condition or an action still to come is not a claim that something moved
           "다음 분기에는 온보딩을 개선해야 한다.", "응답 시간을 개선하기 위해 담당자를 둔다.", "비용을 절감하고자 공급처를 바꾼다.",
           "구독자가 증가하면 발송 도구를 바꾼다.", "처리 속도가 개선되어야 한다.", "개선할 점은 회의에서 정한다.",
           "이번 분기에 배송 시간을 단축합니다.",
           # a change word followed by a separate word that only starts like an ending
           "비용 절감 한계는 재무팀이 정한다.", "개선 해법은 다음 회의에서 정한다.", "품질 개선 함께 검토한다.",
           "매출 감소 세부 원인은 재무팀이 본다.", "가격 하락 위험은 낮다."],
    "D5": ["- 우선순위 1: 담당자 확정" + NL + "- 우선순위 2: 일정표 공유" + NL + "- 우선순위 3: 발송 도구 교체",
           "First issue goes out on 6 May." + NL * 2 + "Next issue covers pricing." + NL * 2 + "Then it moves to every two weeks."],
    "D8": ["The shorter trial cost about 11 points of import completion and the release a further 20." + NL * 2 + "- one" + NL + "- two",
           "Takeaway: the importer fix leads on all three criteria." + NL * 2
           + "| option | speed | cost | risk |" + NL + "|---|---|---|---|" + NL + "".join(f"| o{i} | a | b | c |" + NL for i in range(4)),
           "1. Slide title" + NL + "   - Evidence: the three options with their monthly cost." + NL + "   - Source: finance sheet",
           "세 후보 모두 가지고 있는 약점이 있다." + NL * 2 + "- 인력" + NL + "- 예산" + NL + "- 일정",
           "We wait for two reasons: the budget and the editor." + NL * 2 + "Topics for the first issues:" + NL * 2
           + "- pricing" + NL + "- hiring" + NL + "- tools"],
}


PROPOSAL = json.loads((ROOT / "tests/fixtures/proposal.logic.json").read_text(encoding="utf-8"))
PROPOSAL_DOC = (ROOT / "tests/fixtures/proposal.md").read_text(encoding="utf-8")
# What the engine makes the hidden list carry: the person's hidden answer (the first two sentences) and the goal input.
HIDE = [("person's hidden answer", PROPOSAL["hidden"][0] + " " + PROPOSAL["hidden"][1]), ("goal input", PROPOSAL["hidden"][2])]


def ext(mut):
    s = copy.deepcopy(PROPOSAL)
    mut(s)
    return s


def extra_slide(s, source="new", **added):
    """A sixth slide, a track record the source deck did not have. source is what it declares in from; added, when given,
    is an approval the writer declared in the skeleton, which the engine no longer reads."""
    slide = {"point": "지난 2년 동안 매장 12곳에 설치한 실적이 우리를 믿을 근거다", "proves": "우리가 주는 것",
             "evidence": "매장 12곳 목록", "source": "모라잎 설치 기록", "shown": {"headline": "매장 12곳 실적", "body": []}}
    if source is not None:
        slide["from"] = source
    s["slides"].append(slide)
    if added:
        s["added"] = [added]


# External deck rules: each mutation of the corrected fixture must fire its rule, and each text must pass.
EXTERNAL_FAIL = {
    "E2": [lambda s: s.pop("exposure"),
           lambda s: s["slides"][0].update(title=s["slides"][0].pop("point")),          # a title is taken for on-slide text
           lambda s: s["slides"][1]["shown"].pop("headline"),
           lambda s: s["slides"][1].pop("shown"),
           lambda s: s["slides"][1]["shown"].update(body=[""]),
           lambda s: s["hidden"].pop(2),                                                 # the goal is not in the hidden list
           lambda s: s.update(hidden=[]),
           lambda s: s["hidden"].insert(0, s["hidden"].pop(1))],                         # the person's answer, reordered
    "E7": [lambda s: s.pop("source_slides"),
           lambda s: s.update(source_slides="5 slides"),
           lambda s: s.update(source_slides=0),
           lambda s: extra_slide(s),                                                     # fault 4: marked new, and no card approved it
           lambda s: extra_slide(s, source=None),                                        # fault 4: it says nothing about where it comes from
           lambda s: extra_slide(s, source=[3], slide=6, approved_by="user", why="the person asked for it on 1 December"),
           lambda s: extra_slide(s, slide=6, approved_by="user", why="the person asked for it on 1 December"),  # a writer's approval
           lambda s: s["slides"][1].update({"from": [6]}),                                 # a page beyond the source deck
           lambda s: s["slides"][1].update({"from": []}),
           lambda s: s["slides"][1].update({"from": "신규"}),
           lambda s: s["slides"][1].update({"from": [1.5]}),
           lambda s: s["slides"][1].pop("from"),
           lambda s: s.update(added="the person said yes on 1 December")],               # any added the writer wrote, whatever its shape
    "L1": [lambda s: s["slides"][1].update(point="문제 현황")],
    "L2": [lambda s: s["slides"][1].pop("source")],                                      # the 30% is shown, so it needs its source
}
EXTERNAL_PASS = {
    "E2": [lambda s: s.update(hidden=[HIDE[0][1], HIDE[1][1]])],                         # the answer kept as one sentence
    "E7": [lambda s: s["slides"][1].update({"from": [2, 3]}),                            # two pages of the source deck in one slide
           lambda s: (extra_slide(s, source=None), s.update(source_slides=None),         # the material names no source deck:
                      [x.pop("from", None) for x in s["slides"]])],                      # nothing is compared
}


LIMITS = json.loads((ROOT / "specs/slides/spec.json").read_text(encoding="utf-8"))["shown_limits"]
FAULTS = json.loads((ROOT / "tests/fixtures/proposal-faults.logic.json").read_text(encoding="utf-8"))
FAULTS_DOC = (ROOT / "tests/fixtures/proposal-faults.md").read_text(encoding="utf-8")


def slide2(headline="물 없이 자라는 허브", body=(), hidden=None, names=None, footer=None, table=None, audience=None):
    """The corrected fixture with slide 2 showing other words, and optionally a table, another hidden list, names, footer
    or purpose for part (audience)."""
    def mut(s):
        if audience is not None:
            s["purpose"]["for"] = audience
        s["slides"][1]["shown"] = {"headline": headline, "body": list(body)}
        if table is not None:
            s["slides"][1]["shown"]["table"] = table
        if hidden is not None:
            s["hidden"] = hidden
        if names is not None:
            s["names"] = names
        if footer is not None:
            s["footer"] = footer
    return mut


KO_GOAL = "벨로아 호텔 식음료 총괄과 한 번 더 미팅을 잡는다"
EN_GOAL = "Get Veloa Hotel to try the Morayip herb wall in one restaurant"
SHOWN_FAIL = {
    "E3": [slide2("주방 바로 옆에서 매일 아침 자라는 신선한 허브 정원을 직접 만나는 첫 번째 제안"),        # 32 characters without spaces
           slide2("Fresh herbs grow every morning right beside your kitchen in one small wall garden")],  # 13 words
    "E4": [slide2(h) for h in ("제안드립니다", "함께합니다.", "감사합니다!", "확인해 주십시오", "연락 주세요", "같이 해요", "준비했어요",
                                "저희 팀이에요", "좋아요", "할까요?", "그렇죠", "함께 갑시다", "요청드립니다…", "가능합니까?", "곧 연락드릴게요",
                                "검토해 주시면 됩니다)", "새 메뉴예요.")]
          + [slide2(body=["주 1회 방문합니다"]), slide2(footer="모라잎이 함께합니다"), slide2(table=[["관리", "주 1회 방문합니다"]])]
          # R-6: a polite form before a connective or more text, and one hidden by an invisible character
          + [slide2(h) for h in ("좋습니다만 가격은 미정", "준비했습니다만", "가능합니다만, 일정은 협의", "제안합니다. 함께 가자",
                                 "제안드립니" + chr(0x200B) + "다", "함께합" + chr(0x200D) + "니다", "확인해 주세" + chr(0xFEFF) + "요")]
          + [slide2("다해요 허브 정원", names=["벨로아 호텔"])]                                           # not a name: still a polite ending
          # F-4: the -ㅂ니다 family still fires where its plain form (아니다) must not
          + [slide2(h) for h in ("문제는 가격이 아닙니다", "가격이 아닙니다만, 일정은 협의")],
    "E5": [slide2(body=["바질", "민트", "타임", "로즈마리", "세이지"]),                                    # five body lines
           slide2(body=["허브 정원 " * 29]),                                                              # 124 characters with Hangul
           slide2("Herbs beside the kitchen", body=["fresh basil mint and thyme picked every single morning by the cooks themselves"] * 3),
           slide2(table=[["허브 정원 허브 정원", "허브 정원 허브 정원 허브 정원"]] * 6)],                    # the cells count toward the characters
    "E6": [slide2("오늘 한 번 더 미팅을 요청", hidden=[KO_GOAL]),                                        # fault 1: the ask on the cover
           slide2("A proposal to build kitchen herb gardens with your restaurants, and today we ask for one more meeting",
                  hidden=["Get one more meeting with their head of food and drink"]),
           slide2("Licensing our growing software", hidden=["Our real aim is to license our growing software to hotel chains next year"]),
           slide2("Ready for Series A", hidden=["x y z", {"literal": "Series A"}]),
           slide2(body=["레퍼런스 매장 확보"]),                                                            # fault 5: the plan in plain words
           slide2(table=[["다음", "레퍼런스 매장 확보"]]),                                                   # the same words in a table cell
           slide2("벨로아 호텔 × 모라잎", hidden=[KO_GOAL], names=[], audience="첫 제안을 들고 가는 대표"),     # without names, a name pair counts
           # R-5: spaces removed and particles stripped from one-syllable stems; a run of 2+ content words and 4+ syllables
           slide2("한 번을 요청", hidden=["식음료 총괄에게 미팅을 한 번 요청한다"]),
           slide2("공동판매 제안", hidden=["나중에 공동 판매를 제안한다"]),                                  # joined on the slide
           slide2("공동 판매 시작", hidden=["나중에 공동판매를 시작한다"]),                                  # split on the slide
           slide2(body=["레퍼런스매장 확보"]),
           slide2("다음 단계: 구독 서비스", hidden=["다음 단계로 재배 관리 구독 서비스를 판다"]),             # a label does not shield the rest
           slide2("AI 구독", hidden=["나중에 AI 구독 서비스를 판다"]),                                     # a pair with a Latin word
           slide2("투자 50억", hidden=["다음 투자 50억을 유치한다"]),                                      # a pair with a number
           slide2(body=["레퍼런스 매" + chr(0x200B) + "장 확보"]), slide2("Ready for Seri" + chr(0x200C) + "es A", hidden=["x y z", {"literal": "Series A"}]),  # invisible characters
           slide2("The Morayip herb wall for Veloa Hotel", hidden=[EN_GOAL], names=[]),
           slide2("Veloa Hotel, one restaurant", hidden=[EN_GOAL], names=["Veloa Hotel"]),                # names do not hide the ask
           slide2(footer="시리즈 A 준비 중")],
}
SHOWN_PASS = {
    "E3": [slide2("주방 바로 옆에서 매일 아침 자라는 신선한 허브 정원을 만나는 첫 번째 제안"),             # exactly 30
           slide2("Fresh herbs grow every morning right beside your kitchen in one wall")],              # exactly 12 words
    "E4": [slide2(h) for h in ("주방 옆 허브 정원", "필요한 것만", "중요한 이유", "수요 증가", "주요 고객", "개요", "다음 메뉴에 올릴 허브는?",
                                "향 30% 감소", "한국 가요 차트", "고요한 주방", "매일 아침 수확", "Thank you for your time")]
          + [slide2("다해요 허브 정원", names=["벨로아 호텔", "모라잎", "다해요"]),                       # R-6: a name the audience sees
             slide2("카페 어서오세요 × 모라잎", names=["카페 어서오세요", "모라잎"])]
          # F-4: a plain ending and the connective -니까 are what a good deck uses; only -ㅂ니다 and -ㅂ니까 are written polite
          + [slide2(h) for h in ("문제는 가격이 아니다", "팬이 원하니까, 지금", "바쁘니까 짧게", "아니다")],
    "E5": [slide2(body=["바질", "민트", "타임", "로즈마리"]),
           slide2(body=["바질", "민트"], table=[["허브", "향"], ["바질", "강함"], ["민트", "보통"], ["타임", "약함"], ["세이지", "보통"]])],  # rows are not body lines
    "E6": [slide2("벨로아 호텔 × 모라잎", hidden=[KO_GOAL], names=["벨로아 호텔", "모라잎"]),             # the names the audience sees
           slide2("The Morayip herb wall for Veloa Hotel", hidden=[EN_GOAL], names=["Veloa Hotel", "Morayip herb wall"]),
           slide2("다음 메뉴에 올릴 허브는?", hidden=[KO_GOAL]), slide2("Our sound, your stage", hidden=["our real aim is to license our sound engine"]),
           # R-5: what must still pass with the looser Korean comparison
           slide2("다음 단계", hidden=["상대가 다음 단계를 먼저 묻게 만든다"]),                                  # a section label on its own
           slide2("Next steps", hidden=["Agree the next steps for a paid trial"]),
           slide2("한 번", hidden=[KO_GOAL]),                                                             # two syllables: below the floor
           slide2("식음료 총괄", hidden=[KO_GOAL]),                                                        # words of the purpose's for part
           slide2("벨로아 호텔 × 모라잎", hidden=[KO_GOAL], names=[]),                                    # the same, through for
           slide2("가을 메뉴", hidden=["가을에 구독 서비스를 판다"]),                                     # 가을 is not 가 + 을
           slide2("매일 아침 수확", body=["사과 한 상자"], hidden=["사람들이 사는 곳에 매장을 연다"])],
}
# The five faults the owner named, each with the rule and the slide that must catch it in the fault fixture.
FIVE_FAULTS = {"1: the cover is one long polite sentence that states the ask": [("E3", "Slide 1:"), ("E4", "Slide 1:"), ("E6", "Slide 1:")],
               "2: the slides explain at length": [("E5", "Slide 2 ")],
               "3: written polite endings": [("E4", "Slide 3:"), ("E4", "Slide 6:")],
               "4: a track-record slide added to the source deck without the person's say": [("E7", "Slide 5 is marked new")],
               "5: the presenter's plan in plain text": [("E6", "Slide 4:")]}


def external_rules() -> tuple[set, list]:
    proven, bad = set(), []
    checks = {"E2": lambda s: lt.check_layers(s, HIDE), "E7": lt.check_added, "L1": lambda s: lt.check_slides(s, True),
              "L2": lambda s: lt.check_slides(s, True), **{r: (lambda s: lt.check_shown(s, LIMITS)) for r in ("E3", "E4", "E5", "E6")}}
    EXTERNAL_FAIL.update(SHOWN_FAIL)
    EXTERNAL_PASS.update(SHOWN_PASS)
    found = lt.check_shown(FAULTS, LIMITS) + lt.check_added(FAULTS)
    for fault, needs in FIVE_FAULTS.items():
        for rule, where in needs:
            if not any(r == rule and where in m for r, m in found):
                bad.append(f"fault {fault}: {rule} did not catch it ({where.strip(':')}) in tests/fixtures/proposal-faults.logic.json")
    base = {r for check in checks.values() for r, _ in check(PROPOSAL)}
    if base or lt.check_skeleton(PROPOSAL) or lt.check_doc(PROPOSAL_DOC, PROPOSAL) or lt.check_storyline(PROPOSAL_DOC, PROPOSAL, True):
        bad.append(f"the corrected external fixture does not pass: {sorted(base)}")
    for rule, muts in EXTERNAL_FAIL.items():
        hits = [rule in {r for r, _ in checks[rule](ext(m))} for m in muts]
        if all(hits):
            proven.add(rule)
        bad += [f"{rule}[{i}]: did not fire on its external-deck mutation" for i, h in enumerate(hits) if not h]
    for rule, muts in EXTERNAL_PASS.items():
        for i, m in enumerate(muts):
            hit = [msg for r, msg in checks[rule](ext(m)) if r == rule]
            if hit:
                bad.append(f"{rule} fired on a correct external deck {i}: {hit[0]}")
    # E8: the external storyline is the presenter's, and carries the hidden part apart from what each slide shows
    story = lambda d: {r for r, _ in lt.check_storyline(d, PROPOSAL, True)}
    e8_fail = {"no presenter-only line": PROPOSAL_DOC.replace("> 발표자 전용. ", "> "),
               "a hidden sentence missing": PROPOSAL_DOC.replace("- 나중에 재배 관리 구독 서비스를 판매할 계획이다.\n", ""),
               "a hidden literal missing": PROPOSAL_DOC.replace("어느 장에도 쓰지 않는 문구: 시리즈 A", "어느 장에도 쓰지 않는 문구"),
               "a shown body line missing": PROPOSAL_DOC.replace("   - 매일 아침 수확\n", ""),
               "a point not marked hidden": PROPOSAL_DOC.replace("   - 숨김 논점: 주방 옆 1제곱미터", "   - 논점: 주방 옆 1제곱미터"),
               "a point under the next heading": PROPOSAL_DOC.replace("   - 숨김 논점: 질문 하나로", "\n## 끝\n\n- 숨김 논점: 질문 하나로")}
    e8_pass = {"an English presenter line": PROPOSAL_DOC.replace("> 발표자 전용. ", "> For the presenter only. "),
               "an English hidden mark": PROPOSAL_DOC.replace("   - 숨김 논점: 주방 옆 1제곱미터", "   - Hidden point: 주방 옆 1제곱미터")}
    missed = [k for k, d in e8_fail.items() if "E8" not in story(d)]
    if "E8" not in {r for r, _ in lt.check_storyline(FAULTS_DOC, FAULTS, True)}:
        missed.append("the fault fixture's storyline, which is not marked for the presenter and lists nothing as hidden")
    bad += [f"E8 did not fire on an external storyline with {k}" for k in missed]
    bad += [f"E8 fired on an external storyline with {k}: {lt.check_storyline(d, PROPOSAL, True)}" for k, d in e8_pass.items() if story(d)]
    if not missed:
        proven.add("E8")
    # R-7: a slide may show one table. Its cells are shown text: the deck file may show them, and the storyline lists each row.
    rows = [["수확 직후", "향 100"], ["하루 뒤", "향 70"]]
    tab = ext(lambda s: s["slides"][1]["shown"].update(table=rows))
    tab_doc = PROPOSAL_DOC.replace("   - 주방에 닿을 땐 이미 지친 잎\n", "   - 주방에 닿을 땐 이미 지친 잎\n   - 수확 직후 | 향 100\n   - 하루 뒤 | 향 70\n")
    if lt.check_storyline(tab_doc, tab, True) or not {r for r, _ in lt.check_storyline(PROPOSAL_DOC, tab, True)} & {"E8"}:
        bad.append(f"E8: a storyline must list each table row under its headline: {lt.check_storyline(tab_doc, tab, True)}")
    file_text = [{"part": "p", "texts": [s["shown"]["headline"], *s["shown"]["body"], *[c for r in s["shown"].get("table", []) for c in r]],
                  "notes": []} for s in tab["slides"]]
    if lt.check_deck(file_text, tab):
        bad.append(f"E9: a deck file that shows a slide's stamped table cells failed: {lt.check_deck(file_text, tab)}")
    if lt.check_layers(tab, HIDE) or lt.check_shown(tab, LIMITS) or lt.skeleton_shape(tab):
        bad.append(f"a slide with one table did not pass: {lt.check_layers(tab, HIDE) + lt.check_shown(tab, LIMITS)} {lt.skeleton_shape(tab)}")
    for wrong in ("a | b", ["a", "b"], [["a", 1]], {"rows": []}):
        if not lt.skeleton_shape(ext(lambda s: s["slides"][1]["shown"].update(table=wrong))):
            bad.append(f"a table that is not rows of cells was read: {wrong!r}")
    # L3: the numbered items of an external storyline are the shown headlines, not the hidden points
    points = PROPOSAL_DOC
    for s in PROPOSAL["slides"]:
        points = points.replace(s["shown"]["headline"] + "\n", s["point"] + "\n", 1)
    if "L3" not in {r for r, _ in lt.check_storyline(points, PROPOSAL, True)}:
        bad.append("L3: an external storyline that numbers the hidden points instead of the shown headlines passed")
    return proven, bad


# A two-slide external storyline for the crash walk: the presenter line, then each numbered headline with a line under it.
STORY = "> presenter only" + NL + "1. One writer" + NL + "- 800 words" + NL + "2. x" + NL


def shape_never_crashes():
    """Every field of a skeleton set to every wrong JSON type is either refused by the loader or checked: never a traceback."""
    base = sk(lambda s: s.update(slides=[{"title": "One writer cannot sustain a weekly issue", "proves": "question",
                                          "evidence": "x", "source": "y"},
                                         {"point": "One writer cannot sustain a weekly issue", "proves": "question", "evidence": "x",
                                          "from": [1], "shown": {"headline": "One writer", "body": ["800 words", "weekly"], "table": [["a", "b"]]}}],
                                 method=[{"who": "a", "what": "b", "by": "c"}],
                                 purpose={"why": "w", "for": "f", "achieve": "a", "state": "s"},
                                 exposure="external", hidden=["our real aim", {"literal": "Series A"}], names=["Acme"],
                                 source_slides=1, source_file="source.pptx", added=[{"slide": 2, "approved_by": "user", "why": "asked for it"}],
                                 footer="Acme"))
    spec = {"task": "decision", "question_types": ["which"], "responses": ["decide"], "form": "explain"}
    wrong = [None, 42, 1.5, True, "x", "", [], {}, ["x"], [{}], [None], {"a": 1}, [["x"]]]

    def paths(v, p=()):
        yield p
        children = v.items() if isinstance(v, dict) else enumerate(v) if isinstance(v, list) else ()
        for k, x in children:
            yield from paths(x, p + (k,))

    bad = []
    for p in list(paths(base))[1:]:
        for w in wrong:
            s = copy.deepcopy(base)
            parent = s
            for k in p[:-1]:
                parent = parent[k]
            parent[p[-1]] = copy.deepcopy(w)
            try:
                if lt.skeleton_shape(s) is None:
                    lt.check_skeleton(s), lt.check_doc(DOC, s), lt.check_slides(s), lt.check_storyline(DOC, s), lt.check_task(s, spec)
                    lt.check_purpose(s, base["purpose"])
                    lt.check_slides(s, True), lt.check_storyline(DOC, s, True), lt.check_layers(s, [("goal", "x y")]), lt.check_added(s)
                    lt.check_shown(s, LIMITS)
                    lt.check_presenter_storyline(lt.body_lines(STORY), [1, 3], s)
                    lt.check_deck([{"part": "p", "texts": ["One writer", "Series A"], "notes": ["talk"]}] * 2, s)
            except Exception as e:  # the point of the test: any exception here is the bug
                bad.append(f"skeleton field {list(p)} = {w!r} crashed the checker: {e!r}")
                break
    return bad[:5]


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
    # F4: on a job with a confirmed purpose, a finding that asks to add content quotes the words of the purpose's achieve or
    # state part that cannot be reached without it; naming a part, or quoting why or for, is not enough
    gap = {"rule": "missing", "quote": "There are 800 subscribers", "why": "a complete plan would list the cost of each option"}
    conf = test_engine.PURPOSE
    f4 = {"no purpose part": ([gap], conf, 0), "a part that is not one of the four": ([{**gap, "purpose_part": "completeness"}], conf, 0),
          "the end state only named": ([{**gap, "purpose_part": "state"}], conf, 0),
          "words of the end state": ([{**gap, "purpose_part": "the date of the first issue is on the team calendar"}], conf, 1),
          "words of achieve": ([{**gap, "purpose_part": "a publishing rhythm the editor can keep"}], conf, 1),
          "words of why only": ([{**gap, "purpose_part": "cannot keep a weekly rhythm going"}], conf, 0),
          "words of for only": ([{**gap, "purpose_part": "the 800 subscribers"}], conf, 0),
          "one word of the end state": ([{**gap, "purpose_part": "rhythm"}], conf, 0),
          "words in no part": ([{**gap, "purpose_part": "a complete plan with costs"}], conf, 0),
          "MISSING in capitals": ([{**gap, "rule": "MISSING"}], conf, 0),
          "no confirmed purpose (lt_check alone)": ([gap], None, 1),
          "another rule": ([{"rule": "gap", "quote": "There are 800 subscribers", "why": "the count has no date"}], conf, 1)}
    wrong_f4 = [k for k, (fs, purpose, want) in f4.items() if len(lt.check_findings(fs, DOC, purpose=purpose)[0]) != want]
    bad += [f"F4: a finding with {k} was {'dropped' if f4[k][2] else 'kept'}" for k in wrong_f4]
    f4_proven = {"F4"} if not wrong_f4 else set()
    # a zero-width character inside the quoted sentence does not hide it from the quote check
    ko = "2월 15일까지 가입이 80건 미만이면 200건에 못 미칠 수 있습니다."
    hidden = ko[:12] + chr(0x200B) + ko[12:]
    if not lt.check_findings([{"rule": "gap", "quote": ko, "why": "the threshold has no source"}], DOC + NL + hidden + NL)[0]:
        bad.append("F1: a zero-width space inside the quoted words hid the quote from the check")
    # G1: no stamp fails, a stamp passes, any later edit invalidates it
    with tempfile.TemporaryDirectory() as t:
        t = Path(t)
        (t / "n.md").write_text(DOC, encoding="utf-8")
        (t / "n.logic.json").write_text(json.dumps(SK, ensure_ascii=False), encoding="utf-8")
        if lt.main(["verify", str(t / "n.md")]) != 1:
            bad.append("G1: passed without a stamp")
        if lt.main(["stamp", str(t / "n.md")]) != 0 or lt.main(["verify", str(t / "n.md")]) != 0:
            bad.append("G1: stamping failed")
        stamp = json.loads((t / "n.logic.json").read_text(encoding="utf-8"))["stamp"]
        if stamp.get("engine") is not False or "reviewed" in stamp:
            bad.append(f"G1: a standalone stamp does not mark itself as not an engine stamp, or claims a review: {stamp}")
        (t / "n.md").write_text(DOC + NL + "One more sentence." + NL, encoding="utf-8")
        if lt.main(["verify", str(t / "n.md")]) != 1:
            bad.append("G1: the stamp survived an edit")
        # F1 in a standalone stamp: resolved closes a finding only as a reason in words
        (t / "m.md").write_text(DOC, encoding="utf-8")
        (t / "m.logic.json").write_text(json.dumps(SK, ensure_ascii=False), encoding="utf-8")
        for resolved, closes in ((True, False), (" ", False), ("x", False), ("ok", False), ("n/a", False), ("N/A.", False),
                                 ("수정함", False), ("The count is from this week's export.", True), ("출처를 표 아래에 적었다", True),
                                 ("Superseded", True)):
            (t / "f.json").write_text(json.dumps([{"rule": "gap", "quote": "There are 800 subscribers", "why": "stale",
                                                   "resolved": resolved}]), encoding="utf-8")
            if (test_engine.call("stamp", t / "m.md", "--findings", t / "f.json", main=lt.main)[0] == 0) != closes:
                bad.append(f"F1: resolved={resolved!r} {'did not close' if closes else 'closed'} a finding")
        # a skeleton or findings file of the wrong shape is a refusal that names the file (exit 2), not a traceback
        shapes = {"groups_as_text": {**SK, "groups": ["Where we are", "Criteria"]},
                  "items_as_text": sk(lambda s: s["groups"][0].update(items=["800 subscribers"])),
                  "conclusion_as_text": sk(lambda s: s.update(conclusion="Start every two weeks.")),
                  "question_as_number": sk(lambda s: s["questions"][0].update(text=42)),
                  "because_as_objects": sk(lambda s: s["conclusion"].update(because=[{"id": "q"}])),
                  "title_null": sk(lambda s: s["groups"][0].update(title=None))}
        cases = []
        for name, body in shapes.items():
            (t / f"{name}.logic.json").write_text(json.dumps(body), encoding="utf-8")
            cases += [(["skeleton", t / f"{name}.logic.json"], f"{name}.logic.json"),
                      (["doc", t / "m.md", "--skeleton", t / f"{name}.logic.json"], f"{name}.logic.json")]
        for name, body in (("wrapped", '{"findings": []}'), ("empty_object", "{}"), ("one_finding", '{"rule": "gap"}')):
            (t / f"{name}.json").write_text(body, encoding="utf-8")
            cases.append((["findings", t / f"{name}.json", "--doc", t / "m.md"], f"{name}.json"))
        for argv, name in cases:
            try:
                code, out = test_engine.clean(*argv, main=lt.main)
            except Exception as e:  # the bug this guards against: a traceback where a refusal belongs
                code, out = repr(e), ""
            if code != 2 or name not in out:
                bad.append(f"a malformed input to lt_check {argv[0]} {name} gave exit {code}: {out.strip()[-120:]}")
        bad += shape_never_crashes()
        # a document re-saved with a byte order mark is the same text: same rules, same stamp
        (t / "b.md").write_text(DOC, encoding="utf-8")
        (t / "b.logic.json").write_text(json.dumps(SK, ensure_ascii=False), encoding="utf-8")
        lt.main(["stamp", str(t / "b.md")])
        (t / "b.md").write_bytes(b"\xef\xbb\xbf" + DOC.encode("utf-8"))
        if test_engine.clean("verify", t / "b.md", main=lt.main)[0] != 0:
            bad.append("a byte order mark added to a stamped document voided its stamp")
        if lt.check_doc(lt.read_doc(t / "b.md"), SK) != lt.check_doc(DOC, SK):
            bad.append("a byte order mark changed what the document rules see")
    for rule, texts in MUST_PASS.items():
        for i, text in enumerate(texts):
            hit = [m for r, m in lt.check_doc(DOC + NL + text + NL, SK) if r == rule]
            if hit:
                bad.append(f"{rule} fired on correct text {i}: {hit[0]}")
    # Adding a language as CONTRIBUTING.md says: a number word in NUM and a noun in COUNT_NOUNS are all D8 needs.
    saved = dict(lt.NUM), list(getattr(lt, "COUNT_NOUNS", [])), lt.COUNT
    try:
        lt.NUM["tres"] = 3
        lt.COUNT_NOUNS.append("razones")
        lt.COUNT = lt.count_pattern()
        said = DOC + NL + "Hay tres razones." + NL * 2 + "- a" + NL + "- b" + NL
        if "D8" not in {r for r, _ in lt.check_doc(said, SK)}:
            bad.append("D8: a count in a newly added language did not fire")
    except Exception as e:  # the bug this guards against: a number word COUNT matches but NUM does not know
        bad.append(f"D8: adding a language as documented crashed the check: {e!r}")
    finally:
        lt.NUM.clear(); lt.NUM.update(saved[0]); lt.COUNT_NOUNS = saved[1]; lt.COUNT = saved[2]
    keep = lt.COUNT
    try:
        lt.COUNT = re.compile(r"\b(tres)\s+(?:reasons)\b|(\d+)\s*가지", re.I)
        lt.check_doc(DOC + NL + "Hay tres reasons." + NL * 2 + "- a" + NL + "- b" + NL, SK)
    except Exception as e:
        bad.append(f"D8: a number word missing from NUM crashed the check instead of being skipped: {e!r}")
    finally:
        lt.COUNT = keep
    # an empty box of a frame is recorded as an unknown, with how it could be found
    gap = sk(lambda s: s["groups"][0]["items"].append({"text": "Supplier terms are not known", "kind": "unknown", "find": "call the two distributors"}))
    if lt.check_skeleton(gap):
        bad.append("S8: an unknown item with find did not pass")
    gap["groups"][0]["items"][-1].pop("find")
    if "S8" not in {r for r, _ in lt.check_skeleton(gap)}:
        bad.append("S8: an unknown item without find passed")
    # S14: a plan that says how, with no owner and no date
    plan = sk(lambda s: (s["questions"].append({"text": "How do we start it?", "type": "how"}),
                         s.update(method=[{"who": "the editor", "what": "send the first issue", "by": "6 May"}])))
    if lt.check_skeleton(plan):
        bad.append("S14: a how-question with a full method did not pass")
    plan["method"][0]["who"] = ""
    extra = set()
    if "S14" in {r for r, _ in lt.check_skeleton(plan)}:
        extra.add("S14")
    # L1, L2, L3: a deck planned as slide titles
    titles = ["Should the newsletter go out weekly or every two weeks?", "One writer cannot sustain a weekly issue of 800 words"]
    deck = sk(lambda s: s.update(slides=[
        {"title": titles[0], "proves": "question", "evidence": "the decision and who makes it"},
        {"title": titles[1], "proves": s["groups"][0]["title"], "evidence": "table: hours per issue", "source": "editor's log, April"}]))
    story = "".join(f"{n}. {t}" + NL for n, t in enumerate(titles, 1))
    if lt.check_slides(deck) or lt.check_storyline(story, deck):
        bad.append("L1-L3: a well-formed deck did not pass")
    topic = copy.deepcopy(deck); topic["slides"][1]["title"] = "Workload analysis"       # a topic label, the classic bad slide title
    labels = ["Workload analysis", "Market Size Overview", "Competitive landscape summary", "시장 현황", "Pricing", "Next steps:",
              "시장 개요", "개요", "Delivery speed", "2026년 국내 전기자전거 시장 현황", "가격 문제", "매출 감소"]
    sentences = ["가격이 문제다", "매출이 줄었다", "3분기 매출 20% 감소", "3월까지 가격 정책 검토", "Costs doubled", titles[1],
                 "Customers want a weekly update", "Two causes explain the weak results", "Most agents skip the weekly review",
                 "Legal owns the next steps", "가격 인상이 이탈을 키웠다", "3월까지 가격 정책 검토"]
    l1 = lambda title: "L1" in {r for r, _ in lt.check_slides(sk(lambda s: s.update(slides=[dict(deck["slides"][1], title=title)])))}
    if "L1" in {r for r, _ in lt.check_slides(topic)} and all(l1(t) for t in labels):
        extra.add("L1")
    else:
        bad.append(f"L1 passed a topic label: {[t for t in labels if not l1(t)]}")
    bad += [f"L1 fired on a slide title that states its point: {t!r}" for t in sentences if l1(t)]
    unsourced = copy.deepcopy(deck); unsourced["slides"][1].pop("source")
    if "L2" in {r for r, _ in lt.check_slides(unsourced)}:
        extra.add("L2")
    if "L3" in {r for r, _ in lt.check_storyline(f"1. {titles[1]}" + NL + f"2. {titles[0]}" + NL, deck)}:
        extra.add("L3")
    external_proven, external_bad = external_rules()
    bad += external_bad
    engine_proven, engine_bad = test_engine.run()   # S13, S15, T1, O1, O2, F2 fire only through the engine's stages
    bad += engine_bad
    proven = set(SKELETON_MUTATIONS) | set(DOC_MUTATIONS) | {"F1", "G1"} | extra | engine_proven | f4_proven
    # L1 and L2 are already proven on internal decks; the external cases above must pass too, but prove nothing new.
    proven |= external_proven - {"L1", "L2"}
    for rule in lt.RULES:
        if rule not in proven:
            bad.append(f"{rule}: no test proves it fires")
    print(f"rules={len(lt.RULES)} proven={len(proven & set(lt.RULES))} failures={len(bad)}")
    for b in bad:
        print(" -", b)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
