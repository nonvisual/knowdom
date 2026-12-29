---------------------------- MODULE DailyPractice ----------------------------
EXTENDS Integers, Sequences

CONSTANT Fault
VARIABLES school, day, scheduled, sessions, selected, erased, reply, recovery, compact
state == <<school, day, scheduled, sessions, selected, erased>>
routine == <<state, reply>>
vars == <<routine, recovery, compact>>
InitBase ==
    /\ school = "Absent"
    /\ day = 1
    /\ scheduled = TRUE
    /\ sessions = <<>>
    /\ selected = 0
    /\ erased = FALSE
    /\ reply = 0

\* One representative final question per mission. Position is the stable ID.
\* The detailed branch checks prompt/retry/help with two IDs; the compact
\* branch keeps four IDs for longer journeys and settlement through the cap.
ids == 1..Len(sessions)
last == Len(sessions)
current == sessions[selected]
Open(s) == s.phase \in {"Prompt", "Retry"}
Slots == {"Main", "Side"}
Matches(slot, onDay, i) == sessions[i].slot = slot /\ sessions[i].date = onDay
HasMain(onDay, through) == \E i \in 1..through : Matches("Main", onDay, i)
OpenSlot(slot) == {i \in ids : Matches(slot, day, i) /\ Open(sessions[i])}
DoneToday == \E i \in ids : sessions[i].date = day /\ sessions[i].credit
allowed == IF school = "Confirmed" THEN {"Curriculum", "School"} ELSE {"Curriculum"}
Inputs(effect, normal) ==
    IF Fault = effect /\ school = "Pending" THEN normal \cup {"Draft"} ELSE normal

Allocate(slot, length, sourceKind) ==
    /\ \E source \in Inputs("Exercise", {sourceKind}) :
         sessions' = Append(sessions,
            [date |-> day, slot |-> slot, length |-> length, phase |-> "Prompt", source |-> source,
             replaced |-> FALSE, help |-> {}, attempts |-> 0, assessment |-> "None",
             outcome |-> "None", reward |-> "None", grants |-> 0, paid |-> 0, credit |-> FALSE])
    /\ reply' = last + 1
    /\ UNCHANGED <<school, day, scheduled, selected, erased>>

CanAllocate(slot) == ~erased /\ OpenSlot(slot) = {} /\ last < (IF compact THEN 4 ELSE 2)
StartMain ==
    CanAllocate("Main") /\ scheduled /\ ~HasMain(day, last) /\
    Allocate("Main", 12, "Curriculum")
StartGenerated ==
    /\ CanAllocate("Side")
    /\ \E length \in (IF compact THEN {6, 12} ELSE {6}) :
         Allocate("Side", length, "Curriculum")
StartSchool ==
    CanAllocate("Side") /\ school = "Confirmed" /\ Allocate("Side", 12, "School")

\* Only today's entry in the weekday schedule affects allocation.
EditSchedule ==
    /\ ~erased /\ scheduled' = ~scheduled
    /\ UNCHANGED <<school, day, sessions, selected, erased>>

Review ==
    /\ ~erased
    /\ CASE school = "Absent" -> school' = "Pending"
         [] school = "Pending" -> school' \in {"Confirmed", "Discarded", "TopicsOnly"}
         [] school = "TopicsOnly" -> school' = "Discarded"
         [] OTHER -> FALSE
    /\ UNCHANGED <<day, scheduled, sessions, selected, erased>>

ReturnTomorrow ==
    /\ ~erased /\ day = 1
    /\ day' = 2 /\ selected' = 0
    /\ scheduled' \in BOOLEAN
    /\ sessions' = [i \in ids |-> IF Open(sessions[i])
                                     THEN [sessions[i] EXCEPT !.phase = "Interrupted"]
                                     ELSE sessions[i]]
    /\ UNCHANGED <<school, erased>>

Erase ==
    /\ ~erased /\ erased' = TRUE
    /\ sessions' = <<>> /\ school' = "Absent" /\ selected' = 0
    /\ scheduled' = TRUE
    /\ UNCHANGED day

Save(s) ==
    /\ sessions' = [sessions EXCEPT ![selected] = s]
    /\ selected' = IF Open(s) THEN selected ELSE 0
    /\ UNCHANGED <<school, day, scheduled, erased>>

Help ==
    /\ current.phase = "Prompt"
    /\ \E kind \in {"Hint", "Example"} :
         Save([current EXCEPT !.help = @ \cup {kind}])

\* Abstract the planner's two possible outcomes at the final prompt.
\* A second deferral has no other curriculum topic left.
Defer ==
    /\ current.source = "Curriculum" /\ current.phase = "Prompt"
    /\ \/ /\ ~current.replaced
          /\ Save([current EXCEPT !.replaced = TRUE, !.help = {}])
       \/ Save([current EXCEPT !.phase = "Stopped"])

Cap == 40
\* Seed prior earnings in the compact branch so a short trace can reach
\* the cap. Use representative main and mixed-page worksheet amounts.
PriorEarned(onDay) == IF compact /\ onDay = 1 THEN 37 ELSE 0
RECURSIVE MissionEarned(_, _)
MissionEarned(onDay, i) ==
    IF i = 0 THEN 0
    ELSE MissionEarned(onDay, i-1) + (IF sessions[i].date = onDay THEN sessions[i].paid ELSE 0)
Earned(onDay) == PriorEarned(onDay) + MissionEarned(onDay, last)
FaceValue(s) ==
    CASE s.slot = "Main" -> 10
      [] s.source = "School" -> 7
      [] s.length = 6 -> 2
      [] OTHER -> 5
Payment(s) ==
    LET remaining == Cap - Earned(s.date)
        amount == FaceValue(s)
    IN IF amount < remaining THEN amount ELSE remaining

Answer ==
    \E evidence \in Inputs("Assessment", {current.source}), correct \in BOOLEAN :
      /\ (~compact \/ correct)
      /\ LET attempt == [current EXCEPT !.attempts = @ + 1, !.assessment = evidence]
             outcome == IF ~correct THEN "Revealed"
                        ELSE IF current.help # {} \/ current.phase = "Retry"
                             THEN "Assisted" ELSE "Independent"
         IN IF ~correct /\ current.phase = "Prompt"
            THEN Save([attempt EXCEPT !.phase = "Retry"])
            ELSE \E cause \in Inputs("Reward", {current.source}) :
                   Save([attempt EXCEPT !.phase = "Complete", !.outcome = outcome,
                                        !.reward = cause, !.grants = @ + 1,
                                        !.paid = Payment(current), !.credit = (current.slot = "Main")])

\* Start after a racing commit returns that slot's ID, not the other slot's.
Join(slot) == reply' \in OpenSlot(slot) /\ UNCHANGED state
\* Same-key replay (including a late delivery) is a read of its original
\* mission, not a write or a change to the mission the child is viewing.
Replay ==
    /\ reply' \in ids
    /\ UNCHANGED state

Focus ==
    /\ selected' \in {0} \cup OpenSlot("Main") \cup OpenSlot("Side")
    /\ UNCHANGED <<school, day, scheduled, sessions, erased>>

Practice ==
    /\ selected \in ids
    /\ Open(current)
    /\ (Answer \/ (~compact /\ (Help \/ Defer)))

NextRoutine ==
    \/ StartMain \/ StartGenerated \/ StartSchool
    \/ (\E slot \in Slots : Join(slot)) \/ Replay
    \/ (EditSchedule \/ Review \/ ReturnTomorrow \/ Erase \/ Focus \/ Practice) /\ reply' = 0

\* An independent bounded branch avoids multiplying the round/calendar graph
\* by the number of question histories. Here the prefix records final verdicts,
\* and the stage describes the next saved slot. Eligibility abstracts available
\* verified, unpaused questions; the normal branch still models topic deferral.
RecoveryInit ==
    \E size \in 1..4, source \in {"Curriculum", "School"},
       canGuide \in BOOLEAN, canTry \in BOOLEAN :
        recovery = <<[size |-> size, source |-> source,
                       canGuide |-> canGuide, canTry |-> canTry,
                       stage |-> "Ordinary", results |-> <<>>,
                       aided |-> FALSE, paused |-> FALSE, grants |-> 0]>>

r == recovery[1]
RecoveryPut(value) == recovery' = <<value>> /\ UNCHANGED state
RecoverySave(value) == RecoveryPut(value) /\ reply' = 0
UsedGuide == \E i \in 1..Len(r.results) : r.results[i].stage = "Guide"
RecoveryStage(verdict) ==
    CASE r.source = "School" -> "Ordinary"
      [] r.stage = "Guide" ->
             IF verdict = "Assisted" /\ r.canTry THEN "Fresh" ELSE "Familiar"
      [] r.stage = "Familiar" -> "Familiar"
      [] verdict = "Revealed" ->
             IF r.stage = "Ordinary" /\ ~UsedGuide /\ r.canGuide
             THEN "Guide" ELSE "Familiar"
      [] OTHER -> "Ordinary"

RecoveryAnswer ==
    \E verdict \in {"Revealed", IF r.aided THEN "Assisted" ELSE "Independent"} :
        LET results == Append(r.results, [stage |-> r.stage, verdict |-> verdict])
            stage == IF Len(results) = r.size THEN "Done" ELSE RecoveryStage(verdict)
        IN RecoverySave([r EXCEPT !.results = results, !.stage = stage,
                                  !.aided = (stage = "Guide"), !.grants = IF stage = "Done" THEN 1 ELSE 0])

RecoveryNext ==
    \/ /\ reply' \in 1..Len(r.results)
       /\ UNCHANGED <<state, recovery>>
    \/ /\ r.stage # "Done"
       /\ \/ RecoverySave([r EXCEPT !.paused = ~@])
          \/ /\ ~r.paused
             /\ (RecoverySave([r EXCEPT !.aided = TRUE]) \/ RecoveryAnswer)

Init ==
    /\ InitBase
    /\ \/ recovery = <<>> /\ compact = FALSE
       \/ Fault = "None" /\ recovery = <<>> /\ compact = TRUE
       \/ Fault = "None" /\ RecoveryInit /\ compact = FALSE
Next ==
    /\ UNCHANGED compact
    /\ IF recovery = <<>> THEN NextRoutine /\ UNCHANGED recovery ELSE RecoveryNext
Spec == Init /\ [][Next]_vars

TrustedSources ==
    \A i \in ids :
        LET s == sessions[i] IN
        /\ s.source \in allowed
        /\ s.assessment \in {"None", s.source}
        /\ s.reward \in {"None", s.source}

RoutineSafety ==
    /\ (erased => sessions = <<>> /\ school = "Absent" /\ scheduled)
    /\ selected \in {0} \cup OpenSlot("Main") \cup OpenSlot("Side")
    /\ \A slot \in Slots : \A i, j \in OpenSlot(slot) : i = j
    /\ \A d \in 1..day : Earned(d) \in 0..Cap
    /\ \A i \in ids :
         LET s == sessions[i] IN
         /\ s.slot \in Slots
         /\ (Open(s) => s.date = day)
         /\ (s.phase = "Interrupted" => s.date < day)
         /\ (s.replaced \/ s.phase = "Stopped" => s.source = "Curriculum")
         /\ (s.phase = "Stopped" => s.attempts = 0)
         /\ (s.slot = "Main" => s.source = "Curriculum" /\ ~HasMain(s.date, i-1))
         /\ (s.slot = "Side" => s.length \in {6, 12})
         /\ (s.source = "School" => s.slot = "Side" /\ s.length = 12)
         /\ s.credit = (s.phase = "Complete" /\ s.slot = "Main")
         /\ s.attempts \in 0..2
         /\ (s.phase = "Prompt" => s.attempts = 0)
         /\ (s.phase = "Retry" => s.attempts = 1)
         /\ (s.assessment = "None") = (s.attempts = 0)
         /\ (s.outcome = "Independent" => s.help = {} /\ s.attempts = 1)
         /\ (s.outcome = "Assisted" => s.help # {} \/ s.attempts = 2)
         /\ (s.outcome = "Revealed" => s.attempts = 2)
         /\ IF s.phase = "Complete"
            THEN s.grants = 1 /\ s.reward # "None" /\ s.outcome # "None" /\ s.attempts > 0
                 /\ s.paid \in 0..FaceValue(s)
            ELSE s.grants = 0 /\ s.reward = "None" /\ s.outcome = "None" /\ s.paid = 0

RecoverySafety ==
    /\ Len(r.results) <= r.size
    /\ (r.stage = "Done") = (Len(r.results) = r.size)
    /\ r.grants = IF Len(r.results) = r.size THEN 1 ELSE 0
    /\ (r.stage = "Guide" => r.aided /\ r.canGuide)
    /\ (r.stage = "Fresh" => r.canTry /\ Len(r.results) > 0 /\
           r.results[Len(r.results)] = [stage |-> "Guide", verdict |-> "Assisted"])
    /\ (r.source = "School" => r.stage \in {"Ordinary", "Done"})
    /\ \A i \in 1..Len(r.results) :
         LET item == r.results[i]
         IN /\ (r.source = "School" => item.stage = "Ordinary")
            /\ (item.stage = "Guide" =>
                  item.verdict # "Independent" /\
                  \A j \in 1..(i-1) : r.results[j].stage # "Guide")
            /\ (item.stage = "Fresh" => i > 1 /\
                  r.results[i-1] = [stage |-> "Guide", verdict |-> "Assisted"])

SessionSafety == IF recovery = <<>> THEN RoutineSafety ELSE RecoverySafety

RoutineHistory ==
    ~erased' =>
       /\ Len(sessions') \in last..(last+1)
       /\ (reply' # 0 /\ Len(sessions') = last => reply' \in ids /\ state' = state)
       /\ (scheduled' # scheduled /\ day' = day => sessions' = sessions)
       /\ (selected' # selected /\ selected' # 0 => sessions' = sessions)
       /\ (Len(sessions') > last =>
             LET added == sessions'[last+1] IN
             /\ reply' = last + 1 /\ added.source \in allowed
             /\ added.date = day /\ OpenSlot(added.slot) = {}
             /\ (added.slot = "Main" => scheduled /\ ~HasMain(day, last))
             /\ UNCHANGED <<school, day, scheduled, selected>>)
       /\ (day' = day /\ DoneToday => DoneToday')
       /\ \A i \in ids :
            LET a == sessions[i]
                b == sessions'[i]
            IN IF ~Open(a) THEN a = b
               ELSE IF day' # day THEN b = [a EXCEPT !.phase = "Interrupted"]
               ELSE /\ a.source = b.source /\ a.date = b.date /\ a.slot = b.slot /\ a.length = b.length
                    /\ (i # selected \/ (selected' # selected /\ Open(b)) \/
                        Len(sessions') > last => a = b)
                    /\ (b.phase = "Complete" =>
                          b.paid = Payment(a) /\ b.attempts = a.attempts + 1)
                    /\ IF a.replaced # b.replaced
                       THEN a.phase = "Prompt" /\ ~a.replaced /\
                            b = [a EXCEPT !.replaced = TRUE, !.help = {}]
                       ELSE /\ a.help \subseteq b.help
                            /\ (a.help # b.help => a.phase = "Prompt" /\ b = [a EXCEPT !.help = b.help])
                    /\ (b.phase = "Stopped" => a.phase = "Prompt" /\ b = [a EXCEPT !.phase = "Stopped"])
                    /\ b.attempts \in a.attempts..(a.attempts+1)

RecoveryHistory ==
    LET b == recovery'[1]
        n == Len(r.results)
        m == Len(b.results)
    IN /\ b.size = r.size /\ b.source = r.source
       /\ b.canGuide = r.canGuide /\ b.canTry = r.canTry
       /\ (reply' # 0 => recovery' = recovery /\ reply' \in 1..n)
       /\ (r.paused \/ b.paused => b = [r EXCEPT !.paused = b.paused])
       /\ m \in n..(n+1)
       /\ SubSeq(b.results, 1, n) = r.results
       /\ (m = n => b.stage = r.stage /\ b.grants = r.grants)
       /\ (m = n+1 =>
            /\ b.results[m].stage = r.stage
            /\ (b.results[m].verdict # "Revealed" =>
                  (b.results[m].verdict = "Assisted") = r.aided)
            /\ (b.stage = "Fresh" => ~b.aided)
            /\ (m < r.size /\ r.source = "Curriculum" =>
                 /\ (r.stage = "Ordinary" /\ b.results[m].verdict = "Revealed" =>
                       IF ~UsedGuide /\ r.canGuide THEN b.stage = "Guide" ELSE b.stage = "Familiar")
                 /\ (r.stage = "Guide" =>
                       IF b.results[m].verdict = "Assisted" /\ r.canTry
                       THEN b.stage = "Fresh" ELSE b.stage = "Familiar")
                 /\ (r.stage = "Fresh" /\ b.results[m].verdict = "Revealed" =>
                       b.stage = "Familiar")
                 /\ (r.stage = "Familiar" => b.stage = "Familiar")))

FrozenHistory ==
    [][IF recovery = <<>> THEN RoutineHistory ELSE RecoveryHistory]_vars

\* Both curriculum starts are requested. Neither waits for completion of
\* the other slot or an upload/review. Main is not requested on days off.
RequestMain == StartMain /\ UNCHANGED <<compact, recovery>>
RequestSide == StartGenerated /\ UNCHANGED <<compact, recovery>>
DayOff == ~HasMain(day, last) /\ scheduled /\ EditSchedule /\ reply' = 0 /\
          UNCHANGED <<compact, recovery>>
Upload == school = "Absent" /\ Review /\ reply' = 0 /\ UNCHANGED <<compact, recovery>>
Independent ==
    /\ InitBase /\ recovery = <<>> /\ compact = FALSE
    /\ [][RequestMain \/ RequestSide \/ DayOff \/ Upload]_vars
    /\ WF_vars(RequestMain) /\ WF_vars(RequestSide)
CanStart ==
    <>(OpenSlot("Side") # {} /\ (~scheduled \/ OpenSlot("Main") # {}))
=============================================================================
