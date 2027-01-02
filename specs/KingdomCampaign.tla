------------------------- MODULE KingdomCampaign -------------------------
EXTENDS Integers, FiniteSets
CONSTANT AcceptStale

\* Each row is a saved game. A repeated report cannot satisfy the map gate.
Saves == {
    [route |-> "Dragon", lodge |-> FALSE, reports |-> {}, stories |-> {}],
    [route |-> "Explorer", lodge |-> TRUE, reports |-> {"Mill","Star"}, stories |-> {}],
    [route |-> "Maker", lodge |-> TRUE, reports |-> {}, stories |-> {"Lily","Vine"}],
    [route |-> "Repeat", lodge |-> TRUE, reports |-> {"Mill","Mill"}, stories |-> {"Lily"}],
    [route |-> "NoLodge", lodge |-> FALSE, reports |-> {"Mill","Star"}, stories |-> {}],
    [route |-> "Ravine", lodge |-> TRUE, reports |-> {}, stories |-> {}],
    [route |-> "Picnic", lodge |-> TRUE, reports |-> {}, stories |-> {}],
    [route |-> "Valley", lodge |-> FALSE, reports |-> {}, stories |-> {}],
    [route |-> "Garden", lodge |-> TRUE, reports |-> {}, stories |-> {}]
}
VARIABLES save, seen, turn, paid, wallet, start, done, orders
vars == <<save, seen, turn, paid, wallet, start, done, orders>>

MapOpen == save.lodge /\ (Cardinality(save.reports) >= 2 \/ Cardinality(save.stories) >= 2)
Forest == {"Survey","Rings","Oak"}
Ravine == {"Balance","Drawing","Crossing","FarBank"}
Outings == {"First","Second"}
Menu == CASE save.route = "Garden" -> Outings \cup {"Berry","Bell","Ball"}
          [] save.route = "Dragon" -> {"Nest","Egg","Hatch","Fox"}
          [] save.route = "Valley" -> {"Fox","Turtle","Glow","Invention"}
          [] save.route = "Ravine" -> Ravine
          [] save.route = "Picnic" -> Ravine \cup {"Picnic"}
          [] OTHER -> Forest

Price == [Nest |-> 5, Egg |-> 0, Hatch |-> 0,
          Survey |-> 4, Rings |-> 5, Oak |-> 10, Balance |-> 7, Drawing |-> 3,
          Crossing |-> 18, FarBank |-> 4, Picnic |-> 4, First |-> 2, Second |-> 2,
          Berry |-> 0, Bell |-> 0, Ball |-> 2, Fox |-> 3, Turtle |-> 3, Glow |-> 2, Invention |-> 3]
Length == [Nest |-> 0, Egg |-> 1, Hatch |-> 0,
           Survey |-> 2, Rings |-> 2, Oak |-> 0, Balance |-> 3, Drawing |-> 1,
           Crossing |-> 3, FarBank |-> 2, Picnic |-> 2, First |-> 1, Second |-> 1,
           Berry |-> 1, Bell |-> 2, Ball |-> 0, Fox |-> 1, Turtle |-> 1, Glow |-> 2, Invention |-> 1]
Ranger == {"Survey","Drawing","FarBank","Fox","Turtle","Egg"} \cup Outings
Lab == {"Rings","Balance","Glow","Invention"}
Large == {"Crossing","Picnic"}
Slots == {Ranger, Lab, Large, {"Berry"}, {"Bell"}}
Needs(p) == CASE p = "Oak" -> {"Survey"}
              [] p = "Egg" -> {"Nest"}
              [] p = "Hatch" -> {"Egg"}
              [] p = "Crossing" -> {"Balance","Drawing"}
              [] p = "FarBank" -> {"Crossing"}
              [] p = "Second" -> {"First"}
              [] OTHER -> {}
Owned == {p \in Menu : start[p] >= 0}
Busy == Owned \ done
Due(p) == start[p] + Length[p]
InitialFunds == CASE save.route = "Garden" -> 3
                  [] save.route = "Dragon" -> 5
                  [] save.route = "Valley" -> 8
                  [] OTHER -> 100

Init ==
    /\ save \in Saves
    /\ seen = {} /\ turn = 0 /\ paid = 37 /\ wallet = InitialFunds
    /\ start = [p \in Menu |-> -1] /\ done = {} /\ orders = {}

\* The first pair can finish in either order. Later side IDs are canonical.
\* Replaying any prior ID is possible even with new projects in flight.
Deliver(id) ==
    IF id \in seen THEN UNCHANGED vars
    ELSE LET face == IF id = 1 THEN 10 ELSE 5
             credit == IF paid + face > 40 THEN 40 - paid ELSE face
         IN /\ seen' = seen \cup {id} /\ turn' = turn + 1
            /\ wallet' = wallet + credit /\ paid' = paid + credit
            /\ done' = done \cup {p \in Busy \cap Lab : Due(p) <= turn'}
            /\ UNCHANGED <<save, start, orders>>

CanStart(p) ==
    /\ p \notin Owned /\ Needs(p) \subseteq done
    /\ p \in {"Survey","Rings"} => MapOpen
    /\ \A slot \in Slots : p \in slot => Busy \cap slot = {}
    /\ wallet >= Price[p]

Buy(p) ==
    /\ CanStart(p)
    /\ start' = [start EXCEPT ![p] = turn]
    /\ wallet' = wallet - Price[p]
    /\ done' = IF Length[p] = 0 THEN done \cup {p} ELSE done
    /\ UNCHANGED <<save, seen, turn, paid>>

\* Two requests for the same destination. A lost reply can bring back
\* either the old key or a fresh key with an obsolete expected cycle.
Send(key, cycle) ==
    LET current == Cardinality(Owned \cap Outings)
    IN IF current = 2 \/ key \in {o.key : o \in orders}
          \/ (cycle # current /\ ~AcceptStale)
       THEN UNCHANGED vars
       ELSE /\ Buy(IF current = 0 THEN "First" ELSE "Second")
            /\ orders' = orders \cup {[key |-> key, expected |-> cycle, actual |-> current]}

Collect(p) ==
    /\ p \in Busy \ Lab /\ Due(p) <= turn
    /\ done' = done \cup {p}
    /\ UNCHANGED <<save, seen, turn, paid, wallet, start, orders>>

Next ==
    \/ \E id \in seen \cup {1,2} : Deliver(id)
    \/ /\ turn >= 2 /\ \E p \in Busy : Due(p) > turn
       /\ Deliver(turn + 1)
    \/ \E p \in Menu \ Outings : Buy(p) /\ UNCHANGED orders
    \/ save.route = "Garden" /\ \E k \in 1..2, c \in 0..Cardinality(orders) : Send(k,c)
    \/ \E p \in Menu : Collect(p)

Spec == Init /\ [][Next]_vars /\ WF_vars(Next)

FreshOrders ==
    /\ \A o \in orders : o.expected = o.actual
    /\ Cardinality({o.key : o \in orders}) = Cardinality(Owned \cap Outings)

RECURSIVE Cost(_)
Cost(items) == IF items = {} THEN 0
               ELSE LET p == CHOOSE x \in items : TRUE IN Price[p] + Cost(items \ {p})
ClockAndFunds ==
    /\ turn = Cardinality(seen)
    /\ paid = (IF seen = {} THEN 37 ELSE 40)
    /\ wallet >= 0 /\ wallet + Cost(Owned) = InitialFunds + paid - 37

Projects ==
    /\ "Egg" \in Owned => "Nest" \in done
    /\ "Hatch" \in Owned => "Egg" \in done /\ turn > start["Egg"]
    /\ done \subseteq Owned
    /\ \A slot \in Slots : Cardinality(slot \cap Busy) <= 1
    /\ \A p \in done : Due(p) <= turn
    /\ \A p \in Busy \cap Lab : Due(p) > turn
    /\ \A p \in Owned :
        /\ start[p] <= turn
        /\ Needs(p) \subseteq done
        /\ \A q \in Needs(p) : Due(q) <= start[p]
    /\ save.route \in {"Repeat","NoLodge"} => Owned = {}

Preserved ==
    /\ done \subseteq done'
    /\ \A p \in Owned : start'[p] = start[p]
    /\ \A p \in Owned' \ Owned : start'[p] = turn /\ Needs(p) \subseteq done
    /\ seen # seen' => done' \ done \subseteq Lab
    /\ seen = seen' => turn' = turn
History == [][Preserved]_vars

\* Finite work and weak fairness exclude an infinite run of retries.
Recovery == <>(done = (IF save.route \in {"Repeat","NoLodge"} THEN {} ELSE Menu))
=============================================================================
