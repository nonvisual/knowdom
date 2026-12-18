# Curriculum Taxonomy

Status: v1.0 — schema and process of record. The v0.1 dataset is authored in Phase 0
(see docs/06). This is the unglamorous core of the product: the join point between the
LLM (proposes), the deterministic core (schedules), and content (generates).

## Why a frozen ontology

If topics are free-form LLM tags, "Brueche addieren" and "fraction addition" become two
topics and spaced repetition never links them. The taxonomy is a closed, versioned,
human-reviewed set that every component references. The LLM maps into it; it never
invents members of it.

## Schema

```json
{
  "id": "A4",
  "domain": "Zahlen und Operationen",
  "name_de": "Schriftliche Addition",
  "name_en": "Long addition",
  "grade_band": 4,
  "prereqs": ["A1", "A3"],
  "keywords": ["schriftlich plus", "Uebertrag", "Stellentafel"],
  "exercise_types": ["numeric", "mcq"],
  "constraints": {
    "zahlraum": 100000,
    "term_operands": {"min": 2, "max": 3},
    "digits": {"min": 2, "max": 5}
  }
}
```

- `id` is stable across versions; topics are removed by deprecation, never re-used.
- `prereqs` form the DAG that F-023 PrereqDiagnosis walks ("missing basics").
- `constraints` are the Zahlenraum bounds that generators, verifiers, and PBT-004 read
  from versioned data.
- Per-topic difficulty bands specify operand ranges, allowed formats, and operation
  counts. Generators tag exercises with the band used and mission ramping reads the
  same data.
- Per-topic acceptance defaults specify equality mode (`exact_form`,
  `value_equivalent`, or `canonical_form_required`), allowed units, and formatting
  tolerance. Each verified exercise stores its resolved policy.
- MCQ distractor classes describe topic-specific mistakes such as a missed carry,
  a swapped operation, or an incorrect unit conversion. The verifier checks that
  each distractor is distinct and differs from the accepted result.
- `name_en` is for parent dashboards in the `en` locale; the kid always sees `name_de`
  (ADR-006: math content is German).

## Versioning

- Semantic versioning per release (`taxonomy/v0.1`, `v1.0`, ...); source of truth is a
  directory in-repo (`backend/app/taxonomy/data/`), loaded and served by F-025.
- The MVP configures one pilot curriculum and active version. Keep both values
  with topic-bearing records so a future parent selection applies to new work
  ([DEC-013](09-decision-log.md#dec-013--brandenburg-for-mvp-with-future-parent-curriculum-selection)).
  Activating a new version is a **Tier 3 PR**.
- Bumps ship with a migration mapping: existing `GapRecord`/`MasteryState` rows must
  resolve to topics in the new version (validated in CI; orphaned mastery rows block the
  release).
- Deprecations keep IDs resolvable for at least one version.

### M1.09 runtime subset

`app.taxonomy.catalog.load_taxonomy(curriculum_id, taxonomy_version)` loads the
packaged M1 catalog. The supported pair is `DE-BB / taxonomy/v0.1`; an unsupported
pair or ID raises `KeyError`. Callers pass the pair from pilot configuration
or the topic-bearing record. `Taxonomy.topic(id)` resolves an exact active ID.
Extraction can read the validated `topics` (IDs, names and keywords); exercise
consumers read `Topic.m1_numeric` for Zahlenraum and acceptance constraints.
For [mixed local practice](17-worksheet-practice.md), A2 covers inline
addition, subtraction and multiplication; A3 covers division; A4–A6 cover
the corresponding column layouts. These are selection labels, not evidence
that a child used a specific method. The mixed verifier supplies exact
answer constraints for topics without M1 constraints. The catalog does
not authorize exercises for publication.

The [first comparison profile](decisions/DEC-I152-comparison-scope.md) binds
`compare_natural.v1` to A9 for the pilot Grade 4 release, with both operands
in 0–10,000. It is an explicit profile alongside the frozen M1 catalog; the
legacy `taxonomy/v0.1` arithmetic data is unchanged.

## Authoring process (v0.1, Phase 0)

1. Bootstrap: LLM drafts the topic set from the KMK Bildungsstandards for grade 4 plus
   the Brandenburg Lehrplan. See the [Brandenburg curriculum crosswalk](13-brandenburg-grade-4-mathematics.md)
   for the proposed v0.1 data and the M1 subset.
2. Human review: the founder reviews every topic, merges duplicates, fixes prereq edges.
3. Freeze as v0.1; pilot usage only reveals additions (as new minor versions).
4. Unmappable extraction items (no fitting topic) are flagged to a taxonomy backlog
   instead of forcing a bad mapping — the parent sees "no topic yet" rather than wrong
   data.

## Seed outline (v0.1 draft structure)

This historical outline and its default ranges below are not the M2 coverage
list. Use the [Level C crosswalk](13-brandenburg-grade-4-mathematics.md) and
[M2 method matrix](16-m2-mathematics.md). A7 and D2–D6 remain reserved.

| Domain | Topics (draft) | Prereq sketch |
| --- | --- | --- |
| A Zahlen und Operationen | A1 Zahlverstaendnis (ZR 1.000 -> 1.000.000, Stellenwerte), A2 Kopfrechnen, A3 Halbschriftliche Strategien, A4 Schriftliche Addition, A5 Schriftliche Subtraktion, A6 Schriftliche Multiplikation, A7 Schriftliche Division, A8 Runden und Ueberschlagen | A4 <- A1,A3; A5 <- A1,A3; A6 <- A2,A4; A7 <- A6; A8 <- A1 |
| B Groessen und Messen | B1 Laengen (mm..km), B2 Massen (g, kg, t), B3 Zeit (Uhr, Kalender, Zeitspannen), B4 Geld (Euro/Cent, Wechselgeld), B5 Hohlmasse (ml, l), B6 Groessen-Sachrechnen | B1..B5 <- A-domain ops; B6 <- B1..B5, E1 |
| C Geometrie | C1 Linien, Punkte, Winkel, C2 Ebene Figuren (Ecken, Seiten), C3 Umfang (Rechteck), C4 Flaecheninhalt (Rechteck), C5 Koerper (Wuerfel, Quader) | C3 <- B1, A4; C4 <- A6, C3; C5 <- C2 |
| D Brueche und Dezimalzahlen | D1 Bruchteile und Anschauung, D2 Brueche am Zahlenstrahl, D3 Gleichnamig machen, Erweitern/Kuerzen (Intro), D4 Dezimalzahlen (Hundertstel), D5 Bruch <-> Dezimal (Intro), D6 Gleichnamige Brueche addieren und subtrahieren | D1 <- A1; D2 <- D1; D3 <- D1; D4 <- A1, B4; D5 <- D2, D4; D6 <- D1 |
| E Sachrechnen / Textaufgaben | E1 Ein-Schritt-Textaufgaben, E2 Zwei-Schritt-Textaufgaben | E1 <- A2..A5, B-domain; E2 <- E1 |

## Zahlenraum constraints (grade 4, defaults for v0.1)

| Constraint | Value |
| --- | --- |
| Whole numbers | <= 1.000.000 (written procedures <= 100.000 for readability) |
| Written multiplication | 2–4-digit x 1–2-digit |
| Written division | dividend <= 10.000, divisor 1-digit (2-digit late) |
| Fraction denominators | {2, 3, 4, 6, 8, 10, 100}; proper fractions; same-denominator add/sub |
| Decimals | to hundredths; decimal comma (German notation, fixed — ADR-006) |
| Time | 24h clock, minutes/hours, calendar |
| Money | Euro/Cent, integer cents internally |
| Geometry | perimeter/area of rectangles and composites; axis symmetry |

## Mapping rules (extraction)

- The extraction prompt receives the closed topic list (ID + name + keywords) of the
  active version; the model may output only those IDs (PBT-006 validates the subset
  property).
- The parent sees topic names in review (F-002) and can correct them — the corrected
  mapping is the one that feeds gap computation.
- Extraction items with no plausible topic map to `unmapped` and enter the taxonomy
  backlog, never a wrong topic.

## Maintenance

- Minor versions: additive topics, constraint fixes.
- Major versions: restructuring with migration mapping.
- Every version bump PR includes: validation run over existing DB data (dev snapshot),
  PBT suite green, Tier 3 human approval.
