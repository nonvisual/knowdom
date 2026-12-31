import { t, type Locale } from "../../shared/i18n/messages";
import { formatMathNumber } from "../../shared/mathNotation";

type Props = {
  locale: Locale;
  operands: readonly [number, number, number, number];
  working?: readonly (string | null)[];
};

export function SplitTask({ locale, operands, working }: Props) {
  const [dividend, divisor, left, right] = operands.map(formatMathNumber);
  const task = `${t(locale, "parent.splitDivision")}: ${dividend} : ${divisor}`;
  const parts = `${dividend} = ${left} + ${right} · ${left} : ${divisor} · ${right} : ${divisor}`;
  return <>
    <strong>{task}</strong>
    <div>{parts}</div>
    {working && <div>{t(locale, "review.written")} <SplitValues locale={locale} values={working} /></div>}
  </>;
}

export function SplitValues({ locale, values }: { locale: Locale; values: readonly (string | null)[] }) {
  return <>{t(locale, "parent.splitValues")
    .replace("{left}", values[0] ?? "□")
    .replace("{right}", values[1] ?? "□")
    .replace("{total}", values[2] ?? "□")}</>;
}
