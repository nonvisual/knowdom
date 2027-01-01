import type { Pet } from "../../api/valley";

export function PetArt({ pet, growth, reaction, sleeping }: {
  pet: Pet; growth: number; reaction?: "fed" | "played" | null; sleeping?: boolean;
}) {
  const stage = [25, 10, 3].find((threshold) => growth >= threshold) ?? 0;
  const fox = reaction === "played" ? "fox-play" : reaction === "fed" ? "fox-fed" : sleeping ? "fox-sleep" : "fox";
  const file = pet === "dragon" ? `dragon${stage}` : pet === "fox" ? fox : pet;
  return <img className="kingdom-pet-art" draggable={false} alt="" data-pet={pet} data-growth={stage}
    src={new URL(`./art/${file}.webp`, import.meta.url).href} />;
}
