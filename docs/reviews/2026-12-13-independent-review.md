# Independent Review — 2026-12-13 (GLM-5.3-Flash reviewer)

Provenance: independent reviewer subagent (`console-z-ai/glm-5.3-flash`) reviewing head
`4ccc298` on 2026-12-13, per the owner's issue-to-reviewed-PR workflow. Findings are
dispositioned in [docs/08-open-decisions.md](../08-open-decisions.md) section B. Kept
verbatim as the audit trail; line numbers refer to `4ccc298`.

---

# Independent review — PR #2, docs/planning-baseline @ 4ccc298

Method: read all nine files in full, re-ran the mechanical checks myself (F-ID sets, PBT-ID sets, ADR numbering, relative-link resolution via script, non-ASCII/emoji scan, secret-pattern scan), then did the semantic passes a grep cannot do. Working tree is clean at head 4ccc298; all findings below cite the committed content.

Mechanical classes that pass on re-verification:

- **F-ID sets**: every F-xxx referenced in README/AGENTS/docs/01,03–07 exists in docs/02:21–62; the only defined-but-unreferenced IDs are the Later features F-042/F-044/F-045. Note: the review brief mentions "F-040 Later" — there is no F-040 row in docs/02 at all; the Later set is F-042/F-044/F-045.
- **PBT IDs**: catalog is complete and gap-free, PBT-001..020 (docs/05:67–93); all references in docs/03 (PBT-010, PBT-019), docs/06 (002, 008, 011, 013–015, 018–020), docs/07 (004, 006) exist.
- **ADRs**: ADR-001..009 present and sequential (docs/03:39–224); external pointers (ADR-006 in docs/02:60 and docs/07:39,80; ADR-008 in docs/01:102, docs/06:56; ADR-005 in ADR-009 docs/03:220; ADR-002 in docs/01:115–116) all point at the right decisions.
- **Links**: all relative links in README.md and docs/*.md resolve (script-checked, including `LICENSE`).
- **Safety**: no emojis (only en/em dashes, €, →, and box-drawing characters in the tree diagram); no secrets or key-like strings; no names or personal data of children ("founder's kid", "pilot kid" are anonymous; "Vladimir Fux" appears only as the adult copyright holder in README/LICENSE context).

## BLOCKING

**B1. F-003 / F-004 are MVP but have no acceptance rows in docs/06.**

- docs/02:25–26 mark F-003 WeakTopicsDashboard and F-004 ProgressTimeline as **MVP**.
- The acceptance register "In scope (MVP)" (docs/06:8–26) covers 27 of the 29 MVP IDs — F-003 and F-004 have no row. Their only appearance in docs/06 is the Phase 1 plan line (docs/06:63, "parent dashboard (F-003/F-004)"), which is schedule content, not acceptance criteria. So Phase 1 ships two features against no Given/When/Then, and the head commit's claim ("close acceptance-coverage gaps from self-check") is incomplete.
- Fix: add an `F-003/F-004 WeakTopicsDashboard + ProgressTimeline` row (e.g. Given confirmed gaps/mastery history, when the parent opens the dashboard/timeline, then weak topics with prerequisite diagnosis and mastery trend render, PBT-backed like the other rows).

**B2. The escape-rate KPI is named three different things, one of which collides with a different KPI in docs/06.**

- docs/01:47 ("the disputed-verdict escape rate as a first-class KPI") and docs/01:142–143 ("disputed-verdict escape rate (<= 0.1% ... every escape becomes a regression test)") and docs/05:141–142 ("product KPIs in docs/06 (which include the disputed-verdict escape rate ...)") all name the 0.1%-overturned metric "disputed-verdict escape rate".
- docs/06:46 names the identical metric (same 0.1% target, same trending-to-zero, same 48h regression-test clause) "**Verifier escape rate**" — while docs/06:45 defines a *different* KPI called "**Disputed-verdict rate**" (<= 1% of verdicts disputed, "trust temperature").
- Exact contradiction: docs/05 asserts docs/06 includes a KPI ("disputed-verdict escape rate") that appears nowhere in docs/06's tables, and docs/01's name is a portmanteau that a reader will conflate with docs/06:45's 1% disputed-temperature metric when the substance is docs/06:46's 0.1% escape metric. README:27 ("KPIs (including disputed-verdict rate)") points at the other one of the two.
- Fix: pick one canonical name for the 0.1% metric (e.g. "verifier escape rate" or "disputed-verdict escape rate") and use it in docs/01:47, docs/01:142, docs/05:141, and docs/06:46; keep "disputed-verdict rate" for the 1% trust-temperature metric or rename it too (e.g. "dispute filing rate") to kill the collision.

**B3. The ledger spend invariant is stated incompatibly in ADR-005 vs docs/04 and PBT-009, and ADR-005 omits the daily caps.**

- docs/04:108: "`balance(kid) >= 0` at all times; `cumulative_spend <= cumulative_earn + initial_grant`" — plus "hard daily earn caps are enforced at the ledger" (docs/04:101–102).
- docs/05:77 (PBT-009): "spend <= earnings + initial grant; ... daily earn caps enforced; grant amounts within active policy bounds" — matches docs/04.
- docs/03:112–114 (ADR-005, the TLA+ spec of record for the same ledger): "invariants: balance >= 0, **spend <= cumulative earnings**, each grade event grants exactly once, grant amounts bounded by the active validated RewardPolicy" — no initial-grant term and no daily-cap invariant.
- Exact contradiction, not just an omission: docs/06:10 makes the initial grant real ("starter kingdom is granted (+100 coins, ledger entry present)"). A kid who spends the starter 100 coins before earning anything satisfies docs/04/PBT-009 but violates ADR-005's invariant as literally written. Compounding it, if the initial grant is recorded as an `earn`-type LedgerEntry (the only earn-ish type in docs/03:302's `LedgerEntry` type enum "earn/spend/refund"), docs/04's `cumulative_earn + initial_grant` double-counts it. Three normative documents, two different spend bounds, and an undefined relationship between `initial_grant` and the entry types.
- Fix: define once whether the initial grant is an earn-type entry; state one canonical inequality (e.g. "cumulative_spend <= cumulative_earn, where cumulative_earn includes the initial grant") in docs/04:108, PBT-009, and ADR-005; add the daily earn cap to ADR-005's invariant list so the TLC spec mirrors what PBT-009 checks.

## SUGGESTIONS

1. **ADR-003's job list is stale against docs/03's own pipelines.** ADR-003 enumerates four jobs (docs/03:83–84: extraction, generation, share-card rendering, retention sweep), yet docs/03:367 cites "ADR-003" for the weekly signals digest job and docs/03:383 runs dispute triage as an "async job" — neither is in the enumerated list. Add both to ADR-003's Decision (and to the F-007/F-028 wiring).
2. **F-027 is mapped to two unrelated modules.** docs/03:256 labels the frontend `src/api/` folder "F-027 client: typed, zod-validated", but F-027 LlmBoundary is "the only module that talks to models" (docs/02:58) and is already correctly placed at docs/03:247 (`services/llm/`). The typed HTTP client is not F-027; one F-ID naming two different modules pollutes the shared vocabulary docs/02:3–6 establishes. Drop the F-ID from docs/03:256.
3. **Loose effort-only one-liners** that are not normative but read stale next to ADR-009: AGENTS.md:25 ("effort builds a customizable kingdom") and docs/01:10 ("a kingdom that grows with their effort"). Optional polish ("grows with how they practise"); no contradiction with the reward rules themselves, which are consistent everywhere else (docs/01:34–38, 74–80; docs/03:196–224; docs/04:98–105; docs/05:77, 85; docs/06:21, 81).
4. **Golden-flow range overclaims.** docs/05:109 says "Playwright golden flows per feature ID (`--flow F-001..F-018`)", but docs/02:64–70 defines exactly five flows (F-001, F-012, F-014, F-016, F-005). Reword to "per the docs/02 golden flow list".
5. **Tier-3 path list vs repo layout.** docs/05:125 lists `services/economy|grading|verify` as Tier-3 paths, but docs/03:236–250 shows no `services/verify/` directory (the verifier is described as in-process under generation/core). Concretize the path list when scaffolding lands. Related: AGENTS.md:110's Tier-3 summary omits `specs/` and the ">800-line diff" trigger that docs/05:125 carries — acceptable as a summary since AGENTS points to the charter, but the drift is worth one clause.
6. **Phase 2 traceability nits.** docs/06:64 does not name F-015 RewardMoment (arguably inside "economy"/"kingdom") or F-006 (only F-028 is named, though the acceptance row is the combined F-006/F-028). Add the IDs so every acceptance row is visibly claimed by a phase. The stated check direction passes: every ID Phase 2 references has an acceptance row.
7. **LLM-boundary wording nuance (coherence item 5 — checked, no violation, one optional clarification).** The `reward_tuner` port is cleanly inside the rules: proposals only, deterministic bounds validator disposes, ledger executes validated versions (docs/03:60–66, 202–207; docs/04:103–105; PBT-019 docs/05:85). The `dispute_triage` port is also compliant as written — classification-only, and PBT-018 (docs/05:84) plus the docs/04:136–138 invariant guarantee `Overturned` is unreachable from model output, so the deterministic core disposes. The nuance: docs/04:122 shows `TriageQueued --> ClosedUpheld` with the LLM classification as the labeled trigger, and unlike the reward path there is no deterministic validator between classification and effect — the pipeline executes the close directly. ADR-002's "never state-mutating" (docs/03:62–63) is defensible (the port returns a classification; the service mutates), but one clause in docs/04 or ADR-002 ("the close transition is executed by the deterministic pipeline consuming the classification") would preempt an agent strictly applying AGENTS.md rule 1 from flagging docs/04 as a violation. The verification story overall (LLM never grades, core purity, SymPy anchor, TLA+ on the two real state machines) is internally consistent across AGENTS.md and docs/05.

Verification story, disputes refinement, economy refinement, parent signals (F-007 at docs/02:29, docs/03:358–368 + `ParentSignal` entity docs/03:304 + `/signals` docs/03:411, docs/06:20, PBT-020 docs/05:86), links, and safety: all pass explicitly. The three blockers above are the merge gate.

PR https://github.com/nonvisual/knowledom/pull/2, head 4ccc298, checks and reviews none (docs-only, no CI yet).
