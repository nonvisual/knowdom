import { useId } from "react";

import type { Finish } from "../../api/valley";
import copper from "./art/texture-copper.webp";
import grove from "./art/texture-grove.webp";
import leaves from "./art/texture-leaves.webp";
import rubble from "./art/texture-rubble.webp";
import starlight from "./art/texture-starlight.webp";
import stone from "./art/texture-stone.webp";
import tile from "./art/texture-tile.webp";
import timber from "./art/texture-timber.webp";
import undergrowth from "./art/texture-undergrowth.webp";

type NewSite = "ranger_lodge" | "workshop" | "lab";
type Surface = "roof" | "wall" | "beam" | "stone";
type Paint = { id: string; upgraded: boolean };
const paint = (id: string, key: string) => `url(#${id}-${key})`;

function Materials({ id, roof, masonry }: { id: string; roof: string; masonry: boolean }) {
  return <defs>
    <pattern id={`${id}-roof`} patternUnits="userSpaceOnUse" width="31" height="19" patternTransform="rotate(-8)">
      <image href={roof} width="31" height="19" preserveAspectRatio="none" />
    </pattern>
    <pattern id={`${id}-wall`} patternUnits="userSpaceOnUse" width={masonry ? 33 : 44} height="41">
      <image href={masonry ? stone : timber} width={masonry ? 33 : 44} height="41" preserveAspectRatio="none" />
    </pattern>
    <pattern id={`${id}-stone`} patternUnits="userSpaceOnUse" width="27" height="41">
      <image href={stone} width="27" height="41" preserveAspectRatio="none" />
    </pattern>
    <pattern id={`${id}-beam`} patternUnits="userSpaceOnUse" width="27" height="35" patternTransform="rotate(15)">
      <image href={timber} width="27" height="35" preserveAspectRatio="none" />
    </pattern>
    <linearGradient id={`${id}-sun`} x2=".95" y2="1">
      <stop stopColor="#ffe7aa" stopOpacity=".5" /><stop offset=".48" stopColor="#ffe2aa" stopOpacity=".07" />
      <stop offset="1" stopColor="#332922" stopOpacity=".43" />
    </linearGradient>
    <linearGradient id={`${id}-shade`} x2=".7" y2="1">
      <stop stopColor="#3a241a" stopOpacity=".2" /><stop offset="1" stopColor="#231a1c" stopOpacity=".64" />
    </linearGradient>
    <linearGradient id={`${id}-lit`} x2="1" y2="1">
      <stop stopColor="#694430" /><stop offset=".55" stopColor="#ebb35f" /><stop offset="1" stopColor="#fff0a7" />
    </linearGradient>
    <radialGradient id={`${id}-ground`}>
      <stop stopColor="#272817" stopOpacity=".78" /><stop offset=".7" stopColor="#34401a" stopOpacity=".45" />
      <stop offset="1" stopColor="#373e21" stopOpacity="0" />
    </radialGradient>
  </defs>;
}

function Face({ id, d, material, shade = false }: { id: string; d: string; material: Surface; shade?: boolean }) {
  return <g>
    <path d={d} fill={paint(id, material)} stroke="#4b3529" strokeWidth="1.25" />
    <path d={d} fill={paint(id, shade ? "shade" : "sun")} stroke="none" />
  </g>;
}

function Lodge({ id, upgraded }: Paint) {
  return <>
    {upgraded && <g>
      <Face id={id} material="wall" d="M88 58V26l25-9 18 13v35Z" />
      <Face id={id} material="roof" d="m82 30 23-25 34 21-19 10-15-14-14 12Z" />
      <path d="M101 31v14m8-12v14m9-10v12" stroke={paint(id, "lit")} strokeWidth="3" />
      <path d="M94 41l31 7m-32 4 32 8" stroke="#503523" fill="none" />
    </g>}
    <Face id={id} material="wall" d="M22 63 64 40l66 22v41l-45 12-63-13Z" />
    <Face id={id} material="wall" shade d="m83 71 47-9v41l-45 12Z" />
    <Face id={id} material="roof" d="m10 69 43-43 48 12 39 30-45 10-29-24-26 24Z" />
    <path d="m14 68 39-41 48 11m-63 37 28-23 30 24 40-9" stroke="#d7a06a" opacity=".67" fill="none" />
    <path d="m28 77 17 5m-17 8 18 5m-17 2 17 6m24-21 13 3m-13 9 13 3m-12 4 12 4"
      stroke="#d4aa79" opacity=".51" fill="none" />
    <path d="M46 109V84q9-15 22 3v24m29-31 22-6v17l-22 6Z" fill={paint(id, "lit")} stroke="#553222" />
    <path d="M50 104V88l7-5 7 5m44-11v17m-11-6 21-6m-36 25 47-12" fill="none" stroke="#503728" strokeWidth="1.7" />
    <Face id={id} material="stone" d="M44 107 65 111l7 7-26 2-10-6Z" />
    <path d="M14 110V64m1 4 21-3-4 17-17 2" fill="#b99246" stroke="#654532" strokeWidth="2.2" />
    <path d="m21 76 3-4 4 2-3 4Z" fill="#fff1b1" stroke="none" />
  </>;
}

function Laboratory({ id, upgraded }: Paint) {
  return <>
    {upgraded && <g>
      <Face id={id} material="wall" d="M21 58V29l13-17 14 17v25Z" />
      <Face id={id} material="roof" d="m15 31 18-23 20 23-20 5Z" />
      <path d="M32 38v9m7-8v8" stroke={paint(id, "lit")} strokeWidth="2.6" />
    </g>}
    <Face id={id} material="wall" d="M23 104V59l35-14 37 16v50Z" />
    <Face id={id} material="roof" d="m14 65 39-41 17 20 18-8 16 30-36 11-15-22-20 17Z" />
    <path d="m25 59 27-30 17 23 18-10m-54 28 20-15 14 19 33-9" stroke="#b7c39a" fill="none" />
    <Face id={id} material="wall" d="M80 105V50l18-14 30 3 12 15v52l-31 12Z" />
    <Face id={id} material="wall" shade d="m109 53 31 1v52l-31 12Z" />
    <Face id={id} material="roof" d="M76 53q8-12 13-21 8-11 21-12 15 2 24 20l13 12-33 10Z" />
    <path d="M110 23V7m-5 7h10m-34 34 33 8 27-7m-30-27c-11 9-11 20-15 30m15-28 9 31"
      fill="none" stroke="#d9b477" strokeWidth="1.3" />
    <path d="M36 106V84q11-13 21 3v21m43-10V75q9-15 21-2v20Z" fill={paint(id, "lit")} stroke="#634c37" strokeWidth="2" />
    <path d="M110 72v23m-9-11 19-4m-81 19 15 4m-9-13v16" fill="none" stroke="#644b37" strokeWidth="1.5" />
    <circle cx="70" cy="87" r="6" fill="#9aca98" stroke="#5b6954" strokeWidth="2" />
    <path d="m68 89 3-5m54 16 10-3m-15 12 17-6m-55 2 20 4" stroke="#eddab0" opacity=".6" fill="none" />
  </>;
}

function Smithy({ id, upgraded }: Paint) {
  return <>
    <Face id={id} material="wall" d="M21 68 55 42l79 21v43l-81 10-32-14Z" />
    <Face id={id} material="beam" shade d="m53 76 81-13v11l-81 12Zm-32 16 32 12 81-11v13l-81 10-32-14Z" />
    <Face id={id} material="roof" d="m10 72 40-42 52-2 43 31-36 16-55 6-14-22-15 19Z" />
    <path d="m14 71 36-39 48-2m-72 47 14-18 14 20 55-5 32-14m-55-27 35 33" stroke="#e5a56a" opacity=".74" fill="none" />
    <path d="M60 113V87l44-6v26Z" fill={paint(id, "shade")} stroke="#493124" strokeWidth="2" />
    <Face id={id} material="roof" d="m53 89 58-9 12 11-57 12Z" />
    <path d="m65 101 55-10m-50 10v12m44-20v17m-92-31 8 24m8-20 10 26m75-35v32" fill="none" stroke="#b17f53" strokeWidth="2" />
    <path d="m83 106 8-2 5 1-4 2-3 5-6 1 2-5Z" fill="#4a4940" stroke="#ba9366" />
    <Face id={id} material="beam" d="m96 41 1-21 13-2 10 5v21l-11 5Z" />
    <path d="m94 22 3-4 14-2 11 5-12 5Z" fill="#6c5546" stroke="#a88a6e" />
    {upgraded && <g>
      <Face id={id} material="wall" d="M27 67V38l19-9 24 9v29Z" />
      <Face id={id} material="roof" d="m19 39 22-24 37 20-22 10-16-13-13 10Z" />
      <path d="M46 48v13l13-3V46Z" fill={paint(id, "lit")} stroke="#634329" strokeWidth="1.6" />
      <path d="m46 53 13-2m-7-4v12" stroke="#69432b" fill="none" />
    </g>}
  </>;
}

const broken = {
  ranger_lodge: { wall: "m22 103 7-24 14-4 3 8 11-3 18 15 10-13 23 7 10-3 13 17-46 12Z",
    beams: "M32 96 53 62l29-5m-29 5 4 42m16-30 18 13m-29-22 11 9" },
  lab: { wall: "m21 108 9-30 16-2 10 19 20 5 7-46 13-6 3 8 14-8 10 10-3 49-14 10Z",
    beams: "m87 58 16-21 18 22m-13 11-1 35m-75-22 13 1" },
  workshop: { wall: "m16 105 15-24 18 11 11-7 15 3 10 10 18-7 3-43 13-3 9 7-5 52-31 14Z",
    beams: "m24 98 18-26 20-15 16 17 17-17m-53 15 9 33m31-30 10 27" },
};

function Ruin({ id, site }: { id: string; site: NewSite }) {
  return <>
    <Face id={id} d={broken[site].wall} material="wall" />
    <path d={broken[site].beams} fill="none" stroke="#423428" strokeWidth="4.8" />
    <path d={broken[site].beams} transform="translate(-.6 -.9)" fill="none" stroke="#b38a58" strokeWidth="1.65" />
    <image href={rubble} x="16" y="83" width="74" height="36" preserveAspectRatio="none" />
    <image href={rubble} x="89" y="90" width="59" height="29" preserveAspectRatio="none" />
  </>;
}

export function ValleyBuilding({ site, owned, level, finish }: {
  site: NewSite; owned: boolean; level: number; finish: Finish;
}) {
  const id = useId();
  const roof = finish === "grove" ? grove : finish === "starlight" ? starlight : site === "lab" ? copper : tile;
  const Building = { ranger_lodge: Lodge, lab: Laboratory, workshop: Smithy }[site];
  return <svg className="kingdom-site-art valley-building" viewBox="0 0 160 123"
    aria-hidden="true" data-stage={owned ? level : "ruin"} data-finish={finish}>
    <Materials id={id} roof={roof} masonry={!owned || site === "lab"} />
    <ellipse cx="82" cy="110" rx="78" ry="13" fill={paint(id, "ground")} />
    <image href={leaves} x="105" y={site === "lab" ? 65 : 56} width="55" height="54" opacity=".9" />
    <g strokeLinejoin="round" strokeLinecap="round">
      {owned ? <Building id={id} upgraded={level === 2} /> : <Ruin site={site} id={id} />}
    </g>
    <image href={undergrowth} x="1" y="93" width="52" height="28" preserveAspectRatio="none" />
    <image href={undergrowth} x="108" y="96" width="50" height="25" preserveAspectRatio="none" />
  </svg>;
}
