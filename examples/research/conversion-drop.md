# Why trial-to-paid conversion fell in the second quarter

> Example. The company and every figure are invented.

**Question:** Why did trial-to-paid conversion fall from 18 percent to 11 percent in the second quarter?

**Answer:** Conversion fell because far fewer trials imported their own data (52 to 28 percent), and for new trials the 2 May importer release costs about 5 points against 3 for the shorter trial, so fix the importer first. Over the quarter as a whole the two cost about the same, 3.4 and 2.9 points.

**I need:** your pick now of the importer fix to go first, ahead of any change to trial length or the card requirement. The pick holds unless engineering's estimate, asked for this week, puts delivery after 30 September; only then does restoring the 30-day trial go first instead, although its gain with the current importer is not measured here.

Sources: billing export (3 July), support ticket log (30 June), eight customer interview notes (8 to 24 June), release log, pricing-page history (1 July). Each part below follows a trial from start to purchase.

## Who starts a trial: the card requirement's effect is not found

- Trials started fell from 2,400 in the first quarter to 2,100 in the second (billing export).
- The trial was shortened from 30 to 14 days on 4 April. A card has been required at sign-up since 20 May. List prices did not change in the quarter (pricing-page history).
- **Not found:** whether the card requirement changed what kind of visitor starts a trial. None of the five sources records where a trial came from or how many visitors left at the card form. The web analytics sign-up funnel, owned by marketing, would show it.

What this shows: fewer trials started, but the sources cannot say whether the people who start are now different.

## Getting own data in: where the fall happened and why

Takeaway: the share of trials that completed an import fell most after the 2 May release, not after the shorter trial or the card requirement.

| Trials started | Change in force | Completed an import |
|---|---|---|
| First quarter | 30-day trial | 52 percent |
| 4 to 17 April (ended before 2 May) | 14-day trial | 41 percent |
| 2 to 19 May | 14-day trial, new importer | 22 percent |
| From 20 May | 14-day trial, new importer, card required | 21 percent |
| Whole second quarter | | 28 percent |

Source: billing export, 3 July.

- The 2 May release replaced the spreadsheet importer. Tickets about "import failed" rose from about 40 a week in April to about 125 a week after it (release log, 2 May; support ticket log, 30 June).
- Five of eight interviewees said they ran out of time to test with their own data. Three of those five also named an import error (interview notes, June).

What this shows (judgment, from the table and the dates in the release log and pricing-page history): the shorter trial took import completion from 52 to 41 percent, and the 2 May release took it from 41 to about 21 percent for the trials it reached. The card requirement added almost nothing to that fall.

Takeaway: turned into conversion, the two causes were close over the quarter, but the importer is the larger one for every trial starting now.

| Import rate | Conversion (import rate x 30 percent + rest x 3.6 percent) | Step |
|---|---|---|
| 52 percent (first quarter rate) | 17.3 percent | |
| 41 percent (14-day trial, old importer) | 14.4 percent | shorter trial: minus 2.9 points |
| 28 percent (whole second quarter) | 11.0 percent | release, over the quarter: minus 3.4 points |
| 21 percent (14-day trial, new importer) | 9.1 percent | release, for trials from 2 May: minus 5.3 points |

Judgment, from arithmetic on the billing export. The remaining 0.7 of the 7 lost points is the lower conversion of trials that never imported (next section).

## The buying decision at trial end: unchanged for those who imported

Takeaway: trials that imported bought at the same rate in both quarters; only the trials that never imported got worse.

| Group of trials | First quarter | Second quarter |
|---|---|---|
| Completed an import | 30 percent paid | 30 percent paid |
| Never imported | 5 percent paid | 3.6 percent paid |

Source: billing export, 3 July.

What this shows (judgment, resting on the stable 30 percent and unchanged list prices): price and the offer at trial end are not why conversion fell.

## What to fix first

Criteria: (1) conversion points won back for trials starting now, because the next quarter's trials are what the fix can still reach; (2) whether these sources measure that gain, because a fix sized on data is safer than one sized on a guess; (3) whether it undoes a deliberate choice, because the shorter trial and the card requirement were chosen for reasons this study did not examine, and the importer break was not chosen.

Takeaway: the importer fix leads on every criterion.

| Option | Points won back now | Measured here? | Undoes a deliberate choice? |
|---|---|---|---|
| Fix the importer | about 5.3 (9.1 to 14.4 percent) | yes, early-April trials | no |
| Restore the 30-day trial | about 2.9, once the importer works | only with the old importer | yes |
| Drop the card requirement | no measurable effect on imports | no | yes |
| Do nothing | 0 | yes | no |

## Risks and the cost of waiting

- Fixing the importer alone may lift import completion only to the early-April level of about 41 percent. That gives conversion of about 14 percent, not 18, while the trial stays at 14 days.
- The effort and delivery date of the importer fix are not in these sources. They decide only the condition in the ask: the importer leads on points won back whatever its effort, but a fix that cannot ship by 30 September wins nothing back for this quarter's trials, while a trial-length change may be only a setting.
- If nothing is done, conversion for trials started from May stays near 9 percent: at 2,100 trials a quarter that is about 187 fewer paying customers each quarter than at 18 percent.

## Unverified / what would change the answer

- Whether the card requirement changed the mix of visitors who start a trial. The web analytics sign-up funnel would show it. If it shows a large drop in visitors from the channels that used to convert best, the card requirement deserves a place beside the importer.
- Eight interviews show reasons, not sizes. The sizes above come from the billing export alone.
- If import completion recovers after an importer fix but conversion does not, the answer above is wrong and the trial length is the next suspect.
