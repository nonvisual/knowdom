import { z } from "zod";

export const operation = z.enum(["addition", "subtraction", "multiplication", "division"]);
export const operands = z.array(z.int().min(0).max(99999)).min(2).max(3);
export const blankPosition = z.enum(["result", "first_addend", "second_addend"]).default("result");
export const numericResult = z.string().regex(/^[0-9]{1,6}(R[0-9]{1,5})?$/);
