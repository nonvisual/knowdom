import { t, type Locale } from "./i18n/messages";

const labels = {
  multiplication: (locale) => t(locale, "parent.multiplication"),
  division: (locale) => t(locale, "parent.division"),
  comparison: (locale) => t(locale, "parent.comparison"),
  hundreds: (locale) => t(locale, "neighbours.hundreds"),
  thousands: (locale) => t(locale, "neighbours.thousands"),
} satisfies Record<string, (locale: Locale) => string>;

type PracticeSkill = keyof typeof labels;
export const practiceSkills = Object.keys(labels) as PracticeSkill[];

export function practiceSkillLabel(locale: Locale, skill: PracticeSkill): string {
  return labels[skill](locale);
}
