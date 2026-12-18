# DEC-I155-neighbouring-multiples — Use strict neighbours for hundreds and thousands

2026-12-18 · Vladimir Fux · [#155](https://github.com/nonvisual/knowdom/issues/155)

For Brandenburg Grade 4 A9, use the closest multiple strictly below and strictly
above the target, rather than counting an exact multiple as its own neighbour.
This matches the worksheet: 8,000 has neighbouring hundreds 7,900 and 8,100;
5,000 has neighbouring thousands 4,000 and 6,000. Admit targets 1–9,999 and
answers 0–10,000 so both answers stay in range. Flag and skip worksheet rows
with endpoint targets rather than widening the range, clamping, or asking for
one answer.

Record the step separately in practice history and evidence while retaining
the current A9 review schedule. The learner submits two independent whole-number
fields together for one verdict. Reject incomplete or malformed pairs without
spending a try. A complete but wrong pair spends one try and uses the existing
retry, reveal, and resume sequence.
