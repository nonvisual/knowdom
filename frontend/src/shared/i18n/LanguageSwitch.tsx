import { useState } from "react";

import { t, type Locale } from "./messages";

export function useLanguage(initial: Locale) {
  const [locale, setLocale] = useState(initial);
  function change(next: Locale) {
    const url = new URL(window.location.href);
    url.searchParams.set("lang", next);
    window.history.replaceState(window.history.state, "", url);
    document.documentElement.lang = next;
    setLocale(next);
  }
  return { locale, change };
}

export function LanguageSwitch({ locale, change }: ReturnType<typeof useLanguage>) {
  return <div className="kd-language" role="group" aria-label={t(locale, "language.label")}>
    {(["de", "en"] as const).map((lang) => (
      <button key={lang} type="button" lang={lang} aria-pressed={lang === locale}
        onClick={() => change(lang)}>{t(lang, "language.name")}</button>
    ))}
  </div>;
}
