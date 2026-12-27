# Brandenburg fourth-grade mathematics: taxonomy review

Status: Brandenburg is confirmed for the MVP. This crosswalk and the
[proposed `taxonomy/v0.1` subset](../backend/app/taxonomy/data/v0.1/topics.json)
come from [PR #17](https://github.com/nonvisual/knowdom/pull/17). The subset
contains `A4` and its prerequisites `A1` and `A3`; the broader crosswalk is a
reference for the [M2 mathematics backlog](16-m2-mathematics.md). Curriculum
coverage and the active runtime subset are tracked separately.

[DEC-013](09-decision-log.md#dec-013--brandenburg-for-mvp-with-future-parent-curriculum-selection)
selects Brandenburg. The [official
Berlin-Brandenburg Rahmenlehrplan, Part C Mathematics (2023)][rlp] assigns
Brandenburg grades 3–4 to **Niveaustufe C** (p. 18), without a separate
statewide fourth-grade list. Use all Level C content as the common target by
the end of fourth grade. Use the [KMK primary mathematics standards
(2022)][kmk] as a national cross-check. The IDs and topic boundaries below
are Knowdom proposals, not identifiers defined by either curriculum.

## Content coverage

| Topic | What the topic covers | RLP page |
| --- | --- | --- |
| `A1` Zahlverständnis | Represent and read natural numbers in several forms up to one million; explain place value and bundling; estimate quantities. | 38 |
| `A9` Zahlen ordnen und vergleichen | Count in steps in both directions; compare and order numbers; find neighbouring tens, hundreds and thousands. | 38 |
| `A10` Teilbarkeit und Quadratzahlen | Explain divisibility; apply the rules for 2, 5, 10 and 100; find multiples and divisors; recognize squares up to 100. | 38 |
| `A11` Grundrechenarten und ihre Zusammenhänge | Represent, describe and connect all four operations; move between situation, notation, action and picture; explain individual steps in context. | 39 |
| `A2` Kopfrechnen | Use analogies and decomposition; recall and apply multiplication facts flexibly. | 39 |
| `A3` Halbschriftliche Strategien | Use and describe number relationships, operation laws, and written intermediate steps in flexible calculation, including division strategies. | 39 |
| `A12` Rechenterme auswerten | Combine operations using precedence and parentheses; evaluate natural-number expressions. | 39 |
| `A4` Schriftliche Addition | Perform and explain the written addition algorithm, including carrying. | 39 |
| `A5` Schriftliche Subtraktion | Perform and explain written subtraction. | 39 |
| `A6` Schriftliche Multiplikation | Perform and explain written multiplication. | 39 |
| `A8` Runden, Überschlagen und Prüfen | Round, estimate and check results, including reasonableness in context. | 38–39 |
| `B1` Längen | Estimate, compare, measure and convert lengths; use appropriate units and explain subdivisions on a scale. | 44 |
| `B2` Massen | Estimate, compare, measure and convert masses; use familiar reference quantities and suitable instruments. | 44–45 |
| `B3` Zeit | Read times and scales; distinguish times from durations; convert units and calculate elapsed time in context. | 44–45 |
| `B4` Geld | Compare, represent and calculate with euros and cents in context, building on the earlier denomination work. | 44–45 |
| `B5` Hohlmaße | Estimate, compare, measure and convert capacities; express volumes in suitable capacity units. | 44–45 |
| `B6` Größen-Sachrechnen | Choose relevant units and precision; calculate across units; estimate and judge plausibility using reference quantities. | 44–45 |
| `B7` Volumen mit Einheitswürfeln | Estimate volume by filling with unit cubes and describe the result. | 44 |
| `D1` Bruchteile und Anschauung | Use familiar fractions such as half, quarter and three quarters in quantities. | 44 |
| `C3` Umfang | Recognize perimeter as length; count unit lengths and add measured sides of plane figures. | 44–45 |
| `C4` Flächeninhalt | Estimate area by counting unit areas. | 44 |
| `C1` Linien, Punkte und Lagebeziehungen | Distinguish segments, rays and lines; describe their positions; draw perpendiculars and parallels with tools. | 50 |
| `C2` Ebene Figuren | Recognize and construct plane figures; classify quadrilaterals; describe circle features such as radius and diameter. | 50 |
| `C5` Körper | Describe spheres, cubes and cuboids, including face relationships; build models and nets; read and produce views and plans. | 50–51 |
| `C6` Räumliche Orientierung | Read maps and position sketches; mentally move, tip, unfold or mirror objects. | 50–51 |
| `C7` Symmetrie und Abbildungen | Recognize reflected, translated and rotated figures; produce mirror images and translation-symmetric patterns; compare symmetrical figures and enlarge or reduce on grids. | 50–51 |
| `F1` Terme und Gleichungen darstellen | Translate between a situation, diagram, operator arrows, expressions and equations; use variables as placeholders. | 56 |
| `F2` Gleichwertige Terme vergleichen | Compare expressions involving one or more operations; find and explain equal-valued expressions. | 56 |
| `F3` Gleichungen lösen | Use trial or work backwards, including multiplication and division; explain and check solutions by calculation and in context. | 56 |
| `F4` Muster und Folgen | Analyze and explain rules of numerical and geometric patterns; represent and extend them. | 57 |
| `F5` Zuordnungen und direkte Proportionalität | Represent correspondences in tables; identify and use multiplicative relationships in everyday situations. | 57 |
| `G1` Daten sammeln und darstellen | Gather and classify data; represent it in lists, tables, bar charts or text and move between displays, including with digital tools. | 62 |
| `G2` Daten lesen und auswerten | Compare and relate values; identify most and least frequent values; compare what different displays reveal. | 62 |
| `G3` Kombinatorik | Enumerate possibilities systematically and choose a suitable representation, including lists, tables or supplied tree diagrams. | 63 |
| `G4` Zufall und Chancen | Plan, run and analyze simple experiments; group outcomes, compare absolute frequencies and compare chances from favourable outcomes; distinguish random and non-random events. | 63 |
| `E1`, `E2` Ein- und Zweischritt-Sachaufgaben | Cross-domain modeling: derive a one- or two-step calculation from a situation, then interpret and check the result. Multi-operation representations also belong to `F1`. | 39, 45, 56 |

Section 2.1 (pp. 21–24) also defines seven process competencies: argumentation,
problem solving, modeling, representations, objects and tools, communication,
and working mathematically with media. Treat them as cross-cutting coverage:
explanation in arithmetic and equations, strategy selection in combinatorics,
modeling in word problems, representations in graphs and diagrams, tool use
in measurement and geometry, and media use when representing and interpreting
data. They are review checks across tasks rather than seven replacement topic IDs.

## Daily practice: use a known fact to find another

Level C, p. 39: use a familiar group of 2, 5 or 10 (or one group)
to break a calculation into smaller facts. Start within the small tables,
then split 11–19 groups into tens and ones.

| Reviewed pattern | Example | Method |
| --- | --- | --- |
| Multiply (`A2`) | `7 × 8` | Combine `7 × 5` and `7 × 3`. |
| Reverse the factors (`A2`) | `12 × 7` | Exchange the factors and combine `7 × 10` and `7 × 2`. |
| Divide exactly (`A3`) | `84 ÷ 7` | Find 10 groups of 7 in 70 and 2 more in 14. Check `7 × 12 = 84`. |

These are inline calculations. Division uses the inverse relationship
(`A11`), not the written division algorithm. Use the first smaller fact
as a hint. Reserve the complete relationship for the worked example.
Check the method again with different numbers.

## Reconcile the original draft

- Keep `A4` for written addition. The fixture's column layout demonstrates
  that skill; the written answer `65` and incorrect mark are observations.
  The independent key is `75`. Keep proposed prerequisite links to `A1` and
  `A3`; neither becomes an extra block in the M1 mission.
- Distinguish written division (`A7`, Level D, p. 41) from Level C division
  contexts and strategies (`A11`, `A3`). Keep `A7` reserved for written
  division; do not make it an active Level C mapping.
  [Guided partial quotients](15-staged-answers.md) practise A3. The supplied
  split is a template choice, not a curriculum requirement or evidence that
  the child can independently select a strategy.
- Keep `D1` for familiar fractions with quantities in Level C. Reserve the
  existing `D2`–`D6` IDs for their original meanings; general fraction
  arithmetic and decimal procedures belong to later coverage. Familiar
  representations of quantities are still in scope at Level C.
- Keep `C4` for area; cover Level C estimation with unit areas, without
  assuming the rectangle area formula as a statewide Level C requirement.
- The curriculum gives a number range for Level C; any narrower task
  difficulty or acceptance constraints, including the existing proposed
  written-addition cap, belong to the Knowdom taxonomy and need review as such.

## Review and freeze

Review the rows against every Level C content block (§§3.1–3.5) and the
process competencies (§2.1). Confirm topic boundaries, names, constraints
and prerequisites; flag omissions or overlaps before freezing. For the
frozen dataset, check unique and stable IDs, valid prerequisite references
and an acyclic graph, then verify the exact fixture bytes, extraction,
independent key and `A4` mapping agree. A taxonomy topic's availability to
extraction is separate from availability of a verified practice template:
this crosswalk does not authorize exercises for topics without one.

[rlp]: https://bildungsserver.berlin-brandenburg.de/fileadmin/bbb/unterricht/rahmenlehrplaene/Rahmenlehrplanprojekt/amtliche_Fassung/Teil_C_Mathematik_2015_10_13_Ma_14.08.2023_Berlin_23_11.pdf
[kmk]: https://www.kmk.org/fileadmin/Dateien/veroeffentlichungen_beschluesse/2022/2022_06_23-Bista-Primarbereich-Mathe.pdf
