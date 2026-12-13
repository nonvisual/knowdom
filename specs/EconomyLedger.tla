---------------------------- MODULE EconomyLedger ----------------------------
EXTENDS Integers, Sequences, FiniteSets

CONSTANTS StarterAmount, LastDay, RewardMin, RewardMax, DailyCap,
          AllowDuplicateEarn

VARIABLES day, entries
vars == <<day, entries>>

StarterKey == <<"starter", 1>>
RewardKeys == {<<"reward", id>> : id \in 1..2}
PurchasePrices == {1, StarterAmount}
PurchaseKeys == {<<"purchase", price>> : price \in PurchasePrices}
DisputeKey == <<"overturn", 1>>
RemediationRequests == {1, 2, StarterAmount + Cardinality(RewardKeys) * RewardMax + 1}

RECURSIVE Total(_)
Total(history) ==
    IF history = <<>> THEN 0
    ELSE Head(history).amount + Total(Tail(history))

Earned(history) == Total(SelectSeq(history, LAMBDA e : e.kind = "earn"))
Spent(history) == Total(SelectSeq(history, LAMBDA e : e.kind = "spend"))
Removed(history) == Total(SelectSeq(history, LAMBDA e : e.kind = "compensation"))
Balance(history) == Earned(history) - Spent(history) - Removed(history)

DailyRewards(history, onDay) ==
    Total(SelectSeq(history, LAMBDA e : e.key \in RewardKeys /\ e.day = onDay))

Capped(requested, available) ==
    IF requested <= available THEN requested ELSE available

CompensationDebit(requested, available) == Capped(requested, available)
UncappedDebit(requested, available) == requested

Seen(key) == \E i \in DOMAIN entries : entries[i].key = key

AppendEntry(key, kind, amount, requested) ==
    /\ entries' = Append(entries, [key |-> key, kind |-> kind, day |-> day,
                                    amount |-> amount, requested |-> requested])
    /\ UNCHANGED day

GrantStarter ==
    /\ ~Seen(StarterKey)
    /\ AppendEntry(StarterKey, "earn", StarterAmount, StarterAmount)

Earn(key, amount) ==
    /\ AllowDuplicateEarn \/ ~Seen(key)
    /\ DailyRewards(entries, day) + amount <= DailyCap
    /\ AppendEntry(key, "earn", amount, amount)

Spend(price) ==
    LET key == <<"purchase", price>> IN
    /\ ~Seen(key)
    /\ price <= Balance(entries)
    /\ AppendEntry(key, "spend", price, price)

Compensate(requested) ==
    /\ ~Seen(DisputeKey)
    /\ \E key \in RewardKeys : Seen(key)
    /\ AppendEntry(DisputeKey, "compensation", CompensationDebit(requested, Balance(entries)),
                   requested)

AdvanceDay ==
    /\ day < LastDay
    /\ day' = day + 1
    /\ UNCHANGED entries

Init == day = 0 /\ entries = <<>>

Next ==
    \/ GrantStarter
    \/ /\ Seen(StarterKey)
       /\ \/ \E key \in RewardKeys, amount \in RewardMin..RewardMax : Earn(key, amount)
          \/ \E price \in PurchasePrices : Spend(price)
          \/ \E requested \in RemediationRequests : Compensate(requested)
          \/ AdvanceDay

Spec == Init /\ [][Next]_vars

NonNegativeBalance == Balance(entries) >= 0
SpendsCovered == Spent(entries) <= Earned(entries)

UniqueCauses ==
    \A i, j \in DOMAIN entries : i # j => entries[i].key # entries[j].key

StarterGrantOnce ==
    entries # <<>> =>
        /\ Head(entries).key = StarterKey
        /\ Head(entries).kind = "earn"
        /\ Head(entries).amount = StarterAmount
        /\ \A i \in 2..Len(entries) : entries[i].key # StarterKey

RewardBounds ==
    \A i \in DOMAIN entries :
        entries[i].key \in RewardKeys =>
            /\ entries[i].kind = "earn"
            /\ entries[i].amount \in RewardMin..RewardMax

DailyEarnCap == \A onDay \in 0..LastDay : DailyRewards(entries, onDay) <= DailyCap

CompensationCapped ==
    \A i \in DOMAIN entries :
        LET entry == entries[i] IN
        entry.key = DisputeKey =>
            /\ entry.kind = "compensation"
            /\ entry.amount =
                Capped(entry.requested, Balance(SubSeq(entries, 1, i - 1)))

CatalogPrices ==
    \A i \in DOMAIN entries :
        entries[i].kind = "spend" =>
            /\ entries[i].key \in PurchaseKeys
            /\ entries[i].amount = entries[i].key[2]
=============================================================================
