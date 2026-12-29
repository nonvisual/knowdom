import { useCallback, useId, useRef, useState } from "react";

import type { Item, Kingdom } from "../../api/kingdom";
import { t, type Locale } from "../../shared/i18n/messages";
import { focusScreen } from "../../shared/ui/focusScreen";
import { panelLabels, TownDock, TownHeader, TownPanelClose, type TownPanel } from "./KingdomHud";
import { KingdomScene } from "./KingdomScene";
import type { Light } from "./KingdomPanels";
import { Colors, Companions, GoalPanel, number, Personalize, Sites, type Act } from "./KingdomPanels";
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
function Story({ locale, kingdom, step, busy, saveError, onNext, onSkip, act }: {
  locale: Locale; kingdom: Kingdom; step: number; busy: boolean; saveError: boolean;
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
  return <section className="town-story" data-page={page} aria-labelledby="town-story-heading" data-testid="kingdom-story">
    <div className="town-story-art" aria-hidden="true">
      <div className="town-guide">{last ? <img src={new URL("./art/chest.webp", import.meta.url).href} alt="" />
        : <PetArt pet="dragon" lessons={kingdom.lessons} />}</div>
    </div>
    <div className="town-story-sheet">
      <div key={page} className="town-story-copy">
        <p className="town-kicker">{t(locale, "kingdom.storyStep").replace("{step}", number(locale, step + 1))}</p>
        <h2 id="town-story-heading" tabIndex={-1} ref={focusScreen}>{titles[page]}</h2>
        <p>{bodies[page]}</p>
        {page === "dragon" && <Colors locale={locale} color={kingdom.color} busy={busy} onChange={act} />}
        {saveError && <p role="alert" className="kd-form-error">{t(locale, "kingdom.saveError")}</p>}
      </div>
      <div className="town-actions town-story-actions">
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

function TownContents({ locale, kingdom, saving, saveError, act, picked, select, replay, panel, toggle, closePanel, dismissPanel }: {
  locale: Locale; kingdom: Kingdom; saving: boolean; saveError: boolean; act: Act; picked?: Item;
  select: (item: Item) => void; replay: () => void; panel?: TownPanel;
  toggle: (panel: TownPanel, trigger: HTMLButtonElement) => void; closePanel: () => void; dismissPanel: () => void;
}) {
  const panelId = useId();
  const [light, setLight] = useState<Light>("sun");
  return <>
    <section className="town-map" aria-labelledby="town-map-title" aria-describedby="town-map-help"
      onFocus={panel ? dismissPanel : undefined}>
      <h2 className="town-map-title" id="town-map-title" tabIndex={-1} ref={focusScreen}>
        {t(locale, "kingdom.valley")}
      </h2>
      <p className="town-visually-hidden" id="town-map-help">{t(locale, "kingdom.mapHelp")}</p>
      <KingdomScene kingdom={kingdom} locale={locale} light={light} preview={picked} onSelect={(item) => {
        dismissPanel();
        select(item);
      }} />
    </section>
    <TownDock locale={locale} panel={panel} controls={panelId} toggle={toggle} />
    {panel && (
      <section key={panel} id={panelId} className="town-hud-sheet" aria-label={panelLabels(locale)[panel]}
        tabIndex={-1} ref={focusScreen} data-panel={panel} data-testid="kingdom-panel">
        <TownPanelClose locale={locale} close={closePanel} />
        <div className="town-panel-scroll">
          {panel === "sites" && <Sites locale={locale} kingdom={kingdom} onSelect={select} busy={saving} />}
          {panel === "companions" && <Companions locale={locale} kingdom={kingdom} busy={saving} act={act} select={select} />}
          {panel === "colors" && <Personalize locale={locale} color={kingdom.color} busy={saving} act={act}
            replay={replay} light={light} setLight={setLight} />}
          {panel === "goal" && <GoalPanel locale={locale} kingdom={kingdom} busy={saving} act={act} select={select} />}
          {saveError && <p role="alert" className="kd-form-error town-panel-alert">{t(locale, "kingdom.saveError")}</p>}
        </div>
      </section>
    )}
  </>;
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
  const [panel, setPanel] = useState<TownPanel>();
  const panelTrigger = useRef<HTMLButtonElement>(null);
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
    setPanel(undefined);
    setStep(0);
    setReplay(false);
    leave();
  }

  function closePanel() {
    setPanel(undefined);
    panelTrigger.current?.focus();
  }

  function togglePanel(next: TownPanel, trigger: HTMLButtonElement) {
    panelTrigger.current = trigger;
    if (next === panel) closePanel();
    else setPanel(next);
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
    lang={locale} aria-labelledby="town-title" onCancel={(event) => {
      event.preventDefault();
      if (panel) closePanel();
      else closeTown();
    }}>
    <TownHeader locale={locale} balance={kingdom?.balance} close={closeTown} />
    {saveError && !site && !story && !panel &&
      <p role="alert" className="kd-form-error town-notice">{t(locale, "kingdom.saveError")}</p>}
    {!kingdom && <div className="town-notice">{error ? <>
      <p role="alert">{t(locale, "kingdom.loadError")}</p>
      <button className="kd-button" onClick={retry} type="button">{t(locale, "onboarding.retry")}</button>
    </> : <p role="status">{t(locale, "kingdom.loading")}</p>}</div>}
    {kingdom && (story
      ? <Story locale={locale} kingdom={kingdom} step={step} onSkip={finishStory} busy={saving}
        act={act} saveError={saveError} onNext={() => step + 1 === storyPages.length ? finishStory() : setStep(step + 1)} />
      : <TownContents locale={locale} kingdom={kingdom} saving={saving} act={act} picked={picked} select={select}
        panel={panel} toggle={togglePanel} closePanel={closePanel} dismissPanel={() => setPanel(undefined)} saveError={saveError && !site}
        replay={() => { clearSaveError(); setPanel(undefined); setStep(0); setReplay(true); }} />)}
    {kingdom && site && <SitePreview locale={locale} kingdom={kingdom} site={site} busy={saving}
      saveError={saveError} act={(command) => act(command, () => {
        closePreview();
        if (panel) closePanel();
      })} close={closePreview} attach={preview.attach} select={select} />}
  </dialog>;
}
