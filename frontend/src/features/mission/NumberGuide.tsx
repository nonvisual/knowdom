import type { DailyGuide } from "../../api/numericMission";
import { t, type Locale } from "../../shared/i18n/messages";
import { formatComparison, formatFact, formatMathNumber } from "../../shared/mathNotation";
import { neighbourSteps } from "../../shared/practiceSkills";

import { placeValueSteps } from "./placeValueSteps";

const signs = { [-1]: "<", 0: "=", 1: ">" };

function split(whole: number, parts: readonly number[]) {
  return `${formatMathNumber(whole)} = ${parts.map(formatMathNumber).join(" + ")}`;
}

function MentalExample({ example, skill, locale }: {
  example: [number, number, number] | null;
  skill: "addition" | "subtraction";
  locale: Locale;
}) {
  const hint = t(locale, skill === "addition" ? "coach.addHint" : "coach.subtractHint");
  const plan = example && placeValueSteps(example, skill);
  if (!example || !plan) return <><strong>{t(locale, "coach.hint")}</strong><p>{hint}</p></>;

  const [, right] = example;
  const oneMove = plan.groups.length === 1 && plan.groups[0].moves.length === 1;
  return <>
    <strong>{t(locale, "coach.workedExample")}</strong>
    <p>{t(locale, right === 0 ? "coach.zero" : oneMove ? "coach.onePart"
      : skill === "addition" ? "coach.addParts" : "coach.subtractParts")
      .replace("{number}", formatMathNumber(right))}</p>
    {plan.parts.length > 1 && <p>{split(right, plan.parts)}</p>}
    {!oneMove && plan.groups.length > 0 && <ol>
      {plan.groups.map(({ bridge, moves }, index) => <li key={index}>
        {bridge && <>
          <div>{t(locale, "coach.bridge").replace("{target}", formatMathNumber(bridge.target))}</div>
          <div>{split(bridge.whole, bridge.amounts)}</div>
        </>}
        {moves.map((move, i) => <div key={i}>{formatFact(move, skill)}</div>)}
      </li>)}
    </ol>}
    <p><strong>{formatFact(example, skill)}</strong></p>
  </>;
}

export function NumberGuide({ guide, locale }: { guide: DailyGuide; locale: Locale }) {
  const { example } = guide;
  const title = t(locale, example ? "coach.workedExample" : "coach.hint");
  if (guide.skill === "comparison") return <>
    <strong>{title}</strong>
    <p>{t(locale, "coach.compareHint")}</p>
    {guide.example && <p>
      <strong>{formatComparison(guide.example[0], guide.example[1], signs[guide.example[2]])}</strong>
      {" "}{t(locale, "coach.compareSign")}
    </p>}
  </>;

  if (guide.skill === "addition" || guide.skill === "subtraction") {
    return <MentalExample example={example} skill={guide.skill} locale={locale} />;
  }

  const size = neighbourSteps[guide.skill];
  const step = formatMathNumber(size);
  const nearby = t(locale, size === 10 ? "coach.neighbourTens"
    : size === 100 ? "coach.neighbourHundreds" : "coach.neighbourThousands");
  return <>
    <strong>{title}</strong>
    <p>{nearby}</p>
    {!example ?
      <p>{t(locale, "coach.neighbourHint").replaceAll("{step}", step)}</p>
    : <p>{t(locale, example[1] % size === 0 ? "coach.neighbourExact" : "coach.neighbourBetween")
        .replace("{lower}", formatMathNumber(example[0]))
        .replace("{target}", formatMathNumber(example[1]))
        .replaceAll("{step}", step)
        .replace("{upper}", formatMathNumber(example[2]))}</p>}
  </>;
}
