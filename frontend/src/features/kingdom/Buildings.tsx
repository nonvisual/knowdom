import type { Item } from "../../api/kingdom";

export function SiteArt({ item, owned }: { item: Item; owned: boolean }) {
  const file = `${item}-${owned ? "after" : "before"}`;
  return <img className="kingdom-site-art" draggable={false} alt=""
    src={new URL(`./art/${file}.webp`, import.meta.url).href} />;
}
