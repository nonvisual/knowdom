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

test("neighbour coaching starts nearby and explains both sides, including exact multiples", () => {
  const hint = renderToStaticMarkup(<NumberGuide locale="de" guide={{ skill: "hundreds", example: null }} />);
  expect(hint).toContain("Setze die Zehner- und die Einerstelle auf null.");
  expect(hint).toContain("Bleibt die Zahl gleich, rechne von ihr aus 100 zurück und 100 weiter.");
  expect(hint).not.toContain("300");
  const example = renderToStaticMarkup(<NumberGuide locale="de"
     guide={{ skill: "thousands", example: [1000, 2000, 3000] }} />);
  expect(example).toContain("2.000 bleibt gleich. Die Zahl selbst zählt nicht mit.");
  expect(example).toContain("Rechne 1.000 zurück bis 1.000 und 1.000 weiter bis 3.000.");
  const between = renderToStaticMarkup(<NumberGuide locale="en"
    guide={{ skill: "hundreds", example: [0, 37, 100] }} />);
  expect(between).toContain("For 37, that gives 0, the lower neighbour. Add 100 for the upper neighbour: 100.");
});

test.each([
  ["en", "addition", [38, 24, 62], "Add one part at a time", "Get to 60 first", "58 + 2 = 60", "38 + 24 = 62"],
  ["de", "addition", [38, 24, 62], "Zähle die Teile nacheinander dazu", "Rechne erst bis 60", "58 + 2 = 60", "38 + 24 = 62"],
  ["en", "subtraction", [64, 28, 36], "Take away one part at a time", "Get to 40 first", "44 − 4 = 40", "64 − 28 = 36"],
  ["de", "subtraction", [64, 28, 36], "Ziehe die Teile nacheinander ab", "Rechne erst bis 40", "44 − 4 = 40", "64 − 28 = 36"],
] as const)("%s: %s hides numbers until opening a legacy worked example", (locale, skill, example, help, bridge, move, worked) => {
  const hint = renderToStaticMarkup(<NumberGuide locale={locale} guide={{ skill, example: null }} />);
  expect(hint).toContain(help);
  expect(hint).not.toMatch(/[0-9]/);
  const rendered = renderToStaticMarkup(<NumberGuide locale={locale} guide={{ skill, example: [...example] }} />);
  expect(rendered).toContain(bridge);
  expect(rendered).toContain(move);
  expect(rendered).toContain(worked);
});
