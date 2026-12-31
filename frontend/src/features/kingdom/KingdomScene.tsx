import { useState, type ReactNode } from "react";

import type { Valley, ValleySite } from "../../api/valley";
import { kingdomItems } from "../../shared/i18n/kingdomLabels";
import { t, type Locale } from "../../shared/i18n/messages";
import { homes, waitingAt } from "../../shared/valleyPlan";
import { SiteArt } from "./Buildings";
import type { Light } from "./KingdomPanels";
import { PetArt } from "./PetArt";
import { EggArt, ExpeditionArt, PetProp, PlotArt, StudyArt } from "./ValleyIllustrations";
import "./scene.css";

type Props = {
  kingdom: Valley;
  locale: Locale;
  onSelect: (item: ValleySite) => void;
  preview?: ValleySite;
  light: Light;
};

const sites = [
  "tower", "castle", "treehouse", "sanctuary", "mill", "lab",
  "nest", "garden", "workshop", "bridge", "market", "ranger_lodge", "pond", "flowers", "banner",
] as const satisfies readonly ValleySite[];

const pets = ["dragon", "fox", "owl", "turtle"] as const;

type Marker = { key: string; label: string; ready: boolean; art?: ReactNode };

function projectMarkers(kingdom: Valley, item: ValleySite, locale: Locale): Marker[] {
  return kingdom.forecast.filter(({ site }) => site === item).map((row) => {
    const ready = row.due_turn <= kingdom.turn;
    switch (row.kind) {
      case "harvest": return {
        key: row.kind, ready, label: ready ? t(locale, "valley.markerHarvest") : t(locale, "valley.growing"),
        art: <PlotArt stage={ready ? row.target : "growing"} />,
      };
      case "discovery": return {
        key: row.kind, ready, label: t(locale, "valley.studying"), art: <StudyArt done={false} />,
      };
      default: return {
        key: row.kind, ready, label: ready ? t(locale, "valley.markerTrail") : t(locale, "valley.onTheWay"),
        art: <ExpeditionArt ready={ready} />,
      };
    }
  });
}

function siteMarkers(kingdom: Valley, item: ValleySite, locale: Locale): Marker[] {
  const rows = projectMarkers(kingdom, item, locale);
  const waiting = waitingAt(kingdom, item);
  if (waiting) rows.push({
    key: "welcome", label: t(locale, "valley.meet"), ready: true, art: waiting === "dragon" ? <EggArt /> : undefined,
  });
  if (item === "lab" && !kingdom.study && Object.keys(kingdom.discoveries).length) {
    rows.push({ key: "discovered", label: t(locale, "valley.discovery"), ready: true, art: <StudyArt done /> });
  }
  if (item === "garden" && kingdom.garden_light) {
    rows.push({ key: "light", label: t(locale, "valley.light"), ready: false, art: <PlotArt stage="light" /> });
  }
  return rows.sort((a, b) => Number(b.ready) - Number(a.ready));
}

function SceneSite({ item, kingdom, onSelect, label, preview, markers }: {
  item: ValleySite; kingdom: Valley; onSelect: (item: ValleySite) => void; label: string; preview: boolean; markers: Marker[];
}) {
  const owned = kingdom.owned.includes(item);
  const goal = kingdom.goal === item;
  const [alreadyBuilt] = useState(owned);
  const style = kingdom.styles[item];
  const ariaLabel = [label, ...markers.map((marker) => marker.label)].join(" — ");
  return (
    <button className="kingdom-site" data-item={item} data-owned={owned} data-goal={goal}
      data-preview={preview} data-built={owned && !alreadyBuilt} aria-label={ariaLabel}
      data-level={style?.level ?? 1} data-finish={style?.finish ?? "original"}
      type="button" onClick={() => onSelect(item)} data-testid={`kingdom-map-${item}`}>
      <span className="kingdom-site-illustration"><SiteArt item={item} owned={owned || preview}
        level={style?.level} finish={style?.finish} /></span>
      {owned && !alreadyBuilt && <span className="kingdom-sparks" aria-hidden="true">
        <i /><i /><i /><i /><i /><i />
      </span>}
      {goal && <span className="kingdom-star" aria-hidden="true">
        <svg width="16" height="16" viewBox="0 0 20 20"><path fill="currentColor"
          d="m10 0 3 6 7 1-5 5 1 7-6-3-6 3 1-7-5-5 7-1Z" /></svg>
      </span>}
      <span className="kingdom-site-label" aria-hidden="true">{label}</span>
    </button>
  );
}

function MapEvents({ item, markers }: { item: ValleySite; markers: Marker[] }) {
  if (!markers.length) return null;
  return <div className="valley-map-anchor" data-item={item} aria-hidden="true">
    <div className="valley-map-events">
      {markers.map((marker) => <div className="valley-map-event" key={marker.key} data-ready={marker.ready}>
        {marker.art}<span>{marker.label}</span>
      </div>)}
    </div>
  </div>;
}

function RoyalPennant() {
  return (
    <svg className="kingdom-royal-pennant" viewBox="0 0 54 74" aria-hidden="true" focusable="false">
      <ellipse cx="9" cy="68" rx="8" ry="3" fill="#455538" opacity=".3" />
      <path d="M9 67V10" fill="none" stroke="#75553a" strokeWidth="3" />
      <path d="M9 65V11" fill="none" stroke="#d3aa69" strokeWidth="1.3" />
      <circle cx="9" cy="9" r="3" fill="#f3cb7c" stroke="#927047" />
      <path d="M10 15C24 7 37 22 51 15l-7 12 7 8c-17 8-27-7-41 0Z" fill="var(--kingdom-cloth)" stroke="var(--kingdom-roof-shade)" />
      <path d="M12 17c13-6 24 6 36 2m-36 13c13-4 24 7 36 3" fill="none" stroke="#ffe0a2" strokeWidth="1.2" />
      <path d="m22 22 4 2 3-4 3 6 4-2-2 7-10-2Z" fill="#ffedb9" stroke="#a27e4e" strokeWidth=".55" />
    </svg>
  );
}

export function KingdomScene({ kingdom, locale, onSelect, preview, light }: Props) {
  const labels = kingdomItems(locale);
  const places = sites.map((item) => ({ item, markers: siteMarkers(kingdom, item, locale) }));
  return (
    <div className="kingdom-scene" data-color={kingdom.color} data-light={light} data-testid="kingdom-map"
      role="group" aria-label={t(locale, "kingdom.mapLabel")}>
      <div className="kingdom-stream" aria-hidden="true" />
      <div className="kingdom-bird" aria-hidden="true" />
      {places.map(({ item, markers }) => (
        <SceneSite key={item} item={item} kingdom={kingdom} preview={preview === item}
          label={labels[item]} onSelect={onSelect} markers={markers} />
      ))}
      <RoyalPennant />
      <div className="kingdom-butterfly" aria-hidden="true" />
      {pets.map((pet) => {
        const friend = kingdom.beds[pet];
        const encounter = pet !== "dragon" && waitingAt(kingdom, homes[pet]);
        if (!friend && !encounter) return null;
        return <div key={pet} className="kingdom-scene-pet" data-pet={pet} data-favorite={kingdom.companion === pet}
          data-testid={`kingdom-map-pet-${pet}`} aria-hidden="true">
          <PetArt pet={pet} growth={friend?.growth ?? 0} />
          {friend && (friend.bed || friend.toy) && <PetProp toy={friend.toy} bed={friend.bed} />}
        </div>;
      })}
      {places.map(({ item, markers }) => <MapEvents key={item} item={item} markers={markers} />)}
    </div>
  );
}
