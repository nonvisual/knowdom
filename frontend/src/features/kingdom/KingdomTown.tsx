import { Activity, useCallback, useId, useRef, useState } from "react";

import type { Forecast, Pet, Valley, ValleySite } from "../../api/valley";
import { kingdomItems, kingdomPets } from "../../shared/i18n/kingdomLabels";
import { t, type Locale } from "../../shared/i18n/messages";
import { offerLabel } from "../../shared/i18n/valleyLabels";
import { focusScreen } from "../../shared/ui/focusScreen";
import { forestSites, homes, offersFor, suggestedOffer, visiblePets } from "../../shared/valleyPlan";
import { CampaignBook, CampaignNews } from "./Campaign";
import { panelLabels, TownDock, TownHeader, TownPanelClose, type TownPanel } from "./KingdomHud";
import { KingdomScene } from "./KingdomScene";
import type { Light } from "./KingdomPanels";
import { Colors, GoalPanel, number, Personalize, Sites } from "./KingdomPanels";
import { SitePreview } from "./SitePreview";
import { LoadIssue, SaveIssue, type Act, type ValleyContext } from "./ValleyActions";
import { Friends } from "./ValleyFriends";
import { EggArt } from "./ValleyIllustrations";
import "./KingdomTown.css";
import "./valley.css";
import "./portrait.css";
import "./portraitHud.css";
import "./landmarks.css";

type Props = {
  locale: Locale;
  open: boolean;
  kingdom?: Valley;
  site?: ValleySite;
  outcome?: Forecast;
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
      <div className="town-guide"><img alt="" src={last ? new URL("./art/chest.webp", import.meta.url).href
        : page === "dragon" ? new URL("./art/nest-before.webp", import.meta.url).href
        : new URL("./art/castle-before.webp", import.meta.url).href} /></div>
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

type Page = { panel?: TownPanel; source?: TownPanel; site?: ValleySite; pet?: Pet; outcome?: Forecast };
type Previous = { page: Page; scroll: number; focus?: string };

function useNavigation(site?: ValleySite, outcome?: Forecast) {
  const [page, setPage] = useState<Page>({ site: outcome?.site ?? site, outcome });
  const history = useRef<Previous[]>([]);
  const previous = useRef<Previous | null>(null);

  function map() {
    history.current = [];
    previous.current = null;
    setPage({});
  }

  function back() {
    const last = history.current.pop();
    if (!last) return map();
    previous.current = last;
    setPage(last.page);
  }

  function open(next: Page) {
    const active = document.activeElement;
    const body = active?.closest(".town-panel-scroll, .valley-preview-body");
    if (page.panel || page.site) {
      history.current.push({ page, scroll: body?.scrollTop ?? 0, focus: active?.getAttribute("data-testid") ?? undefined });
    } else if (active instanceof HTMLButtonElement) {
      history.current.push({ page: {}, scroll: 0, focus: active.dataset.testid });
    }
    setPage({ ...next, source: page.panel ?? page.source });
  }

  function restore(element: HTMLElement | null) {
    if (!element || !previous.current) return;
    const { focus, scroll } = previous.current;
    previous.current = null;
    const body = element.querySelector(page.site ? ".valley-preview-body" : ".town-panel-scroll");
    if (body) body.scrollTop = scroll;
    const target = page.site ? body : element;
    if (focus) target?.querySelector<HTMLElement>(`[data-testid="${CSS.escape(focus)}"]`)?.focus({ preventScroll: true });
  }

  function toggle(panel: TownPanel, button: HTMLButtonElement) {
    if (page.panel === panel) return map();
    history.current = [{ page: {}, scroll: 0, focus: button.dataset.testid }];
    setPage({ panel });
  }
  return { page, open, toggle, back, map, restore };
}

function News({ forest, ...context }: ValleyContext & { forest: boolean }) {
  const { locale, valley, select, visit } = context;
  if (forest && !valley.completed.hollow_oak) {
    return <button className="campaign-news town-small-button" type="button" onClick={() => select("hollow_oak")}>
      {t(locale, "valley.openSite", { where: kingdomItems(locale).hollow_oak })}
    </button>;
  }
  const ready = valley.forecast.some((row) => row.due_turn <= valley.turn);
  if (ready || valley.next_step || forest) return <CampaignNews {...context} />;
  const firstMeeting = !valley.goal && valley.owned.includes("nest") && valley.encounters.includes("dragon")
    ? offersFor(valley, "welcome", "dragon").find(offer => !offer.blocked) : undefined;
  const suggestion = firstMeeting ?? suggestedOffer(valley);
  const site = suggestion?.site;
  if (!site || !suggestion) return <CampaignNews {...context} />;
  const pet = suggestion.command.action === "welcome" ? suggestion.command.target : undefined;
  if (!pet && valley.forecast.length) return <CampaignNews {...context} />;
  const where = pet ? t(locale, "valley.petOpen", { what: kingdomPets(locale)[pet] }) : offerLabel(locale, suggestion);
  return <button className="campaign-news town-small-button" type="button" onClick={() => pet && visit ? visit(pet) : select(site)}
    data-testid="kingdom-invitation">
    {pet === "dragon" && valley.owned.includes("nest") && <EggArt />}
    {t(locale, "valley.openSite", { where })}
  </button>;
}

function Sheet({ panel, light, setLight, replay, ...context }: ValleyContext & {
  panel: TownPanel; light: Light; setLight: (value: Light) => void; replay: () => void;
}) {
  switch (panel) {
    case "sites": return <><CampaignBook {...context} /><Sites {...context} /></>;
    case "companions": return <Friends {...context} />;
    case "colors": return <Personalize {...context} replay={replay} light={light} setLight={setLight} />;
    case "goal": return <GoalPanel {...context} />;
  }
}

function TownContents({ locale, kingdom, busy, saving, saveError, retrySave, act, navigation, replay, retryLoad }: {
  locale: Locale; kingdom: Valley; busy: boolean; saving: boolean; saveError: boolean; retrySave?: () => void;
  act: Act; navigation: ReturnType<typeof useNavigation>; replay: () => void; retryLoad?: () => void;
}) {
  const panelId = useId();
  const { page: { panel, source, site, pet, outcome }, open, toggle, back, map, restore } = navigation;
  const sheet = panel ?? source;
  const [region, setRegion] = useState(Boolean(site && forestSites.includes(site)));
  const forest = Boolean(kingdom.completed.survey && (site && !pet ? forestSites.includes(site) : region));
  const [light, setLight] = useState<Light>("sun");
  const select = (item: ValleySite) => open({ site: item });
  const visit = (friend: Pet) => open({ site: homes[friend], pet: friend });
  const context = { locale, valley: kingdom, busy, act, select, visit };
  const detail = Boolean(site);
  return <div className="town-contents" ref={restore}>
    <section className="town-map" aria-labelledby="town-map-title" aria-describedby="town-map-help"
      inert={detail || Boolean(panel)}>
      <h2 className="town-map-title" id="town-map-title" tabIndex={-1} ref={focusScreen}>
        {kingdom.completed.survey ? <span className="town-regions">
          <button type="button" className="town-dock-button" data-testid="region-valley" aria-pressed={!forest}
            onClick={() => setRegion(false)}>{t(locale, "kingdom.region.valley")}</button>
          <button type="button" className="town-dock-button" data-testid="region-forest" aria-pressed={forest}
            onClick={() => setRegion(true)}>{t(locale, "kingdom.region.forest")}</button>
        </span> : t(locale, "kingdom.valley")}
        <small>{t(locale, "valley.chapter", { count: kingdom.turn })}</small>
      </h2>
      <p className="town-visually-hidden" id="town-map-help">{t(locale, "kingdom.mapHelp")}</p>
      <KingdomScene kingdom={kingdom} locale={locale} light={light} preview={site} onSelect={select}
        onPet={visit} forest={forest} />
    </section>
    {(panel || detail) && <button className="town-landscape" data-testid="kingdom-landscape" type="button"
      tabIndex={-1} aria-label={t(locale, "kingdom.cancel")} onClick={map} />}
    {!panel && !detail && <News {...context} forest={forest} />}
    <TownDock locale={locale} panel={panel} controls={panelId} toggle={toggle} map={map} detail={detail}
      goal={Boolean(kingdom.goal)} friends={visiblePets(kingdom).length > 0} />
    {sheet && <Activity mode={panel ? "visible" : "hidden"}>
      <section key={sheet} id={panelId} className="town-hud-sheet" aria-label={panelLabels(locale)[sheet]}
        tabIndex={-1} ref={focusScreen} data-panel={sheet} data-testid="kingdom-panel">
        <TownPanelClose locale={locale} close={back} />
        <div className="town-panel-scroll">
          {panel && <SaveIssue locale={locale} busy={saving} saveError={saveError} retrySave={retrySave} />}
          <Sheet {...context} panel={sheet} replay={replay} light={light} setLight={setLight} />
        </div>
      </section>
    </Activity>}
    {site && <SitePreview {...context} site={site} pet={pet} outcome={outcome} saving={saving}
      retryLoad={retryLoad} saveError={saveError} retrySave={retrySave} close={back} />}
  </div>;
}

function useDialog() {
  const ref = useRef<HTMLDialogElement | null>(null);
  const attach = useCallback((element: HTMLDialogElement | null) => {
    ref.current = element;
    if (!element || element.open) return;
    element.showModal();
    element.querySelector<HTMLElement>(".valley-preview-header h2, .town-story h2")?.focus({ preventScroll: true });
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

function blocked({ saving, checking, error, retrySave }: Pick<Props, "saving" | "checking" | "error" | "retrySave">) {
  return saving || checking || error || Boolean(retrySave);
}

function OpenTown({ locale, kingdom, site, outcome, error, checking, saving, saveError, retrySave, act, leave, retry, clearSaveError }: Omit<Props, "open">) {
  const town = useDialog();
  const navigation = useNavigation(site, outcome);
  const detail = Boolean(navigation.page.site || navigation.page.panel);
  const [step, setStep] = useState(0);
  const [replay, setReplay] = useState(false);
  const story = kingdom && (!kingdom.introduced || replay);
  const busy = blocked({ saving, checking, error, retrySave });

  function closeTown() {
    town.ref.current?.close();
    leave();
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
      if (detail && !story) navigation.back();
      else closeTown();
    }}>
    <TownHeader locale={locale} balance={kingdom?.balance} close={closeTown} />
    <TownNotice locale={locale} kingdom={kingdom} error={error && !(kingdom && navigation.page.site)} retry={retry} saving={saving} saveError={saveError}
      retrySave={retrySave} showSave={!detail && !story} />
    {kingdom && (story
      ? <Story locale={locale} kingdom={kingdom} step={step} onSkip={finishStory} busy={busy} saving={saving}
        act={act} saveError={saveError} retrySave={retrySave}
        onNext={() => step + 1 === storyPages.length ? finishStory() : setStep(step + 1)} />
      : <TownContents locale={locale} kingdom={kingdom} saving={saving} busy={busy} act={act}
        navigation={navigation} retryLoad={error ? retry : undefined}
        saveError={saveError} retrySave={retrySave}
        replay={() => { clearSaveError(); navigation.map(); setStep(0); setReplay(true); }} />)}
  </dialog>;
}
