# Can a child come back and finish a kingdom project?

[KingdomCampaign](../../specs/KingdomCampaign.tla) checks eight synthetic
saves for [#330](https://github.com/nonvisual/knowdom/issues/330). It uses
the [campaign prices and prerequisites](../kingdom-80-missions.md#what-unlocks-what)
approved in [DEC-I326](../decisions/DEC-I326-kingdom-campaign.md) and the
[saved valley clock](../kingdom-api.md#when-does-a-project-finish).

## What can happen in each save?

TLC explores all orders of the listed actions, including multiple purchases
between lessons. Each save starts with the homes, recipes, equipment and
other prerequisites outside its menu already available.

| Save | What the check exercises |
|---|---|
| Valley | Two searches compete for the ranger. Two studies compete for the lab. The two slots can work together. Eight saved Embers plus three earned pay for exactly these four starts. |
| Garden | Two beds grow independently while the ranger can go out twice. With three saved Embers, buying a ball leaves too little for the first outing until a mission pays. Replaying a request or sending a stale offer must preserve the wallet and projects. |
| Explorer, Maker | Lodge II plus two different reports or two different stories opens the map. Survey and Tree rings can overlap. Hollow Oak requires the collected survey. |
| Repeat, NoLodge | Two copies of one report and one story do not qualify. Two distinct reports without lodge II also leave the map closed. |
| Ravine, Picnic | Grafting and Resonance are complete. Balance and the ravine drawing must both finish before the crossing. The far bank requires the completed crossing. A second run adds an eligible flower picnic that competes for the same large project slot. |

The six map and ravine saves each start with 100 synthetic Embers. Funding
changes only the wallet. It cannot satisfy a prerequisite or finish a timer.

## What would fail?

- `ClockAndFunds` counts unique completion IDs and reconciles every start
  with the wallet. One main and one side can arrive in either order. The
  first takes daily earnings from 37 to 40. Later lessons pay zero and
  still advance every timer. A duplicate ID can arrive at any time.
- `Projects` and `History` check slot occupancy, prerequisites at purchase,
  unchanged start times, completion deadlines and permanent results. The
  lab finishes automatically. Crops and trips wait for collection. The
  model represents unveiling a large project as a collection too.
- `FreshOrders` checks that each accepted ranger order used a distinct key
  and the current cycle. The two outings represent the same destination.
- `Recovery` requires every eligible save to finish its entire finite menu.
  The two locked saves must stay empty. Weak fairness assumes that while
  some useful action remains possible, one eventually happens. Repeated
  refreshes and retries can delay that step arbitrarily. After the first
  two completions, fresh side IDs are issued only while a timer needs them.
  With finite purchases and collections, a stuck project therefore fails
  the eventual completion check. The separate Ravine save checks that a
  festival can be skipped entirely.

## Reproduce the check

Use the [pinned Java and TLC setup](../../specs/README.md), then run:

```sh
uv run --locked knowdom tlc
sh specs/check-kingdom-trace.sh
```

The second command tests sensitivity. It enables `AcceptStale`, sends the
ranger, completes a mission and collects the result. A new key carrying
cycle zero can then spend another two Embers at cycle one. The script
requires TLC exit 12, `FreshOrders` and the mismatched cycles in the trace.
The default CI run checks the valid model. Run this mutation separately.

## Limits

These are separate bounded journeys for one child on one day. They do
not establish reachability from a new account through all 80 missions,
affordability across days, or coverage of every catalogue entry. Later
side IDs use a fixed order and representative reward amounts. The model
assumes atomic commits and treats reloads and rejected requests as leaving
saved state unchanged. It omits response bodies, session changes, database
races, browser rendering and migration. Runtime tests must check those
boundaries and compare actual offers, prices and durations with the design.
Fairness describes a player who keeps acting; it cannot predict engagement.
