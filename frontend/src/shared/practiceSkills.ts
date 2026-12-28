import { t, type Locale } from "./i18n/messages";

const labels = {
  multiplication: (locale) => t(locale, "parent.multiplication"),
  division: (locale) => t(locale, "parent.division"),
  comparison: (locale) => t(locale, "parent.comparison"),
  hundreds: (locale) => t(locale, "neighbours.hundreds"),
  thousands: (locale) => t(locale, "neighbours.thousands"),
  addition: (locale) => t(locale, "parent.addition"),
  subtraction: (locale) => t(locale, "parent.subtraction"),
  tens: (locale) => t(locale, "neighbours.tens"),
} satisfies Record<string, (locale: Locale) => string>;

export const neighbourSteps = { tens: 10, hundreds: 100, thousands: 1000 } as const;
export type NeighbourStep = typeof neighbourSteps[keyof typeof neighbourSteps];

type PracticeSkill = keyof typeof labels;
export const practiceSkills = Object.keys(labels) as PracticeSkill[];

export function practiceSkillLabel(locale: Locale, skill: PracticeSkill): string {
  return labels[skill](locale);
}
