import type { Finish, ValleySite } from "../../api/valley";
import { ValleyBuilding } from "./ValleyBuilding";

export function SiteArt({ item, owned, level = 1, finish = "original", shape }: {
  item: ValleySite; owned: boolean; level?: number; finish?: Finish; shape?: string;
}) {
  const forest = ["hollow_oak", "moss_bed", "nursery", "echo_post", "crossing"].includes(item);
  const forestArt = item === "crossing" ? crossingArt(owned, shape) : item;
  const file = forest ? forestArt : `${item}-${owned ? "after" : "before"}`;
  const workshop = item === "ranger_lodge" || item === "lab" || item === "workshop";
  return <span className="valley-legacy-art" data-finish={finish} data-shape={shape}
    data-sketch={forest && !owned} data-level={level}>
    {workshop ? <ValleyBuilding site={item} owned={owned} level={level} finish={finish} />
      : <img className="kingdom-site-art" draggable={false} alt=""
        src={new URL(`./art/${file}.webp`, import.meta.url).href} />}
    {owned && level >= 2 && <Annex site={item} second={shape === "second"} level={level} />}
    {owned && finish !== "original" && <span className="valley-finish-seal" aria-hidden="true" />}
  </span>;
}

function crossingArt(owned: boolean, shape?: string) {
  if (!owned) return "upgrade-jetty";
  return shape === "wildlife" ? "wildlife" : "crossing";
}

const annexes: Record<ValleySite, [string, string, string]> = {
  garden: ["wall", "arch", "nursery"], flowers: ["wall", "fountain", "arch"],
  pond: ["jetty", "wall", "lilies"], nest: ["porch", "lookout", "oven"],
  bridge: ["wall", "jetty", "flags"], banner: ["canopy", "porch", "flags"],
  tower: ["turret", "lookout", "telescope"], castle: ["wall", "turret", "fountain"],
  treehouse: ["lookout", "porch", "glider"], mill: ["porch", "canopy", "oven"],
  sanctuary: ["arch", "fountain", "porch"], market: ["canopy", "wall", "flags"],
  lab: ["turret", "porch", "dome"], workshop: ["porch", "canopy", "flags"],
  ranger_lodge: ["canopy", "porch", "lookout"], hollow_oak: ["canopy", "porch", "flags"],
  echo_post: ["lookout", "wall", "flags"], moss_bed: ["arch", "wall", "flags"],
  nursery: ["wall", "porch", "flags"], crossing: ["jetty", "wall", "flags"],
};

function Annex({ site, second, level }: { site: ValleySite; second: boolean; level: number }) {
  const [a, b, extra] = annexes[site];
  const file = ["nursery", "telescope", "glider"].includes(extra) ? extra : `upgrade-${extra}`;
  const shape = second ? b : a;
  return <>
    <img className="valley-annex" alt="" src={new URL(`./art/upgrade-${shape}.webp`, import.meta.url).href} />
    {level === 3 && <img className="kingdom-extension" data-extra={extra} alt=""
      src={new URL(`./art/${file}.webp`, import.meta.url).href} />}
  </>;
}
