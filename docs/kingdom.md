# How a child restores the kingdom

A new child starts with 5 Dragon Embers, meets a dragon and chooses royal
colours. They can spend all 5 on a garden, or repair the bridge and save
for a treehouse. Returning children keep their balance. The child can stop at the result
screen. A break costs nothing. No building produces currency.

## What owns each decision?

```mermaid
flowchart LR
    Home[Tablet: home or result] --> Town[Settlement and purchase preview]
    Home --> Runner[Mission runner]
    Town -->|GET or POST /api/v1/kid/kingdom| API[Child API]
    Runner -->|Final answer| Grade[Grading and completion]
    Grade --> Policy[Deterministic reward policy]
    Policy --> Treasury[(PostgreSQL treasury and ledger)]
    API -->|Validate prerequisite and price| Catalogue[Server catalogue]
    API -->|Purchase transaction| Treasury
    API --> Choices[(Child preferences)]
```

The existing React app, FastAPI service and PostgreSQL database serve the
whole journey. The valley fills the screen. Each of the twelve sites is a
button with two paintings: forgotten and restored. A preview shows the new
painting in place. Cancelling restores the previous view. Only a confirmed
server response changes ownership. The dock opens a list of sites, friends,
colours and the saved goal. The royal colours change the flags. Sunshine,
sunset and snow are local effects that reset when the child leaves the town.

During development a single fictional landscape prompt produced the valley
with OpenAI `gpt-image-2` at 1536 × 1024, medium quality. The prompt describes
an open terraced meadow, mountains, a left oak and a right waterfall. The
landscape and three additional sheets of original buildings, ruins and
characters were generated during development. The client loads the cut-out
WebP assets locally. No key, model call, family data or image service is
needed for the illustrations. Reduced motion leaves the scene still.

## What happens when practice ends?

The final graded answer, mission completion and grant commit together.
Version 4 uses the saved mission slot. A main earns 10. Compare incorrect
attempts, including retries, with the most recent completed main of the
same question count. Fewer mistakes earn 3 extra; otherwise a perfect
round earns 2 extra. This measures a change between rounds. Different
topics and amounts of help limit what it says about mastery.

All side missions share one sequence in Berlin completion-day order:
5, 3, then 1 each. Length, worksheet freshness and the order in which
missions started do not affect it. The shared daily cap of 40 clips the
bonus first, then the base, even if a child did many side missions first.
Spending cannot reopen the cap. A completion at the cap records zero and
still counts toward the dragon's growth at 3, 10 and 25 lessons.
The committed receipt describes that mission. The current balance can
change after the receipt, for example when a child spends from the result.

## How does a purchase survive a lost response?

1. The authenticated child session determines the family and child.
   `GET /api/v1/kid/kingdom` returns one snapshot: current balance,
   completed lesson count, owned sites, catalogue and saved choices.
   The browser validates the response and caches it for the child session.
2. The child chooses a site and sees the price, remaining balance and
   dependencies before confirming. `POST` to the same route sends
   `{"action":"buy","value":"garden"}` with a UUID `Idempotency-Key`.
   The browser cannot supply a price, child ID or award.
3. The service locks family and session, then the same treasury row used by
   grants. It rechecks expiry, prior requests, ownership, prerequisites and
   available funds. A valid purchase appends a debit with a stable item ID,
   binds the request key and clears a matching goal in one transaction.
   The debit is also the ownership record. Two equal-priced items have
   different IDs. A failure rolls back every write.
4. A retry with the same key and site returns current state. Reusing the
   key for a different site fails. A new key for an owned site cannot charge
   again. On a stale choice the tablet refreshes; a lost reply permits retry.
   Closing a preview before confirming sends no purchase.

The other actions set `color`, `goal`, `companion` or `introduce` on the
child profile. Replaying the story never recreates the inheritance.
The dragon is free. The garden, pond and treehouse unlock the fox, turtle
and owl. A goal reserves no funds. Family export and erasure include the
child's kingdom records. Purchases and goals never influence grading.

## Can children afford the first goals?

The [catalogue](../backend/app/kingdom_schema.py) totals 80. The
bridge unlocks the treehouse and mill, the nest unlocks the sanctuary,
and the tower unlocks the castle. After restoring the garden with the
starter gift, one ordinary main pays for a pond, flowers and a banner
with one Ember left. Saving for a tower and castle takes three ordinary
mains. The whole restoration catalogue takes eight base-rate mains
beyond the inheritance, without bonuses or side missions. At four or
five mains a week, a child can exhaust the restoration catalogue in
week two. This price change does not add activities once sites are
restored; see the [next steps in the game design](kingdom-game.md).
These are affordability estimates. See the [four-week rehearsal and private
observation guide](verification/kingdom-pilot.md) for what the checks establish
and what still needs family observation.

## Rollout and recovery

Apply migration 0033 before enabling the budget change. Only onboarding
for a new child writes a starter grant using version 5. Lesson rewards
still use version 4, and existing ledger entries and request keys are
unchanged. A downgrade retains any policy that committed grants need.
Keep earlier policies and grant amounts intact. Introducing a returning
child uses their actual balance. The settlement has one server catalogue;
keep item IDs stable and coordinate price changes with client refresh.
Back up before deployment. After a purchase, 0032 refuses a destructive
downgrade. Fix forward to preserve ownership. Before any purchase, reverting
0032 drops the new preferences. Retain version 4 while grants refer to it.

Exercise the transaction boundaries with `knowdom test-postgres --kingdom`
and the tablet with `knowdom e2e --flow F-013`. The routed browser cases
simulate response loss; the database proof exercises real races and rollback.
For decision history see [lesson budget](decisions/DEC-I264-lesson-kingdom.md),
[spending](decisions/DEC-I269-kingdom-prototype.md) and
[awards](decisions/DEC-I270-ember-rewards.md).
