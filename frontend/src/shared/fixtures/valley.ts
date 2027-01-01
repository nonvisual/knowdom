import type { Command, Offer, Valley, ValleySite } from "../valleySchema";

const prices = {
  flowers: 2, banner: 2, bridge: 5, garden: 5, nest: 5, pond: 5, treehouse: 7, mill: 7, sanctuary: 8,
  tower: 8, market: 8, castle: 18, ranger_lodge: 5, lab: 5, workshop: 5,
} satisfies Partial<Record<ValleySite, number>>;
const dependencies: Partial<Record<ValleySite, ValleySite>> = {
  treehouse: "bridge", mill: "bridge", sanctuary: "nest", castle: "tower",
};

export function fixtureOffer(command: Command, fields: Partial<Omit<Offer, "command">> = {}): Offer {
  return { command, site: null, price: 0, turns: 0, blocked: null, requires_sites: [], requires_discovery: null, ...fields };
}

export function fixtureValley(balance: number, turn = 0): Valley {
  return {
    balance, turn, color: "gold", introduced: false, goal: null, companion: null, owned: [],
    beds: {}, encounters: ["dragon"], styles: {}, crop: null, garden_cycle: 0, berries: 0,
    luminous: 0, treats: 0, kitchen_cycle: 0, garden_light: false, study: null, research_cycle: 0,
    discoveries: {}, trip: null, ranger_cycle: 0, keepsakes: {}, offers: [], forecast: [],
    campaign_cycle: 0, used_sites: [], completed: {}, designs: {}, arrangements: {}, supplies: {}, harvested: [], rolls: 0,
    plots: {}, expedition: null, construction: null, wish: null, next_step: null, staging: null,
  };
}

// Only the choices used by the routed fixtures. Prices here are test data,
// never a source of offers for the tablet.
export function withFixtureOffers(state: Valley): Valley {
  const { owned, balance } = state;
  const restore = (Object.keys(prices) as (keyof typeof prices)[]).map((site) => {
    const requires = dependencies[site];
    return fixtureOffer({ action: "restore", target: site, choice: "", expected_cycle: null }, {
      site, price: prices[site], requires_sites: requires ? [requires] : [],
      blocked: owned.includes(site) ? "already_owned" : requires && !owned.includes(requires) ? "item_locked"
        : balance < prices[site] ? "insufficient_embers" : null,
    });
  });
  const colors = (["gold", "berry", "ocean", "forest", "violet", "sunset"] as const).map((target) =>
    fixtureOffer({ action: "color", target, choice: "", expected_cycle: null }, { site: "banner" }));
  const goals = (["", "castle", "garden"] as const).map((target) =>
    fixtureOffer({ action: "goal", target, choice: "", expected_cycle: null }, { site: target || null }));
  return {
    ...state,
    offers: [...restore, ...colors, ...goals, ...state.offers,
      fixtureOffer({ action: "introduce", target: "", choice: "", expected_cycle: null }, {
        blocked: state.introduced ? "already_owned" : null,
      })],
  };
}
