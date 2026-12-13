# #28 — Persist the bounded ledger and reward policy (F-024/F-030)

Use the [reviewed M1.01 contract and fixture pins on #28](https://github.com/nonvisual/knowdom/issues/28)
and the approved [initial policy](../09-decision-log.md#dec-016--initial-m1-mission-rewards-and-daily-cap).
Accept only server-established family/kid, cause, mission sequence, and mistake
count. Later issues supply onboarding, completed missions, dispute decisions,
and authenticated treasury routes. No spending operation is exposed.

| Criterion | Implementation and evidence |
| --- | --- |
| Invalid policy cannot activate | Persist the fixed initial version; validate the stored policy before use. PBT-019 checks invalid terms and grant bounds for generated mission outcomes. |
| Replays do not grant twice | Scope each ledger and request key to family/kid, reserve one result per natural cause, and return the persisted result on replay. Prove with PBT-009 and two PostgreSQL sessions. |
| Concurrent grants stay within daily cap | Serialize writes per treasury and compute gross mission earnings by Berlin date inside the transaction. Test competing grants at the cap, date rollover, and restart/replay against PostgreSQL. |
| Compensation cannot overdraw | Append a distinct debit limited by the committed balance, leaving prior grants and cap usage intact. Check PBT-009, concurrent PostgreSQL debits, and the bounded TLC invariants. |

Tier 3: economy and migration changes require independent review and maintainer
approval. Run the existing CLI's fast, PostgreSQL, smoke, and TLC gates.
