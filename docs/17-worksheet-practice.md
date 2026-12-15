# From a worksheet to daily practice

Decisions [DEC-030 and DEC-031](09-decision-log.md), [#84](https://github.com/nonvisual/knowdom/issues/84).

## Parent

1. Choose or photograph one identifier-free test page. Check the preview and
   approve it. The local worker reads attempted calculations, written answers
   and visible marks. It must not solve the problems or infer marks.
2. Compare the rows with the paper. Exclude anything misread. The app warns
   about missing work and skips unreadable or unsupported rows. There is no
   manual problem entry. A page needs at least one usable, included row.
3. Check mark conflicts. If `13 ÷ 3 = 4 R 1` is crossed out, the arithmetic
   is still right. If `47 + 28 = 65` is unmarked, it still counts as a mistake.
   The mark is evidence, not the verdict. A model can misread a plausible
   answer, so the parent must check the actual digits before confirming.
4. Confirm once for this page. The photo and temporary draft are deleted.
   Upload another page if needed. Pages confirmed before the child starts
   are pooled; later pages cannot alter a started set.

## Child

Before the first confirmation, wait. Resume unfinished practice first, even
across midnight. Then today's set is available. The app chooses the work;
the parent does not select drills. Each set contains 12 different, verified
problems with new numbers and similar difficulty. Division keeps exact
division separate from division with a remainder.

| Available evidence | From mistakes | From correct work | Due review |
| --- | ---: | ---: | ---: |
| All three | 6 | 4 | 2 |
| No due skills | 8 | 4 | 0 |
| Only correct work, nothing due | 0 | 12 | 0 |
| Only mistakes and due skills | 10 | 0 | 2 |

Empty slots go to mistakes, then correct work, then due review. On days
without new uploads, start with due skills and fill from confirmed history,
favoring past mistakes. The split is a first version, not a permanent rule.

## What returns

Track each child's skill by topic and operation, separating exact division
from remainder work. One daily rating summarizes resolved problems: any
unresolved mistake after retry means Again; otherwise any retry means Hard;
otherwise Good. Replay those daily ratings with FSRS to find due skills.
The day boundary is Europe/Berlin. No model assigns a grade or reward.

**Later:** investigate LLM diagnosis of which exercises are difficult and
why, using evidence from attempts. No diagnosis or adaptive weighting is
part of this version.

## Verification change

The original M1 contract pinned exactly three nodes and required A4 to be
last. That would reject A6, which depends on A4. The Tier 3 change pins all
six nodes and every prerequisite edge, and checks their topological order.
The original A4 fixture and its answer remain pinned.
