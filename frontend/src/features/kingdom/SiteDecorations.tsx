import { campaignLabel } from "../../shared/i18n/campaign";
import type { Locale } from "../../shared/i18n/messages";
import type { Valley, ValleySite } from "../../shared/valleySchema";

const objects = ["ticket_booth", "chime", "tunnel", "path_light"] as const;

export function SiteDecorations({ valley, site, locale }: { valley: Valley; site: ValleySite; locale?: Locale }) {
  const placed = objects.filter(id => id === "ticket_booth"
    ? site === "crossing" && valley.completed.ticket_booth
    : valley.designs[id] === site);
  if (!placed.length) return null;
  return <span className={locale ? "site-collection" : "scene-collection"}>
    {placed.map(id => {
      const file = id === "path_light" ? "cue-lantern" : id;
      return <span key={id} data-decoration={id}>
        <img src={new URL(`./art/${file}.webp`, import.meta.url).href} alt="" />
        {locale && campaignLabel(locale, id)}
      </span>;
    })}
  </span>;
}
