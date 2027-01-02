import { expect, test } from "../../shared/browserProof";
import type { CampaignId } from "../../shared/valleySchema";
import { fundedCampaign, meet, previewLab, previewNest, study, type Campaign } from "./campaignProof";

async function festival(c: Campaign, target: CampaignId, first: string, second: string, turns = 2) {
  await c.plan(target);
  await c.advance(turns);
  // Skip rehearsal entirely. The choice still belongs to the player.
  await c.rejected(c.offer("campaign", target, "collect"), "project_not_ready");
  if (target === "theatre") {
    await c.open();
    await c.id("kingdom-dock-sites").click();
    await c.id("campaign-category-festivals").click();
    await c.id("campaign-goal-theatre").click();
    await c.click(c.offer("campaign", target, first), `valley-campaign-theatre-${first}`);
    await expect(c.id("valley-campaign-theatre-collect")).toBeEnabled();
    await c.capture("theatre-staging");
  } else {
    await c.plan(target, first);
  }
  await c.plan(target, "collect");
  expect(c.offer("campaign", target)).toMatchObject({ price: 2, turns: 1 });
  await c.plan(target);
  await c.plan(target, second);
  await c.advance();
  await c.plan(target, "collect");
  expect(c.state.arrangements[target]).toEqual([first, second]);
  const saved = c.state.balance;
  await c.plan(target, first);
  await c.plan(target, "garden");
  expect(c.state.souvenirs).toMatchObject({ [target]: "garden" });
  expect(c.state.designs[target]).toBe(first);
  expect(c.state.balance).toBe(saved);
}

async function survey(c: Campaign) {
  await c.act("research", "tree_rings");
  await c.plan("survey");
  await c.advance();
  await c.rejected(c.offer("campaign", "survey", "collect"), "project_not_ready");
  await c.open();
  await expect(c.id("region-forest")).toHaveCount(0);
  await c.capture("survey");
  await c.advance();
  await c.open();
  await c.site("ranger_lodge");
  await c.click(c.offer("campaign", "survey", "collect"), "valley-campaign-survey-collect");
  await c.open();
  await c.id("region-forest").click();
  await expect(c.id("kingdom-map-hollow_oak")).toBeVisible();
  await c.capture("first-forest");
  await c.site("hollow_oak");
  await c.click(c.offer("campaign", "hollow_oak"), "valley-campaign-hollow_oak");
  await expect(c.id("kingdom-map-hollow_oak")).toHaveAttribute("data-owned", "true");
  expect(c.state.owned).toContain("hollow_oak");
}

async function crossing(c: Campaign, layout: "railway" | "wildlife") {
  await c.act("research", "balance");
  await c.travel("ravine", 1);
  await c.rejected(c.offer("campaign", "crossing", layout), "research_required");
  await c.advance(2);
  await c.open();
  await c.id("region-forest").click();
  await c.site("crossing");
  await c.click(c.offer("campaign", "crossing", layout), `valley-campaign-crossing-${layout}`);
  await c.advance();
  await c.rejected(c.offer("campaign", "crossing", "collect"), "project_not_ready");
  await c.rejected(c.offer("campaign", "far_bank"), "item_locked");
  if (layout === "railway") {
    await c.rejected(c.offer("campaign", "picnic"), "project_busy");
    for (const id of ["ticket_booth", "paint", "crest", "rail_garden", "arrival_bell"]) await c.plan(id);
    await c.plan("paint", "berry");
    await c.open();
    await c.id("region-forest").click();
    await c.site("crossing");
    await expect(c.id("kingdom-preview").locator('[data-decoration="ticket_booth"]')).toBeVisible();
    await c.capture("unfinished-crossing");
  }
  await c.advance(2);
  await c.open();
  await c.id("region-forest").click();
  await c.site("crossing");
  await c.click(c.offer("campaign", "crossing", "collect"), "valley-campaign-crossing-collect");
  expect(c.state.designs.crossing).toBe(layout);
  await c.travel("far_bank", 2);
  await c.rejected(c.offer("campaign", "sample"), "item_locked");
}

test("funded explorer reaches the model without pets, lights or festivals @F-013", async ({ page }, info) => {
  test.setTimeout(180_000);
  const c = await fundedCampaign(page, info, "explorer");
  await c.act("introduce", "");
  for (const site of ["tower", "pond", "lab", "ranger_lodge"]) await c.act("restore", site);
  await c.act("upgrade", "ranger_lodge");
  await study(c, "invention", 1);
  await study(c, "waterproofing", 2);
  await c.plan("boathouse");
  await c.plan("boat");
  await c.act("research", "lenses");
  await c.travel("island", 2);
  await c.travel("island", 2);
  await c.plan("island", "shelf");
  await c.rejected(c.offer("campaign", "survey"), "item_locked");
  await c.plan("telescope");
  await c.travel("stars", 1);
  await survey(c);
  await c.plan("carver");
  await c.plan("figure");
  await c.travel("stump", 1);
  await study(c, "grafting", 3);
  expect(c.offer("research", "balance")).toMatchObject({
    blocked: "research_required", requires_discovery: "resonance",
  });
  await study(c, "clockwork", 2);
  await c.plan("walking_toy");
  await c.plan("echo_post");
  await c.travel("trail", 1);
  await study(c, "resonance", 2);
  await crossing(c, "wildlife");
  await c.plan("inspect", "hollow_oak");
  await c.travel("sample", 1);
  await c.plan("model", "tower");
  expect(c.state.beds).toEqual({});
  expect(c.state.garden_light).toBe(false);
  expect(c.state.designs.model).toBe("tower");
  await c.open();
  await c.id("region-forest").click();
  await c.capture("wildlife-crossing");
  await c.id("region-valley").click();
  await expect(c.id("kingdom-map-tower").locator(".scene-model")).toBeVisible();
  await c.site("tower");
  const model = await c.project("model");
  await expect(model.locator('[data-id="model"]')).toHaveAttribute("data-choice", "tower");
  await c.capture("tower-model", model.locator('[data-id="model"]'));
  await c.finish();
});

async function maker(c: Campaign) {
  await c.act("introduce", "");
  await c.open();
  await c.id("kingdom-dock-sites").click();
  await expect(c.id("campaign-book").getByRole("combobox")).toHaveCount(0);
  await expect(c.id("campaign-category-festivals")).toHaveCount(0);
  await c.capture("first-book");
  await c.id("campaign-category-friends").click();
  await expect(c.id("campaign-goal-otter").locator('[data-pet="otter"]')).toBeVisible();
  await c.id("campaign-goal-otter").click();
  await c.click(c.offer("wish", "otter"), "valley-wish-otter");
  await expect(c.id("campaign-wish")).toBeVisible();
  await c.capture("otter-wish");
  await c.id("campaign-wish").locator('[aria-current="step"] button').click();
  await expect(c.id("kingdom-preview")).toHaveAttribute("data-site", c.state.next_step!.site!);
  await c.id("kingdom-cancel").click();
  await expect(c.id("campaign-wish")).toBeVisible();
  expect(c.state.next_step?.blocked).toBeNull();
  await c.rejected(c.offer("campaign", "den"), "item_locked");
  await c.open();
  await c.capture("arrival");
  await c.retryGarden();
  const seed = c.offer("plant", "berries");
  await c.act("plant", "berries");
  await c.rejected(seed, "stale_cycle");
  await c.act("restore", "lab");
  await c.act("research", "luminous_plants");
  await c.act("wish", "clear");
  expect(c.state.study?.target).toBe("luminous_plants");
  await c.rejected(c.offer("research", "invention"), "project_busy");
  await c.advance();
  await c.act("harvest", "berries");
  await c.advance();
  await c.act("plant", "luminous");
  await c.act("research", "soil");
  await c.act("restore", "nest");
  await c.act("search", "dragon");
  await c.advance();
  await c.act("collect", "dragon");
  await c.act("upgrade", "garden");
  await c.plan("bed_two");
  await c.act("plant", "berries", "second");
  await c.advance();
  await c.plan("pick_all");
  expect(c.state.harvested).toEqual(expect.arrayContaining(["berries", "luminous"]));
  for (const site of ["workshop", "ranger_lodge"]) await c.act("restore", site);
  await c.act("upgrade", "ranger_lodge");
  await c.act("light", "garden");
  await c.rejected(c.offer("campaign", "survey"), "item_locked");
  await festival(c, "picnic", "meadow", "table");
  await survey(c);
}

async function residents(c: Campaign) {
  await c.plan("keeper");
  await c.plan("moss_bed");
  await c.act("plant", "bell", "moss");
  await c.travel("moss_bank", 1);
  await c.plan("cushion");
  await c.rejected(c.offer("campaign", "roof_garden"), "supplies_missing");
  await c.act("research", "grafting");
  await c.travel("moss_bank", 1);
  await c.plan("roof_garden");
  await c.act("harvest", "bell", "moss");
  await c.plan("chime", "garden");
  await c.travel("stump", 1);
  await c.advance();
  await c.plan("nursery");
  await c.plan("cross_seeds");
  await c.plan("trellis");
  await c.plan("carver");
  await c.plan("figure");
  expect(c.offer("campaign", "keeper").price).toBe(0);
  await checkOak(c, "carver");
  const balance = c.state.balance;
  await c.plan("keeper");
  expect(c.state.balance).toBe(balance);
  await checkOak(c, "keeper");
  await c.act("upgrade", "hollow_oak");
  expect(c.state.balance).toBe(balance - 6);
  await study(c, "invention", 1);
  await study(c, "clockwork", 2);
  await c.plan("cart");
  await c.plan("echo_post");
  await c.travel("trail", 1);
  await c.plan("walking_toy");
  await study(c, "resonance", 2);
  for (const motif of ["leaf", "moon", "star"]) await c.plan("motif", motif);
  await c.plan("marker");
  await c.travel("echo", 2);
  await c.act("upgrade", "echo_post");
  await c.plan("roost");
  await meet(c, "bat", "pip");
  await study(c, "night_bloom", 2);
  await c.act("upgrade", "garden", "third");
  await c.plan("bed_three");
  await c.act("plant", "striped");
  await c.act("plant", "nightbell", "second");
  await c.act("plant", "striped", "third");
  await c.act("plant", "nightbell", "moss");
  await c.advance(2);
  await c.open();
  await expect(c.id("kingdom-map-garden").locator(".scene-beds [data-ripe=true]")).toHaveCount(3);
  await c.capture("ripe-garden");
  await c.site("garden");
  await c.capture("ripe-beds");
  await c.click(c.offer("campaign", "pick_all"), "valley-campaign-pick_all");
  expect(c.state.supplies).toMatchObject({ striped: 2, nightbell: 2 });
  await c.plan("stripes");
  await c.act("feed", "bat", "striped");
  await c.plan("path_light", "echo_post");
  await c.plan("shadow_prop");
  await c.act("buy_finish", "echo_post", "night");
  await c.act("buy_finish", "hollow_oak", "striped");
  await c.act("hangout", "bat", "hollow_oak");
  await c.open();
  await expect(c.id("kingdom-map-garden").locator('[data-decoration="chime"]')).toBeVisible();
  await c.id("region-forest").click();
  await expect(c.id("kingdom-map-echo_post").locator('[data-decoration="path_light"]')).toBeVisible();
  await c.site("hollow_oak");
  await expect(c.id("kingdom-preview").locator("[data-resident]")).toHaveCount(2);
  await c.capture("two-residents");
}

async function checkOak(c: Campaign, active: string) {
  await c.open();
  await c.id("region-forest").click();
  await c.site("hollow_oak");
  const resident = c.id("kingdom-preview").locator("[data-resident]");
  await expect(resident).toHaveCount(1);
  await expect(resident).toHaveAttribute("data-resident", active);
  await c.capture(`oak-${active}`);
}

async function valley(c: Campaign) {
  for (const site of ["pond", "tower", "castle", "bridge", "treehouse", "mill", "sanctuary", "flowers",
    "banner", "market"]) await c.act("restore", site);
  await previewNest(c);
  await meet(c, "fox", "clover");
  await meet(c, "turtle", "pip");
  await meet(c, "owl", "moss");
  await c.act("outing", "fox", "leaf");
  await c.rejected(c.offer("campaign", "moss_bank"), "project_busy");
  await c.advance();
  await c.act("collect", "fox");
  await c.act("outing", "turtle", "shell");
  await c.advance();
  await c.act("collect", "turtle");
  await c.plan("seed_house");
  for (const plot of ["", "second", "third"]) await c.act("plant", "pumpkin", plot);
  await study(c, "warmth", 2);
  await c.plan("pick_all");
  await c.act("upgrade", "mill");
  await c.act("upgrade", "mill", "third");
  await c.plan("roll");
  await c.plan("shared_picnic", "bat");
  await c.act("feed", "fox", "pumpkin");
  await c.plan("roll");
  await c.act("feed", "bat", "roll");
  await c.plan("replant");
  await study(c, "pigments", 2);
  await c.plan("pick_all");
  for (const plot of ["", "second", "third"]) await c.act("plant", "petal", plot);
  await study(c, "weaving", 2);
  await c.plan("pick_all");
  for (const color of ["blue", "coral"]) {
    await c.plan("swatch", color);
    await c.act("buy_finish", "mill", color);
  }
  await c.plan("garland");
  for (const plot of ["", "second", "third"]) await c.act("plant", "luminous", plot);
  await study(c, "waterproofing", 2);
  await c.plan("pick_all");
  await c.plan("lantern");
  await c.plan("glow_trail");
  await c.travel("dusk", 1);
  await c.act("plant", "moth");
  await c.plan("boathouse");
  await c.plan("boat");
  await c.plan("boat", "second");
  await c.travel("island", 2);
  await c.act("harvest", "moth");
  await c.plan("wings");
  await c.act("plant", "lily");
  await c.plan("den");
  await meet(c, "otter", "moss");
  await study(c, "lenses", 2);
  await c.act("harvest", "lily");
  await c.plan("float_lily");
  await c.plan("telescope");
  await c.travel("stars", 1);
  await c.plan("star_chart");
  await study(c, "wind", 3);
  await c.plan("sky_landing");
  await c.plan("glider");
  await c.travel("meadow", 2);
  await c.plan("burrow");
  await meet(c, "hare", "clover");
  await c.act("plant", "pea");
  await c.act("plant", "pea", "second");
  await c.act("upgrade", "lab");
  await study(c, "aurora", 3);
  await c.plan("pick_all");
  await c.plan("vine");
  await c.plan("cloud_roof");
  await c.plan("palette", "northern");
  await c.plan("panorama", "first");
  await c.open();
  await c.capture("sunlit-valley");
  await c.site("castle");
  await c.project("panorama");
  await c.click(c.offer("campaign", "panorama", "second"), "valley-campaign-panorama-second");
  await expect(c.id("kingdom-preview").locator(".town-preview-art [data-panorama=second]")).toBeAttached();
  await c.open();
  await expect(c.id("kingdom-map-castle").locator("[data-panorama=second]")).toBeVisible();
  await c.capture("moonlit-valley");
  await c.plan("picture", "castle");
  await c.plan("picture", "ocean");
  expect(c.state.pictures?.[Math.floor(c.state.turn / 3)]).toEqual({ site: "castle", color: "ocean" });
  await c.plan("bouquet", "luminous");
  await festival(c, "lanterns", "river", "courtyard");
  await festival(c, "parade", "pet", "resident");
}

async function personalize(c: Campaign) {
  for (const site of ["flowers", "banner", "nest", "pond", "bridge", "treehouse", "ranger_lodge", "lab", "workshop",
    "market", "sanctuary", "tower", "castle"] as const) {
    if (!c.state.styles[site]) await c.act("upgrade", site);
    if (site === "lab") await previewLab(c);
    else {
      await c.act("upgrade", site, "third");
      await c.act("shape", site, "second");
    }
    expect(c.state.styles[site]?.level).toBe(3);
  }
  await c.act("buy_bed", "bat");
  for (const toy of ["ball", "kite", "ribbon", "mobile", "enchanted"]) await c.act("buy_toy", "bat", toy);
  await c.act("choose_toy", "bat", "mobile");
  await c.act("companion", "bat");
  for (const plot of ["", "second", "third", "moss"]) await c.act("plant", "berries", plot);
  await c.advance();
  await c.plan("pick_all");
  await c.plan("double_treat");
  await c.act("make_treat", "treat");
  await c.act("feed", "bat", "berries");
  for (let i = 0; i < 3; i++) await c.act("feed", "bat", "treat");
  for (let round = 0; round < 2; round++) {
    for (const plot of ["", "second", "third"]) await c.act("plant", "pumpkin", plot);
    await c.advance(2);
    await c.plan("pick_all");
    for (let i = 0; i < 3; i++) await c.act("feed", "bat", "pumpkin");
  }
  expect(c.state.beds.bat?.growth).toBe(25);
  await c.act("pose", "bat", "second");
  await c.open();
  await c.id("kingdom-dock-companions").click();
  await c.id("kingdom-pet-bat").click();
  await c.click(c.offer("play", "bat"), "valley-play-bat");
  expect(c.state.beds.bat).toMatchObject({ reaction: "played", growth: 25, pose: "second" });
  await expect(c.id("valley-care-bat").locator(".bat-scene")).toHaveAttribute("src", /bat-hang/);
  await c.capture("bat-care");
  await c.click(c.offer("pose", "bat", "first"), "valley-pose-bat-first");
  await expect(c.id("valley-care-bat").locator(".bat-scene")).toHaveAttribute("src", /bat-flying/);
  await c.capture("bat-flight");
  await c.click(c.offer("pose", "bat", "second"), "valley-pose-bat-second");
}

async function finale(c: Campaign) {
  await crossing(c, "railway");
  expect(c.offer("campaign", "crossing", "wildlife").price).toBe(8);
  await c.plan("crossing", "wildlife");
  expect(c.offer("campaign", "crossing", "railway").price).toBe(0);
  await c.plan("crossing", "railway");
  await c.travel("backdrop", 1);
  const beforeTunnel = c.state.balance;
  await c.plan("tunnel", "garden");
  await c.open();
  const gardenTunnel = c.id("kingdom-map-garden").locator('[data-decoration="tunnel"]');
  await expect(gardenTunnel).toBeVisible();
  await c.plan("tunnel", "hollow_oak");
  expect(c.state.balance).toBe(beforeTunnel - 5);
  await c.open();
  await expect(gardenTunnel).toHaveCount(0);
  await c.id("region-forest").click();
  await expect(c.id("kingdom-map-hollow_oak").locator('[data-decoration="tunnel"]')).toBeVisible();
  await expect(c.id("kingdom-map-crossing").locator('[data-decoration="ticket_booth"]')).toBeVisible();
  for (const project of ["sign", "wheel", "lookout", "seat", "gallery", "balcony", "shadow_figures", "cabinet"]) {
    await c.plan(project);
  }
  await festival(c, "theatre", "animal", "shadow", 3);
  await c.plan("table");
  await c.plan("trim");
  await c.act("wish", "model");
  await c.plan("inspect", "castle");
  await c.plan("inspect", "tower");
  await c.plan("lens_frame");
  await c.travel("sample", 1);
  await c.rejected(c.offer("campaign", "diorama"), "item_locked");
  await c.open();
  await c.id("region-forest").click();
  await c.site("hollow_oak");
  const placement = await c.project("model");
  await placement.locator(".campaign-placement > summary").click();
  await placement.getByTestId("campaign-placement-model-hollow_oak").click();
  await expect(placement.getByTestId("campaign-placement-model-hollow_oak")).toHaveAttribute("aria-pressed", "true");
  await c.click(c.offer("campaign", "model", "hollow_oak"), "valley-campaign-model-hollow_oak");
  expect(c.state.wish).toBeNull();
  await c.plan("model", "castle");
  await c.plan("plinth");
  for (const scene of ["puppet_stage", "houseboat", "sky_garden", "village", "reading_room", "organ", "diorama"] as const) {
    await c.plan(scene);
    const balance = c.state.balance;
    await c.plan(scene, "second");
    await c.plan(scene, "first");
    expect(c.state.balance).toBe(balance);
    expect(c.state.completed[scene]).toBe(1);
  }
  await c.open();
  await expect(c.id("kingdom-map-castle").locator(".scene-model")).toBeVisible();
  await expect(c.id("kingdom-map-nest").locator("img").first()).toHaveAttribute("src", /\/point-nest-3/);
  await c.capture("restored-valley");
  await c.id("kingdom-dock-sites").click();
  await expect(c.id("kingdom-panel")).toBeVisible();
  await c.capture("book-cover");
  await c.id("campaign-category-scenes").click();
  await c.id("campaign-goal-diorama").click();
  const diorama = c.id("campaign-book").locator('[data-project="diorama"] [data-id="diorama"]');
  await expect(diorama).toBeVisible();
  await expect(diorama.locator('img[src*="model"]')).toBeVisible();
  await c.capture("book");
  const back = c.id("campaign-book").locator(".campaign-heading > button");
  await back.click();
  await expect(c.id("campaign-goal-diorama")).toBeVisible();
  await back.click();
  await expect(c.id("campaign-category-scenes")).toBeVisible();
  await c.id("kingdom-panel-close").click();
  await c.site("castle");
  const model = await c.project("model");
  await expect(model.locator('[data-id="model"]')).toHaveAttribute("data-choice", "castle");
  await c.capture("castle-model", model.locator('[data-id="model"]'));
  await c.id("kingdom-cancel").click();
  await c.id("region-forest").click();
  await expect(c.id("kingdom-map-hollow_oak").locator(".scene-model")).toHaveCount(0);
  await c.capture("finished-forest");
  await c.site("crossing");
  await c.capture("railway");
}

test("funded maker explores both regions, every study, crop, friend and festival @F-013", async ({ page }, info) => {
  test.setTimeout(360_000);
  const c = await fundedCampaign(page, info, "maker");
  const start = c.state.turn;
  await page.setViewportSize({ width: 390, height: 844 });
  for (const stage of [maker, residents, valley, personalize, finale]) await test.step(stage.name, () => stage(c));
  expect(c.state.turn - start).toBe(80);
  expect(c.state.owned).toHaveLength(20);
  expect(Object.keys(c.state.beds)).toHaveLength(7);
  expect(Object.keys(c.state.discoveries)).toHaveLength(16);
  expect(c.state.harvested).toHaveLength(10);
  expect(c.state.designs).toMatchObject({ crossing: "railway", model: "castle", diorama: "first" });
  await c.finish();
});
