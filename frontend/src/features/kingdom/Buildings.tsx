import type { Finish, Valley, ValleySite } from "../../api/valley";
import { forestSites } from "../../shared/valleyPlan";

function ruin(site: ValleySite, { construction, turn }: Valley) {
  switch (site) {
    case "hollow_oak": return "treehouse-before";
    case "nursery": return "garden-before";
    case "echo_post": return "tower-before";
    case "moss_bed": return "empty";
    case "crossing": {
      if (construction?.target !== site) return "scaffold-1";
      return `scaffold-${Math.max(1, Math.min(3, 4 + turn - construction.due_turn))}`;
    }
    default: return `${site}-before`;
  }
}

function painting(site: ValleySite, level: number, shape?: string) {
  if (site === "crossing") return shape === "wildlife" ? "wildlife" : "crossing";
  if (level >= 2) return `${shape === "second" ? "point-" : ""}${site}-${level}`;
  return forestSites.includes(site) ? site : `${site}-after`;
}

function artwork(item: ValleySite, valley: Valley, owned: boolean, level: number, shape?: string) {
  if (!owned) return ruin(item, valley);
  const egg = item === "nest" && valley.encounters.includes("dragon");
  return (egg ? "egg-" : "") + painting(item, level, shape);
}

export function SiteArt({ item, valley, owned: showBuilt = true, level = valley.styles[item]?.level ?? 1,
  finish = valley.styles[item]?.finish ?? "original", shape = valley.designs[item] }: {
  item: ValleySite; valley: Valley; owned?: boolean; level?: number; finish?: Finish; shape?: string;
}) {
  const owned = showBuilt && valley.owned.includes(item);
  const file = artwork(item, valley, owned, level, shape);
  const src = new URL(`./art/${file}.webp`, import.meta.url).href;
  const panorama = owned && item === "castle" ? valley.designs.panorama : undefined;
  return <span className="valley-legacy-art" data-finish={owned ? finish : "original"} data-shape={shape}
    data-banner={owned && item === "banner" ? valley.color : undefined} data-level={level} data-panorama={panorama}>
    <img className="kingdom-site-art" draggable={false} alt="" data-stage={owned ? level : "ruin"} src={src} />
    {owned && finish === "striped" && <img className="kingdom-site-art roof-stripes" draggable={false} alt="" src={src} />}
  </span>;
}
