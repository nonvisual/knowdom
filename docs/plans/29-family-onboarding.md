# #29 — Consented family onboarding (F-005)

Use the [reviewed M1.01 contract and fixture pins on #29](https://github.com/nonvisual/knowdom/issues/29),
[DEC-017](../09-decision-log.md#dec-017--synthetic-only-onboarding-consent-and-kingdom-names),
and the existing parent auth and ledger. Pairing and PIN follow in #30. Photo upload
follows separately; this slice ends at its prompt.

| Criterion | Implementation and evidence |
| --- | --- |
| Consent, one profile and name survive refresh | Parent-scoped GET reads committed state. Verify API restart, DB record, and Playwright reload. |
| Missing consent and invalid names fail; retry grants once | Validate the versioned opt-in and allowlist before writing. Lock by family; commit kid, consent and starter grant together. Prove concurrent replay, changed input, and rollback in PostgreSQL. |
| Families are isolated | Resolve owner from the existing parent principal. Exercise two signed-in families with independent state and the same request key. |
| Onboarding leads to photo prompt | Localized Playwright slice with real local auth/database and independent recording using synthetic evidence. |

Tier 3: decision log and migrations require maintainer approval. Run the existing
fast, PostgreSQL, exercise (if available), F-005 browser, and TLC gates.
