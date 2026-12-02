# Examples

One worked example per task. Each folder holds four files for one document: the document (`.md`), its reasoning skeleton (`.logic.json`), its job (`.job.json`) and the reviewer's findings (`.findings.json`). The company and every figure in them are invented.

Each job holds a purpose in four parts (why, for, to achieve, end state) confirmed on a card. The skeleton carries that purpose word for word, and the gates check the document against it. These documents were written before the purpose card existed, so each was brought under a new job with `start --adopt`, and its stamp records `skeleton_first: false`.

No real person answered these purpose cards: for each one, `hooks/gate.py card-answer` received the payload that Claude Code sends after a person picks "Correct", with the card exactly as `next` printed it.

| Task | Example | What it shows |
|---|---|---|
| decision | [decision/billing-model.md](decision/billing-model.md) | A request for a choice between three billing models, doing nothing included: ranked criteria, every option rated on every criterion, a recommendation, the risk and the cost of not deciding. |
| market-analysis | [market-analysis/ebike-service.md](market-analysis/ebike-service.md) | A go or no-go on a new service, built from four boxes that cover the market; one box could not be filled, and the answer is conditional on it. |
| plan | [plan/referral-launch.md](plan/referral-launch.md) | A launch plan where every step has one owner, one action and a date, with the two dependencies that can move the date named first. One input (the outcome) is assumed and reported as unverified. |
| report | [report/support-backlog.md](report/support-backlog.md) | A status report in the parallel form: the answer first, then non-overlapping groups of facts and judgments, each with its source. One input (the sources) is assumed. |
| research | [research/conversion-drop.md](research/conversion-drop.md) | A research brief that sizes two causes of a fall from internal data, marks what the sources could not show, and says what would change the answer. One input (the depth) is assumed. |
| slides | [slides/second-agent.md](slides/second-agent.md) | The storyline of a deck for the company's own leadership team: one message per slide as a full sentence, ordered so the titles alone make the argument, with the evidence and source for each slide. It was stamped before the slides task asked who will see the deck, so its stamp records no `spec_version`. A deck for people outside keeps two layers; `tests/fixtures/proposal.md` shows one. |
| strategy | [strategy/roaster-focus.md](strategy/roaster-focus.md) | A strategy proposal that tests every direction against two hard limits before profit, says what the company will and will not do, and names the assumptions that would make it revisit the plan. |
