---------------------------- MODULE ArtifactPipeline ----------------------------
EXTENDS Integers, FiniteSets

CONSTANTS LastUploadHour, AcceptTicket(_, _)
VARIABLES artifacts, issued, hour, erased

vars == <<artifacts, issued, hour, erased>>
Captures == 1..2
Hashes == 1..2
NoHour == -1
MaxAttempts == 3
Pending == {"Uploaded", "ExtractionQueued", "Extracting", "AwaitingRetry",
            "ExtractionFailed", "DraftReady", "AwaitingParentReview"}
Drafts == {"Incomplete", "Correctable", "Usable"}

Empty == [phase |-> "Empty", hash |-> 0, uploaded |-> NoHour, disposed |-> NoHour,
          photo |-> FALSE, draft |-> "None", draftTicket |-> 0,
          receipt |-> FALSE, gaps |-> 0, plans |-> 0, started |-> FALSE, grants |-> 0]

Init ==
    /\ artifacts = [id \in Captures |-> Empty]
    /\ issued = [id \in Captures |-> 0]
    /\ hour = 0
    /\ erased = FALSE

UploadDeadline(a) == a.uploaded + 1
PhotoReadable(a) == a.photo /\ hour < UploadDeadline(a)
RawCleared(a) == ~a.photo /\ a.draft = "None" /\ a.draftTicket = 0
ClearRaw(a) == [a EXCEPT !.photo = FALSE, !.draft = "None", !.draftTicket = 0]
Disposition(a, phase) == [a EXCEPT !.phase = phase, !.disposed = hour]

ReservesHash(a) == a.phase \in Pending \cup {"Confirmed"}
ReservedWithHash(hash) ==
    {id \in Captures : artifacts[id].hash = hash /\ ReservesHash(artifacts[id])}

Update(id, a) ==
    /\ artifacts' = [artifacts EXCEPT ![id] = a]
    /\ UNCHANGED <<issued, hour, erased>>

Receive(id, hash) ==
    /\ ~erased
    /\ hour <= LastUploadHour
    /\ IF id = 1 THEN hour = 0 /\ hash = 1 ELSE artifacts[1] # Empty
    /\ artifacts[id] = Empty
    /\ LET duplicate == ReservedWithHash(hash) # {}
       IN Update(id, [Empty EXCEPT !.phase = IF duplicate THEN "RejectedDuplicate" ELSE "Uploaded",
                                    !.hash = hash, !.uploaded = hour, !.photo = ~duplicate])

Enqueue(id, a) ==
    /\ a.phase = "Uploaded"
    /\ Update(id, [a EXCEPT !.phase = "ExtractionQueued"])

ParentRetry(id, a) ==
    /\ a.phase = "ExtractionFailed"
    /\ PhotoReadable(a)
    /\ issued' = [issued EXCEPT ![id] = 0]
    /\ artifacts' = [artifacts EXCEPT ![id].phase = "ExtractionQueued"]
    /\ UNCHANGED <<hour, erased>>

StartAttempt(id, a) ==
    /\ a.phase \in {"ExtractionQueued", "AwaitingRetry", "Extracting"}
    /\ PhotoReadable(a)
    /\ issued[id] < MaxAttempts
    /\ issued' = [issued EXCEPT ![id] = @ + 1]
    /\ artifacts' = [artifacts EXCEPT ![id].phase = "Extracting"]
    /\ UNCHANGED <<hour, erased>>

FailAttempt(id, a, ticket) ==
    /\ a.phase = "Extracting"
    /\ ticket = issued[id]
    /\ IF issued[id] < MaxAttempts
          THEN Update(id, [a EXCEPT !.phase = "AwaitingRetry"])
          ELSE Update(id, [a EXCEPT !.phase = "ExtractionFailed"])

CurrentTicket(ticket, latest) == ticket = latest
AnyIssuedTicket(ticket, latest) == ticket \in 1..latest

CommitDraft(id, a, ticket, draft) ==
    /\ ~erased
    /\ a.phase = "Extracting"
    /\ PhotoReadable(a)
    /\ AcceptTicket(ticket, issued[id])
    /\ Update(id, [a EXCEPT !.phase = "DraftReady", !.draft = draft, !.draftTicket = ticket])

NotifyParent(id, a) ==
    /\ a.phase = "DraftReady"
    /\ Update(id, [a EXCEPT !.phase = "AwaitingParentReview"])

Confirm(id, a, correction) ==
    /\ a.phase = "AwaitingParentReview"
    /\ IF correction THEN a.draft = "Correctable" ELSE a.draft = "Usable"
    /\ Update(id, [Disposition(a, "Confirmed") EXCEPT !.receipt = TRUE])

Discard(id, a) ==
    /\ a.phase \in {"AwaitingParentReview", "ExtractionFailed"}
    /\ Update(id, Disposition(a, "Discarded"))

WriteGaps(id, a) ==
    /\ a.receipt
    /\ Update(id, [a EXCEPT !.gaps = IF @ = 0 THEN @ + 1 ELSE @])

WritePlan(id, a) ==
    /\ a.gaps > 0
    /\ Update(id, [a EXCEPT !.plans = IF @ = 0 THEN @ + 1 ELSE @])

StartFirstMission(id, a) ==
    /\ a.plans > 0
    /\ \A other \in Captures : ~artifacts[other].started
    /\ Update(id, [a EXCEPT !.started = TRUE])

GrantForMission(id, a) ==
    /\ a.started
    /\ Update(id, [a EXCEPT !.grants = IF @ = 0 THEN @ + 1 ELSE @])

Purge(id, a) ==
    /\ a.disposed # NoHour
    /\ ~RawCleared(a)
    /\ Update(id, ClearRaw(a))

Sweep(a, nextHour) ==
    LET expired == a.phase \in Pending /\ nextHour >= UploadDeadline(a)
        disposed == IF expired
                       THEN [a EXCEPT !.phase = "Discarded", !.disposed = nextHour]
                       ELSE a
    IN IF expired
          \/ nextHour >= UploadDeadline(a)
          \/ (a.disposed # NoHour /\ nextHour >= a.disposed + 24)
          THEN ClearRaw(disposed)
          ELSE disposed

AdvanceHour ==
    /\ hour < LastUploadHour + 1
    /\ hour' = hour + 1
    /\ artifacts' = [id \in Captures |-> Sweep(artifacts[id], hour')]
    /\ UNCHANGED <<issued, erased>>

EraseFamily ==
    /\ ~erased
    /\ erased' = TRUE
    /\ artifacts' = [id \in Captures |-> Empty]
    /\ UNCHANGED <<issued, hour>>

Next ==
    \/ AdvanceHour
    \/ EraseFamily
    \/ \E id \in Captures :
         LET a == artifacts[id] IN
         \/ \E hash \in Hashes : Receive(id, hash)
         \/ Enqueue(id, a)
         \/ ParentRetry(id, a)
         \/ StartAttempt(id, a)
         \/ \E ticket \in 1..issued[id] :
              \/ FailAttempt(id, a, ticket)
              \/ \E draft \in Drafts : CommitDraft(id, a, ticket, draft)
         \/ NotifyParent(id, a)
         \/ \E correction \in BOOLEAN : Confirm(id, a, correction)
         \/ Discard(id, a)
         \/ WriteGaps(id, a)
         \/ WritePlan(id, a)
         \/ StartFirstMission(id, a)
         \/ GrantForMission(id, a)
         \/ Purge(id, a)

Spec == Init /\ [][Next]_vars

ConfirmationGatesPractice ==
    \A id \in Captures :
        LET a == artifacts[id] IN
        /\ (a.gaps > 0 => a.receipt)
        /\ (a.plans > 0 => a.gaps > 0)
        /\ (a.started => a.plans > 0)
        /\ (a.grants > 0 => a.started)

ReplayIsIdempotent ==
    /\ \A hash \in Hashes : Cardinality(ReservedWithHash(hash)) <= 1
    /\ \A id \in Captures :
         LET a == artifacts[id] IN
         /\ a.gaps <= 1
         /\ a.plans <= 1
         /\ a.grants <= 1

RetentionDeadlines ==
    \A id \in Captures :
        LET a == artifacts[id] IN
        /\ ((a.phase = "RejectedDuplicate") => RawCleared(a))
        /\ ((a.uploaded # NoHour /\ hour >= UploadDeadline(a)) =>
             RawCleared(a) /\ a.phase \notin Pending)
        /\ ((a.disposed # NoHour /\ hour >= a.disposed + 24) => RawCleared(a))

CurrentDraftTicket ==
    \A id \in Captures : artifacts[id].draftTicket \in {0, issued[id]}

BoundedRetries == \A id \in Captures : issued[id] \in 0..MaxAttempts

ErasureIsTerminal == erased => \A id \in Captures : artifacts[id] = Empty

ValidTransitions ==
    [][\A id \in Captures :
        LET before == artifacts[id]
            after == artifacts'[id]
        IN /\ ((after.uploaded # NoHour /\ before.uploaded # NoHour) =>
                 after.uploaded = before.uploaded)
           /\ ((before = Empty /\ after # Empty) =>
                 after.phase = (IF ReservedWithHash(after.hash) = {}
                                 THEN "Uploaded" ELSE "RejectedDuplicate"))
           /\ ((after.receipt /\ ~before.receipt) =>
                 before.phase = "AwaitingParentReview" /\ before.draft \in {"Usable", "Correctable"})
           /\ ((after.draftTicket # 0 /\ after.draftTicket # before.draftTicket) =>
                 ~erased /\ before.phase = "Extracting" /\ PhotoReadable(before))
           /\ ((after.phase \in {"AwaitingRetry", "ExtractionFailed"} /\ after.phase # before.phase) =>
                 ~erased /\ before.phase = "Extracting" /\ PhotoReadable(before))
           /\ ((before.phase = "ExtractionFailed" /\ after.phase = "ExtractionQueued") =>
                 PhotoReadable(before) /\ issued'[id] = 0 /\ after.hash = before.hash)
           /\ ((before.phase = "Discarded") => after.phase \in {"Discarded", "Empty"})]_vars

================================================================================
