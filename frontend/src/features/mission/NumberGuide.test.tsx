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

test.each([
  ["en", "addition", [38, 24, 62], "Add the hundreds", "38 + 24 = 62"],
  ["de", "addition", [38, 24, 62], "Zähle erst die Hunderter", "38 + 24 = 62"],
  ["en", "subtraction", [64, 28, 36], "Take away the hundreds", "64 − 28 = 36"],
  ["de", "subtraction", [64, 28, 36], "Ziehe erst die Hunderter", "64 − 28 = 36"],
  ["en", "tens", [10, 20, 30], "steps of 10", "The closest neighbour below 20 is 10"],
  ["de", "tens", [10, 20, 30], "Schritten von 10", "Der nächste Nachbar unter 20 ist 10"],
] as const)("%s: %s hint is general and the example is checked", (locale, skill, example, help, worked) => {
  const hint = renderToStaticMarkup(<NumberGuide locale={locale} guide={{ skill, example: null }} />);
  expect(hint).toContain(help);
  expect(hint).not.toContain(worked);
  const rendered = renderToStaticMarkup(<NumberGuide locale={locale} guide={{ skill, example: [...example] }} />);
  expect(rendered).toContain(worked);
});
