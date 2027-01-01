import type { PetName, Toy } from "../../api/valley";
import type { Crop } from "../../shared/valleySchema";

export function PlotArt({ stage }: { stage: "seed" | "growing" | Crop | "light" }) {
  if (stage !== "light") {
    const file = stage === "seed" ? "empty" : stage === "growing" ? "sprout" : stage === "berries" ? "ripe" : stage;
    return <img className="valley-plot" src={new URL(`./art/${file}.webp`, import.meta.url).href} alt="" />;
  }
  return <img className="valley-plot" alt="" src={new URL("./art/cue-lantern.webp", import.meta.url).href} />;
}

export function ExpeditionArt({ ready }: { ready: boolean }) {
  const file = ready ? "chest" : "ranger_lodge-after";
  return <img src={new URL(`./art/${file}.webp`, import.meta.url).href} alt="" />;
}

export function StudyArt({ done }: { done: boolean }) {
  const file = done ? "lab-2" : "lab-after";
  return <img className="campaign-object" src={new URL(`./art/${file}.webp`, import.meta.url).href} alt="" />;
}

export function NameCrest({ name }: { name: PetName }) {
  const motif: Record<PetName, string> = {
    pip: "M20 31C8 23 13 12 27 12c-1 9-2 14-7 19Z",
    moss: "M8 28q8-22 14-10 6-6 12 10Z",
    clover: "M18 24C1 25 9 10 17 17c-4-12 11-11 9 0 9-6 15 10-1 7l-4 10Z",
    spark: "m21 8 3 10 10 3-10 3-3 10-3-10-10-3 10-3Z",
  };
  const ink = { pip: "#a45945", moss: "#50784f", clover: "#3d776e", spark: "#b47b2d" }[name];
  return <svg aria-hidden="true" viewBox="0 0 42 46">
    <path d="M3 4h36v22c0 8-8 13-18 17C12 39 3 34 3 26Z" fill="#fff6d8" stroke={ink} strokeWidth="2" />
    <path d={motif[name]} fill={ink} />
  </svg>;
}

export function EggArt() {
  return <img className="nest-egg" src={new URL("./art/egg-nest-after.webp", import.meta.url).href} alt="" />;
}

export function PetProp({ toy, bed }: { toy: Toy | null; bed: boolean }) {
  return <svg className="valley-pet-props" viewBox="0 0 100 70" aria-hidden="true">
    {bed && <g fill="#ffda75" stroke="#935720" strokeWidth=".6" strokeLinejoin="round">
      <path d="M11 45a8 8 0 1 0 9 10A9 9 0 0 1 11 45Z" />
      <path d="m18 44 1 3 3 1-3 1-1 3-1-3-3-1 3-1Z" />
    </g>}
    <g className="valley-toy">
    {toy === "ball" && <g><circle cx="80" cy="57" r="10" fill="#b74e46" stroke="#814232" strokeWidth="2" />
      <path d="m74 50 12 13m-8-15 11 10" stroke="#f2bc7c" strokeWidth="2" /></g>}
    {toy === "kite" && <g><path d="m84 28 13 13-13 14-13-14Z" fill="#548784" stroke="#366053" strokeWidth="2" />
      <path d="M84 28v27q0 6 12 10M72 41h24" fill="none" stroke="#ecad64" strokeWidth="2" /></g>}
    {toy === "enchanted" && <path d="m84 43 5 9 9 5-9 2-5 9-5-9-9-2 9-5Z" fill="#c4a8d7" stroke="#7f568e" strokeWidth="2" />}
    {toy === "ribbon" && <path d="M70 62Q96 51 84 42C65 32 70 57 90 60" fill="none" stroke="#b53f5c" strokeWidth="5" />}
    {toy === "mobile" && <g stroke="#916029" strokeWidth="1.6" fill="#f3c35f">
      <path d="M82 3v9M68 26V12h27v19M82 12v10" fill="none" />
      <path d="m68 20 2 4 5 2-5 2-2 5-2-5-5-2 5-2Z" />
      <circle cx="82" cy="24" r="4" /><circle cx="95" cy="33" r="3" />
    </g>}
    </g>
  </svg>;
}
