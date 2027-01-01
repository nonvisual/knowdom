import type { CampaignId, Command, Pet, Valley, ValleySite } from "../../shared/valleySchema";
import { SiteArt } from "./Buildings";
import { forestPlaces, location, pets, places, seeds, studies } from "./CampaignRoutes";
import { PetArt } from "./PetArt";
import { StudyArt } from "./ValleyIllustrations";

type Choice = Extract<Command, { action: "campaign" }>["choice"];
type Scene = { site?: ValleySite; friend?: Pet; guest?: Pet; boat?: boolean; forest?: boolean };
const objects: CampaignId[] = [...seeds, "glider", "model", "telescope"];
const singleSubjects: CampaignId[] = [...pets, ...objects];
const pictures: Scene[] = [
  { site: "garden", friend: "fox" }, { site: "pond", friend: "turtle", boat: true },
  { site: "tower", friend: "owl" }, { site: "treehouse", friend: "hare" },
  { site: "hollow_oak", friend: "bat", forest: true }, { site: "mill", friend: "otter" },
  { site: "crossing", friend: "fox", forest: true }, { site: "castle", friend: "dragon" },
];

function commission(id: CampaignId, choice?: Choice): Scene | undefined {
  const second = choice === "second";
  switch (id) {
    case "houseboat": return { site: "pond", friend: "otter", boat: true };
    case "puppet_stage": return { site: "mill", friend: second ? "hare" : "fox", guest: second ? "bat" : "owl" };
    case "sky_garden": return { site: "treehouse", friend: second ? "owl" : "hare" };
    case "village": return { site: second ? "tower" : "pond" };
    case "reading_room": return { site: "hollow_oak", friend: "owl", forest: !second };
    case "organ": return { site: "echo_post", friend: "bat", forest: true };
    case "diorama": return { site: "crossing", forest: second, friend: second ? "hare" : undefined };
    case "model": {
      const site = places.find(place => place === choice) ?? "hollow_oak";
      return { site, forest: forestPlaces.includes(site) };
    }
  }
}

function sceneFor(valley: Valley, id: CampaignId, turn: number, choice?: Choice): Scene {
  const friend = valley.companion ?? "fox";
  switch (id) {
    case "picture": return pictures[Math.floor(Math.max(0, turn - 1) / 3) % pictures.length];
    case "island": case "boat": return { site: "pond", friend: "otter", boat: true };
    case "survey": return { site: "hollow_oak", forest: true };
    case "picnic": return { site: choice === "table" ? "market" : "garden", friend };
    case "lanterns": return { site: choice === "courtyard" ? "castle" : "bridge", friend };
    case "parade": return { site: choice === "resident" ? "hollow_oak" : "sanctuary", friend, guest: "dragon" };
    case "theatre": return { site: "hollow_oak", friend: "hare", guest: "owl", forest: true };
    case "crossing": return { site: "crossing", forest: true, friend: choice === "wildlife" ? friend : undefined };
    default: {
      const site = location(valley, id) ?? undefined;
      return commission(id, choice) ?? { site, friend: pets.find(pet => pet === id), forest: site && forestPlaces.includes(site) };
    }
  }
}

function Ornament({ id, choice }: { id: CampaignId; choice?: Choice }) {
  if (id === "motif") {
    const shape = choice === "moon" ? "M17 0a12 12 0 1 0 7 19A13 13 0 0 1 17 0Z" :
      choice === "star" ? "m12 0 4 8 8 4-8 4-4 8-4-8-8-4 8-4Z" : "M1 23Q0 0 24 1Q24 24 1 23Z";
    return <svg className="campaign-frieze" viewBox="0 0 120 30">
      {[6, 48, 90].map(x => <path key={x} transform={`translate(${x} 3)`} fill="#ffe89c" stroke="#674229" d={shape} />)}
    </svg>;
  }
  if (id === "organ") return <svg className="campaign-frieze" viewBox="0 0 120 40">
    {[14, 21, 33, 25, 16, 29, 34].map((height, i) => <rect key={i} x={i * 17} y={38 - height} width="12"
      height={height} rx="5" stroke="#fff4c4" fill={`hsl(${(choice === "second" ? 160 : 5) + i * 10} 75% 65%)`} />)}
  </svg>;
  return null;
}

function Subjects({ valley, scene, stage, choice }: { valley: Valley; scene: Scene; stage: number; choice?: Choice }) {
  const { site, friend, guest, boat } = scene;
  const style = site && valley.styles[site];
  return <>
    {stage >= 1 && site && <span className="campaign-house"><SiteArt item={site} owned level={style?.level}
      shape={site === "crossing" ? choice : valley.designs[site]} finish={style?.finish} /></span>}
    {stage >= 2 && boat && <img className="campaign-boat" alt="" src={new URL("./art/boat.webp", import.meta.url).href} />}
    {stage >= 2 && friend && <PetArt pet={friend} growth={valley.beds[friend]?.growth ?? 10} />}
    {guest && <span className="campaign-guest"><PetArt pet={guest} growth={10} /></span>}
  </>;
}

export function CampaignArt({ valley, id, preview, turn = valley.turn }: {
  valley: Valley; id: CampaignId; preview?: Choice; turn?: number;
}) {
  const choice = preview ?? (valley.construction?.target === id ? valley.staging : valley.designs[id]) ?? undefined;
  const scene = sceneFor(valley, id, turn, choice);
  const stage = id === "picture" ? (turn ? (turn - 1) % 3 + 1 : 0) : 3;
  const colour = id === "picture" && stage === 3 ? valley.pictures?.[turn / 3]?.color : undefined;
  return <span className="campaign-art" aria-hidden="true" data-id={id} data-choice={choice}
    data-picture-colour={colour} data-forest={!!scene.forest} data-single={singleSubjects.includes(id)}>
    {id === "diorama" && <CampaignObject id="model" />}
    <Subjects valley={valley} scene={scene} stage={stage} choice={choice} />
    {id === "village" && <span className="campaign-village"><SiteArt item="garden" owned /><SiteArt item="mill" owned /></span>}
    {studies.some(study => study === id) && !scene.site && <StudyArt done={id in valley.discoveries} />}
    {objects.includes(id) && <CampaignObject id={id} />}
    {stage === 3 && <span className="campaign-sparkles" />}
    <Ornament id={id} choice={choice} />
  </span>;
}

export function CampaignObject({ id }: { id: CampaignId | "sprout" }) {
  const file = id === "berries" ? "ripe" : id;
  return <img className="campaign-object" src={new URL(`./art/${file}.webp`, import.meta.url).href} alt="" />;
}
