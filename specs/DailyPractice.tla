---------------------------- MODULE DailyPractice ----------------------------
EXTENDS Integers, Sequences

CONSTANT Fault
VARIABLES school, day, scheduled, sessions, paused, erased, reply
state == <<school, day, scheduled, sessions, paused, erased>>
vars == <<state, reply>>
Init ==
    /\ school = "Absent"
    /\ day = 1
    /\ scheduled = TRUE
    /\ sessions = <<>>
    /\ paused = FALSE
    /\ erased = FALSE
    /\ reply = 0

\* One representative final question per session. Position is the stable ID.
ids == 1..Len(sessions)
last == Len(sessions)
current == sessions[last]
active == IF last = 0 THEN FALSE ELSE current.phase \in {"Prompt", "Retry"}
DayKinds == {"Daily", "Voluntary"}
DayRound(onDay, i) == sessions[i].date = onDay /\ sessions[i].kind \in DayKinds
HasDayRound(onDay, through) ==
    \E i \in 1..through : DayRound(onDay, i) /\ sessions[i].phase # "Stopped"
DayRoundDone(onDay, through) ==
    \E i \in 1..through : DayRound(onDay, i) /\ sessions[i].phase = "Complete"
LatestCompleted(onDay, after, through) ==
    /\ after \in 1..through
    /\ sessions[after].date = onDay /\ sessions[after].phase = "Complete"
    /\ \A i \in (after+1)..through :
         sessions[i].date # onDay \/ sessions[i].phase # "Complete"
allowed == IF school = "Confirmed" THEN {"Curriculum", "School"} ELSE {"Curriculum"}
Inputs(effect, normal) ==
    IF Fault = effect /\ school = "Pending" THEN normal \cup {"Draft"} ELSE normal

Allocate(kind, after, sources) ==
    /\ \E source \in Inputs("Exercise", sources) :
         sessions' = Append(sessions,
            [date |-> day, kind |-> kind, after |-> after, phase |-> "Prompt", source |-> source,
             replaced |-> FALSE, help |-> {}, attempts |-> 0, assessment |-> "None",
             outcome |-> "None", reward |-> "None", grants |-> 0])
    /\ UNCHANGED <<school, day, scheduled, paused, erased>>

CanAllocate == ~erased /\ ~active /\ last < 2
StartDayRound ==
    /\ CanAllocate /\ ~HasDayRound(day, last)
    /\ Allocate(IF scheduled THEN "Daily" ELSE "Voluntary", 0, {"Curriculum"})
StartExtra(after) ==
    /\ CanAllocate /\ DayRoundDone(day, last) /\ LatestCompleted(day, after, last)
    /\ Allocate("Extra", after, {"Curriculum"})
StartSchool == CanAllocate /\ school = "Confirmed" /\ Allocate("School", 0, {"School"})
Start == StartDayRound \/ StartSchool \/ (\E after \in ids : StartExtra(after))

\* Only today's entry in the weekday schedule affects allocation.
EditSchedule ==
    /\ ~erased /\ scheduled' = ~scheduled
    /\ UNCHANGED <<school, day, sessions, paused, erased>>

Review ==
    /\ ~erased
    /\ CASE school = "Absent" -> school' = "Pending"
         [] school = "Pending" -> school' \in {"Confirmed", "Discarded", "TopicsOnly"}
         [] school = "TopicsOnly" -> school' = "Discarded"
         [] OTHER -> FALSE
    /\ UNCHANGED <<day, scheduled, sessions, paused, erased>>

ReturnTomorrow ==
    /\ ~erased /\ day = 1
    /\ day' = 2 /\ paused' = FALSE
    /\ scheduled' \in BOOLEAN
    /\ sessions' = IF active THEN [sessions EXCEPT ![last].phase = "Interrupted"]
                             ELSE sessions
    /\ UNCHANGED <<school, erased>>

Erase ==
    /\ ~erased /\ erased' = TRUE
    /\ sessions' = <<>> /\ school' = "Absent" /\ paused' = FALSE
    /\ scheduled' = TRUE
    /\ UNCHANGED day

Save(s) ==
    /\ sessions' = [sessions EXCEPT ![last] = s]
    /\ UNCHANGED <<school, day, scheduled, paused, erased>>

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

Answer ==
    \E evidence \in Inputs("Assessment", {current.source}), correct \in BOOLEAN :
      LET attempt == [current EXCEPT !.attempts = @ + 1, !.assessment = evidence]
          outcome == IF ~correct THEN "Revealed"
                     ELSE IF current.help # {} \/ current.phase = "Retry"
                          THEN "Assisted" ELSE "Independent"
      IN IF ~correct /\ current.phase = "Prompt"
         THEN Save([attempt EXCEPT !.phase = "Retry"])
         ELSE \E cause \in Inputs("Reward", {current.source}) :
                Save([attempt EXCEPT !.phase = "Complete", !.outcome = outcome,
                                     !.reward = cause, !.grants = @ + 1])

\* A racing start returns the active ID. A lost response can be replayed
\* for any saved ID, including an old one after rollover.
Replay ==
    /\ reply' \in ids
    /\ UNCHANGED state

Practice ==
    /\ active
    /\ \/ /\ paused' = ~paused
          /\ UNCHANGED <<school, day, scheduled, sessions, erased>>
       \/ /\ ~paused
          /\ (Help \/ Answer \/ Defer)

Next ==
    Replay \/ ((Start \/ EditSchedule \/ Review \/ ReturnTomorrow \/ Erase \/ Practice)
               /\ reply' = 0)
Spec == Init /\ [][Next]_vars

TrustedSources ==
    \A i \in ids :
        LET s == sessions[i] IN
        /\ s.source \in allowed
        /\ s.assessment \in {"None", s.source}
        /\ s.reward \in {"None", s.source}

SessionSafety ==
    /\ (erased => sessions = <<>> /\ school = "Absent" /\ scheduled)
    /\ (paused => active)
    /\ \A i \in ids :
         LET s == sessions[i] IN
         /\ (s.phase \in {"Prompt", "Retry"} => i = last /\ s.date = day)
         /\ (s.phase = "Interrupted" => s.date < day)
         /\ (s.replaced \/ s.phase = "Stopped" => s.source = "Curriculum")
         /\ (s.phase = "Stopped" => s.attempts = 0)
         /\ (s.kind \in DayKinds => ~HasDayRound(s.date, i-1))
         /\ IF s.kind = "Extra"
            THEN DayRoundDone(s.date, i-1) /\ LatestCompleted(s.date, s.after, i-1)
            ELSE s.after = 0
         /\ s.attempts \in 0..2
         /\ (s.phase = "Prompt" => s.attempts = 0)
         /\ (s.phase = "Retry" => s.attempts = 1)
         /\ (s.assessment = "None") = (s.attempts = 0)
         /\ (s.outcome = "Independent" => s.help = {} /\ s.attempts = 1)
         /\ (s.outcome = "Assisted" => s.help # {} \/ s.attempts = 2)
         /\ (s.outcome = "Revealed" => s.attempts = 2)
         /\ IF s.phase = "Complete"
            THEN s.grants = 1 /\ s.reward # "None" /\ s.outcome # "None" /\ s.attempts > 0
            ELSE s.grants = 0 /\ s.reward = "None" /\ s.outcome = "None"

FrozenHistory ==
    [][~erased' =>
       /\ (reply' # 0 => reply' \in ids /\ state' = state)
       /\ Len(sessions') >= last
       /\ (active => Len(sessions') = last)
       /\ (scheduled' # scheduled /\ day' = day => sessions' = sessions)
       /\ (Len(sessions') > last =>
             LET added == sessions'[last+1] IN
             /\ Len(sessions') = last + 1 /\ added.source \in allowed
             /\ (added.kind \in DayKinds => (added.kind = "Daily") = scheduled)
             /\ (added.kind = "Extra" => LatestCompleted(day, added.after, last)))
       /\ \A i \in ids :
            LET a == sessions[i]
                b == sessions'[i]
            IN IF a.phase \in {"Complete", "Interrupted", "Stopped"} THEN a = b
               ELSE IF day' # day THEN b = [a EXCEPT !.phase = "Interrupted"]
               ELSE /\ a.source = b.source /\ a.date = b.date /\ a.kind = b.kind /\ a.after = b.after
                    /\ (paused \/ paused' => a = b)
                    /\ IF a.replaced # b.replaced
                       THEN a.phase = "Prompt" /\ ~a.replaced /\
                            b = [a EXCEPT !.replaced = TRUE, !.help = {}]
                       ELSE /\ a.help \subseteq b.help
                            /\ (a.help # b.help => a.phase = "Prompt" /\ b = [a EXCEPT !.help = b.help])
                    /\ (b.phase = "Stopped" => a.phase = "Prompt" /\ b = [a EXCEPT !.phase = "Stopped"])
                    /\ b.attempts \in a.attempts..(a.attempts+1)]_vars

\* A child requests the first curriculum round and stays on the same day.
\* Neither setting requires a prior completion, upload or confirmation.
Request == StartDayRound /\ reply' = 0
DayOff == last = 0 /\ scheduled /\ EditSchedule /\ reply' = 0
Upload == school = "Absent" /\ Review /\ reply' = 0
Independent == Init /\ [][Request \/ DayOff \/ Upload]_vars /\ WF_vars(Request)
CanStart == <>(last = 1 /\ active /\ current.source = "Curriculum")
=============================================================================
