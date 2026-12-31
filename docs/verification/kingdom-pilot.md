# Four-week private kingdom observation guide

[Issue #263](https://github.com/nonvisual/knowdom/issues/263) asks whether a
child comes back by choice for a goal they picked and can stop comfortably.
Start with the integrated journey demonstrated in
[#283](https://github.com/nonvisual/knowdom/pull/283). A working journey is
not evidence that a child wants to return.

## Before starting

- Rehearse locally with synthetic accounts and exercises. Keep the
  [private MVP safeguards](pilot.md#private-mvp-checks) on. No hosting or
  remote processing, personal data, or new telemetry.
- Do not invite or observe a real family until the
  [required safeguards](pilot.md#required-before-real-family-use) are verified
  as tracked in [#114](https://github.com/nonvisual/knowdom/issues/114), and the
  maintainer and family have agreed a separate private scope and
  duration. This guide is not approval to start. Use only non-identifying
  checklist marks for real observations; no names, dates, quotes,
  worksheets, recordings, or screenshots. Keep the checklist private.

## What did the synthetic checks establish?

Run `knowdom check` for the [four-week budget cases](../../backend/app/services/test_kingdom.py).
These cases use the original 12-site catalogue, purchase checks and reward policy with simulated
history and storage. The child restores the garden with the five-Ember gift,
then buys flowers, banner and pond after one ordinary main, leaving one Ember.
The spender keeps buying in order: bridge, treehouse, mill, nest, sanctuary,
market, tower and castle. Each cell shows sites owned and Embers remaining.

| Ordinary mains per week | Week 1 | Week 2 | Week 3 | Week 4 |
| --- | --- | --- | --- | --- |
| 2 | 5 sites, 6 | 8 sites, 7 | 11 sites, 3 | 12 sites, 5 |
| 4 | 8 sites, 7 | 12 sites, 5 | 12 sites, 45 | 12 sites, 85 |
| 5 | 10 sites, 1 | 12 sites, 25 | 12 sites, 75 | 12 sites, 125 |
| 5 with week 2 off | 10 sites, 1 | 10 sites, 1 | 12 sites, 25 | 12 sites, 75 |

A saver can buy the tower for 8 after the first ordinary main and the
castle for 18 after the third, whether they spent the starter gift or saved it.
All sites can be bought within four weeks even at two ordinary lessons a
week. This proves affordability, not that there are enough activities beyond
restoration. Separate [valley cases](../../backend/app/services/test_valley_rules.py)
rehearse spending, saving and returning with the project rules and 15-site
catalogue.

Run `knowdom e2e --flow F-013` for the browser checks. The recorded
[return journey](../../frontend/src/features/kidAuth/returnJourney.ts) starts
with 5 saved. After buying flowers, the child has 3 toward a garden.
A hint, two wrong answers and a completed main bring the balance to 13.
The child finishes for the day, returns seven simulated days later, buys
the garden once and has 8 toward a castle after reloading. The test checks
requests and screens against scripted replies. The separate [real-service
journey](../../frontend/src/features/kidAuth/kingdomVideoProof.ts) puts a
harvest, a search and two studies through five lessons, with a break and
reload. It uses simulated calendar dates and real grading, prices and
saves. Run
`knowdom test-postgres --kingdom` for storage and retry checks.

The earlier balance-only build (`be31665`) showed a worksheet side reward,
the total and another practice choice. The current result shows the chosen
goal and an explicit finish action. The recordings cover different lessons;
compare the choices on screen, not the amounts earned. The earlier build
had no saved site to revisit. No child participated in these checks.

## Optional four-week rehearsal

| Week | Synthetic rehearsal |
| --- | --- |
| 1 | Restore the garden with 5 Embers. Finish a guided main lesson with help and mistakes. Spend 5 on the bridge and 2 each on flowers and the banner, leaving 1. Save for the treehouse and check that its price and what remains to earn are clear. Check for lasting progress and an obvious place to stop at the result. |
| 2 | Simulate a missed week without practice. On return, check that the balance, purchases and saved goal are intact and there is no catch-up demand. |
| 3 | Reopen the saved goal and finish ordinary practice. Separately, simulate 35 Embers already earned from side missions that day. A main should award only 5. Buy flowers, then finish a side mission on the same day: expect zero Embers, but any active valley projects should still advance. |
| 4 | Buy the treehouse for 7 and reload. Check that ownership persists, the acquired goal clears, and starting another lesson is not required. |

For this example, use one main in week 1, two in week 3 and one in week 4,
each on a separate day without a bonus. These are fixture steps, not a
calendar or lesson quota for a child. See the
[catalogue and earning rules](../kingdom.md)
and [#309](https://github.com/nonvisual/knowdom/issues/309).
Rehearse the same practice, help, break and stopping points in the earlier
balance-only experience. Compare what the balance tells you with what the
kingdom shows about a next goal, progress on a hard day and where to stop.
Note any earning-rule differences; do not treat different balances as an
effect of the kingdom. If the baseline is unavailable, mark it untested.

If real observation is approved, leave practice and goals up to the child.
Do not schedule a missed week, prompt a return, or ask for extra sessions to
reach a goal or cap. Count a return for the chosen goal only when the child
starts without an adult reminder and the reason is clear; otherwise mark it
prompted or unclear. Help during a lesson is separate from a reminder to
start one. A missed week needs no make-up. Stop immediately if the child
wants to stop, participation feels compulsory, or ordinary progress needs
extra sessions. Ending without buying a goal is a valid outcome.

## Blank weekly checklist

Copy this once per week for up to four weeks; keep synthetic and real sheets
separate. Mark each applicable option. Use **not observed** rather than
guessing when there was no opportunity or the evidence is missing.

- Week (1–4): ___ · Path: ☐ Synthetic rehearsal ☐ Real private observation
- View: ☐ Kingdom ☐ Balance only · Baseline: ☐ Compared ☐ Untested
- Return: ☐ Child initiated for chosen goal ☐ Adult reminded ☐ Reason unclear ☐ Missed week ☐ Not observed
- Practice: ☐ Assisted ☐ Unassisted ☐ Not observed
- Next goal: ☐ Understood ☐ Confusing ☐ Not chosen ☐ Not observed
- Progress: ☐ First purchase ☐ Hard-day progress ☐ Saved goal intact after break ☐ Goal acquired ☐ Not observed
- Cap (rehearsal): ☐ Award clipped ☐ Zero award still counted ☐ Spending did not reopen cap ☐ Untested
- Stopping: ☐ Comfortable ☐ Hard to stop ☐ Stopped observation for pressure or extra sessions ☐ Not observed

At the end, mark **observed**, **unclear** or **stopped early** for each
question: Did the child come back for a chosen goal? Did a difficult lesson
still make sense as progress? Could the child finish comfortably? Report
reminders and missed opportunities separately. If the child withdraws,
stop, discard the private marks and follow the agreed account deletion plan.

For the #263 handoff, record reproducible synthetic steps and expected versus
observed behavior. Distinguish a real local app run with synthetic inputs
from simulated states, real voluntary behavior and untested paths. Report
gaps as gaps, not outcomes; rehearsal cannot establish motivation.
