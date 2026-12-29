import type { Page } from "@playwright/test";
import type { Locale } from "./i18n/messages";
import { proofMessage } from "./localeProof";

type Mission = {
  mission_id: string;
  source_receipt_id: string | null;
  practice_date: string;
  status: string;
  blocks: { exercise_ids: string[] }[];
};

export function practiceHome({
  day = "2026-12-15", mainStatus = "day_off", main = null, side = null, schools = [], adventures = [],
  sideAward = 5,
}: {
  day?: string;
  mainStatus?: "ready" | "day_off" | "unavailable" | "started" | "completed" | "stopped";
  main?: Mission | null;
  side?: Mission | null;
  schools?: ("fresh" | "reinforcement")[];
  sideAward?: number;
  adventures?: ("mixed" | "familiar" | "retry")[];
} = {}) {
  function slot(mission: Mission | null) {
    const remaining = mission?.status === "started"
      ? mission.blocks.reduce((sum, block) => sum + block.exercise_ids.length, 0) : null;
    return {
      mission, remaining_exercises: remaining,
      estimated_minutes: remaining ? Math.ceil(remaining * 5 / 6) : null,
    };
  }
  return {
    practice_date: day, main: { ...slot(main), status: mainStatus },
    side: {
      ...slot(side), latest_mission_id: side?.mission_id ?? null,
      lesson_kind: side ? (side.source_receipt_id ? "worksheet" : "side") : null,
      mode: side && !side.source_receipt_id ? "mixed" : null,
      minutes: side && !side.source_receipt_id ? 5 : null,
      skill: null, generated_modes: adventures, worksheet_mission_types: schools,
      lengths: [
        { minutes: 5, exercise_count: 6, base_coins: sideAward },
        { minutes: 10, exercise_count: 12, base_coins: sideAward },
      ], default_minutes: 5,
    },
  };
}

export function emberReadout(page: Page, amount: number, locale: Locale = "en",
  key: "practice.balance" | "runner.reward" | "runner.balance" = "practice.balance") {
  const labels = {
    "practice.balance": proofMessage(locale, "practice.balance"),
    "runner.reward": proofMessage(locale, "runner.reward"),
    "runner.balance": proofMessage(locale, "runner.balance"),
  };
  return page.getByText(`${labels[key]} ${new Intl.NumberFormat(locale).format(amount)}`, { exact: true });
}

export function sideEmberPreview(page: Page, amount: number, locale: Locale = "en") {
  return page.getByText(proofMessage(locale, "missionChoice.sideEmbers").replace("{embers}", String(amount)), { exact: true });
}

export const choiceCopy = {
  en: {
    choose: "Choose a side mission", start: "Start side mission", resume: "Continue side mission",
    mix: "A bit of everything", familiar: "A familiar trail", again: "Practise again", fresh: "Fresh work", review: "Reinforcement",
    back: "Go back", ten: "10 minutes",
  },
  de: {
    choose: "Such dir eine Nebenmission aus", start: "Nebenmission starten", resume: "Nebenmission fortsetzen",
    mix: "Von allem etwas", familiar: "Ein vertrauter Weg", again: "Noch mal üben", fresh: "Neue Aufgaben", review: "Wiederholung",
    back: "Zurück", ten: "10 Minuten",
  },
} as const;

export function sideChooser(page: Page, locale: keyof typeof choiceCopy = "en") {
  const copy = choiceCopy[locale];
  return {
    open: page.getByRole("button", { name: copy.choose, exact: true }),
    start: page.getByRole("button", { name: copy.start, exact: true }),
    resume: page.getByRole("button", { name: copy.resume, exact: true }),
    mix: page.getByRole("radio", { name: copy.mix, exact: true }),
    familiar: page.getByRole("radio", { name: copy.familiar, exact: true }),
    again: page.getByRole("radio", { name: copy.again, exact: true }),
    fresh: page.getByRole("radio", { name: copy.fresh, exact: true }),
    review: page.getByRole("radio", { name: copy.review, exact: true }),
    ten: page.getByRole("radio", { name: copy.ten, exact: true }),
    back: page.getByRole("button", { name: copy.back, exact: true }),
  };
}

export async function launchSide(page: Page, choice: "fresh" | "review" | "mix",
  locale: keyof typeof choiceCopy = "en", minutes: 5 | 10 = 5) {
  const chooser = sideChooser(page, locale);
  await chooser.open.click();
  await chooser[choice].check();
  if (choice === "mix" && minutes === 10) await chooser.ten.check();
  await chooser.start.click();
}
