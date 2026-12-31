import type { Command, Forecast, Offer, Pet, Valley, ValleySite } from "./valleySchema";

export const homes = { dragon: "nest", fox: "garden", turtle: "pond", owl: "treehouse" } as const satisfies Record<Pet, ValleySite>;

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
  const studies = ["luminous_plants", "invention"] as const;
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
  const goal = valley.goal && restoration(valley, valley.goal);
  if (goal && !goal.blocked) return goal;
  const garden = restoration(valley, "garden");
  if (garden && !garden.blocked) return garden;
  for (const action of ["plant", "outing", "search", "research", "restore"] as const) {
    const choice = offersFor(valley, action).find(({ site, blocked }) => site && !blocked);
    if (choice) return choice;
  }
  return undefined;
}
