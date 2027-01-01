import type { Command, Discovery, Forecast, Offer, Pet, Valley, ValleySite } from "./valleySchema";

export const homes = {
  dragon: "nest", fox: "garden", turtle: "pond", owl: "treehouse", otter: "pond", hare: "treehouse", bat: "echo_post",
} as const satisfies Record<Pet, ValleySite>;

export const forestSites: ValleySite[] = ["hollow_oak", "moss_bed", "nursery", "echo_post", "crossing"];

export function visiblePets(valley: Valley) {
  const found = { otter: valley.completed.island, hare: valley.completed.meadow, bat: valley.completed.echo };
  return (Object.keys(homes) as Pet[]).filter((pet) =>
    valley.beds[pet] || valley.encounters.includes(pet) || valley.trip?.target === pet
    || (pet === "otter" || pet === "hare" || pet === "bat" ? found[pet] : valley.owned.includes(homes[pet])));
}

type Action = Command["action"];
type ActionOffer<A extends Action> = Offer & { command: Extract<Command, { action: A }> };

export function offersFor<A extends Action>(valley: Valley, action: A, target?: string): ActionOffer<A>[] {
  return valley.offers.filter((offer): offer is ActionOffer<A> => offer.command.action === action
    && (target === undefined || offer.command.target === target));
}

export function restoration(valley: Valley, site: ValleySite) {
  return offersFor(valley, "restore", site)[0];
}

export function nextTurn(valley: Valley) {
  return valley.forecast.filter(({ due_turn }) => due_turn === valley.turn + 1);
}

export function readyAt(valley: Valley, site: ValleySite) {
  return valley.forecast.find((row) => row.site === site && row.due_turn <= valley.turn);
}

export function waitingAt(valley: Valley, site: ValleySite) {
  return valley.encounters.find((pet) => homes[pet] === site);
}

export function resultOutcomes(valley: Valley, before?: number) {
  const ready: Forecast[] = valley.forecast.filter((row) => row.due_turn <= valley.turn);
  const studies = Object.keys(valley.discoveries) as Discovery[];
  for (const target of studies) {
    const due_turn = valley.discoveries[target];
    if (due_turn !== undefined && due_turn <= valley.turn) ready.push({ kind: "discovery", target, site: "lab", due_turn });
  }
  const canAttribute = before !== undefined && before + 1 === valley.turn;
  const completed = canAttribute ? ready.filter((row) => row.due_turn === valley.turn) : [];
  const waiting = ready.filter((row) => !completed.includes(row) && row.kind !== "discovery");
  const unlocked = canAttribute ? [] : ready.filter((row) => row.kind === "discovery" && row.due_turn === valley.turn);
  return { completed, waiting, unlocked, next: nextTurn(valley) };
}

export function suggestedOffer(valley: Valley) {
  if (valley.next_step?.site && !valley.next_step.blocked) return valley.next_step;
  const goal = valley.goal && restoration(valley, valley.goal);
  if (goal && !goal.blocked) return goal;
  const missing = goal && goal.requires_sites.find((site) => !valley.owned.includes(site));
  const prerequisite = missing && restoration(valley, missing);
  if (prerequisite && !prerequisite.blocked) return prerequisite;
  const garden = restoration(valley, "garden");
  if (garden && !garden.blocked) return garden;
  const ready = valley.offers.filter(({ site, blocked }) => site && !blocked);
  const firsts = [
    ready.find(({ command }) => command.action === "welcome"),
    ready.find(({ command }) => command.action === "harvest"),
    !valley.harvested.length && ready.find(({ command }) => command.action === "plant" && command.target === "berries"),
    !Object.keys(valley.discoveries).length && ready.find(({ command }) => command.action === "research"),
    !valley.garden_light && ready.find(({ command }) => command.action === "light"),
  ];
  for (const offer of firsts) if (offer) return offer;
  for (const action of ["search", "plant", "research", "outing", "restore"] as const) {
    const choice = offersFor(valley, action).find(({ site, blocked }) => site && !blocked);
    if (choice) return choice;
  }
  return undefined;
}
