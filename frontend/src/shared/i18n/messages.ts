import de from "./de.json";
import en from "./en.json";

type MessageKey = keyof typeof de;
export type Locale = "de" | "en";

const catalogs: Record<Locale, Record<MessageKey, string>> = { de, en };

export function localeFromSearch(search: string): Locale {
  return new URLSearchParams(search).get("lang") === "en" ? "en" : "de";
}

export function t(locale: Locale, key: MessageKey, values?: Record<string, string | number>): string {
  const text = catalogs[locale][key];
  if (!values) return text;
  return text.replace(/\{(\w+)\}/g, (field, name: string) => {
    const value = values[name];
    return typeof value === "number" ? new Intl.NumberFormat(locale).format(value) : value ?? field;
  });
}
