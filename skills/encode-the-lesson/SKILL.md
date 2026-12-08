---
name: encode-the-lesson
description: "When the same correction to your writing or reasoning arrives a second time, turn it into a check that fails, instead of another line of advice. Also use to change, relax or remove a logicstack rule. Use for /encode-the-lesson or when a person says 'I told you this before'."
disable-model-invocation: true
---

# Encode the lesson

Advice is the weakest way to prevent a mistake: nothing fails when it is skipped. A correction that had to be given twice has shown that advice was not enough.

## Steps

1. **State the class of mistake,** not the instance. "The summary claimed more than the table showed", not "line 12 was wrong".
2. **Confirm it happened twice.** Name both cases. One case is a fix, not a rule.
3. **Push it to the highest level that can hold it.**

   Takeaway: try each level in order and stop at the first that works.

   | level | means | choose it when |
   |---|---|---|
   | structure | add or tighten a field in the skeleton so the mistake cannot be written | the mistake is a missing or mismatched part of the reasoning |
   | lint | add a rule to `lt_check.py` that reads the document | the mistake leaves a mark in the text that a script can find |
   | review | add a row to the `logic-adversary` table | finding it needs understanding of meaning |
   | prose | add a line to a skill | it is a judgment call that none of the above can catch |

4. **Prove the check fails on the real mistake.** Add a mutation to `tests/test_rules.py` that reproduces it. If the new rule does not fire on the mutation, it is not a rule yet. The test run fails for any rule that has no proof.
5. **Regenerate the rule table:** `python tools/lt_check.py rules > RULES.md`.
6. **Say what you did:** the class, the two cases, the level you chose, and why a higher level could not hold it.

## When a rule is wrong

- A rule blocked correct writing once: waive it on the line, with the reason.
- The same rule blocked correct writing twice for the same cause: fix the rule. Add both cases to the tests as text that must pass.
- A mistake can no longer happen because the structure prevents it: delete the rule and its test.

## In a project that only uses logicstack

You may not be able to change the plugin. Keep a project-local list of rule and enforcer pairs in the project's agent instruction file, add project checks to the project's own pre-commit or CI, and open an issue upstream with the two cases.
