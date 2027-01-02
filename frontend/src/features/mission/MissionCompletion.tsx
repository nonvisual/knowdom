import { useId, type ComponentType, type ReactNode } from "react";

import type { MissionProgress } from "../../api/numericMission";
import type { Forecast, Pet, Valley, ValleySite } from "../../api/valley";
import { kingdomItems } from "../../shared/i18n/kingdomLabels";
import { t, type Locale } from "../../shared/i18n/messages";
import { offerLabel, outcomeLabel } from "../../shared/i18n/valleyLabels";
import { CoinReadout } from "../../shared/ui/CoinReadout";
import { focusScreen } from "../../shared/ui/focusScreen";
import { restoration, resultOutcomes, suggestedOffer } from "../../shared/valleyPlan";
import "./MissionCompletion.css";

export type CompletionArtwork = {
  PetArt: ComponentType<{ pet: Pet; growth: number }>;
  SiteArt: ComponentType<{ item: ValleySite; valley: Valley; owned: boolean }>;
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

function OutcomeGroup({ locale, rows, group, visit }: {
  locale: Locale; rows: Forecast[]; group: "new" | "waiting" | "forecast" | "unlocked";
  visit: (site: ValleySite, outcome?: Forecast) => void;
}) {
  if (!rows.length) return null;
  const places = kingdomItems(locale);
  const heading = {
    new: t(locale, "valley.new"), waiting: t(locale, "valley.waiting"), forecast: t(locale, "valley.forecast"),
    unlocked: t(locale, "valley.unlocked"),
  };
  const actions = (items: Forecast[]) => <ul>{items.map((row) => <li key={`${row.kind}:${row.target}:${row.site}`}>
      <button type="button" className="completion-outcome" onClick={() => visit(row.site, row)}>
        <strong>{outcomeLabel(locale, row)}</strong><span>{t(locale, "valley.openSite", { where: places[row.site] })}</span>
      </button>
    </li>)}</ul>;
  return <div className="completion-outcomes" data-testid={`valley.${group}`}>
    <h3>{heading[group]}</h3>
    {actions(rows.slice(0, 1))}
    {rows.length > 1 && <details>
      <summary>{t(locale, "valley.moreChanges", { count: rows.length - 1 })}</summary>
      {actions(rows.slice(1))}
    </details>}
  </div>;
}

function Changes({ plan, wish, locale, visit }: {
  plan: ReturnType<typeof resultOutcomes>; wish: Valley["wish"]; locale: Locale; visit: (site: ValleySite, outcome?: Forecast) => void;
}) {
  const groups = { new: plan.completed, waiting: plan.waiting, unlocked: plan.unlocked, forecast: plan.next };
  const priority = (row: Forecast) => row.target === wish ? 0 : row.kind === "encounter" ? 1 : row.kind === "harvest" ? 3 : 2;
  const rows = (Object.keys(groups) as (keyof typeof groups)[]).flatMap(group => {
    const distinct = new Map(groups[group].map(row => [`${row.kind}:${row.site}:${row.target}`, row]));
    return [...distinct.values()].sort((a, b) => priority(a) - priority(b)).map(row => ({ group, row }));
  });
  if (!rows.length) return null;
  return <div className="completion-changes">
    {(Object.keys(groups) as (keyof typeof groups)[]).map(key =>
      <OutcomeGroup key={key} locale={locale} rows={rows.filter(entry => entry.group === key).map(entry => entry.row)}
        group={key} visit={visit} />)}
  </div>;
}

function LessonMilestones({ kingdom, baseline, locale, artwork: { PetArt, SiteArt }, visit }: {
  kingdom?: Valley; baseline?: Pick<Valley, "turn" | "wish">; locale: Locale; artwork: CompletionArtwork;
  visit: (site: ValleySite, outcome?: Forecast) => void;
}) {
  if (!kingdom) return null;
  const goal = kingdom.goal && restoration(kingdom, kingdom.goal);
  const plan = resultOutcomes(kingdom, baseline?.turn);
  const wish = baseline && baseline.turn + 1 === kingdom.turn ? baseline.wish : kingdom.wish;
  const pet = plan.completed.find(row => row.kind === "encounter")?.target ?? kingdom.companion;
  const quiet = !Object.values(plan).some(group => group.length);
  const suggestion = quiet ? suggestedOffer(kingdom) : undefined;
  const format = new Intl.NumberFormat(locale);
  return <div className="completion-milestones">
    <div className="completion-milestone" aria-live="polite" data-testid="kingdom-progress">
      {pet && <div className="completion-pet-art" aria-hidden="true">
        <PetArt pet={pet} growth={kingdom.beds[pet]?.growth ?? 0} />
      </div>}
      <div>
        <h2>{t(locale, "valley.chapter", { count: kingdom.turn })}</h2>
        {quiet && <p>{t(locale, "valley.quietTurn")}</p>}
      </div>
    </div>
    <Changes plan={plan} wish={wish} locale={locale} visit={visit} />
    {suggestion?.site && <div className="completion-outcomes">
      <h3>{t(locale, "valley.suggest")}</h3>
      <button type="button" className="completion-outcome" data-testid="valley-result-suggestion"
        onClick={() => suggestion.site && visit(suggestion.site)}>
        <strong>{offerLabel(locale, suggestion)}</strong>
        <span>{suggestion.price ? t(locale, "kingdom.embers", { amount: suggestion.price }) : t(locale, "valley.free")}
          {t(locale, "valley.divider")}{t(locale, "valley.go")}</span>
      </button>
    </div>}
    {goal && kingdom.goal && <div className="completion-milestone">
      <div className="completion-site-art" aria-hidden="true"><SiteArt item={kingdom.goal} valley={kingdom} owned /></div>
      <div><p data-testid="kingdom-result-goal">
        {t(locale, "kingdom.resultGoal").replace("{item}", kingdomItems(locale)[kingdom.goal])
          .replace("{saved}", format.format(Math.min(kingdom.balance, goal.price)))
          .replace("{price}", format.format(goal.price))}
      </p>
        <progress aria-label={kingdomItems(locale)[kingdom.goal]} value={Math.min(kingdom.balance, goal.price)} max={goal.price} />
      </div>
    </div>}
  </div>;
}

export function MissionCompletion({
  locale, slot, reward, celebrate, count, onHome, kingdom, baseline, mainCompleted, onVisitKingdom, artwork,
}: {
  slot: "main" | "side";
  locale: Locale;
  reward: MissionProgress["reward"] | undefined;
  celebrate: boolean;
  count: ReactNode;
  onHome: () => void;
  kingdom?: Valley;
  baseline?: Pick<Valley, "turn" | "wish">;
  mainCompleted?: boolean;
  onVisitKingdom: (site?: ValleySite, outcome?: Forecast) => void;
  artwork: CompletionArtwork;
}) {
  const bonusId = useId();
  const bonusAmount = reward?.bonus_amount ?? 0;
  const note = reward && awardNote(locale, slot, reward);
  const reason = slot === "main" && bonusAmount > 0 ? bonusReason(locale, reward) : undefined;
  const balance = kingdom?.balance ?? reward?.balance_after;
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
        <div className="completion-coins" data-wide={balance !== undefined && balance >= 100_000}>
          <div className={`completion-coin${celebrate ? " numeric-reward" : ""}`}>
            <CoinReadout locale={locale} label={t(locale, "runner.reward")} amount={reward.amount} />
          </div>
          <div className="completion-coin">
            <CoinReadout locale={locale} label={t(locale, "runner.balance")} amount={balance ?? reward.balance_after} />
          </div>
        </div>
        {reason && <p className="completion-bonus" id={bonusId} data-testid="mission-ember-bonus">
          <strong>{t(locale, "runner.bonusIncluded").replace("{amount}", String(bonusAmount))}</strong>
          <span>{reason}</span>
        </p>}
        {note && <p>{note}</p>}
      </> : <p>{t(locale, "runner.missingReward")}</p>}
      <p>{t(locale, "kingdom.stopAfterLesson")}</p>
      <div className="completion-actions">
        <button type="button" className="kd-button completion-finish" onClick={onHome}>{t(locale, "runner.finishToday")}</button>
        <button type="button" className="kd-button completion-visit" onClick={() => onVisitKingdom()} data-testid="kingdom-open">
          {t(locale, "kingdom.open")}
          <svg aria-hidden="true" viewBox="0 0 20 20" width="22" height="22">
            <path d="M3 10h13m-5-5 5 5-5 5" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" />
          </svg>
        </button>
      </div>
      <LessonMilestones kingdom={kingdom} baseline={baseline} locale={locale} artwork={artwork} visit={onVisitKingdom} />
    </div>
  </section>;
}
