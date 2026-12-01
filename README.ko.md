# logicstack

에이전트가 비즈니스 문서를 쓰기 전에 생각의 구조부터 세우게 하는 엔진과 스킬 묶음이다. 구조가 빠지면 다음 단계로 넘어가지 못한다.

[English](README.md)

에이전트가 쓴 문서는 매끄럽지만 결론이 뒤에 있고, 기준 없이 추천하고, 자기 작업 과정을 늘어놓는다. "논리적으로 써라"는 조언이고, 조언은 건너뛸 수 있다. logicstack은 절차를 프로그램에 넣는다.

- 비즈니스 산출물 종류마다 **업무**가 하나씩 있다. 보고서, 결정 요청, 전략, 실행 계획, 시장 분석, 리서치, 슬라이드 구성이다. 업무 하나는 작은 명세 파일 하나다.
- **엔진**이 문서마다 작업을 열고 단계를 파일에 기록한다. 단계는 입력(`intake`), 뼈대(`skeleton`), 초안(`draft`), 검토(`review`), 도장(`stamped`)이다. 앞 단계를 통과하지 않은 명령은 거부한다.
- 엔진은 먼저 그 일에 필요한 입력을 나열한다. 에이전트는 대화와 문서에서 채울 수 있는 것을 채우고, 남은 것만 사람에게 묻는다.
- 에이전트는 글보다 먼저 **뼈대 파일**을 쓴다. 질문, 결론, 근거 묶음, 그리고 선택이라면 선택지 × 기준 표 전체가 들어간다. 빈칸이 있으면 스크립트가 거부한다.
- 문서를 뼈대와 대조한다. 결론이 앞에 있는가, 묶음마다 제목이 있는가, 변화에 숫자가 있는가, 모호한 조건이나 과정 나열이 없는가.
- 글을 쓰지 않은 **독립 에이전트**가 논리를 깨 보려고 시도한다. 지적은 문서 속 문장을 정확히 인용해야 살아남는다.
- 모두 통과하면 바로 그 문서와 뼈대에 **도장**을 찍는다. 도장에는 검토가 최종 본문을 읽었는지도 기록된다. 도장의 해시는 본문과 도장이 내세우는 모든 항목을 덮는다. 문서, 뼈대, 도장 중 하나라도 고치면 도장은 무효가 된다.
- Claude Code에서는 **훅**이 네 가지를 한다. 세션을 시작할 때 엔진을 안내하고, 작업 없이 산출물 폴더에 쓰는 것을 거부하고, 저장할 때마다 검사를 돌리고, 도장 없는 작업이나 산출물 폴더의 도장 없는 파일이 있으면 에이전트가 끝내지 못하게 한 번 멈춰 세운다.

## 설치

Claude Code:

```text
/plugin marketplace add blazethrottle/logicstack
/plugin install logicstack@logicstack
```

설치하지 않고 써 보려면 `claude --plugin-dir <logicstack 폴더>`.

Cursor 등 다른 환경은 logicstack 폴더 전체를 한곳에 두고, 그 안의 `skills/` 를 그 환경이 읽는 폴더에 연결한다. 스킬마다 두 단계 위 폴더의 `tools/` 에서 엔진을 실행하고 `specs/` 를 읽으므로, 폴더 밖으로 옮긴 스킬은 이것들을 찾지 못한다. [docs/harness.md](docs/harness.md) 참고. Claude Code 밖에는 훅이 없다. 그래도 순서는 훅이 아니라 엔진이 갖고 있으므로, 순서를 건너뛴 명령은 거기서도 거부된다.

Python 3.9 이상이 `python3`, `python`, `py -3` 중 하나로 실행되어야 한다. 추가 패키지는 없다. Windows에서는 Claude Code 훅이 Git Bash로 돌아가므로 Git for Windows를 설치한다.

## 사용

보고서, 추천, 계획, 분석을 그냥 요청한다. 플러그인이 설치돼 있으면 세션이 작업을 여는 법을 이미 안다. 직접 시작하려면 `/logicstack:logic-mode` 나 업무 스킬 이름을 쓴다.

알 수 있는 것: 업무 스킬 일곱 개는 자동으로도, 이름으로도 시작한다. 생각 스킬은 엔진의 안내나 이름으로만 불린다.

| 스킬 | 업무 | 쓰는 곳 |
|---|---|---|
| `write-report` | `report` | 현황, 결과, 한 일의 요약 |
| `decision-request` | `decision` | 선택이나 승인을 요청하는 글 |
| `strategy` | `strategy` | 방향, 우선순위, 그만둘 것 |
| `work-plan` | `plan` | 누가 무엇을 언제까지 |
| `market-analysis` | `market-analysis` | 시장, 경쟁사, 사업 상황 |
| `research-brief` | `research` | 한 질문에 대해 자료가 뒷받침하는 것 |
| `slide-storyline` | `slides` | 슬라이드를 그리기 전에 제목만으로 논지를 세운다 |
| `logic-mode` | | 안내. 업무를 고르고 작업을 연다 |
| `frame-the-question`, `split-and-group`, `so-what-check`, `set-criteria` | | 생각 스킬 (이름으로만) |
| `logic-gate` | | 엔진, 파일, 도장의 참고서 (이름으로만) |
| `encode-the-lesson` | | 같은 지적을 두 번 받으면 실패하는 검사로 만든다 (이름으로만) |

업무 스킬은 `specs/<업무>/` 에서 생성하고, 엔진도 같은 파일을 읽는다. 스킬이 말하는 것과 엔진이 검사하는 것이 어긋날 수 없다.

## 엔진

```text
python tools/logicstack.py tasks                               # 업무 목록과 각 업무의 쓰임
python tools/logicstack.py start decision reports/pricing.md   # 작업 열기. 문서에는 아직 본문이 없어야 한다
python tools/logicstack.py start report reports/q3.md --adopt  # 이미 본문이 있는 문서로 작업 열기
python tools/logicstack.py next reports/pricing.md             # 지금 단계에 필요한 것
python tools/logicstack.py answer reports/pricing.md decider --source user --value="영업 총괄"
python tools/logicstack.py check reports/pricing.md            # 이 단계의 관문. 통과하면 다음 단계로
python tools/logicstack.py review reports/pricing.md           # 독립 검토 기록
python tools/logicstack.py stamp reports/pricing.md            # 통과 기록
python tools/logicstack.py verify reports/pricing.md           # 유효한 엔진 도장이 있고 작업이 도장 단계인가
python tools/logicstack.py drop reports/pricing.md             # 작업을 버리고 도장을 지운다. 파일은 남는다
python tools/logicstack.py migrate reports/pricing.md          # 한 번만: 이전 엔진 버전의 도장을 새 형식으로 바꾼다
python tools/logicstack.py status .                            # 폴더 아래 작업과 단계
python tools/logicstack.py log .                               # 시작 · 도장 · 규칙별 실패 건수
```

규칙 목록은 코드에서 생성한 [RULES.md](RULES.md), 절차와 도장 항목과 옛 도장 바꾸기는 [docs/PROCESS.md](docs/PROCESS.md), 업무별 예시는 [examples/](examples/) 에 있다. 엔진의 안내와 스킬 본문은 영어다.

훅이 폴더를 지키게 하려면 프로젝트 맨 위의 `.logicstack.json` 에 폴더 이름을 적는다: `{"deliverables": ["reports"]}`. 그러면 그 폴더의 마크다운 파일은 모두 엔진 도장이 있어야, 에이전트가 한 번 멈춰 세워지지 않고 차례를 끝낸다.

## 무엇을 강제하고 무엇을 못 하나

알 수 있는 것: 위에 있는 층일수록 건너뛰기 어렵다.

| 층 | 강제 수단 | 잡는 것 |
|---|---|---|
| 순서 | 엔진의 단계 | 뼈대보다 먼저 쓴 글, 검토 전의 도장, 차례를 건너뛴 명령 |
| 입력 | 업무 명세, 규칙 S13 | 누가 결정하는지, 기한이 언제인지, 무엇이 고정인지 모르고 시작하는 것 |
| 형식 | 뼈대 규칙 | 질문과 안 맞는 결론, 선택지 하나뿐인 "선택", 기준 없는 판단, 담당자나 날짜 없는 계획, 위험 누락 |
| 문서 검사 | 문서 규칙 | 뒤에 숨은 결론, 모호한 조건, 숫자 없는 변화, 과정 나열, 긴 목록 |
| 검토 | `logic-adversary`, 인용 확인 | 겹침, 빠짐, 비약, 자료보다 앞서 나간 주장 |
| 관문 | 도장, 훅, CI | 초안을 완료라고 보고하는 것, 고친 글을 "검토됨"이라고 하는 것 |

한계

- 에이전트가 작업을 여는지는 여전히 글에 달려 있다. 세션 시작 안내와 스킬 설명문이다. 산출물 폴더 밖에 작업 없이 쓴 문서는 어떤 장치도 보지 못한다.
- 쓰기 훅은 `Write`, `Edit`, `MultiEdit` 만 본다. 셸 명령이나 커넥터로 쓴 파일은 차례가 끝날 때, 그것도 산출물 폴더 안에서만 잡힌다. 커넥터로 보낸 사본은 도장이 보증하지 않는다.
- 엔진은 문서가 등록되기 전에 뼈대가 통과했다는 것만 기록한다. 다른 곳에 미리 써 둔 글은 보지 못한다.
- 겹침과 비약은 뜻을 이해해야 잡으므로 검토 에이전트에 의존한다. 이 층은 100%가 아니다. 검토가 독립적이었는지도, 검토자가 실제로 돌았는지도 코드가 확인하지 못한다. 작성자가 직접 쓴 지적 파일과 검토자가 돌려준 지적 파일을 엔진은 구별하지 못한다.
- 엔진은 검토를 넘긴 뒤 바뀐 글에 대한 지적을 거부한다. 다만 고친 뒤 `next` 를 실행하면 새 글로 검토를 다시 넘기므로, 옛 글에 대한 지적이 새 글에 기록될 수 있다.
- 계속 바뀌는 글의 검토는 수렴하지 않는다. 엔진은 문서 하나에 검토를 두 번까지만 받고, 그 횟수는 이벤트 기록에서 작업을 가로질러 센다. 이벤트 기록을 지우지 않는 한, 작업을 버리거나 다시 열어도 횟수는 그대로다. 자기 검토가 없는 작업은 도장을 받을 수 없으므로, 앞선 작업이 두 번을 다 쓴 문서는 초안으로 남는다. 마지막 검토 뒤에 문서나 뼈대가 바뀌었으면 도장에 `reviewed: before-edit` 로 기록한다.
- 도장의 해시에는 비밀 키가 없다. `verify` 는 작업 파일이 있으면 그 작업이 도장 단계인지도 확인하지만, 작업 파일이 없는 폴더(작업 파일을 커밋하지 않는 저장소 등)에서는 손으로 계산한 도장도 통과한다.
- `Stop` 훅은 프로젝트 전체를 보므로, 같은 저장소에서 다른 세션이 연 도장 없는 작업도 알린다.
- 슬라이드 업무는 구성 문서에 도장을 찍는다. 슬라이드 파일은 검사하지 않는다. 제목을 일반 글상자에 넣은 파일이 많아서, 스크립트가 어느 글이 제목인지 알 수 없다.
- 낱말 목록은 영어와 한국어를 다룬다. 바른 글을 막기보다 한 경우를 놓치는 쪽을 택한다.
- 실제 문서 적용 사례가 아직 적다. 잘못 막으면 그 줄에 이유와 함께 예외 표시를 하고 이슈로 알려 주기 바란다.

## 규칙은 증명되거나, 없거나

모든 규칙에는 "통과하는 예시를 그 규칙이 금지하는 방식으로 망가뜨렸을 때 규칙이 걸리는지" 확인하는 시험이 있다. 그런 시험이 없는 규칙이 있으면 시험 전체가 실패한다. CI는 `RULES.md` 가 코드와 같은지, 생성된 스킬이 명세와 같은지, 함께 배포하는 예시에 유효한 엔진 도장이 있는지도 확인한다.

```text
python tests/test_rules.py     # 규칙마다 발동 증명. 엔진 시험도 함께 돈다
python tests/test_engine.py    # 엔진이 순서를 어긴 명령을 거부하는가. 문서가 실제 명령만 적는가
python tests/test_hooks.py     # 훅이 사건마다 맞게 답하는가
python tests/test_skills.py    # 스킬마다 이름과 설명이 있는가
python tools/gen_skills.py --check
```

규칙이나 업무를 더하거나 바꾸려면 [CONTRIBUTING.md](CONTRIBUTING.md) 를 본다.

## 출처

강제 방식은 Lauren Tan의 [pstack](https://github.com/cursor/plugins/tree/main/pstack) 에서 배웠다. 실수는 가장 높은 층에서 막는다, 검사마다 실제 실수에서 실패함을 증명한다, 증명된 지적만 남긴다. pstack은 이를 코드에, logicstack은 문서에 적용한다. pstack의 글이나 코드는 들어 있지 않다.

사고 방법(결론 먼저, 겹치지 않는 묶음, "그래서 / 왜", 명시된 기준)은 구조적 글쓰기에서 오래 쓰여 온 관행이다. 이 저장소의 스킬 본문과 예시는 모두 새로 쓴 것이다.

## 라이선스

MIT
