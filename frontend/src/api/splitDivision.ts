import { z } from "zod";

export const splitLayout = "a3_split_division_v1";
export const splitRows = ["left", "right", "total"] as const;
export type SplitRow = typeof splitRows[number];
export const splitNumberPattern = String.raw`[+\-]?(?:[0-9]+|[0-9]{1,3}(?:\.[0-9]{3})+)(?:,[0-9]+)?`;
export const splitNumber = z.string().max(32).regex(new RegExp(`^${splitNumberPattern}$`));

// Match the server's frozen spelling without using floating-point arithmetic.
export function canonicalSplitNumber(value: string) {
  const [whole, fraction] = value.replace(/[+.\-]/g, "").split(",");
  const integer = whole.replace(/^0+(?=[0-9])/, "");
  const decimals = fraction?.replace(/0+$/, "");
  const sign = value.startsWith("-") && (integer !== "0" || decimals) ? "-" : "";
  return `${sign}${integer}${decimals ? `,${decimals}` : ""}`;
}

const working = {
  left: splitNumber,
  right: splitNumber,
  total: splitNumber,
};
export const splitAnswer = z.strictObject({ layout: z.literal(splitLayout), ...working });
export const splitRetry = z.strictObject({ ...working, wrong: z.enum(splitRows) });
export type SplitAnswer = z.infer<typeof splitAnswer>;
export type SplitRetry = z.infer<typeof splitRetry>;

const twoDigits = z.int().min(10).max(99);
const part = z.int().min(1).max(99);
export const splitParameters = z.strictObject({
  kind: z.undefined().optional(),
  layout: z.literal(splitLayout),
  operation: z.literal("division"),
  topic_id: z.literal("A3"),
  blank_position: z.literal("result").default("result"),
  operands: z.tuple([twoDigits, z.int().min(2).max(9), part, part]),
}).refine(({ operands: [dividend, divisor, left, right] }) =>
  left + right === dividend && left % (10 * divisor) === 0 && right % divisor === 0 && right < 10 * divisor);
export type SplitParameters = z.infer<typeof splitParameters>;

export const splitReveal = z.string().regex(/^[0-9]{1,2}\|[0-9]\|[0-9]{1,2}$/);

export function matchesSplitReveal(parameters: SplitParameters, answer: string) {
  const [dividend, divisor, left, right] = parameters.operands;
  const [first, second, total] = answer.split("|").map(Number);
  return first * divisor === left && second * divisor === right && total * divisor === dividend;
}
