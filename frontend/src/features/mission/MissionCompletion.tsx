import { useId, type ComponentType, type ReactNode } from "react";

import type { Item, Kingdom } from "../../api/kingdom";
import type { MissionProgress } from "../../api/numericMission";
import { kingdomItems } from "../../shared/i18n/kingdomLabels";
import { t, type Locale } from "../../shared/i18n/messages";
import { CoinReadout } from "../../shared/ui/CoinReadout";
import { focusScreen } from "../../shared/ui/focusScreen";
import "./MissionCompletion.css";

export type CompletionArtwork = {
  PetArt: ComponentType<{ pet: "dragon"; lessons: number }>;
  SiteArt: ComponentType<{ item: Item; owned: boolean }>;
};

function bonusReason(locale: Locale, reward: MissionProgress["reward"] | undefined) {
  switch (reward?.bonus) {
    case "improved": return t(locale, "runner.bonusImproved");
    case "perfect": return t(locale, "runner.bonusPerfect");
    default: return undefined;
  }
}

function awardNote(locale: Locale, slot: "main" | "side", reward: NonNullable<MissionProgress["reward"]>) {
  if (reward.amount === 0) return t(locale, "practice.capReached");
  if (slot !== "main" || reward.bonus !== "none") return;
  if (reward.amount < 10) return t(locale, "runner.limitAward");
  if (reward.amount === 10) return t(locale, "runner.baseAward");
}

function LessonMilestones({ kingdom, locale, artwork: { PetArt, SiteArt } }: {
  kingdom?: Kingdom; locale: Locale; artwork: CompletionArtwork;
}) {
  const goal = kingdom?.catalogue.find(({ item }) => item === kingdom.goal);
  const format = new Intl.NumberFormat(locale);
  return <div className="completion-milestones">
    <div className="completion-milestone" aria-live="polite" data-testid="kingdom-progress">
      {kingdom && <div className="completion-pet-art" aria-hidden="true">
        <PetArt pet="dragon" lessons={kingdom.lessons} />
      </div>}
      <div>
        {kingdom && <p><strong>{t(locale, "kingdom.lessonTotal").replace("{count}", format.format(kingdom.lessons))}</strong></p>}
        <p>{t(locale, "kingdom.resultProgress")}</p>
      </div>
    </div>
    {kingdom && goal && <div className="completion-milestone">
      <div className="completion-site-art" aria-hidden="true"><SiteArt item={goal.item} owned /></div>
      <div><p data-testid="kingdom-result-goal">
        {t(locale, "kingdom.resultGoal").replace("{item}", kingdomItems(locale)[goal.item])
          .replace("{saved}", format.format(Math.min(kingdom.balance, goal.price)))
          .replace("{price}", format.format(goal.price))}
      </p>
        <progress aria-label={kingdomItems(locale)[goal.item]} value={Math.min(kingdom.balance, goal.price)} max={goal.price} />
      </div>
    </div>}
  </div>;
}

export function MissionCompletion({
  locale, slot, reward, celebrate, count, onHome, kingdom, mainCompleted, onVisitKingdom, artwork,
}: {
  slot: "main" | "side";
  locale: Locale;
  reward: MissionProgress["reward"] | undefined;
  celebrate: boolean;
  count: ReactNode;
  onHome: () => void;
  kingdom?: Kingdom;
  mainCompleted?: boolean;
  onVisitKingdom: () => void;
  artwork: CompletionArtwork;
}) {
  const bonusId = useId();
  const bonusAmount = reward?.bonus_amount ?? 0;
  const note = reward && awardNote(locale, slot, reward);
  const reason = slot === "main" && bonusAmount > 0 ? bonusReason(locale, reward) : undefined;
  return <section className="mission-completion">
    <header className="completion-hero">
      <p className="completion-slot">{slot === "main" ? t(locale, "missionChoice.main") : t(locale, "missionChoice.side")}</p>
      <h1 className="kd-display-heading" tabIndex={-1} ref={focusScreen}
        aria-describedby={reason ? bonusId : undefined}>{t(locale, "runner.complete")}</h1>
      {mainCompleted && <p>{t(locale, "daily.done")}</p>}
    </header>
    <div className="completion-body">
      {count}
      {reward ? <>
        <div className="completion-coins">
          <div className={`completion-coin${celebrate ? " numeric-reward" : ""}`}>
            <CoinReadout locale={locale} label={t(locale, "runner.reward")} amount={reward.amount} />
          </div>
          <div className="completion-coin">
            <CoinReadout locale={locale} label={t(locale, "runner.balance")} amount={kingdom?.balance ?? reward.balance_after} />
          </div>
        </div>
        {reason && <p className="completion-bonus" id={bonusId} data-testid="mission-ember-bonus">
          <strong>{t(locale, "runner.bonusIncluded").replace("{amount}", String(bonusAmount))}</strong>
          <span>{reason}</span>
        </p>}
        {note && <p>{note}</p>}
      </> : <p>{t(locale, "runner.missingReward")}</p>}
      <LessonMilestones kingdom={kingdom} locale={locale} artwork={artwork} />
      <p>{t(locale, "kingdom.stopAfterLesson")}</p>
      <div className="completion-actions">
        <button type="button" className="kd-button completion-finish" onClick={onHome}>{t(locale, "runner.finishToday")}</button>
        <button type="button" className="kd-button completion-visit" onClick={onVisitKingdom} data-testid="kingdom-open">
          {t(locale, "kingdom.open")}
          <svg aria-hidden="true" viewBox="0 0 20 20" width="22" height="22">
            <path d="M3 10h13m-5-5 5 5-5 5" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" />
          </svg>
        </button>
      </div>
    </div>
  </section>;
}
