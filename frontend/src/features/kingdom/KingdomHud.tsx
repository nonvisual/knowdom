import { t, type Locale } from "../../shared/i18n/messages";
import { number } from "./KingdomPanels";

export type TownPanel = "sites" | "companions" | "colors" | "goal";

export function panelLabels(locale: Locale) {
  return {
    sites: t(locale, "kingdom.book"),
    companions: t(locale, "kingdom.companions"),
    colors: t(locale, "kingdom.colors"),
    goal: t(locale, "kingdom.goalTitle"),
  };
}

const icons = {
  sites: "M12 6Q7 3 2 5v15q5-2 10 1 5-3 10-1V5q-5-2-10 1v15",
  map: "M2 5l7-2 6 2 7-2v16l-7 2-6-2-7 2ZM9 3v16m6-14v16",
  companions: "M7 16c1-1 2-4 5-4s4 3 5 4c3 3 0 6-3 5l-2-1-2 1c-3 1-6-2-3-5Z M6 9a2 2 0 1 1-4 0 2 2 0 0 1 4 0Zm5-4a2 2 0 1 1-4 0 2 2 0 0 1 4 0Zm6 0a2 2 0 1 1-4 0 2 2 0 0 1 4 0Zm5 4a2 2 0 1 1-4 0 2 2 0 0 1 4 0Z",
  colors: "M5 22V2m1 2c5-4 9 3 15 0l-3 5 3 5c-6 3-10-4-15 0",
  goal: "M12 2c1 6 4 9 10 10-6 1-9 4-10 10-1-6-4-9-10-10 6-1 9-4 10-10Z",
  back: "M20 12H4m7-7-7 7 7 7",
  close: "m6 6 12 12M18 6 6 18",
};

function Icon({ name }: { name: keyof typeof icons }) {
  return <svg aria-hidden="true" focusable="false" viewBox="0 0 24 24">
    <path d={icons[name]} fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round" />
  </svg>;
}

export function TownDock({ locale, panel, controls, toggle, map, detail, goal, friends }: {
  locale: Locale; panel?: TownPanel; controls: string; map: () => void; detail: boolean; goal: boolean; friends: boolean;
  toggle: (panel: TownPanel, trigger: HTMLButtonElement) => void;
}) {
  const labels = panelLabels(locale);
  function button(option: TownPanel) {
    return (
      <button key={option} type="button" className="town-dock-button" data-testid={`kingdom-dock-${option}`}
        title={labels[option]}
        aria-expanded={panel === option} aria-controls={panel === option ? controls : undefined}
        onClick={(event) => toggle(option, event.currentTarget)}>
        <Icon name={option} />
        <span>{labels[option]}</span>
      </button>
    );
  }
  return <div className="town-navigation">
    <nav className="town-dock" aria-label={t(locale, "kingdom.title")}>
      <button className="town-dock-button" type="button" data-testid="kingdom-dock-map"
        aria-current={!panel && !detail ? "page" : undefined} onClick={map}>
        <Icon name="map" /><span>{t(locale, "kingdom.map")}</span>
      </button>
      {friends && button("companions")}
      {button("sites")}
    </nav>
    <div className="town-tools">
      {button("colors")}
      {(goal || panel === "goal") && button("goal")}
    </div>
  </div>;
}

export function TownPanelClose({ locale, close }: { locale: Locale; close: () => void }) {
  return <button className="town-hud-close" type="button" data-testid="kingdom-panel-close"
    aria-label={t(locale, "kingdom.backToTown")} title={t(locale, "kingdom.backToTown")} onClick={close}>
    <Icon name="close" />
  </button>;
}

export function TownHeader({ locale, balance, close }: { locale: Locale; balance?: number; close: () => void }) {
  return <header className="town-header">
    <button className="town-close" type="button" data-testid="kingdom-close"
      title={t(locale, "kingdom.close")} onClick={close}>
      <Icon name="back" />
      <span>{t(locale, "kingdom.close")}</span>
    </button>
    <h1 id="town-title" className="town-visually-hidden">{t(locale, "kingdom.title")}</h1>
    {balance !== undefined && <p className="town-balance" data-testid="kingdom-balance" aria-live="polite">
      <svg aria-hidden="true" focusable="false" width="19" height="23" viewBox="0 0 20 24">
        <path d="M11 1c1 6 8 8 8 14a9 9 0 1 1-18 0c0-4 3-8 5-9 0 3 1 5 2 5 3-3 3-6 3-10Z" fill="#dc8045" />
        <path d="M11 12c0 3 4 4 4 7a5 5 0 0 1-10 0c0-2 2-4 3-5 0 2 1 2 2 2Z" fill="#ffda82" />
      </svg>
      <span className="town-full-price">{balance === 1 ? t(locale, "kingdom.oneEmber") : t(locale, "kingdom.embers").replace("{amount}", number(locale, balance))}</span>
      <span aria-hidden="true" className="town-compact-price" data-amount={number(locale, balance)} />
    </p>}
  </header>;
}
