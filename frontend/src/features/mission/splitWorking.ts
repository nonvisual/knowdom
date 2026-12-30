import type { NumericAnswer, NumericPrompt, NumericVerdict } from "../../api/numericMission";
import {
  canonicalSplitNumber, matchesSplitReveal, splitAnswer, splitLayout, splitNumber, splitNumberPattern,
  splitReveal, splitRows, type SplitAnswer, type SplitParameters, type SplitRow,
} from "../../api/splitDivision";

export { splitLayout, splitNumberPattern, splitRows };
type Parts = "left" | "right";
type Values = Omit<SplitAnswer, "layout">;
export type SplitWorking = {
  row: SplitRow;
  values: Values;
  confirmed: Record<Parts, boolean>;
};

export function restoreSplit(prompt: NumericPrompt | null | undefined): SplitWorking | undefined {
  if (!prompt || prompt.parameters.kind !== undefined || prompt.parameters.layout !== splitLayout) return undefined;
  const retry = prompt.split_retry;
  return {
    row: retry?.wrong ?? "left",
    values: { left: retry?.left ?? "", right: retry?.right ?? "", total: retry?.total ?? "" },
    confirmed: { left: Boolean(retry), right: Boolean(retry) },
  };
}

export function canEditSplit({ confirmed }: SplitWorking, row: SplitRow) {
  return row === "left" || (confirmed.left && (row === "right" || confirmed.right));
}

export function editSplit(working: SplitWorking, row: SplitRow): SplitWorking {
  return canEditSplit(working, row) ? { ...working, row } : working;
}

export function changeSplit(working: SplitWorking, value: string): SplitWorking {
  const { row, values, confirmed } = working;
  if (value === values[row]) return working;
  if (row === "total") return { ...working, values: { ...values, total: value } };
  return { ...working, values: { ...values, [row]: value, total: "" }, confirmed: { ...confirmed, [row]: false } };
}

export function confirmSplit(working: SplitWorking): SplitWorking {
  const { row, values, confirmed } = working;
  if (row === "total" || !splitNumber.safeParse(values[row]).success) return working;
  return { ...working, row: row === "left" ? "right" : "total", confirmed: { ...confirmed, [row]: true } };
}

export function completeSplit(working: SplitWorking): SplitAnswer | undefined {
  if (working.row !== "total" || !canEditSplit(working, "total") || !splitNumber.safeParse(working.values.total).success) {
    return undefined;
  }
  return { layout: splitLayout, ...working.values };
}

export function resolvedSplit(
  task: SplitParameters,
  verdict: Pick<NumericVerdict, "verdict" | "ordinal" | "reveal_answer"> | undefined,
  submitted: NumericAnswer,
): Values | undefined {
  if (!verdict) return undefined;
  const saved = splitAnswer.safeParse(submitted);
  const candidate = verdict.verdict === "correct"
    ? saved.success && splitRows.map((row) => canonicalSplitNumber(saved.data[row])).join("|")
    : verdict.ordinal === 2 && verdict.reveal_answer;
  const result = splitReveal.safeParse(candidate);
  if (!result.success || !matchesSplitReveal(task, result.data)) return undefined;
  const [left, right, total] = result.data.split("|");
  return { left, right, total };
}
