import { t, type Locale } from "./i18n/messages";
import { type NeighbourStep, practiceSkillLabel } from "./practiceSkills";

const germanNumber = new Intl.NumberFormat("de-DE", { maximumFractionDigits: 20 });

export function formatMathNumber(value: number): string {
  return germanNumber.format(value);
}
export const signs = { addition: "+", subtraction: "−", multiplication: "·", division: ":" };

export function formatFact([left, right, result]: [number, number, number], operation: keyof typeof signs = "multiplication") {
  return `${formatMathNumber(left)} ${signs[operation]} ${formatMathNumber(right)} = ${formatMathNumber(result)}`;
}

export function formatMissingAddend(
  [visible, total]: readonly number[], position: "first_addend" | "second_addend",
): string {
  const addend = formatMathNumber(visible);
  const sum = position === "first_addend" ? `□ + ${addend}` : `${addend} + □`;
  return `${sum} = ${formatMathNumber(total)}`;
}

export function formatComparison(left: number, right: number, sign = "□"): string {
  return `${formatMathNumber(left)} ${sign} ${formatMathNumber(right)}`;
}

export function neighbourLabel(locale: Locale, step: NeighbourStep | null): string {
  if (step === null) return t(locale, "neighbours.unknownStep");
  return practiceSkillLabel(locale, step === 10 ? "tens" : step === 100 ? "hundreds" : "thousands");
}

export function neighbourPrompt(locale: Locale, target: number, step: NeighbourStep): string {
  return t(locale, "neighbours.prompt")
    .replace("{kind}", neighbourLabel(locale, step)).replace("{target}", formatMathNumber(target));
}

export function formatNeighbourPair(answer: string): string {
  return answer.split("|").map((part) => formatMathNumber(Number(part))).join(" · ");
}
