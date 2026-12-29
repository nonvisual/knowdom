import type { DailyGuide } from "../../api/numericMission";
import { t, type Locale } from "../../shared/i18n/messages";
import { formatComparison, formatFact, formatMathNumber } from "../../shared/mathNotation";
import { neighbourSteps } from "../../shared/practiceSkills";

const signs = { [-1]: "<", 0: "=", 1: ">" };

export function NumberGuide({ guide, locale }: { guide: DailyGuide; locale: Locale }) {
  const { example } = guide;
  const title = example ? t(locale, "daily.example") : t(locale, "coach.hint");
  if (guide.skill === "comparison") return <>
    <strong>{title}</strong>
    <p>{t(locale, "coach.compareHint")}</p>
    {guide.example && <p>
      <strong>{formatComparison(guide.example[0], guide.example[1], signs[guide.example[2]])}</strong>
      {" "}{t(locale, "coach.compareSign")}
    </p>}
  </>;

  if (guide.skill === "addition" || guide.skill === "subtraction") return <>
    <strong>{title}</strong>
    <p>{guide.skill === "addition" ? t(locale, "coach.addHint") : t(locale, "coach.subtractHint")}</p>
    {example && <p><strong>{formatFact(example, guide.skill)}</strong></p>}
  </>;

  const step = formatMathNumber(neighbourSteps[guide.skill]);
  return <>
    <strong>{title}</strong>
    <p>{t(locale, "coach.neighbourHint").replace("{step}", step)}</p>
    {example && <p>{t(locale, "coach.neighbourExample")
      .replace("{lower}", formatMathNumber(example[0]))
      .replace("{target}", formatMathNumber(example[1]))
      .replace("{upper}", formatMathNumber(example[2]))}</p>}
  </>;
}
