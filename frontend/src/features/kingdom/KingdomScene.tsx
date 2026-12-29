import { useState } from "react";

import type { Item, Kingdom } from "../../api/kingdom";
import { kingdomItems } from "../../shared/i18n/kingdomLabels";
import { t, type Locale } from "../../shared/i18n/messages";
import { SiteArt } from "./Buildings";
import type { Light } from "./KingdomPanels";
import { PetArt } from "./PetArt";
import "./scene.css";

type Props = {
  kingdom: Kingdom;
  locale: Locale;
  onSelect: (item: Item) => void;
  preview?: Item;
  light: Light;
};

const sites = [
  "tower", "castle", "treehouse", "sanctuary", "mill", "banner",
  "nest", "garden", "bridge", "market", "pond", "flowers",
] as const satisfies readonly Item[];

const habitats = [
  { pet: "dragon", item: null },
  { pet: "fox", item: "garden" },
  { pet: "owl", item: "treehouse" },
  { pet: "turtle", item: "pond" },
] as const;

function SceneSite({ item, owned, goal, onSelect, label, preview }: {
  item: Item; owned: boolean; goal: boolean; onSelect: (item: Item) => void; label: string; preview: boolean;
}) {
  const [alreadyBuilt] = useState(owned);
  return (
    <button className="kingdom-site" data-item={item} data-owned={owned} data-goal={goal}
      data-preview={preview} data-built={owned && !alreadyBuilt} aria-label={label}
      type="button" onClick={() => onSelect(item)} data-testid={`kingdom-map-${item}`}>
      <span className="kingdom-site-illustration"><SiteArt item={item} owned={owned || preview} /></span>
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
  const owned = new Set(kingdom.owned);
  const listed = new Set(kingdom.catalogue.map(({ item }) => item));
  return (
    <div className="kingdom-scene" data-color={kingdom.color} data-light={light} data-testid="kingdom-map"
      role="group" aria-label={t(locale, "kingdom.mapLabel")}>
      <div className="kingdom-stream" aria-hidden="true" />
      <div className="kingdom-bird" aria-hidden="true" />
      {sites.filter((item) => listed.has(item)).map((item) => (
        <SceneSite key={item} item={item} owned={owned.has(item)} goal={kingdom.goal === item} preview={preview === item}
          label={labels[item]} onSelect={onSelect} />
      ))}
      <RoyalPennant />
      <div className="kingdom-butterfly" aria-hidden="true" />
      {habitats.filter(({ item }) => item === null || owned.has(item)).map(({ pet }) => (
        <div key={pet} className="kingdom-scene-pet" data-pet={pet} data-favorite={kingdom.companion === pet}
          data-testid={`kingdom-map-pet-${pet}`} aria-hidden="true">
          <PetArt pet={pet} lessons={kingdom.lessons} />
        </div>
      ))}
    </div>
  );
}
