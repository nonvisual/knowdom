import { readFileSync } from "node:fs";
import type { Locale } from "./i18n/messages";

type Catalogue = typeof import("./i18n/de.json");
type Key = keyof Catalogue;

// Playwright runs helpers in Node, outside Vite's JSON module transform.
const catalogue = (locale: Locale): Catalogue =>
  JSON.parse(readFileSync(new URL(`./i18n/${locale}.json`, import.meta.url), "utf8"));
const locales = { de: catalogue("de"), en: catalogue("en") };

export function proofMessage(locale: Locale, key: Key) {
  return locales[locale][key];
}
