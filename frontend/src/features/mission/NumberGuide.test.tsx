import { renderToStaticMarkup } from "react-dom/server";
import { expect, test } from "vitest";

import { NumberGuide } from "./NumberGuide";

test("comparison hints teach the method and worked examples show only the checked comparison", () => {
  const hint = renderToStaticMarkup(<NumberGuide locale="en" guide={{ skill: "comparison", example: null }} />);
  expect(hint).toContain("compare from left to right");
  expect(hint).not.toContain("42");
  const example = renderToStaticMarkup(<NumberGuide locale="en"
    guide={{ skill: "comparison", example: [42, 47, -1] }} />);
  expect(example).toContain("42 &lt; 47");
  expect(example).toContain("The open side faces the bigger number");
});

test("neighbour coaching names the step and explains both sides, including exact multiples", () => {
  const hint = renderToStaticMarkup(<NumberGuide locale="de" guide={{ skill: "hundreds", example: null }} />);
  expect(hint).toContain("Schritten von 100");
  expect(hint).toContain("Die Zahl selbst zählt nicht mit");
  expect(hint).not.toContain("300");
  const example = renderToStaticMarkup(<NumberGuide locale="de"
    guide={{ skill: "thousands", example: [1000, 2000, 3000] }} />);
  expect(example).toContain("Schritten von 1.000");
  expect(example).toContain("Der nächste Nachbar unter 2.000 ist 1.000. Der nächste darüber ist 3.000.");
});
