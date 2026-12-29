import { renderToStaticMarkup } from "react-dom/server";
import { expect, it, vi } from "vitest";

import { MainMissionCard, SideMissionEntry } from "./MissionHomeCards";
import { SideMissionChooser, type SideMissionOptions } from "./SideMissionChooser";

const mix = {
  mix: true, familiar: false, practiseAgain: false, worksheets: [], defaultMinutes: 5,
  lengths: [{ minutes: 5, baseCoins: 2 }, { minutes: 10, baseCoins: 5 }],
} satisfies SideMissionOptions;
const onContinue = vi.fn();
const actions = { onStart: vi.fn(), onBack: vi.fn() };

it.each([
  ["en", "Main mission", "Start main mission", "Choose a side mission", "today’s goal"],
  ["de", "Hauptmission", "Hauptmission starten", "Such dir eine Nebenmission aus", "Tagesziel"],
] as const)("keeps the main action distinct from optional practice in %s", (locale, title, start, choose, goal) => {
  const html = renderToStaticMarkup(<>
    <MainMissionCard locale={locale} state="ready" minutes={15} onContinue={onContinue} />
    <SideMissionEntry locale={locale} state="available" onContinue={onContinue} />
  </>);
  expect(html).toContain(`${title}</h2>`);
  expect(html).toContain(goal);
  expect(html).toContain(`${start}</button>`);
  expect(html).toContain(`${choose}</button>`);
  expect(html).not.toContain('type="radio"');
  expect(html).not.toContain("<select");
});

it("offers the two saved missions independently", () => {
  const html = renderToStaticMarkup(<>
    <MainMissionCard locale="en" state="saved" minutes={3} onContinue={onContinue} />
    <SideMissionEntry locale="en" state="saved" minutes={2} onContinue={onContinue} />
  </>);
  expect(html).toContain("Continue main mission");
  expect(html).toContain("Continue side mission");
  expect(html).toContain("Time left: about 3 min.");
  expect(html).toContain("Time left: about 2 min.");
  expect(html).not.toContain("Choose a side mission");
});

it.each([
  ["day-off", "No practice is planned for today."],
  ["done", "Done for today!"],
] as const)("does not restart a main mission in state %s", (state, copy) => {
  const html = renderToStaticMarkup(<>
    <MainMissionCard locale="en" state={state} />
    <SideMissionEntry locale="en" state="available" onContinue={onContinue} />
  </>);
  expect(html).toContain(copy);
  expect(html).not.toContain("Start main mission");
  expect(html).toContain("Choose a side mission");
});

it.each([
  ["en", "A bit of everything", "About 5 min.", "Coins for finishing: 2", "10 minutes", "Practise again"],
  ["de", "Von allem etwas", "Etwa 5 Min.", "Münzen fürs Abschließen: 2", "10 Minuten", "Noch mal üben"],
] as const)("defaults to five minutes and omits unavailable cards in %s", (locale, title, time, reward, length, retry) => {
  const html = renderToStaticMarkup(<SideMissionChooser locale={locale} options={mix} {...actions} />);
  expect(html).toContain(title);
  expect(html).toContain(time);
  expect(html).toContain(reward);
  expect(html).toContain(length);
  expect(html).not.toContain(retry);
  expect(html).not.toContain("<select");
});

it("explains new retry examples without treating asking for help as an error", () => {
  const html = renderToStaticMarkup(<SideMissionChooser locale="en" options={{ ...mix, practiseAgain: true }} {...actions} />);
  expect(html).toContain("Practise again");
  expect(html).toContain("Try new questions like the ones where you got help or made a mistake.");
});

it.each([
  ["en", "A familiar trail", "like ones you solved on your own"],
  ["de", "Ein vertrauter Weg", "die du allein gelöst hast"],
] as const)("offers a familiar purpose, not a topic or difficulty picker in %s", (locale, title, purpose) => {
  const first = renderToStaticMarkup(<SideMissionChooser locale={locale} options={mix} {...actions} />);
  expect(first).not.toContain(title);
  const html = renderToStaticMarkup(<SideMissionChooser locale={locale}
    options={{ ...mix, familiar: true }} {...actions} />);
  expect(html).toContain(title);
  expect(html).toContain(purpose);
  expect(html).not.toContain("<select");
  expect(html.match(/type="radio"/g)).toHaveLength(4); // Two purposes and two lengths.
});

it("shows only the available worksheet choice and uses its estimate, not the generated lengths", () => {
  const html = renderToStaticMarkup(<SideMissionChooser locale="en"
    options={{ ...mix, mix: false, worksheets: [{ kind: "fresh", minutes: 10 }] }} {...actions} />);
  expect(html).toContain("Fresh work");
  expect(html).not.toContain("Reinforcement");
  expect(html).toContain("About 10 min.");
  expect(html).toContain("Coins for finishing: 2");
  expect(html).not.toContain("How long would you like to practise?");
});

it("still lets the child start practice at the coin limit", () => {
  const html = renderToStaticMarkup(<SideMissionChooser locale="en" options={mix} coinLimitReached {...actions} />);
  expect(html).toContain("You can still practise!");
  expect(html).not.toContain("Coins for finishing:");
  expect(html).not.toContain('type="submit" disabled=""');
});
