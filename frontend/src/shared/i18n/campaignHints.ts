import type { CampaignId, ValleySite } from "../valleySchema";
import type { Locale } from "./messages";

type Hint = readonly [de: string, en: string];
const map = [
  "Baue die Waldhütte auf Stufe II aus. Sammle zwei verschiedene Berichte aus dem Tal oder erlebe zwei Geschichten.",
  "Upgrade the lodge to level II. Bring back two different valley reports or finish two stories.",
] as const;
const stories = [
  "Zwei Geschichten zählen: Gartenlicht, schwimmende Lilie, Sternkarte, Ranke oder dein erstes Fest.",
  "Finish two stories: the garden light, floating lily, star chart, vine or your first festival.",
] as const;
const firstStories = [
  "Erlebe zwei Geschichten, etwa das Gartenlicht und die schwimmende Lilie.",
  "Finish two stories, like the garden light and the floating lily.",
] as const;

const hints: Partial<Record<CampaignId, Hint>> = {
  fox: ["Wer hat die Beeren angeknabbert? Suche im Garten.", "Who nibbled the berries? Search the garden."],
  turtle: ["Am Teich wackelt ein Panzer.", "A shell rocks beside the pond."],
  dragon: ["Erst das Nest reparieren, dann die Waldwache nach einem Ei schicken.", "Mend the nest, then send the ranger for an egg."],
  owl: ["Folge der Feder zum Baumhaus.", "Follow the feather to the treehouse."],
  otter: ["Otter schwimmen gern. Vom Teich aus kannst du zur Schilfinsel fahren.", "Otters love water. You can sail from the pond to Reed Island."],
  hare: ["Zwei Ohren im Gras! Nach dem Flug zur Hochwiese braucht der Hase einen Bau.", "Two ears in the grass! After the flight to High Meadow, build a burrow."],
  bat: ["Folge dem Echo. Baue am Echoposten II einen Schlafplatz.", "Follow the echo. Make a roost at the level II echo post."],
  garden_light: ["Bring eine Leuchtpflanze in die Werkstatt. Dein Garten strahlt!", "Take a glow plant to the workshop to light the garden."],
  survey: map, tree_rings: map, aurora: stories,
  dusk: ["Mit der Waldlaterne findest du an der Mühle Faltersamen.", "Take a lantern to the mill to find moth seeds."],
  island: ["Segle zu den Otterspuren und bring Liliensamen mit.", "Sail to the otter tracks and bring back lily seeds."],
  stars: ["Schau am Turm durchs Fernrohr. Zeichne eine Sternkarte.", "Look through the telescope at the tower to draw a star chart."],
  meadow: ["Fliege mit dem Gleiter zu Wolkenerbsen und Hasenspuren.", "Fly the glider to find cloud peas and hare tracks."],
  moss_bank: ["Das Moos reicht für ein Kissen oder einen Dachgarten.", "Bring back enough moss for a cushion or a roof garden."],
  stump: ["Eine Holzfigur oder die erste Glockenblume lockt ein Eichhörnchen an.", "A wooden figure or the first bell flower draws out a squirrel."],
  trail: ["Schicke den Wagen oder das Laufspielzeug los. Welche Spur bleibt?", "Send out the cart or walking toy. What mark will it leave?"],
  echo: ["Der Weg leuchtet! Folge ihm zu Fledermaus und Nachtglocke.", "The path glows! Follow it to the bat and nightbell seeds."],
  ravine: ["Verbinde Zweige und erforsche Wellen. Dann kannst du das andere Ufer zeichnen.", "Learn grafting and resonance to draw the far bank."],
  crossing: ["Erforsche das Gleichgewicht und erkunde die Schlucht. Wer fährt zuerst hinüber?", "Study balance and survey the ravine. Who goes across first?"],
  far_bank: ["Jenseits des Wipfelwegs glitzert ein Stein.", "A stone glitters beyond the crossing."],
  backdrop: ["Zeichne am anderen Ufer Zweige für das Schattenspiel ab.", "Trace branches on the far bank for a shadow show."],
  sample: ["Untersuche den Stein vom anderen Ufer. Im Kristall steckt ein kleines Gebirge!", "Inspect the stone from the far bank. Tiny mountains hide inside!"],
  inspect: ["Halte den Stein an der Eiche, am Turm oder auf der Burg ins Licht.", "Hold the stone up to the light at the oak, tower or castle."],
  picnic: ["Wähle für dein Picknick die Wiese oder den Tisch.", "Pick a spot for your picnic: the meadow or the table."],
  lanterns: ["Bring einen Ort zum Leuchten und stelle die Fahne auf.", "Light a place and raise the banner."],
  parade: ["Gib zwei Freunden Namen. Wer führt den Umzug an?", "Name two friends. Who will lead the parade?"],
  theatre: ["Lade nach der Reise ans andere Ufer einen Nachbarn der Eiche ein.", "After the far bank trip, invite a neighbour from the oak."],
  hollow_oak: ["Hinter der kleinen Tür ist ein Zimmer frei. Wer zieht ein?", "There’s a room behind the tiny door. Who will move in?"],
  keeper: ["Die Samenhüterin bringt Glockensamen. Ab Stufe II wohnen beide hier.", "The keeper brings bell seeds. Two neighbours can live here at level II."],
  carver: ["Der Schnitzer macht Figuren. Ab Stufe II wohnen beide hier.", "The carver makes figures. Two neighbours can live here at level II."],
  soil: ["Leuchtende Wurzeln zeigen, wie du Platz für ein zweites Beet schaffst.", "Glowing roots show how to make room for a second bed."],
  pigments: ["Ernte etwas und erforsche Leuchtpflanzen. Dann kannst du Färbeblüten säen.", "Harvest a crop and study glow plants to grow dye petals."],
  warmth: ["Erforsche die Erde und heize den Ofen in der Mühle für Kürbisbrötchen an.", "Study soil and heat the mill oven for pumpkin rolls."],
  lenses: ["Nach den Erfindungen kannst du Linsen für ein Fernrohr schleifen.", "After inventions, grind lenses for a telescope."],
  waterproofing: ["Teste am Teich, wie dein Boot trocken bleibt.", "Test how to keep a boat dry at the pond."],
  weaving: ["Verbinde Farben und Erfindungen zu einem Spielband.", "Combine pigments and inventions to weave a play ribbon."],
  wind: ["Mit Linsen und einem Andenken vom Ausflug kannst du einen Gleiter planen.", "Use lenses and a ranger keepsake to plan a glider."],
  grafting: ["Lies Jahresringe und erkunde einen Waldweg. Dann wächst die Baumschule.", "Read tree rings and take a forest walk to grow a nursery."],
  clockwork: ["Zeig einem Nachbarn in der Eiche deine Erfindungen. Nun rollen die Räder.", "Show an oak neighbour your inventions to get the wheels moving."],
  resonance: ["Die Spur vom Moospfad lässt Wege leuchten.", "The mark from the moss trail makes paths glow."],
  night_bloom: ["Die Samen vom Echopfad blühen im Dunkeln.", "Seeds from the echo trail flower in the dark."],
  balance: ["Verbinde Zweige und erforsche Wellen für den Wipfelweg.", "Combine grafting and resonance to plan the crossing."],
  bed_two: ["Garten II und gute Erde geben Platz für zwei Pflanzen.", "A level II garden and soil research give two crops room."],
  bed_three: ["Baue den Garten auf Stufe III aus.", "Upgrade the garden to level III."],
  cross_seeds: ["Kreuze in der Baumschule Glockensamen der Hüterin mit einer Beere.", "Cross the keeper’s bell seeds with a berry at the nursery."],
  double_treat: ["Zwei Beeren für die Mühle auf Stufe II.", "Take two berries to the level II mill."],
  roll: ["Backe mit einem Kürbis im warmen Ofen.", "Bake a pumpkin in the warm oven."],
  cushion: ["Hol weiches Moos vom Moosufer.", "Bring soft moss from the moss bank."],
  roof_garden: ["Hol frisches Moos vom Moosufer.", "Bring fresh moss from the moss bank."],
  motif: ["Probiere die Zeichen aus. Schau, welche Form sich wiederholt.", "Try the symbols. Look for the shape that repeats."],
  roost: ["Erkunde den Echopfad und baue den Posten auf Stufe II aus.", "Follow the echo trail and upgrade the post to level II."],
};

export function campaignHint(locale: Locale, id: CampaignId, showFestivals = true) {
  if (id === "aurora" && !showFestivals) return firstStories[locale === "de" ? 0 : 1];
  return hints[id]?.[locale === "de" ? 0 : 1];
}

export function upgradeHint(locale: Locale, site: ValleySite, showFestivals = true) {
  if (site === "castle") return campaignHint(locale, "aurora", showFestivals);
  if (site === "garden") return locale === "de" ? "Gute Erde und ein Gartenlicht." : "Soil research and a garden light.";
}
