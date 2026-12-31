import { useCallback, useId, useRef, useState } from "react";

import type { Valley, ValleySite } from "../../api/valley";
import { t, type Locale } from "../../shared/i18n/messages";
import { focusScreen } from "../../shared/ui/focusScreen";
import { offersFor } from "../../shared/valleyPlan";
import { panelLabels, TownDock, TownHeader, TownPanelClose, type TownPanel } from "./KingdomHud";
import { KingdomScene } from "./KingdomScene";
import type { Light } from "./KingdomPanels";
import { Colors, GoalPanel, number, Personalize, Sites } from "./KingdomPanels";
import { SitePreview } from "./SitePreview";
import { LoadIssue, SaveIssue, type Act } from "./ValleyActions";
import { Friends } from "./ValleyFriends";
import { EggArt } from "./ValleyIllustrations";
import "./KingdomTown.css";
import "./valley.css";

type Props = {
  locale: Locale;
  open: boolean;
  kingdom?: Valley;
  site?: ValleySite;
  error: boolean;
  checking: boolean;
  saving: boolean;
  saveError: boolean;
  act: Act;
  leave: () => void;
  retry: () => void;
  retrySave?: () => void;
  clearSaveError: () => void;
};

const storyPages = ["valley", "dragon", "inheritance"] as const;
function Story({ locale, kingdom, step, busy, saving, saveError, retrySave, onNext, onSkip, act }: {
  locale: Locale; kingdom: Valley; step: number; busy: boolean; saving: boolean; saveError: boolean; retrySave?: () => void;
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
        : <EggArt />}</div>
    </div>
    <div className="town-story-sheet">
      <div key={page} className="town-story-copy">
        <p className="town-kicker">{t(locale, "kingdom.storyStep").replace("{step}", number(locale, step + 1))}</p>
        <h2 id="town-story-heading" tabIndex={-1} ref={focusScreen}>{titles[page]}</h2>
        <p>{bodies[page]}</p>
        {page === "dragon" && <Colors locale={locale} valley={kingdom} busy={busy} act={act} />}
        <SaveIssue locale={locale} busy={saving} saveError={saveError} retrySave={retrySave} />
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

function TownContents({ locale, kingdom, busy, saving, saveError, retrySave, act, picked, select,
  replay, panel, toggle, closePanel, dismissPanel }: {
  locale: Locale; kingdom: Valley; busy: boolean; saving: boolean; saveError: boolean; retrySave?: () => void;
  act: Act; picked?: ValleySite; select: (item: ValleySite) => void; replay: () => void; panel?: TownPanel;
  toggle: (panel: TownPanel, trigger: HTMLButtonElement) => void; closePanel: () => void; dismissPanel: () => void;
}) {
  const panelId = useId();
  const [light, setLight] = useState<Light>("sun");
  const context = { locale, valley: kingdom, busy, act, select };
  return <>
    <section className="town-map" aria-labelledby="town-map-title" aria-describedby="town-map-help"
      onFocus={panel ? dismissPanel : undefined}>
      <h2 className="town-map-title" id="town-map-title" tabIndex={-1} ref={focusScreen}>
        {t(locale, "kingdom.valley")}
        <small>{t(locale, "valley.chapter", { count: kingdom.turn })}</small>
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
          {panel === "sites" && <Sites {...context} />}
          {panel === "companions" && <Friends {...context} />}
          {panel === "colors" && <Personalize {...context} replay={replay} light={light} setLight={setLight} />}
          {panel === "goal" && <GoalPanel {...context} />}
          {!picked && <SaveIssue locale={locale} busy={saving} saveError={saveError} retrySave={retrySave} />}
        </div>
      </section>
    )}
  </>;
}

function useDialog() {
  const ref = useRef<HTMLDialogElement | null>(null);
  const attach = useCallback((element: HTMLDialogElement | null) => {
    ref.current = element;
    if (!element || element.open) return;
    // A result shortcut mounts both dialogs together. Child refs attach
    // first, but the valley must enter the top layer before its detail.
    const parent = element.parentElement?.closest<HTMLDialogElement>(".town-dialog");
    if (parent && !parent.open) parent.showModal();
    element.showModal();
    if (parent) element.querySelector<HTMLElement>("h2")?.focus({ preventScroll: true });
  }, []);
  return { ref, attach };
}

export function KingdomTown({ open, ...props }: Props) {
  return open ? <OpenTown {...props} /> : null;
}

function TownNotice({ locale, kingdom, error, retry, saving, saveError, retrySave, showSave }: Pick<
  Props, "locale" | "kingdom" | "error" | "retry" | "saving" | "saveError" | "retrySave"
> & { showSave: boolean }) {
  if (error) return <div className="town-notice"><LoadIssue locale={locale} retry={retry} /></div>;
  if (!kingdom) return <div className="town-notice"><p role="status">{t(locale, "kingdom.loading")}</p></div>;
  if (showSave && (saveError || retrySave)) return <div className="town-notice">
    <SaveIssue locale={locale} busy={saving} saveError={saveError} retrySave={retrySave} />
  </div>;
  return null;
}

function OpenTown({ locale, kingdom, site, error, checking, saving, saveError, retrySave, act, leave, retry, clearSaveError }: Omit<Props, "open">) {
  const town = useDialog();
  const preview = useDialog();
  const [picked, setPicked] = useState<ValleySite | undefined>(site);
  const [panel, setPanel] = useState<TownPanel>();
  const panelTrigger = useRef<HTMLButtonElement>(null);
  const [step, setStep] = useState(0);
  const [replay, setReplay] = useState(false);
  const story = kingdom && (!kingdom.introduced || replay);
  const busy = saving || checking || error || Boolean(retrySave);

  function closePreview() {
    preview.ref.current?.close();
    setPicked(undefined);
  }

  function closeTown() {
    town.ref.current?.close();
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

  function select(item: ValleySite) {
    clearSaveError();
    setPicked(item);
  }

  function finishStory() {
    function done() { setStep(0); setReplay(false); }
    if (kingdom?.introduced) done();
    else if (kingdom) {
      const offer = offersFor(kingdom, "introduce")[0];
      if (offer) act(offer, done);
    }
  }

  return <dialog className="town-dialog" ref={town.attach} data-testid="kingdom-town" data-color={kingdom?.color}
    lang={locale} aria-labelledby="town-title" onCancel={(event) => {
      event.preventDefault();
      if (panel) closePanel();
      else closeTown();
    }}>
    <TownHeader locale={locale} balance={kingdom?.balance} close={closeTown} />
    <TownNotice locale={locale} kingdom={kingdom} error={error} retry={retry} saving={saving} saveError={saveError}
      retrySave={retrySave} showSave={!picked && !story && !panel} />
    {kingdom && (story
      ? <Story locale={locale} kingdom={kingdom} step={step} onSkip={finishStory} busy={busy} saving={saving}
        act={act} saveError={saveError} retrySave={retrySave}
        onNext={() => step + 1 === storyPages.length ? finishStory() : setStep(step + 1)} />
      : <TownContents locale={locale} kingdom={kingdom} saving={saving} busy={busy} act={act} picked={picked} select={select}
        panel={panel} toggle={togglePanel} closePanel={closePanel} dismissPanel={() => setPanel(undefined)}
        saveError={saveError} retrySave={retrySave}
        replay={() => { clearSaveError(); setPanel(undefined); setStep(0); setReplay(true); }} />)}
    {!story && kingdom && picked && <SitePreview locale={locale} valley={kingdom} site={picked} busy={busy} saving={saving}
      retryLoad={error ? retry : undefined} saveError={saveError} retrySave={retrySave} act={act}
      close={closePreview} attach={preview.attach} select={select} />}
  </dialog>;
}
