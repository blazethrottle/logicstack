# logicstack

에이전트가 글을 쓰기 전에 생각의 구조부터 세우게 하는 스킬 묶음이다. 구조가 빠지면 관문이 작업을 통과시키지 않는다.

[English](README.md)

에이전트가 쓴 문서는 매끄럽지만 결론이 뒤에 있고, 기준 없이 추천하고, 자기 작업 과정을 늘어놓는다. "논리적으로 써라"는 조언이고, 조언은 건너뛸 수 있다. logicstack은 그 조언을 검사로 바꾼다.

- 에이전트는 글보다 먼저 **뼈대 파일**을 쓴다. 질문, 결론, 근거 묶음, 그리고 선택이라면 선택지 × 기준 표 전체가 들어간다. 빈칸이 있으면 스크립트가 거부한다.
- 문서를 뼈대와 대조한다. 결론이 앞에 있는가, 묶음마다 제목이 있는가, 변화에 숫자가 있는가, 모호한 조건이나 과정 나열이 없는가.
- 글을 쓰지 않은 **독립 에이전트**가 논리를 깨 보려고 시도한다. 지적은 문서 속 문장을 정확히 인용해야 살아남는다.
- 모두 통과하면 그 글에 **도장**을 찍는다. 글을 고치면 도장은 무효가 된다.
- Claude Code에서는 **훅**이 저장할 때마다 검사를 돌리고, 도장 없는 산출물이 있으면 에이전트가 작업을 끝내지 못하게 한 번 멈춰 세운다.

## 설치

Claude Code:

```text
/plugin marketplace add blazethrottle/logicstack
/plugin install logicstack@logicstack
```

설치하지 않고 써 보려면 `claude --plugin-dir <logicstack 폴더>`.

Cursor, Grok Bot 등 다른 환경은 `skills/` 와 `agents/` 를 그 환경이 읽는 폴더에 복사하거나 연결한다. [docs/harness.md](docs/harness.md) 참고. Claude Code 밖에는 훅이 없으므로, 스킬이 에이전트에게 마지막 관문을 직접 돌리라고 지시한다.

Python 3.9 이상이 `python` 으로 실행되어야 한다. 추가 패키지는 없다.

## 사용

`/logicstack:logic-mode` 뒤에 할 일을 적거나, 그냥 보고서 · 추천 · 분석을 요청한다. 안내 스킬이 필요한 스킬을 고른다.

알 수 있는 것: 생각을 다듬는 스킬 다섯, 산출물 형식 스킬 넷, 규칙을 관리하는 스킬 하나, 그리고 안내 스킬이다.

| 스킬 | 하는 일 |
|---|---|
| `logic-mode` | 안내. 질문을 정하고 아래 스킬을 골라 관문까지 데려간다 |
| `frame-the-question` | 요청을 "답할 질문"과 "읽는 사람에게 바라는 반응"으로 바꾼다 |
| `split-and-group` | 전체를 겹침 · 빠짐 · 섞임 없이 나누거나, 흩어진 자료를 그렇게 묶는다 |
| `so-what-check` | 자료에서 결론을 뽑고, 그 자료만으로 결론이 증명되는지 거꾸로 검사한다 |
| `set-criteria` | 기준이 주어지지 않았을 때 기준을 세우고 모든 선택지를 평가한다 |
| `logic-gate` | 뼈대 검사, 문서 검사, 독립 검토, 도장 |
| `write-report` | 현황, 결과, 요약 보고 |
| `decision-request` | 선택이나 승인을 요청하는 글 |
| `market-analysis` | 시장, 경쟁사, 사업 상황 분석 |
| `slide-storyline` | 슬라이드를 그리기 전에 제목만으로 논지를 세운다 |
| `encode-the-lesson` | 같은 지적을 두 번 받으면 조언이 아니라 실패하는 검사로 만든다 |

## 관문

```text
python tools/lt_check.py skeleton report.logic.json     # 1. 생각이 빠짐없이 짜였나
python tools/lt_check.py doc report.md                  # 2. 문서가 뼈대를 따르나
python tools/lt_check.py findings report.findings.json --doc report.md   # 3. 검토 지적 중 진짜는
python tools/lt_check.py stamp report.md --findings report.findings.json # 4. 통과 기록
python tools/lt_check.py verify report.md               # 5. 도장이 아직 유효한가
```

규칙 목록은 코드에서 생성한 [RULES.md](RULES.md), 절차는 [docs/PROCESS.md](docs/PROCESS.md), 예시는 [examples/](examples/) 에 있다. 검사 메시지와 스킬 본문은 영어다. 한국어 문서도 검사한다(낱말 목록에 한국어 포함).

## 무엇을 강제하고 무엇을 못 하나

알 수 있는 것: 위에 있는 층일수록 건너뛰기 어렵다.

| 층 | 강제 수단 | 잡는 것 |
|---|---|---|
| 구조 | 뼈대 파일이 있어야 한다 | 질문 · 결론 없이 쓰기 시작하는 것 |
| 형식 | `lt_check skeleton` | 질문과 안 맞는 결론, 선택지 하나뿐인 "선택", 기준 없는 판단, 위험 누락 |
| 문서 검사 | `lt_check doc` | 뒤에 숨은 결론, 모호한 조건, 숫자 없는 변화, 과정 나열, 긴 목록 |
| 검토 | `logic-adversary` + `lt_check findings` | 겹침, 빠짐, 비약, 자료보다 앞서 나간 주장 |
| 관문 | 도장, 훅, CI | 초안을 완료라고 보고하는 것 |

한계

- 뼈대 없이 쓴 문서는 훅이 보지 못한다. 스킬이 뼈대를 요구하고, 저장소에서는 `lt_check verify` 를 커밋 전 검사나 CI에 걸어 요구할 수 있다.
- 겹침과 비약은 뜻을 이해해야 잡으므로 검토 에이전트에 의존한다. 이 층은 100%가 아니다.
- 실제 문서 적용 사례가 아직 적다. 잘못 막으면 그 줄에 이유와 함께 예외 표시를 하고 이슈로 알려 주기 바란다.

## 규칙은 증명되거나, 없거나

모든 규칙에는 "통과하는 예시를 그 규칙이 금지하는 방식으로 망가뜨렸을 때 규칙이 걸리는지" 확인하는 시험이 있다. 그런 시험이 없는 규칙이 있으면 시험 전체가 실패한다.

```text
python tests/test_rules.py
```

## 출처

강제 방식은 Lauren Tan의 [pstack](https://github.com/cursor/plugins/tree/main/pstack) 에서 배웠다. 실수는 가장 높은 층에서 막는다, 검사마다 실제 실수에서 실패함을 증명한다, 증명된 지적만 남긴다. pstack은 이를 코드에, logicstack은 문서에 적용한다. pstack의 글이나 코드는 들어 있지 않다.

사고 방법(결론 먼저, 겹치지 않는 묶음, "그래서 / 왜", 명시된 기준)은 구조적 글쓰기에서 오래 쓰여 온 관행이다. 이 저장소의 스킬 본문과 예시는 모두 새로 쓴 것이다.

## 라이선스

MIT
