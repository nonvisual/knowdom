---------------------------- MODULE DailyPractice ----------------------------
EXTENDS Integers, Sequences

CONSTANT Fault
VARIABLES school, day, sessions, paused, erased, reply
state == <<school, day, sessions, paused, erased>>
vars == <<state, reply>>
Init ==
    /\ school = "Absent"
    /\ day = 1
    /\ sessions = <<>>
    /\ paused = FALSE
    /\ erased = FALSE
    /\ reply = 0

\* One representative final question per session. Position is the stable ID.
ids == 1..Len(sessions)
last == Len(sessions)
current == sessions[last]
active == IF last = 0 THEN FALSE ELSE current.phase \in {"Prompt", "Retry"}
done == \E i \in ids : sessions[i].date = day /\ sessions[i].phase = "Complete"
allowed == IF school = "Confirmed" THEN {"Curriculum", "School"} ELSE {"Curriculum"}
Inputs(effect, normal) ==
    IF Fault = effect /\ school = "Pending" THEN normal \cup {"Draft"} ELSE normal

Start ==
    /\ ~erased /\ ~active /\ last < 2
    /\ \E source \in Inputs("Exercise", allowed) :
         sessions' = Append(sessions,
            [date |-> day, extra |-> done, phase |-> "Prompt", source |-> source,
             help |-> {}, attempts |-> 0, assessment |-> "None",
             outcome |-> "None", reward |-> "None", grants |-> 0])
    /\ UNCHANGED <<school, day, paused, erased>>

Review ==
    /\ ~erased
    /\ CASE school = "Absent" -> school' = "Pending"
         [] school = "Pending" -> school' \in {"Confirmed", "Discarded"}
         [] OTHER -> FALSE
    /\ UNCHANGED <<day, sessions, paused, erased>>

ReturnTomorrow ==
    /\ ~erased /\ day = 1
    /\ day' = 2 /\ paused' = FALSE
    /\ sessions' = IF active THEN [sessions EXCEPT ![last].phase = "Interrupted"]
                             ELSE sessions
    /\ UNCHANGED <<school, erased>>

Erase ==
    /\ ~erased /\ erased' = TRUE
    /\ sessions' = <<>> /\ school' = "Absent" /\ paused' = FALSE
    /\ UNCHANGED day

Save(s) ==
    /\ sessions' = [sessions EXCEPT ![last] = s]
    /\ UNCHANGED <<school, day, paused, erased>>

Help ==
    /\ current.phase = "Prompt"
    /\ \E kind \in {"Hint", "Example"} :
         Save([current EXCEPT !.help = @ \cup {kind}])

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
          /\ UNCHANGED <<school, day, sessions, erased>>
       \/ /\ ~paused
          /\ (Help \/ Answer)

Next == Replay \/ ((Start \/ Review \/ ReturnTomorrow \/ Erase \/ Practice) /\ reply' = 0)
Spec == Init /\ [][Next]_vars

TrustedSources ==
    \A i \in ids :
        LET s == sessions[i] IN
        /\ s.source \in allowed
        /\ s.assessment \in {"None", s.source}
        /\ s.reward \in {"None", s.source}

SessionSafety ==
    /\ (erased => sessions = <<>> /\ school = "Absent")
    /\ (paused => active)
    /\ \A i \in ids :
         LET s == sessions[i] IN
         /\ (s.phase \in {"Prompt", "Retry"} => i = last /\ s.date = day)
         /\ (s.phase = "Interrupted" => s.date < day)
         /\ s.extra = (\E j \in 1..(i-1) :
                sessions[j].date = s.date /\ sessions[j].phase = "Complete")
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
       /\ (Len(sessions') > last =>
             Len(sessions') = last + 1 /\ sessions'[last+1].source \in allowed)
       /\ \A i \in ids :
            LET a == sessions[i]
                b == sessions'[i]
            IN IF a.phase \in {"Complete", "Interrupted"} THEN a = b
               ELSE IF day' # day THEN b = [a EXCEPT !.phase = "Interrupted"]
               ELSE /\ a.source = b.source /\ a.date = b.date
                    /\ (paused \/ paused' => a = b)
                    /\ a.help \subseteq b.help
                    /\ (a.help # b.help => a.phase = "Prompt" /\ b = [a EXCEPT !.help = b.help])
                    /\ b.attempts \in a.attempts..(a.attempts+1)]_vars

\* A child requests a start and stays on the same day. No upload,
\* confirmation, clock advance or erasure is required for progress.
Request == Start /\ reply' = 0
Upload == school = "Absent" /\ Review /\ reply' = 0
Independent == Init /\ [][Request \/ Upload]_vars /\ WF_vars(Request)
CanStart == <>(last = 1 /\ active /\ current.source = "Curriculum")
=============================================================================
