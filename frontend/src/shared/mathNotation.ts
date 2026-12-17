const germanNumber = new Intl.NumberFormat("de-DE", { maximumFractionDigits: 20 });

export function formatMathNumber(value: number): string {
  return germanNumber.format(value);
}
export const signs = { addition: "+", subtraction: "−", multiplication: "·", division: ":" };

export function formatComparison(left: number, right: number, sign = "□"): string {
  return `${formatMathNumber(left)} ${sign} ${formatMathNumber(right)}`;
}
