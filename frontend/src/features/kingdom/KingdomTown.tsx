import { useCallback, useRef, useState } from "react";

import type { Item, Kingdom } from "../../api/kingdom";
import { t, type Locale } from "../../shared/i18n/messages";
import { focusScreen } from "../../shared/ui/focusScreen";
import { KingdomScene } from "./KingdomScene";
import { Colors, Companions, GoalPanel, number, Sites, type Act } from "./KingdomPanels";
import { PetArt } from "./PetArt";
import { SitePreview } from "./SitePreview";
import "./KingdomTown.css";

type Props = {
  locale: Locale;
  open: boolean;
  kingdom?: Kingdom;
  error: boolean;
  saving: boolean;
  saveError: boolean;
  act: Act;
  leave: () => void;
  retry: () => void;
  clearSaveError: () => void;
};

const storyPages = ["valley", "dragon", "inheritance"] as const;
function Story({ locale, kingdom, step, busy, onNext, onSkip, act }: {
  locale: Locale; kingdom: Kingdom; step: number; busy: boolean;
  onNext: () => void; onSkip: () => void; act: Act;
}) {
  const page = storyPages[step];
  const last = page === "inheritance";
  const titles = {
    valley: t(locale, "kingdom.storyTitle.valley"), dragon: t(locale, "kingdom.storyTitle.dragon"),
    inheritance: t(locale, "kingdom.storyTitle.inheritance"),
  };
  const bodies = {
    valley: t(locale, "kingdom.storyBody.valley"), dragon: t(locale, "kingdom.storyBody.dragon"),
    inheritance: kingdom.introduced ? t(locale, "kingdom.storyReplayEnd") : t(locale, "kingdom.storyBody.inheritance"),
  };
  return <section className="town-story" aria-labelledby="town-story-heading" data-testid="kingdom-story">
    <div className="town-story-art" aria-hidden="true">
      <div className="town-guide"><PetArt pet="dragon" lessons={kingdom.lessons} /></div>
    </div>
    <div className="town-story-copy">
      <p className="town-kicker">{t(locale, "kingdom.storyStep").replace("{step}", number(locale, step + 1))}</p>
      <h2 key={page} id="town-story-heading" tabIndex={-1} ref={focusScreen}>{titles[page]}</h2>
      <p aria-live="polite">{bodies[page]}</p>
      {page === "dragon" && <Colors locale={locale} color={kingdom.color} busy={busy} onChange={act} />}
      <div className="town-actions">
        <button className="kd-button" type="button" disabled={busy} data-testid="kingdom-story-next" onClick={onNext}>
          {last ? t(locale, "kingdom.enterTown") : t(locale, "kingdom.storyNext")}
        </button>
        <button className="town-small-button" type="button" disabled={busy} data-testid="kingdom-story-skip" onClick={onSkip}>
          {t(locale, "kingdom.storySkip")}
        </button>
      </div>
    </div>
  </section>;
}

function TownContents({ locale, kingdom, saving, act, select, replay }: {
  locale: Locale; kingdom: Kingdom; saving: boolean; act: Act;
  select: (item: Item) => void; replay: () => void;
}) {
  return <>
    <section className="town-map" aria-labelledby="town-map-title">
      <header className="town-map-heading">
        <div><p className="town-kicker">{t(locale, "kingdom.mapLabel")}</p>
          <h2 id="town-map-title" tabIndex={-1} ref={focusScreen}>{t(locale, "kingdom.valley")}</h2></div>
        <p>{t(locale, "kingdom.mapHelp")}</p>
      </header>
      <KingdomScene kingdom={kingdom} locale={locale} onSelect={select} />
    </section>
    <div className="town-panels">
      <GoalPanel locale={locale} kingdom={kingdom} busy={saving} act={act} select={select} />
      <section className="town-panel town-personalize">
        <Colors locale={locale} color={kingdom.color} busy={saving} onChange={act} />
        <button className="town-small-button" type="button" data-testid="kingdom-story-replay" onClick={replay}>
          {t(locale, "kingdom.storyReplay")}
        </button>
      </section>
      <Sites locale={locale} kingdom={kingdom} onSelect={select} />
      <Companions locale={locale} kingdom={kingdom} busy={saving} act={act} select={select} />
    </div>
  </>;
}

function TownHeader({ locale, kingdom, close }: { locale: Locale; kingdom?: Kingdom; close: () => void }) {
  return <header className="town-header">
    <div className="town-title">
      <svg aria-hidden="true" width="36" height="40" viewBox="0 0 36 40">
        <path d="M3 3h30v18q0 8-15 16Q3 29 3 21Z" fill="var(--swatch, #dfa941)" stroke="#ffedbd" strokeWidth="2" />
        <path d="m8 24 1-12 5 5 4-8 4 8 5-5 1 12Z" fill="#203d37" />
      </svg>
      <h1 id="town-title" className="kd-display-heading">{t(locale, "kingdom.title")}</h1>
    </div>
    {kingdom && <p className="town-balance" data-testid="kingdom-balance" aria-live="polite">
      <svg aria-hidden="true" width="20" height="23" viewBox="0 0 20 24">
        <path d="M11 1c1 6 8 8 8 14a9 9 0 1 1-18 0c0-4 3-8 5-9 0 3 1 5 2 5 3-3 3-6 3-10Z" fill="#bd582d" />
        <path d="M11 12c0 3 4 4 4 7a5 5 0 0 1-10 0c0-2 2-4 3-5 0 2 1 2 2 2Z" fill="#f2bc4c" />
      </svg>
      {t(locale, "kingdom.embers").replace("{amount}", number(locale, kingdom.balance))}
    </p>}
    <button className="town-close" type="button" data-testid="kingdom-close" onClick={close}>
      <svg aria-hidden="true" width="18" height="18" viewBox="0 0 20 20">
        <path d="M3 10h13m-8-5-5 5 5 5" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" />
      </svg>
      {t(locale, "kingdom.close")}
    </button>
  </header>;
}

function useDialog() {
  const ref = useRef<HTMLDialogElement | null>(null);
  const attach = useCallback((element: HTMLDialogElement | null) => {
    ref.current = element;
    if (element && !element.open) element.showModal();
  }, []);
  return { ref, attach };
}

export function KingdomTown({ locale, open, kingdom, error, saving, saveError, act, leave, retry, clearSaveError }: Props) {
  const town = useDialog();
  const preview = useDialog();
  const [picked, setPicked] = useState<Item>();
  const [step, setStep] = useState(0);
  const [replay, setReplay] = useState(false);
  const story = kingdom && (!kingdom.introduced || replay);
  const site = kingdom?.catalogue.find(({ item }) => item === picked);

  function closePreview() {
    preview.ref.current?.close();
    setPicked(undefined);
  }

  function closeTown() {
    town.ref.current?.close();
    setPicked(undefined);
    leave();
  }

  function select(item: Item) {
    if (saving) return;
    clearSaveError();
    setPicked(item);
  }

  function finishStory() {
    function done() { setStep(0); setReplay(false); }
    if (kingdom?.introduced) done();
    else act({ action: "introduce", value: "" }, done);
  }

  if (!open) return null;
  return <dialog className="town-dialog" ref={town.attach} data-testid="kingdom-town" data-color={kingdom?.color}
    aria-labelledby="town-title" onCancel={(event) => { event.preventDefault(); closeTown(); }}>
    <TownHeader locale={locale} kingdom={kingdom} close={closeTown} />
    {saveError && !site && <p role="alert" className="kd-form-error town-notice">{t(locale, "kingdom.saveError")}</p>}
    {!kingdom && <div className="town-notice">{error ? <>
      <p role="alert">{t(locale, "kingdom.loadError")}</p>
      <button className="kd-button" onClick={retry} type="button">{t(locale, "onboarding.retry")}</button>
    </> : <p role="status">{t(locale, "kingdom.loading")}</p>}</div>}
    {kingdom && (story
      ? <Story locale={locale} kingdom={kingdom} step={step} onSkip={finishStory} busy={saving}
        act={act} onNext={() => step + 1 === storyPages.length ? finishStory() : setStep(step + 1)} />
      : <TownContents locale={locale} kingdom={kingdom} saving={saving} act={act} select={select}
        replay={() => { clearSaveError(); setStep(0); setReplay(true); }} />)}
    {kingdom && site && <SitePreview locale={locale} kingdom={kingdom} site={site} busy={saving}
      saveError={saveError} act={act} close={closePreview} attach={preview.attach} select={select} />}
  </dialog>;
}
