import de from "./de.json";
import en from "./en.json";

type MessageKey = keyof typeof de;
export type Locale = "de" | "en";

const catalogs: Record<Locale, Record<MessageKey, string>> = { de, en };

export function localeFromSearch(search: string): Locale {
  return new URLSearchParams(search).get("lang") === "en" ? "en" : "de";
}

export function t(locale: Locale, key: MessageKey): string {
  return catalogs[locale][key];
}
