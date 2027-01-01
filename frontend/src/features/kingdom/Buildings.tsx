import type { Finish, ValleySite } from "../../api/valley";
import { forestSites } from "../../shared/valleyPlan";

function painting(site: ValleySite, owned: boolean, level: number, shape?: string) {
  if (site === "crossing") {
    if (!owned) return "scaffold-1";
    return shape === "wildlife" ? "wildlife" : "crossing";
  }
  if (owned && level >= 2) return `${shape === "second" ? "point-" : ""}${site}-${level}`;
  if (forestSites.includes(site)) return site;
  return `${site}-${owned ? "after" : "before"}`;
}

export function SiteArt({ item, owned, level = 1, finish = "original", shape, egg }: {
  item: ValleySite; owned: boolean; level?: number; finish?: Finish; shape?: string; egg?: boolean;
}) {
  const file = (egg && item === "nest" ? "egg-" : "") + painting(item, owned || !!egg, level, shape);
  const src = new URL(`./art/${file}.webp`, import.meta.url).href;
  return <span className="valley-legacy-art" data-finish={finish} data-shape={shape}
    data-sketch={forestSites.includes(item) && !owned} data-level={level}>
    <img className="kingdom-site-art" draggable={false} alt="" data-stage={owned ? level : "ruin"} src={src} />
    {finish === "striped" && <img className="kingdom-site-art roof-stripes" draggable={false} alt="" src={src} />}
  </span>;
}
