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

Run `knowdom check` for the [four-week cases](../../backend/app/services/test_kingdom.py).
They use the shipped prices, purchase checks and reward policy with simulated
history and storage. Spending all 100 starting Embers on the bridge, garden,
nest and pond leaves zero. Buy the treehouse, mill and tower in that order
as funds allow. Each cell shows the purchase and remaining Embers at week end.

| Ordinary mains per week | Week 1 | Week 2 | Week 3 | Week 4 |
| --- | --- | --- | --- | --- |
| 2 | 20 | Treehouse, 0 | 20 | 40 |
| 4 | Treehouse, 0 | 40 | Mill, 35 | Tower, 15 |
| 5 | Treehouse, 10 | Mill, 15 | Tower, 5 | 55 |
| 5 with week 2 off | Treehouse, 10 | 10 | Mill, 15 | Tower, 5 |

The castle is a longer goal. If the child buys only the tower first, the
remaining 40 covers part of the 120 price. Eight ordinary mains cover the
rest. Starting from zero without a tower takes 18 mains including the tower.
At two or four mains a week that exceeds the four-week window. Watch for
confusion about prerequisites before proposing price changes.

Run `knowdom e2e --flow F-013` for the browser checks. The recorded
[return journey](../../frontend/src/features/kidAuth/returnJourney.ts) starts
with 20 saved. After buying flowers, the child has 15 toward a garden.
A hint, two wrong answers and a completed main bring the balance to 25.
The child finishes for the day, returns seven simulated days later, buys
the garden once and has 5 toward a banner after reloading. The test checks
requests and screens against scripted replies. The separate real-service
journey checks a garden purchase, a reload and lesson earnings. Run
`knowdom test-postgres --kingdom` for storage and retry checks.

The earlier balance-only build (`be31665`) showed a worksheet side reward,
the total and another practice choice. The current result shows the chosen
goal and an explicit finish action. The recordings cover different lessons;
compare the choices on screen, not the amounts earned. The earlier build
had no saved site to revisit. No child participated in these checks.

## Optional four-week rehearsal

| Week | Synthetic rehearsal |
| --- | --- |
| 1 | Start with 100 Embers. Restore the garden first, then the bridge, nest and pond (100 total). Save the treehouse as the next goal; check that its price and what remains to earn are clear. Finish a guided main lesson with help and mistakes. Check for lasting progress and an obvious place to stop at the result. |
| 2 | Simulate a missed week without practice. On return, check that the balance, purchases and saved goal are intact and there is no catch-up demand. |
| 3 | Reopen the saved goal and finish ordinary practice. Separately, simulate 35 Embers already earned from side missions that day. A main should award only 5. Buy flowers, then finish a side mission on the same day: expect zero Embers, but the lesson should still count toward dragon growth. |
| 4 | When ordinary earnings reach 40 Embers, buy the treehouse and reload. Check that ownership persists, the acquired goal clears, and starting another lesson is not required. |

For this example, use one main in week 1, two in week 3 and one in week 4,
each on a separate day without a bonus. These are fixture steps, not a
calendar or lesson quota for a child. See the
[catalogue and earning rules](../kingdom.md#can-children-afford-the-first-goals)
and [#259 pricing comparison](https://github.com/nonvisual/knowdom/issues/259#issuecomment-8180381353).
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
