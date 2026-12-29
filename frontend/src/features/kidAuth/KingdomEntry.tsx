import { useId } from "react";

import { t, type Locale } from "../../shared/i18n/messages";
import "./KingdomEntry.css";

export function KingdomEntry({ locale, onOpen }: {
  locale: Locale; onOpen: () => void;
}) {
  const label = useId();
  const description = useId();
  return <button className="kingdom-entry" type="button" onClick={onOpen} data-testid="kingdom-open"
    aria-labelledby={label} aria-describedby={description}>
    <span className="kingdom-entry-copy">
      <span className="kingdom-entry-tag">{t(locale, "kingdom.entryTag")}</span>
      <strong id={label}>{t(locale, "kingdom.open")}</strong>
      <span id={description}>{t(locale, "kingdom.entryTeaser")}</span>
    </span>
    <svg aria-hidden="true" viewBox="0 0 20 20" width="22" height="22">
      <path d="M3 10h13m-5-5 5 5-5 5" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" />
    </svg>
  </button>;
}
