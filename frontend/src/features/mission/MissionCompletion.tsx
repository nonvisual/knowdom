import type { ReactNode } from "react";

import type { MissionProgress } from "../../api/numericMission";
import { t, type Locale } from "../../shared/i18n/messages";
import { CoinReadout } from "../../shared/ui/CoinReadout";
import { focusScreen } from "../../shared/ui/focusScreen";

export function MissionCompletion({ locale, slot, reward, celebrate, count, onHome, extraChoice }: {
  slot: "main" | "side";
  locale: Locale;
  reward: MissionProgress["reward"] | undefined;
  celebrate: boolean;
  count: ReactNode;
  extraChoice: ReactNode;
  onHome: () => void;
}) {
  const basis = reward?.material && {
    new: t(locale, "practice.newCoins"),
    mixed: t(locale, "practice.mixedCoins"),
    review: t(locale, "practice.reviewCoins"),
  }[reward.material];
  return <section className="kd-form-stack numeric-runner mission-completion">
    <h1 className="kd-display-heading" tabIndex={-1} ref={focusScreen}>{t(locale, "runner.complete")}</h1>
    <p>{slot === "main" ? t(locale, "missionChoice.main") : t(locale, "missionChoice.side")}</p>
    {count}
    {reward ? <>
      <div className="completion-coins">
        <div className={`completion-coin${celebrate ? " numeric-reward" : ""}`}>
          <CoinReadout locale={locale} label={t(locale, "runner.reward")} amount={reward.amount} />
        </div>
        <div className="completion-coin">
          <CoinReadout locale={locale} label={t(locale, "runner.balance")} amount={reward.balance_after} />
        </div>
      </div>
      {basis && <p>{basis}</p>}
      {reward.amount === 0 && <p>{basis ? t(locale, "practice.capReached") : t(locale, "runner.zeroReward")}</p>}
    </> : <p>{t(locale, "runner.missingReward")}</p>}
    <button className="kd-button" onClick={onHome}>{t(locale, "runner.home")}</button>
    {extraChoice}
  </section>;
}
