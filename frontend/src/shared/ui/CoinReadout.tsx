import { Fragment } from "react";

import type { Locale } from "../i18n/messages";
import "./CoinReadout.css";

export function CoinReadout({ locale, label, amount }: { locale: Locale; label: string; amount: number }) {
  const parts = new Intl.NumberFormat(locale).formatToParts(amount);
  return <p className="coin-readout">
    <svg aria-hidden="true" viewBox="0 0 48 48" width="36" height="36">
      <circle cx="24" cy="24" r="21" fill="#eaba53" stroke="#674122" strokeWidth="2" />
      <circle cx="24" cy="24" r="16" fill="#fae2a2" stroke="#926223" strokeWidth="1.5" />
      <path d="m24 13 3 7 8 1-6 5 2 8-7-4-7 4 2-8-6-5 8-1Z" fill="#926223" />
    </svg>
    {label} <strong>{parts.map(({ type, value }, index) => <Fragment key={index}>
      {value}{type === "group" && <wbr />}
    </Fragment>)}</strong>
  </p>;
}
