# #27 — Scoped parent authentication (F-005/F-010)

Implement ADR-007 and DEC-014 in one API-only PR against the [reviewed M1.01
pins on #27](https://github.com/nonvisual/knowdom/issues/27).

1. Add a reversible Postgres migration for family, parent, session and refresh
   credentials. Rotate refresh credentials under a session lock; keep consumed
   credential digests until session expiry so reuse revokes the session.
2. Add password login, refresh, logout and scoped parent reads under `/api/v1`.
   API guards derive role and ownership from authenticated principals. Kid PIN,
   onboarding and domain endpoints belong to later issues.
3. Provide a loopback-only CLI provisioner for synthetic local accounts. Email
   is only the login identifier; this flow needs no mail adapter.
4. Prove credential lifecycle, concurrent refresh replay and restart persistence
   using isolated Postgres. Exercise PBT-010 against both roles and families,
   including indistinguishable `404` responses for missing and foreign records.
   Run the `knowdom` gates and request independent Tier 3 review.
