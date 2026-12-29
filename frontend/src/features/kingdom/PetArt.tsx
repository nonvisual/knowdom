import type { Companion } from "../../api/kingdom";

export function PetArt({ pet, lessons }: { pet: Companion; lessons: number }) {
  const stage = [25, 10, 3].find((threshold) => lessons >= threshold) ?? 0;
  const file = pet === "dragon" ? `dragon${stage}` : pet;
  return <img className="kingdom-pet-art" draggable={false} alt=""
    src={new URL(`./art/${file}.webp`, import.meta.url).href} />;
}
