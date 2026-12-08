---
name: set-criteria
description: "Set the criteria for a judgment when none were given, and evaluate every option on every criterion. Use for any recommendation, comparison, prioritisation, go/no-go or 'which is better' question, and whenever you are about to write 'I recommend'."
disable-model-invocation: true
---

# Set criteria

A recommendation without criteria is a preference. The reader cannot check it, cannot adjust it, and will ask the same question again next time.

## Steps

1. **List every option,** including the ones you do not like and "do nothing". One option is not a choice.
2. **Find the words in the question that need judging** ("best", "worth it", "priority", "ready").
3. **Draw candidate criteria from the reader's purpose,** not from what is easy to measure. Run through these axes and keep what applies: effect, cost, time, risk, reversibility, fit with what already exists.
4. **Cut to 2 to 4 criteria.** They must not overlap. For each, write one line: why this criterion, for this reader, now. A criterion you cannot justify is one the reader will not accept.
5. **Say how the criteria rank** when they pull in different directions. "Reversibility outweighs speed here because the data cannot be restored."
6. **Fill the whole grid:** every option on every criterion. An empty cell means you judged that option on a feeling.
7. **State the conclusion with its criteria inside it.** "Go with B: it is the cheapest to undo and the only one that fits this quarter."

## Checks

- Would the reader, shown only the criteria and their reasons, agree these are the right ones? If not, settle the criteria with them before evaluating.
- Did a new criterion appear during evaluation? Add it to the list and evaluate every option on it, or drop it.
- Are any cells a fact dressed as a judgment, or the reverse? Mark which is which.
- What would have to be true for the losing option to win? Write that as the condition for revisiting.

## Record

In the skeleton: `form: "explain"`, `options`, `criteria` (each with `why`), `matrix` (option x criterion), and `conclusion.because` listing the criteria the conclusion rests on. `lt_check` rejects a single option, a criterion without a reason, an empty cell, and a conclusion that names no criterion.
