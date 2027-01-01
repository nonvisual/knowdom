import type { PetName, Toy } from "../../api/valley";
import type { Crop } from "../../shared/valleySchema";

export function PlotArt({ stage }: { stage: "seed" | "growing" | Crop | "light" }) {
  if (stage !== "light") {
    const file = stage === "seed" ? "empty" : stage === "growing" ? "sprout" : stage === "berries" ? "ripe" : stage;
    return <img className="valley-plot" src={new URL(`./art/${file}.webp`, import.meta.url).href} alt="" />;
  }
  return <svg className="valley-plot" viewBox="0 0 100 72" aria-hidden="true">
    <ellipse cx="50" cy="61" rx="48" ry="10" fill="#524230" opacity=".28" />
    <path d="M50 64V22m-8 43h16" stroke="#6a463c" strokeWidth="5" strokeLinecap="round" />
    <path d="m50 6 7 11 11 6-11 5-7 12-6-12-12-5 12-6Z" fill="#ffd46a" stroke="#fff9ba" strokeWidth="3" />
  </svg>;
}

export function ExpeditionArt({ ready }: { ready: boolean }) {
  return <svg viewBox="0 0 100 72" aria-hidden="true">
    <path d="M5 61 31 16l10 14 15-24 38 50Z" fill="#98a77c" stroke="#42604e" strokeWidth="2" />
    <path d="m29 19 8 13-5-3-7 5m31-26 12 16-9-3-5 6-7-5" fill="#faffde" />
    <path d="M21 65c4-18 38-11 43-22 4-9-9-8-7-17" fill="none" stroke="#fcdf97" strokeWidth="4" strokeDasharray="3 5" />
    {ready && <path d="M56 36V10m0 2h24l-8 7 7 7H56" fill="#b95845" stroke="#773c35" strokeWidth="2" />}
  </svg>;
}

export function StudyArt({ done }: { done: boolean }) {
  return <svg viewBox="0 0 100 72" aria-hidden="true">
    <path d="M18 61q0-7 20-8h24q20 2 20 8t-32 7q-32 0-32-7Z" fill="#6c7961" opacity=".27" />
    <path d="M42 8h16m-13 1v17L27 51q-5 11 9 11h30q13-1 7-12L56 26V9" fill="#f5f6df" stroke="#42604e" strokeWidth="3" strokeLinecap="round" />
    <path d="M33 45q13-6 31 0l6 10q0 4-6 4H36q-9-1-3-14Z" fill={done ? "#efa952" : "#6f9c84"} />
    <g fill={done ? "#efb148" : "#9ab19a"}><circle cx="48" cy="39" r="4" /><circle cx="54" cy="27" r="2" />
      {done && <path d="m75 9 3 7 8 3-8 2-3 8-2-8-8-2 8-3Z" />}</g>
  </svg>;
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
  return <svg viewBox="0 0 100 85" aria-hidden="true">
    <path d="M13 68q21-16 40-12 27-1 35 13L75 81H28Z" fill="#9d683f" stroke="#614732" strokeWidth="2" />
    <path d="M31 78 17 67m54 11 13-12M23 76l55 1" stroke="#d7a665" strokeWidth="3" strokeLinecap="round" />
    <path d="M49 9C31 9 23 40 26 54c4 23 42 27 49 2 5-15-9-47-26-47Z" fill="#f0ce84" stroke="#aa734a" strokeWidth="2" />
    <path d="M36 41c3-11 7-15 13-20m-12 33 9-7 4 6 7-3" fill="none" stroke="#fff2b1" strokeWidth="3" strokeLinecap="round" />
    <path d="M65 36q5 8 4 17m-13 8 8-2" stroke="#d28659" strokeWidth="4" strokeLinecap="round" />
  </svg>;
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
