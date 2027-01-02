# Saved valley API

The tablet uses `GET /api/v1/kid/kingdom/valley` and
`POST /api/v1/kid/kingdom/valley`. The original `/api/v1/kid/kingdom`
still serves older clients. Both use the child's tablet session and return
`Cache-Control: no-store`. The new POST also needs `X-Knowdom-Tablet: 1`
and a UUID `Idempotency-Key`. Generated frontend types are `ValleySnapshot`,
`ValleyCommand`, and `Offer`. Use the new route for both the valley and
the lesson forecast; don't combine its pet state with the old town.

## What should the map show?

- `owned` lists restored sites. A restored site without a `styles` entry
  has level 1 and its original finish. Level 2 changes its structure;
  `finish` changes its appearance independently. `garden_light` is a
  permanent decoration, not a crop.
- `offers` contains server-priced actions. Group them by `site`; the
  workshop can also show finishes whose `requires_sites` includes it.
  An offer gives the exact `command` to submit, `price` in Embers,
  `turns` until the result, the sites and discovery it requires, and
  `blocked` (null when usable). Show the next relevant choice, not every
  blocked offer. Localize the fixed IDs and explain missing prerequisites.
- `beds` contains companions at home. `encounters` contains animals
  still waiting for a welcome, including the free starter dragon on new
  saves. `companion` is the active friend or null. A migrated friend can
  have `name: null` until named; naming does not reset its growth.
  `growth` is permanent: use the existing 0, 3, 10 and 25 art thresholds.
  `reaction` with `care_cycle` lets the UI replay the same reaction
  after a later feed or play.
- `berries`, `luminous` and `treats` are inventory counts. Ranger
  `keepsakes` is keyed by destination (companion ID); each entry gives a
  `kind` and a trip `count`. For example, `fox: {kind: "leaf", count: 2}`.

## When does a project finish?

`turn` is the child's committed lesson count, across main and side
lessons. Refresh after completing a lesson or returning to the map.
Waiting, answering part of a lesson, replaying the final reply and
collecting a result never advance turns. A completed lesson at the
Ember cap still advances one turn.

- Before a lesson, show `forecast` rows with `due_turn === turn + 1`.
  Each row contains an outcome `kind`, a `target`, and the map `site`
  to open. After the lesson, use `due_turn <= turn` to show a ready
  crop or trip. Use `discoveries` (which maps study ID to the turn
  completed) to show research outcomes. For a lesson result, compare
  against the turn before the lesson to distinguish new results from
  results that were already waiting. Take the actual Ember earnings
  from the lesson completion, not the valley balance.
- Harvest and ranger collection are manual. An unclaimed crop or trip
  waits and occupies its slot. Collecting a search reveals the encounter
  and frees the ranger; naming the friend can wait. Research unlocks
  its new offer automatically at the due turn and frees the lab.
- If nothing is due, still show the chapter (`turn`) advancing. Offer
  a renewable berry crop or a ranger outing if either is available.

## What do actions cost and unlock?

| Action | Server rule |
|---|---|
| Restore | Existing sites keep their #309 prices and prerequisites. Lodge, lab, and workshop each cost 5. |
| Plant | The first bed accepts berries even before restoration. Berries take one turn; luminous crops take two and require the luminous plants study. Planting is free. Harvesting adds one to the basket. |
| Research | One project at a time: `luminous_plants` costs 2 and takes two turns; `invention` costs 3 and takes one. Invention unlocks starlight finishes and an enchanted toy at the workshop. Either line can go first. |
| Search | The fox, turtle and owl routes cost 3 and take one turn. Restore the corresponding home first; no lodge needed. No duplicate companions. |
| Outing | The ranger lodge and the destination's restored home are required. The preview names the guaranteed keepsake. Each trip costs 2 and takes one turn; search and outing share one ranger. |
| Welcome, feed and play | The supplied names are fixed choices. A berry adds one point; a mill treat adds two. Make a treat from one berry. Growth caps at 25. Food and play still produce a reaction after that. |
| Furnish | The ball costs 2 with no shop requirement. The market kite costs 2, the enchanted toy costs 3, and a sanctuary bed costs 3. Use or switch owned toys for free. |
| Upgrade | Valley level II costs 3. Level III costs 8 and requires level II and the site's prerequisites. Only the Hollow Oak and Echo Post offer a forest upgrade: level II for 6. |
| Decorate | Grove and starlight finishes cost 2 with workshop access, except the free grove pattern for flowers and crest for the banner. Reapply owned finishes for free. Use one luminous harvest at the workshop to light the garden. |

These are prototype prices. The first week in the design is possible
using only ten base Embers per main lesson. See the [campaign](kingdom-80-missions.md)
for the remaining recipes, studies and projects.

The garden starts with one bed. Soil and garden II unlock a second bed for 3;
garden III unlocks a third for 5. After restoring the Hollow Oak, the moss bed
costs 5 and accepts berries, bell, striped and nightbell seeds. All active
beds grow together. The original bed uses `choice=""` and `garden_cycle`;
`second`, `third` and `moss` each use their own entry in `plot_cycles`.
Planting and harvesting advance only the affected bed's cycle.

## How should the client recover?

Submit the exact offer command. In particular don't recompute
`expected_cycle`: it protects the specific garden, ranger, research,
kitchen or pet interaction shown to the child. Keep the same key and
payload if a request might have been committed but the reply was lost.
A successful replay returns the **current** snapshot; it never
reapplies the action. Using that key for a different payload yields
`idempotency_conflict`. With a fresh key, a stale cycle yields
`stale_cycle`; refresh and confirm a new offer rather than automatically
submitting it. The server also rechecks prerequisites and balance.
Clear pending requests on session changes, and ignore late results
from an old session.

Picture offers cover one page. For example, turns 3–5 share page 1.
When lesson 6 opens page 2, a delayed site or color edit for page 1
returns `stale_cycle`. Retrying an edit that already succeeded with its
original key and payload still returns the current snapshot.

Family export includes the saved `valley` document and identifies
non-restoration debits in `ledger_entries[].valley_action`. Erasure
removes the saved document and request receipts. The old route still
infers companions from habitats. It cannot add them to the saved valley.

## Can I roll back migration `0035_campaign`?

Downgrade to `0034_saved_valley` is blocked once any saved valley contains
`campaign_cycle`. Any successful valley command can write this field,
even a free action. Reading a valley alone does not write it. After that
first write, keep the migration in place and apply fixes forward.
