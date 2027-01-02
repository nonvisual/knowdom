import type { ReactNode } from "react";

import type { Forecast, Offer, Pet, Valley, ValleySite } from "../../api/valley";
import { kingdomItems, kingdomPets } from "../../shared/i18n/kingdomLabels";
import { t, type Locale } from "../../shared/i18n/messages";
import { cropLabels, nameLabels, offerLabel, studyLabels, turnLabel } from "../../shared/i18n/valleyLabels";
import { focusScreen } from "../../shared/ui/focusScreen";
import type { Crop } from "../../shared/valleySchema";

export type Act = (offer: Offer, afterSave?: (updated: Valley) => void) => void;
export type SelectSite = (site: ValleySite) => void;
export type ValleyContext = {
  locale: Locale; valley: Valley; busy: boolean; act: Act; select: SelectSite; visit?: (pet: Pet) => void;
  outcome?: Forecast;
};

export function petLabel(locale: Locale, valley: Valley, pet: Pet) {
  const name = valley.beds[pet]?.name;
  return name ? nameLabels(locale)[name] : kingdomPets(locale)[pet];
}

export function SiteLink({ locale, site, select, children }: {
  locale: Locale; site: ValleySite; select: SelectSite; children?: ReactNode;
}) {
  return <button type="button" className="town-small-button valley-link" data-testid={`valley-link-${site}`} onClick={() => select(site)}>
    {children ?? kingdomItems(locale)[site]} <span aria-hidden="true">{t(locale, "valley.go")}</span>
  </button>;
}

export function OfferBlock({ offer, locale, valley, select }: ValleyContext & { offer: Offer }) {
  const missing = offer.requires_sites.find((site) => !valley.owned.includes(site));
  if (offer.blocked === "item_locked" && missing) {
    return <SiteLink locale={locale} site={missing} select={select}>
      {t(locale, "kingdom.requirement", { item: kingdomItems(locale)[missing] })}
    </SiteLink>;
  }
  if (offer.blocked === "research_required" && offer.requires_discovery) {
    return <SiteLink locale={locale} site="lab" select={select}>
      {t(locale, "valley.requireResearch", { what: studyLabels(locale)[offer.requires_discovery] })}
    </SiteLink>;
  }
  if (offer.blocked === "insufficient_embers") {
    const amount = offer.price - valley.balance;
    return <p className="town-quiet">{amount === 1 ? t(locale, "kingdom.shortfallOne")
      : t(locale, "kingdom.shortfall", { amount })}</p>;
  }
  if (offer.blocked === "supplies_missing") return <p className="town-quiet">{t(locale, "valley.supplies")}</p>;
  return null;
}

export function OfferButton({ offer, primary = false, label, testId, showPrice = true, ...context }: ValleyContext & {
  offer?: Offer; primary?: boolean; label?: string; testId?: string; showPrice?: boolean;
}) {
  if (!offer || offer.blocked === "already_owned") return null;
  const { locale, busy, act } = context;
  if (offer.blocked === "insufficient_embers") return <div className="valley-choice valley-locked-choice">
    <strong>{label ?? offerLabel(locale, offer)}</strong>
    <OfferTerms locale={locale} offer={offer} showPrice={showPrice} balance={context.valley.balance} />
    <OfferBlock {...context} offer={offer} />
  </div>;
  if (offer.blocked) return <OfferBlock {...context} offer={offer} />;
  const { action, target, choice } = offer.command;
  return <button type="button" className={primary ? "kd-button valley-action" : "town-small-button valley-action"}
    disabled={busy} onClick={() => act(offer)} data-testid={testId ?? `valley-${action}-${target}${choice ? `-${choice}` : ""}`}>
    <span>{label ?? offerLabel(locale, offer)}</span>
    <OfferTerms locale={locale} offer={offer} showPrice={showPrice} balance={context.valley.balance} />
  </button>;
}

function OfferTerms({ locale, offer, showPrice, balance }: {
  locale: Locale; offer: Offer; showPrice: boolean; balance: number;
}) {
  const cost = showPrice && offer.price > 0 ? t(locale, "kingdom.embers", { amount: offer.price }) : "";
  const time = offer.turns > 0 ? turnLabel(locale, offer.turns) : "";
  const left = cost && balance >= offer.price && t(locale, "valley.left", { count: balance - offer.price });
  const terms = [cost, left, time].filter(Boolean).join(t(locale, "valley.divider"));
  return terms ? <small>{terms}</small> : null;
}

export function Basket({ locale, valley }: Pick<ValleyContext, "locale" | "valley">) {
  const crops = cropLabels(locale);
  const extras = (Object.keys(valley.supplies) as Crop[]).flatMap((key) => {
    const count = valley.supplies[key];
    return count && key !== "berries" && key !== "luminous" ? [t(locale, "valley.times", { what: crops[key], count })] : [];
  });
  if (valley.rolls) extras.push(t(locale, "valley.rolls", { count: valley.rolls }));
  return <p className="valley-basket" data-testid="valley-basket">
    {t(locale, "valley.basket", { berries: valley.berries, luminous: valley.luminous, treats: valley.treats })}
    {extras.map((item) => <span key={item}>{t(locale, "valley.divider")}{item}</span>)}
  </p>;
}

export function SaveIssue({ locale, busy, saveError, retrySave }: {
  locale: Locale; busy: boolean; saveError: boolean; retrySave?: () => void;
}) {
  if (!saveError && !retrySave) return null;
  return <div className="valley-save-issue" tabIndex={-1} ref={focusScreen}>
    <p role="alert">{retrySave ? t(locale, "kingdom.saveError") : t(locale, "valley.changeRejected")}</p>
    {retrySave && <button className="town-small-button" type="button" disabled={busy} onClick={retrySave}
      data-testid="valley-retry-save">{t(locale, "valley.retrySave")}</button>}
  </div>;
}

export function LoadIssue({ locale, retry }: { locale: Locale; retry: () => void }) {
  return <div className="valley-save-issue">
    <p role="alert">{t(locale, "kingdom.loadError")}</p>
    <button className="town-small-button" onClick={retry} type="button">{t(locale, "onboarding.retry")}</button>
  </div>;
}
