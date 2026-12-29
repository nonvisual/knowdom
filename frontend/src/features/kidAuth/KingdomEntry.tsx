import { t, type Locale } from "../../shared/i18n/messages";
import "./KingdomEntry.css";

function ValleyGate() {
  return <svg className="kingdom-entry-gate" aria-hidden="true" viewBox="0 0 160 110">
    <path d="M8 87Q19 68 45 67q27-20 58-7 32 2 49 24-9 22-70 22Q20 107 8 87Z" fill="#668951" />
    <path d="M18 88q35-25 64-12 33-9 58 11-27 13-65 12-36 0-57-11Z" fill="#a5b66b" />
    <circle cx="119" cy="27" r="20" fill="#fff0b5" opacity=".8" />
    <path d="m75 71 15 1 36 17-11 5-33-14-19 1Z" fill="#efd988" />
    <path d="M35 69V51h20V32h48v19h20v21l-22 8H55Z" fill="#334f46" />
    <path d="M39 68V47h14v8h50v-8h14v21l-18 7H57Z" fill="#e7c182" />
    <path d="M57 71V36h43v35Z" fill="#f3d9a4" />
    <path d="M66 74V59a12 12 0 0 1 24 0v15Z" fill="#293d39" />
    <path d="m32 47 14-17 14 17Zm66 0 14-17 14 17ZM49 37l30-22 30 22Z" fill="#a34d4d" />
    <path d="M78 20V4m1 1 22 2-8 7-14-2" stroke="#604535" strokeWidth="2" fill="#f4b852" />
    <path d="M48 53v7m65-7v7m-33-20v6" stroke="#815542" strokeWidth="3" strokeLinecap="round" />
    <path d="m22 72 3-10 3 10m103 3 3-11 4 11" fill="none" stroke="#31594a" strokeWidth="3" />
  </svg>;
}

export function KingdomEntry({ locale, onOpen, result = false }: {
  locale: Locale; onOpen: () => void; result?: boolean;
}) {
  return <button className="kingdom-entry" type="button" onClick={onOpen} data-testid="kingdom-open">
    <ValleyGate />
    <span className="kingdom-entry-copy">
      <span className="kingdom-entry-tag">{t(locale, "kingdom.entryTag")}</span>
      <strong>{t(locale, "kingdom.open")}</strong>
      <span>{result ? t(locale, "kingdom.resultTeaser") : t(locale, "kingdom.entryTeaser")}</span>
    </span>
    <svg aria-hidden="true" viewBox="0 0 20 20" width="22" height="22">
      <path d="M3 10h13m-5-5 5 5-5 5" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" />
    </svg>
  </button>;
}
