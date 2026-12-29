import { useId, type ReactNode } from "react";

import type { MissionProgress } from "../../api/numericMission";
import { t, type Locale } from "../../shared/i18n/messages";
import { CoinReadout } from "../../shared/ui/CoinReadout";
import { focusScreen } from "../../shared/ui/focusScreen";

function bonusReason(locale: Locale, reward: MissionProgress["reward"] | undefined) {
  switch (reward?.bonus) {
    case "improved": return t(locale, "runner.bonusImproved");
    case "perfect": return t(locale, "runner.bonusPerfect");
    default: return undefined;
  }
}

export function MissionCompletion({ locale, slot, reward, celebrate, count, onHome, extraChoice, liveBalance }: {
  slot: "main" | "side";
  locale: Locale;
  reward: MissionProgress["reward"] | undefined;
  celebrate: boolean;
  count: ReactNode;
  extraChoice: ReactNode;
  onHome: () => void;
  liveBalance?: number;
}) {
  const bonusId = useId();
  const bonusAmount = reward?.bonus_amount ?? 0;
  const reason = slot === "main" && bonusAmount > 0 ? bonusReason(locale, reward) : undefined;
  return <section className="kd-form-stack numeric-runner mission-completion">
    <h1 className="kd-display-heading" tabIndex={-1} ref={focusScreen}
      aria-describedby={reason ? bonusId : undefined}>{t(locale, "runner.complete")}</h1>
    <p>{slot === "main" ? t(locale, "missionChoice.main") : t(locale, "missionChoice.side")}</p>
    {count}
    {reward ? <>
      <div className="completion-coins">
        <div className={`completion-coin${celebrate ? " numeric-reward" : ""}`}>
          <CoinReadout locale={locale} label={t(locale, "runner.reward")} amount={reward.amount} />
        </div>
        <div className="completion-coin">
          <CoinReadout locale={locale} label={t(locale, "runner.balance")} amount={liveBalance ?? reward.balance_after} />
        </div>
      </div>
      {reason && <p className="completion-bonus" id={bonusId} data-testid="mission-ember-bonus">
        <strong>{t(locale, "runner.bonusIncluded").replace("{amount}", String(bonusAmount))}</strong>
        <span>{reason}</span>
      </p>}
      {reward.amount === 0 && <p>{t(locale, "practice.capReached")}</p>}
    </> : <p>{t(locale, "runner.missingReward")}</p>}
    <p>{t(locale, "kingdom.stopAfterLesson")}</p>
    <button className="kd-button" onClick={onHome}>{t(locale, "runner.home")}</button>
    {extraChoice}
  </section>;
}
