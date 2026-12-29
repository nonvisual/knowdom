import { Fragment } from "react";

import type { Locale } from "../i18n/messages";
import "./CoinReadout.css";

export function CoinReadout({ locale, label, amount }: { locale: Locale; label: string; amount: number }) {
  const parts = new Intl.NumberFormat(locale).formatToParts(amount);
  return <p className="coin-readout">
    <svg aria-hidden="true" viewBox="0 0 48 48" width="36" height="36">
      <circle cx="24" cy="24" r="21" fill="#fbe8b6" stroke="#956132" strokeWidth="2" />
      <path d="M25 7c1 9 10 11 11 21a12 12 0 0 1-24 0c0-6 3-10 6-13 0 5 2 7 3 7 4-5 5-10 4-15Z"
        fill="#bf542e" stroke="#874129" strokeWidth="1.3" strokeLinejoin="round" />
      <path d="M26 23c0 3 5 6 5 10a6 6 0 0 1-12 0c0-3 2-5 4-7 0 3 2 4 2 4Z" fill="#ffca63" />
    </svg>
    {label} <strong>{parts.map(({ type, value }, index) => <Fragment key={index}>
      {value}{type === "group" && <wbr />}
    </Fragment>)}</strong>
  </p>;
}
