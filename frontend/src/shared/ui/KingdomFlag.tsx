import { t, type Locale } from "../i18n/messages";

export function KingdomFlag({ locale }: { locale: Locale }) {
  return <div className="kid-mission-resume" role="status">
    <svg aria-hidden="true" viewBox="0 0 100 80" width="100" height="80">
      <path d="M50 46V5" stroke="#285d49" strokeWidth="4" />
      <path d="M52 5H86L76 15L86 25H52Z" fill="#d19623" />
      <path d="M10 73V32H20V41H30V32H40V48H60V32H70V41H80V32H90V73Z"
        fill="#f7e9cc" stroke="#285d49" strokeWidth="3" strokeLinejoin="round" />
      <path d="M42 74V63a8 8 0 0 1 16 0V74" fill="#285d49" />
    </svg>
    <strong>{t(locale, "daily.done")}</strong>
  </div>;
}
