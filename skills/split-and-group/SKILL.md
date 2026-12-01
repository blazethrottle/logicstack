---
name: split-and-group
description: "Split a whole into parts that do not overlap, leave nothing out and share one basis (MECE), or sort a pile of notes, data or findings into such groups. Use when listing options, causes, segments, tasks or evidence, and when a list has grown past five items."
disable-model-invocation: true
---

# Split and group

A reader can hold a few groups, not a long list. Show the whole and its parts before any detail.

## Split a whole

1. **Name the whole in one phrase.** Define it from the reader's side. For a service that is "what the customer gets", not "what our team does".
2. **Pick one basis for the split** and say it. Sources of a basis:
   - a complete division: A and not-A, inside and outside, before and after
   - a sequence: the steps of a process, a timeline, a funnel
   - a formula: revenue = price x volume, profit = revenue - cost
   - a common frame the reader already trusts: customer / competitor / company, product / price / place / promotion, short / medium / long term, quality / quantity, fact / judgment
3. **Check the three failures.**

   Takeaway: each failure has its own test.

   | failure | test |
   |---|---|
   | overlap | can one item sit in two parts? |
   | gap | name something in the whole that fits no part |
   | mixed basis | are all parts answers to the same question? |

4. **Choose the basis that serves the reader's purpose,** not the most precise one. A split that is slightly loose but maps to the reader's decision beats a perfect split of something they do not care about.

## Group a pile

1. Lay out every item. Do not sort yet.
2. Choose the basis from the question, not from the wording of the items.
3. Sort. Give each group a title. If a group resists a title, it holds two kinds of thing.
4. Check: an item in two groups or in none means the basis is wrong. Change the basis, do not force the item.
5. Balance: if one group holds most of the items, split that group again. Keep 2 to 5 groups at each level.

## When no basis comes to mind

Pick one clear part, call the rest "everything else", then split "everything else". If that still fails, sort by similarity first and read the basis off the group titles. Check the titles for the three failures afterwards.

## Record

Each group goes in the skeleton with its `title`, its `basis`, and its items. `lt_check` rejects fewer than 2 or more than 5 groups, a group without a basis, an item in two groups, and one group holding over 70% of the items.
