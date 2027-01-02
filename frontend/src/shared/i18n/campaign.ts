import type { CampaignId, Command } from "../valleySchema";
import { t, type Locale } from "./messages";

type Pair = readonly [de: string, en: string];
const text = (locale: Locale, pair: Pair) => pair[locale === "de" ? 0 : 1];

const names = {
  hollow_oak: ["Hohle Eiche", "Hollow Oak"], moss_bed: ["Moosbeet", "Moss bed"],
  nursery: ["Baumschule", "Nursery"], echo_post: ["Echoposten", "Echo post"],
  crossing: ["Wipfelweg", "Canopy crossing"], otter: ["Otter", "Otter"],
  hare: ["Wolkenhase", "Cloud hare"], bat: ["Fledermaus", "Bat"],
  petal: ["Färbeblüte", "Dye petal"], pumpkin: ["Kürbis", "Pumpkin"], lily: ["Mondlilie", "Moon lily"],
  pea: ["Wolkenerbse", "Cloud pea"], moth: ["Falterblume", "Moth flower"], bell: ["Glockenblume", "Bell flower"],
  striped: ["Streifenbeeren", "Striped berries"], nightbell: ["Nachtglocke", "Nightbell"],
  soil: ["Gute Erde", "Soil"], pigments: ["Blütenfarben", "Pigments"], warmth: ["Ofenwärme", "Warmth"],
  lenses: ["Linsen", "Lenses"], waterproofing: ["Wasserschutz", "Waterproofing"], weaving: ["Weben", "Weaving"],
  wind: ["Wind", "Wind"], aurora: ["Polarlicht", "Aurora"], tree_rings: ["Jahresringe", "Tree rings"],
  grafting: ["Zweige verbinden", "Grafting"], clockwork: ["Uhrwerk", "Clockwork"], resonance: ["Wellen", "Resonance"],
  night_bloom: ["Nachtblüte", "Night bloom"], balance: ["Gleichgewicht", "Balance"],
  clear: ["Wunsch löschen", "Clear wish"], garden_light: ["Gartenlicht", "Garden light"],
  dusk: ["Mühle am Abend", "Mill at dusk"], island: ["Schilfinsel", "Reed Island"],
  stars: ["Sternenpfad", "Star trail"], meadow: ["Hochwiese", "High Meadow"],
  survey: ["Flüsterwald erkunden", "Explore Whispering Forest"], moss_bank: ["Moosufer", "Moss bank"],
  stump: ["Baumstumpf", "The stump"], trail: ["Moospfad", "Moss trail"], echo: ["Echopfad", "Echo trail"],
  ravine: ["Schlucht erkunden", "Survey the ravine"], far_bank: ["Anderes Ufer", "Far bank"],
  backdrop: ["Äste abzeichnen", "Trace the branches"], sample: ["Kristall holen", "Bring back a crystal"],
  picnic: ["Blumenpicknick", "Flower picnic"], lanterns: ["Laternenfest", "Lantern gathering"],
  parade: ["Umzug der Freunde", "Friends’ parade"], theatre: ["Waldtheater", "Woodland theatre"],
  bed_two: ["Zweites Beet", "Second bed"], bed_three: ["Drittes Beet", "Third bed"],
  seed_house: ["Samenhaus", "Seed house"], boathouse: ["Bootshaus", "Boathouse"],
  sky_landing: ["Landeplatz", "Sky landing"], lantern: ["Waldlaterne", "Ranger’s lantern"],
  boat: ["Segelboot", "Sailboat"], telescope: ["Fernrohr", "Telescope"], glider: ["Gleiter", "Glider"],
  den: ["Otterhöhle", "Otter den"], burrow: ["Hasenbau", "Hare burrow"], roost: ["Schlafplatz", "Bat roost"],
  float_lily: ["Lilie aufs Wasser setzen", "Float a lily"], star_chart: ["Sternkarte aufhängen", "Hang the star chart"],
  vine: ["Ranke aufhängen", "Hang the vine"], keeper: ["Samenhüterin", "Seed keeper"],
  carver: ["Holzschnitzer", "Woodcarver"], figure: ["Holzfigur", "Wooden figure"],
  walking_toy: ["Laufspielzeug", "Walking toy"], cart: ["Samenwagen leihen", "Borrow the seed cart"],
  inspect: ["Stein untersuchen", "Inspect the stone"], model: ["Bergmodell", "Mountain model"],
  puppet_stage: ["Puppenbühne", "Puppet stage"], houseboat: ["Hausboot", "Houseboat"],
  sky_garden: ["Himmelsgarten", "Sky garden"], village: ["Minidorf", "Miniature village"],
  reading_room: ["Lesestube", "Reading room"], organ: ["Lichtorgel", "Light organ"],
  diorama: ["Wald in Miniatur", "Forest diorama"], cushion: ["Mooskissen", "Moss cushion"],
  roof_garden: ["Dachgarten", "Roof garden"], trellis: ["Rankgitter", "Trellis"], sign: ["Türschild", "Door sign"],
  wheel: ["Holzrad", "Carved wheel"], marker: ["Wegweiser", "Trail marker"], motif: ["Wegzeichen", "Trail symbol"],
  rail_garden: ["Lebendes Geländer", "Living handrail"], arrival_bell: ["Ankunftsglocke", "Arrival bell"],
  ticket_booth: ["Kartenhäuschen", "Ticket booth"], paint: ["Wagen bemalen", "Paint the carriage"],
  crest: ["Wappen", "Crest"], lookout: ["Aussichtspunkt", "Lookout"], seat: ["Sitzplatz", "Extra seat"],
  gallery: ["Bildergalerie", "Gallery"], tunnel: ["Spieltunnel", "Play tunnel"], balcony: ["Waldbalkon", "Forest balcony"],
  shadow_figures: ["Schattenfiguren", "Shadow puppets"], table: ["Festtafel", "Festive table"],
  trim: ["Bogen schmücken", "Trim the arch"], cabinet: ["Kristallschrank", "Crystal cabinet"],
  lens_frame: ["Linsenrahmen", "Lens frame"], plinth: ["Sockel", "Plinth"], chime: ["Türglöckchen", "Door chime"],
  stripes: ["Streifenmuster", "Stripe pattern"], path_light: ["Weglicht", "Path light"],
  wings: ["Falter anlocken", "Attract moths"], swatch: ["Farbprobe", "Colour swatch"],
  roll: ["Kürbisbrötchen backen", "Bake a pumpkin roll"], double_treat: ["Zwei Leckerli machen", "Make two treats"],
  pick_all: ["Alles ernten", "Pick all ripe crops"], replant: ["Neu säen", "Replant"],
  cross_seeds: ["Samen kreuzen", "Cross seeds"], picture: ["Bilderbuch", "Chronicle"],
  shared_picnic: ["Gemeinsam picknicken", "Share a picnic"], bouquet: ["Blumenstrauß", "Bouquet"],
  panorama: ["Rundblick", "Panorama"], palette: ["Himmelsfarben", "Sky colours"],
  glow_trail: ["Leuchtspur", "Glowing trail"], garland: ["Blumenkette", "Garland"],
  cloud_roof: ["Wolkendach", "Cloud roof"], shadow_prop: ["Schattenlicht", "Shadow light"],
} as const satisfies Partial<Record<CampaignId, Pair>>;

const existing = {
  garden: locale => t(locale, "kingdom.item.garden"), bridge: locale => t(locale, "kingdom.item.bridge"),
  mill: locale => t(locale, "kingdom.item.mill"), castle: locale => t(locale, "kingdom.item.castle"),
  tower: locale => t(locale, "kingdom.item.tower"), sanctuary: locale => t(locale, "kingdom.item.sanctuary"),
  treehouse: locale => t(locale, "kingdom.item.treehouse"), nest: locale => t(locale, "kingdom.item.nest"),
  market: locale => t(locale, "kingdom.item.market"), flowers: locale => t(locale, "kingdom.item.flowers"),
  banner: locale => t(locale, "kingdom.item.banner"), pond: locale => t(locale, "kingdom.item.pond"),
  lab: locale => t(locale, "valley.site.lab"), workshop: locale => t(locale, "valley.site.workshop"),
  ranger_lodge: locale => t(locale, "valley.site.ranger_lodge"), fox: locale => t(locale, "kingdom.pet.fox"),
  turtle: locale => t(locale, "kingdom.pet.turtle"), owl: locale => t(locale, "kingdom.pet.owl"),
  dragon: locale => t(locale, "kingdom.pet.dragon"), berries: locale => t(locale, "valley.crop.berries"),
  luminous: locale => t(locale, "valley.crop.luminous"), luminous_plants: locale => t(locale, "valley.study.luminous_plants"),
  invention: locale => t(locale, "valley.study.invention"),
} satisfies Record<Exclude<CampaignId, keyof typeof names>, (locale: Locale) => string>;

export function campaignLabel(locale: Locale, id: CampaignId): string {
  if (id in existing) return existing[id as keyof typeof existing](locale);
  return text(locale, names[id as keyof typeof names]);
}

type Choice = Extract<Command, { action: "campaign" }>["choice"];
const choices = {
  collect: ["Abholen", "Collect"], railway: ["Baumkronenbahn", "Canopy railway"],
  wildlife: ["Tierbrücke", "Wildlife bridge"], meadow: ["Auf der Wiese", "On the meadow"],
  table: ["Am Tisch", "At the table"], river: ["Am Fluss", "By the river"], courtyard: ["Im Hof", "In the courtyard"],
  pet: ["Tier voran", "Pet leads"], resident: ["Nachbar voran", "Resident leads"],
  animal: ["Tierspiel", "Animal show"], shadow: ["Schattenspiel", "Shadow play"],
  first: ["Rund", "Round"], second: ["Spitz", "Pointed"], shelf: ["Im Buch", "In the book"],
  leaf: ["Blatt", "Leaf"], moon: ["Mond", "Moon"], star: ["Stern", "Star"],
  blue: ["Blau", "Blue"], coral: ["Koralle", "Coral"], northern: ["Nordlicht", "Northern lights"],
  firefly: ["Glühwürmchen", "Fireflies"], gold: ["Gold", "Gold"], berry: ["Beerenrot", "Berry red"],
  ocean: ["Meer", "Ocean"], forest: ["Waldgrün", "Forest green"], violet: ["Violett", "Violet"],
  sunset: ["Abendrot", "Sunset"],
} as const satisfies Record<Exclude<Choice, CampaignId | ""> | "table" | "meadow", Pair>;

const layouts: Partial<Record<CampaignId, [Pair, Pair]>> = {
  panorama: [["Sonne über dem Tal", "Sunlit valley"], ["Mond über den Bergen", "Moonlit mountains"]],
  puppet_stage: [["Fuchs und Eule", "Fox and owl"], ["Hase und Fledermaus", "Hare and bat"]],
  houseboat: [["Sonnendeck", "Sun deck"], ["Mondsegel", "Moon sail"]],
  sky_garden: [["Blütenbogen", "Flower arch"], ["Sternenspur", "Star trail"]],
  village: [["Am Teich", "By the pond"], ["Am Turm", "By the tower"]],
  reading_room: [["Waldbilder", "Forest pictures"], ["Talbilder", "Valley pictures"]],
  organ: [["Sonnenfarben", "Sun colours"], ["Meeresfarben", "Ocean colours"]],
  diorama: [["Zug im Tal", "Valley train"], ["Tiere im Wald", "Forest friends"]],
};

export function choiceLabel(locale: Locale, id: CampaignId, choice: Choice) {
  if (!choice) return campaignLabel(locale, id);
  const pair = layouts[id];
  if (pair && (choice === "first" || choice === "second")) return text(locale, pair[choice === "first" ? 0 : 1]);
  return choice in choices ? text(locale, choices[choice as keyof typeof choices]) : campaignLabel(locale, choice as CampaignId);
}

const ui = {
  wish: ["Mein Wunsch", "My wish"], pin: ["Das wünsche ich mir", "Make this my wish"],
  planPlace: ["Wunsch wählen", "Choose a wish"],
  safe: ["Wünschen ist kostenlos. Deine Pläne laufen weiter.", "Wishes are free. Your projects keep going."],
  next: ["Nächster Schritt", "Next step"], route: ["Dein Weg", "Your path"],
  previous: ["Zurück", "Back"], following: ["Weiter", "Next"], done: ["Erledigt", "Done"],
  repairNest: ["Nest reparieren", "Fix nest"], freeSearch: ["Gratis suchen", "Search for free"],
  collectEgg: ["Ei holen", "Collect egg"], welcomeDragon: ["Namen geben", "Give a name"],
  celebrate: ["Wenn du magst, feiere mit deinen Freunden. Danach kannst du dein Tal damit schmücken:",
    "Celebrate with your friends if you like. Keep this to decorate your valley:"],
  browse: ["Was möchtest du entdecken?", "What would you like to discover?"],
  friends: ["Freunde", "Friends"], places: ["Alle Orte", "All places"], journeys: ["Ausflüge", "Expeditions"],
  growing: ["Saatgut", "Seeds"], studies: ["Forschung", "Research"], plans: ["Pläne", "Plans"],
  stories: ["Geschichten", "Stories"], festivals: ["Feste", "Festivals"], scenes: ["Wunschszenen", "Commissions"],
  designs: ["Form und Ausbau", "Shape and upgrades"], extras: ["Schmuck", "Decorations"],
  food: ["Küche", "Kitchen"], firstBed: ["Erstes Beet", "First bed"],
  third: ["Auf Stufe III ausbauen", "Upgrade to level III"], ready: ["Bereit", "Ready"],
  saved: ["Gespeichert", "Saved"], choose: ["Wähle die Szene", "Choose the scene"],
  busy: ["Erst den laufenden Plan abschließen.", "Finish the current project first."],
  newPlan: ["Planen", "Plan"], preview: ["Vorschau", "Preview"], picture: ["Bild", "Picture"],
  detail: ["Details", "Details"], more: ["Weitere Ideen", "More ideas"], unlocked: ["Entdeckt", "Discovered"],
  activate: ["Einladen", "Invite"], start: ["Aufbrechen", "Set out"],
  keepsakes: ["Picknickdecke", "Picnic rug"], arch: ["Lichterbogen", "Lantern arch"],
  portrait: ["Doppelbild", "Portrait pair"], screen: ["Faltkulisse", "Folding backdrop"],
  place: ["Ort wählen", "Choose a place"], recolour: ["Bild färben", "Recolour picture"],
  useSite: ["Baue den Ort auf und probiere dort etwas aus.", "Restore the place and try an activity there."],
  freeChanges: ["Du kannst die Szene später kostenlos ändern.", "You can change the scene later for free."],
} as const satisfies Record<string, Pair>;

export type CampaignKey = keyof typeof ui;
export const bookText = (locale: Locale, key: CampaignKey) => text(locale, ui[key]);
