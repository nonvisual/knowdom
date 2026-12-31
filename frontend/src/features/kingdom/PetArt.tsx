import type { Pet } from "../../api/valley";

export function PetArt({ pet, growth }: { pet: Pet; growth: number }) {
  const stage = [25, 10, 3].find((threshold) => growth >= threshold) ?? 0;
  const file = pet === "dragon" ? `dragon${stage}` : pet;
  return <img className="kingdom-pet-art" draggable={false} alt="" data-pet={pet} data-growth={stage}
    src={new URL(`./art/${file}.webp`, import.meta.url).href} />;
}
