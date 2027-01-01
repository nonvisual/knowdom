import { useState, type ReactNode } from "react";

import type { Valley, ValleySite } from "../../api/valley";
import { kingdomItems } from "../../shared/i18n/kingdomLabels";
import { petLabel } from "./ValleyActions";
import { t, type Locale } from "../../shared/i18n/messages";
import { forestSites, homes, waitingAt } from "../../shared/valleyPlan";
import type { Pet } from "../../api/valley";
import { SiteArt } from "./Buildings";
import { SiteDecorations } from "./SiteDecorations";
import type { Light } from "./KingdomPanels";
import { PetArt } from "./PetArt";
import { EggArt, PetProp, PlotArt } from "./ValleyIllustrations";
import "./scene.css";

type Props = {
  kingdom: Valley;
  locale: Locale;
  onSelect: (item: ValleySite) => void;
  preview?: ValleySite;
  light: Light;
  forest?: boolean;
  onPet?: (pet: Pet) => void;
};

const sites = [
  "tower", "castle", "treehouse", "sanctuary", "mill", "lab",
  "nest", "garden", "workshop", "bridge", "market", "ranger_lodge", "pond", "flowers", "banner",
] as const satisfies readonly ValleySite[];

const pets = Object.keys(homes) as Pet[];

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
        key: row.kind, ready, label: t(locale, "valley.studying"), art: <Potion />,
      };
      default: return {
        key: row.kind, ready, label: ready ? t(locale, "valley.markerTrail") : t(locale, "valley.onTheWay"),
        art: <img alt="" src={new URL("./art/cue-scroll.webp", import.meta.url).href} />,
      };
    }
  });
}

function Potion() {
  return <img alt="" src={new URL("./art/cue-potion.webp", import.meta.url).href} />;
}

function siteMarkers(kingdom: Valley, item: ValleySite, locale: Locale): Marker[] {
  const rows = projectMarkers(kingdom, item, locale);
  const waiting = waitingAt(kingdom, item);
  if (waiting) rows.unshift({
    key: "welcome", label: t(locale, "valley.meet"), ready: true, art: waiting === "dragon" ? <EggArt />
      : <img alt="" src={new URL("./art/tracks.webp", import.meta.url).href} />,
  });
  if (item === "lab" && !kingdom.study && Object.keys(kingdom.discoveries).length) {
    rows.push({ key: "discovered", label: t(locale, "valley.discovery"),
      ready: Object.values(kingdom.discoveries).includes(kingdom.turn), art: <Potion /> });
  }
  return rows.sort((a, b) => Number(b.ready) - Number(a.ready));
}

function Planting({ item, kingdom }: { item: ValleySite; kingdom: Valley }) {
  const plot = item === "moss_bed" ? kingdom.plots.moss : kingdom.crop;
  const seed = plot?.target === "berries" ? "ripe" : plot?.target;
  const stage = plot && plot.due_turn > kingdom.turn ? "sprout" : seed ?? "empty";
  const tracks = item === "garden" && !kingdom.beds.fox && kingdom.harvested.includes("berries");
  return <>
    <img className="scene-plot" alt="" src={new URL(`./art/${stage}.webp`, import.meta.url).href} />
    {tracks && <img className="scene-tracks" alt="" src={new URL("./art/tracks.webp", import.meta.url).href} />}
  </>;
}

function PlaceDetails({ item, kingdom }: { item: ValleySite; kingdom: Valley }) {
  const { completed, designs, expedition, construction } = kingdom;
  return <>
    {(item === "garden" || item === "moss_bed") && <Planting item={item} kingdom={kingdom} />}
    {item === "pond" && !!completed.boat && <img className="scene-boat" alt="" data-sailing={expedition?.target === "island"}
      src={new URL("./art/boat.webp", import.meta.url).href} />}
    {designs.model === item && <img className="scene-model" alt="" src={new URL("./art/model.webp", import.meta.url).href} />}
    {construction?.target === "crossing" && item === "crossing" && <progress
      max={3} value={3 - Math.max(0, construction.due_turn - kingdom.turn)} aria-hidden="true" />}
  </>;
}

function SceneSite({ item, kingdom, onSelect, label, preview, markers }: {
  item: ValleySite; kingdom: Valley; onSelect: (item: ValleySite) => void; label: string; preview: boolean; markers: Marker[];
}) {
  const owned = kingdom.owned.includes(item);
  const goal = kingdom.goal === item || kingdom.next_step?.site === item;
  const [alreadyBuilt] = useState(owned);
  const style = kingdom.styles[item];
  const ariaLabel = [label, ...markers.map((marker) => marker.label)].join(" — ");
  return (
    <button className="kingdom-site" data-item={item} data-owned={owned} data-goal={goal}
      data-preview={preview} data-built={owned && !alreadyBuilt} aria-label={ariaLabel}
      data-level={style?.level ?? 1} data-finish={style?.finish ?? "original"}
      type="button" onClick={() => onSelect(item)} data-testid={`kingdom-map-${item}`}>
      <span className="kingdom-site-illustration"><SiteArt item={item} owned={owned || preview}
        level={style?.level} finish={style?.finish} shape={kingdom.designs[item]} />
        {(owned || kingdom.construction?.target === item) && <PlaceDetails item={item} kingdom={kingdom} />}
        <SiteDecorations site={item} valley={kingdom} />
        {item === "garden" && kingdom.garden_light && <span className="valley-map-event garden-lantern" aria-hidden="true">
          <span><img alt="" src={new URL("./art/cue-lantern.webp", import.meta.url).href} /></span>
        </span>}
      </span>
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
  const [marker] = markers;
  return <div className="valley-map-anchor" data-item={item} aria-hidden="true" data-event={marker.key}>
    <div className="valley-map-events">
      <div className="valley-map-event" data-ready={marker.ready}>
        <span>{marker.art}</span>
      </div>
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

function MapFriends({ kingdom, locale, onSelect, onPet, forest = false }: Props) {
  return pets.map((pet) => {
    const friend = kingdom.beds[pet];
    const place = friend?.hangout ?? homes[pet];
    if (forestSites.includes(place) !== forest || (!friend && (pet === "dragon" || !kingdom.encounters.includes(pet)))) return null;
    return <button type="button" key={pet} className="kingdom-scene-pet" data-pet={pet} data-item={friend?.hangout}
      data-pose={friend?.pose}
      data-favorite={kingdom.companion === pet} data-testid={`kingdom-map-pet-${pet}`}
      aria-label={petLabel(locale, kingdom, pet)} onClick={() => onPet ? onPet(pet) : onSelect(place)}>
      <PetArt pet={pet} growth={friend?.growth ?? 0} reaction={friend?.reaction} />
      {friend && (friend.bed || friend.toy) && <PetProp toy={friend.toy} bed={friend.bed} />}
    </button>;
  });
}

export function KingdomScene(props: Props) {
  const { kingdom, locale, onSelect, preview, light, forest = false } = props;
  const labels = kingdomItems(locale);
  const places = (forest ? forestSites : sites).map((item) => ({ item, markers: siteMarkers(kingdom, item, locale) }));
  const marked = places.filter(({ markers }) => markers.length)
    .sort((a, b) => Number(b.markers[0].ready) - Number(a.markers[0].ready)).slice(0, 3);
  return (
    <div className="kingdom-scene" data-color={kingdom.color} data-light={light} data-testid="kingdom-map"
      data-forest={forest} data-clearing={!forest && kingdom.owned.length < 3}
      role="group" aria-label={t(locale, "kingdom.mapLabel")}>
      {!forest && <div className="kingdom-stream" aria-hidden="true" />}
      <div className="kingdom-bird" aria-hidden="true" />
      {places.map(({ item, markers }) => (
        <SceneSite key={item} item={item} kingdom={kingdom} preview={preview === item}
          label={item === "garden" && kingdom.garden_light ? [labels[item], t(locale, "valley.light")].join(" — ") : labels[item]}
          onSelect={onSelect} markers={markers} />
      ))}
      {!forest && <RoyalPennant />}
      <div className="kingdom-butterfly" aria-hidden="true" />
      <MapFriends {...props} />
      {marked.map(({ item, markers }) => <MapEvents key={item} item={item} markers={markers} />)}
    </div>
  );
}
