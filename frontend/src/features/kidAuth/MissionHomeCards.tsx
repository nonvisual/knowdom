import { useId } from "react";

import { t, type Locale } from "../../shared/i18n/messages";
import { KingdomFlag } from "../../shared/ui/KingdomFlag";
import "./MissionChoices.css";

type MissionAction = { minutes?: number; remaining?: number; onContinue: () => void };
type MainMissionCardProps = {
  locale: Locale;
  disabled?: boolean;
} & (
  | ({ state: "ready"; welcome?: boolean } & MissionAction)
  | ({ state: "saved" } & MissionAction)
  | { state: "done" | "day-off" | "unavailable" | "stopped" }
);

export function MainMissionCard(props: MainMissionCardProps) {
  const { locale, state, disabled } = props;
  const heading = useId();
  const description = useId();
  if (state === "done") return <KingdomFlag locale={locale} />;
  const details = {
    "day-off": t(locale, "daily.dayOff"), unavailable: t(locale, "daily.noneAvailable"),
    stopped: t(locale, "runner.closed"), ready: t(locale, "missionChoice.mainPurpose"),
    saved: t(locale, "missionChoice.mainPurpose"),
  };
  const duration = state === "saved" ? t(locale, "daily.remainingTime") : t(locale, "daily.duration");
  return <section className="mission-home-card mission-home-main" aria-labelledby={heading}>
    <h2 id={heading}>{t(locale, "missionChoice.main")}</h2>
    <p id={description}>{details[state]}</p>
    {(state === "ready" || state === "saved") && <>
      {props.minutes !== undefined && <p>{duration.replace("{minutes}", String(props.minutes))}</p>}
      {props.remaining !== undefined && <p>
        {t(locale, "daily.remainingExercises").replace("{count}", String(props.remaining))}
      </p>}
      {state === "ready" && (props.welcome
        ? <div className="mission-welcome">
          <strong>{t(locale, "missionChoice.firstSteps")}</strong>
          <ol>
            <li>{t(locale, "missionChoice.try")}</li>
            <li>{t(locale, "missionChoice.mainEmbers")}</li>
            <li>{t(locale, "missionChoice.spend")}</li>
          </ol>
        </div>
        : <p className="mission-preview-note">{t(locale, "missionChoice.mainEmbers")}</p>)}
      <button type="button" className="kd-button" aria-describedby={description} disabled={disabled}
        onClick={props.onContinue}>
        {state === "ready" ? t(locale, "missionChoice.startMain") : t(locale, "missionChoice.resumeMain")}
      </button>
    </>}
  </section>;
}

export function SideMissionEntry(props: {
  locale: Locale;
  disabled?: boolean;
} & (({ state: "saved" } & MissionAction) | { state: "available"; onContinue: () => void })) {
  const { locale, disabled, state, onContinue } = props;
  const heading = useId();
  const description = useId();
  const saved = state === "saved";
  return <section className="mission-home-card" aria-labelledby={heading}>
    <h2 id={heading}>{t(locale, "missionChoice.side")}</h2>
    <p id={description}>{saved ? t(locale, "missionChoice.sideSaved") : t(locale, "missionChoice.sidePurpose")}</p>
    {saved && props.minutes !== undefined &&
      <p>{t(locale, "daily.remainingTime").replace("{minutes}", String(props.minutes))}</p>}
    {saved && props.remaining !== undefined && <p>
      {t(locale, "daily.remainingExercises").replace("{count}", String(props.remaining))}
    </p>}
    <button type="button" className="kd-button mission-choice-secondary" aria-describedby={description}
      disabled={disabled} onClick={onContinue}>
      {saved ? t(locale, "missionChoice.resumeSide") : t(locale, "missionChoice.chooseSide")}
    </button>
  </section>;
}
