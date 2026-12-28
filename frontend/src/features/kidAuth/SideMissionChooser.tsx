import { useId, useState, type FormEvent } from "react";

import { t, type Locale } from "../../shared/i18n/messages";
import { practiceSkillLabel, type practiceSkills } from "../../shared/practiceSkills";
import { focusScreen } from "../../shared/ui/focusScreen";
import "./MissionChoices.css";

type Topic = typeof practiceSkills[number];
type WorksheetKind = "fresh" | "reinforcement";
type GeneratedKind = "mix" | "topic" | "again";
type SideKind = GeneratedKind | WorksheetKind;
type SideMinutes = 5 | 10;

export type SideMissionSelection =
  | { kind: "mix" | "again"; minutes: SideMinutes }
  | { kind: "topic"; topic: Topic; minutes: SideMinutes }
  | { kind: WorksheetKind };

export type SideMissionOptions = {
  mix: boolean;
  topics: readonly Topic[];
  practiseAgain: boolean;
  worksheets: readonly { kind: WorksheetKind; minutes: number }[];
  defaultMinutes: SideMinutes;
  lengths: readonly { minutes: SideMinutes; baseCoins: number }[];
};

const cards = {
  mix: (locale) => ({ title: t(locale, "missionChoice.mix"), purpose: t(locale, "missionChoice.mixPurpose"), mark: "✦" }),
  topic: (locale) => ({
    title: t(locale, "missionChoice.topic"), purpose: t(locale, "missionChoice.topicPurpose"), mark: "◎",
  }),
  again: (locale) => ({ title: t(locale, "practice.again"), purpose: t(locale, "missionChoice.againPurpose"), mark: "↻" }),
  fresh: (locale) => ({ title: t(locale, "practice.fresh"), purpose: t(locale, "missionChoice.freshPurpose"), mark: "＋" }),
  reinforcement: (locale) => ({
    title: t(locale, "practice.reinforcement"), purpose: t(locale, "missionChoice.reviewPurpose"), mark: "✓",
  }),
} satisfies Record<SideKind, (locale: Locale) => { title: string; purpose: string; mark: string }>;

function availableKinds(options: SideMissionOptions): SideKind[] {
  const kinds: SideKind[] = [];
  if (options.mix) kinds.push("mix");
  if (options.topics.length > 0) kinds.push("topic");
  if (options.practiseAgain) kinds.push("again");
  return kinds.concat(options.worksheets.map((worksheet) => worksheet.kind));
}

function isGenerated(kind: SideKind | undefined): kind is GeneratedKind {
  return kind === "mix" || kind === "topic" || kind === "again";
}

function MissionOptionCard({ locale, kind, name, checked, onChoose }: {
  locale: Locale;
  kind: SideKind;
  name: string;
  checked: boolean;
  onChoose: () => void;
}) {
  const title = useId();
  const purpose = useId();
  const card = cards[kind](locale);
  return <label className="kd-choice-card mission-option-card">
    <span className="mission-option-mark" aria-hidden="true">{card.mark}</span>
    <span className="mission-option-copy">
      <strong id={title}>{card.title}</strong>
      <span id={purpose}>{card.purpose}</span>
    </span>
    <input type="radio" name={name} className="kd-check-control" checked={checked}
      aria-labelledby={title} aria-describedby={purpose} onChange={onChoose} />
  </label>;
}

function SidePreview({ locale, minutes, reward, coinLimitReached }: {
  locale: Locale;
  minutes: number;
  reward?: string;
  coinLimitReached: boolean;
}) {
  return <div className="mission-preview">
    <p><strong>{t(locale, "daily.duration").replace("{minutes}", String(minutes))}</strong></p>
    {!coinLimitReached && reward && <p>{reward}</p>}
    <p className="mission-preview-note">
      {coinLimitReached ? t(locale, "practice.capReached") : t(locale, "missionChoice.coinNote")}
    </p>
  </div>;
}

function selectedTopic(picked: Topic | undefined, topics: readonly Topic[]): Topic | undefined {
  if (picked) return topics.includes(picked) ? picked : undefined;
  return topics.length === 1 ? topics[0] : undefined;
}

function selectionFor(
  kind: SideKind | undefined, topic: Topic | undefined, minutes: SideMinutes,
): SideMissionSelection | undefined {
  if (!kind) return undefined;
  if (kind === "topic") return topic ? { kind, topic, minutes } : undefined;
  return isGenerated(kind) ? { kind, minutes } : { kind };
}

export function SideMissionChooser({
  locale, options, disabled, coinLimitReached = false, onBack, onStart,
}: {
  locale: Locale;
  options: SideMissionOptions;
  disabled?: boolean;
  coinLimitReached?: boolean;
  onBack: () => void;
  onStart: (selection: SideMissionSelection) => void;
}) {
  const name = useId();
  const kinds = availableKinds(options);
  const [picked, setPicked] = useState<SideKind | undefined>(kinds[0]);
  const [pickedTopic, setPickedTopic] = useState<Topic | undefined>();
  const [minutes, setMinutes] = useState<SideMinutes>(options.defaultMinutes);
  const kind = picked && kinds.includes(picked) ? picked : undefined;
  const topic = selectedTopic(pickedTopic, options.topics);
  const selection = selectionFor(kind, topic, minutes);
  const worksheet = options.worksheets.find((option) => option.kind === kind);
  const generated = isGenerated(kind);
  const previewMinutes = generated ? minutes : worksheet?.minutes;
  const baseCoins = worksheet ? 5 : options.lengths.find((length) => length.minutes === minutes)?.baseCoins;
  const reward = worksheet?.kind === "fresh" ? t(locale, "missionChoice.freshCoins")
    : baseCoins === undefined ? undefined : t(locale, "missionChoice.coins").replace("{coins}", String(baseCoins));

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!disabled && selection) onStart(selection);
  }

  return <section className="mission-chooser kd-form-stack" aria-labelledby={`${name}-title`}>
    <header>
      <span className="kd-badge">{t(locale, "missionChoice.optional")}</span>
      <h1 className="kd-display-heading" id={`${name}-title`} tabIndex={-1} ref={focusScreen}>
        {t(locale, "missionChoice.chooseSide")}
      </h1>
      <p>{t(locale, "missionChoice.sidePurpose")}</p>
    </header>
    <form className="kd-form-stack" onSubmit={submit}>
      {kinds.length > 0 ? <fieldset className="kd-fieldset" disabled={disabled}>
        <legend>{t(locale, "missionChoice.what")}</legend>
        <div className="mission-option-grid">
          {kinds.map((option) => <MissionOptionCard key={option} locale={locale} kind={option} name={name}
            checked={kind === option} onChoose={() => setPicked(option)} />)}
        </div>
      </fieldset> : <p>{t(locale, "missionChoice.noSide")}</p>}
      {kind === "topic" && <label className="kd-field kd-field-label">
        {t(locale, "missionChoice.whichTopic")}
        <select className="kd-text-input" value={topic ?? ""} disabled={disabled}
          onChange={(event) => setPickedTopic(options.topics.find((option) => option === event.target.value))}>
          <option value="" disabled>{t(locale, "missionChoice.pickTopic")}</option>
          {options.topics.map((option) => <option key={option} value={option}>
            {practiceSkillLabel(locale, option)}
          </option>)}
        </select>
      </label>}
      {generated && <fieldset className="kd-fieldset" disabled={disabled}>
        <legend>{t(locale, "missionChoice.howLong")}</legend>
        <div className="mission-lengths">
          {options.lengths.map(({ minutes: length }) => <label key={length} className="kd-choice-card mission-length">
            <input type="radio" name={`${name}-minutes`} className="kd-check-control"
              checked={length === minutes} onChange={() => setMinutes(length)} />
            {t(locale, "missionChoice.minutes").replace("{minutes}", String(length))}
          </label>)}
        </div>
      </fieldset>}
      <div role="status">
        {previewMinutes !== undefined &&
          <SidePreview locale={locale} minutes={previewMinutes} reward={reward} coinLimitReached={coinLimitReached} />}
      </div>
      <div className="mission-choice-actions">
        {kinds.length > 0 && <button className="kd-button" type="submit" disabled={disabled || !selection}>
          {t(locale, "missionChoice.startSide")}
        </button>}
        <button className="kd-button mission-choice-secondary" type="button" onClick={onBack} disabled={disabled}>
          {t(locale, "missionChoice.back")}
        </button>
      </div>
    </form>
  </section>;
}
