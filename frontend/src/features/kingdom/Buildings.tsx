import type { Finish, ValleySite } from "../../api/valley";
import { ValleyBuilding } from "./ValleyBuilding";

export function SiteArt({ item, owned, level = 1, finish = "original" }: {
  item: ValleySite; owned: boolean; level?: number; finish?: Finish;
}) {
  if (item === "ranger_lodge" || item === "lab" || item === "workshop") {
    return <ValleyBuilding site={item} owned={owned} level={level} finish={finish} />;
  }
  const file = `${item}-${owned ? "after" : "before"}`;
  return <span className="valley-legacy-art" data-finish={finish}>
    <img className="kingdom-site-art" draggable={false} alt=""
      src={new URL(`./art/${file}.webp`, import.meta.url).href} />
    {owned && level === 2 && <Annex site={item} />}
    {owned && finish !== "original" && <span className="valley-finish-seal" aria-hidden="true" />}
  </span>;
}

function Annex({ site }: { site: ValleySite }) {
  const low = ["garden", "flowers", "pond", "nest", "bridge", "banner"].includes(site);
  return <svg className="valley-annex" viewBox="0 0 88 90" aria-hidden="true" data-low={low}>
    {low ? <g stroke="#674a32" strokeWidth="3" strokeLinecap="round" strokeLinejoin="round">
      <path d="M10 80V52l18-18 41 2 9 13v34M10 57l22-9 46 3m-55 4v25m44-27v27" fill="none" />
      <path d="M8 53c16 3 21-25 38-21 6 2 10 9 15 7 7-3 16-4 18 10-12-5-13 8-22 6-11-1-12-13-21-9-8 3-12 15-28 7Z"
        fill="var(--valley-annex-roof, #7a9551)" />
    </g> : <g stroke="#624a36" strokeWidth="3" strokeLinejoin="round">
      <path d="M25 51h42l7 30-45 5-9-5Z" fill="#dbc28e" />
      <path d="M16 54 42 22l14-2 22 29-28 7Z" fill="var(--valley-annex-roof, #b5673d)" />
      <path d="M42 22V12m1 3 15 3-13 5M30 48l19-23m4 41v16m-20-19 12-1v11H33Z" fill="#f5d992" />
    </g>}
  </svg>;
}
