import { randomUUID } from "node:crypto";
import type { Locator, Page, TestInfo } from "@playwright/test";

import type { KidPracticeHome } from "../../api/firstMission";
import type { MissionProgress, NumericAnswer, NumericPrompt, NumericVerdict } from "../../api/numericMission";
import { expect } from "../../shared/browserProof";
import { snapshot, type CampaignId, type Command, type Discovery, type Offer, type Pet, type Valley, type ValleySite } from "../../shared/valleySchema";

const root = "/api/v1/kid";
const valley = "/kingdom/valley";
const fixedDay = { "X-Test-Campaign": "1" };

// Solve the published prompts. There is no endpoint for advancing the turn.
function solve(task: NumericPrompt["parameters"]): NumericAnswer {
  if (task.kind === "compare_natural") return task.left < task.right ? "<" : task.left === task.right ? "=" : ">";
  if (task.kind === "neighbouring_multiples") {
    const { target, step } = task;
    return `${Math.floor((target - 1) / step) * step}|${(Math.floor(target / step) + 1) * step}`;
  }
  const [a, b, left, right] = task.operands;
  if (task.layout === "a3_split_division_v1") {
    return { layout: task.layout, left: String(left / b), right: String(right / b), total: String(a / b) };
  }
  switch (task.operation) {
    case "addition": return String(task.blank_position && task.blank_position !== "result"
      ? b - a : task.operands.reduce((sum, operand) => sum + operand));
    case "subtraction": return String(a - b);
    case "multiplication": return String(a * b);
    case "division": return `${Math.floor(a / b)}R${a % b}`;
  }
}

export async function fundedCampaign(page: Page, info: TestInfo, route: "maker" | "explorer") {
  const fixture = process.env.KNOWDOM_TEST_CAMPAIGN;
  if (!fixture) throw new Error("Missing isolated F-013 campaign tablets");
  const tokens: Record<string, string> = JSON.parse(fixture)[route];
  const cookies = Object.entries(tokens);
  await page.context().addCookies(cookies.map(([name, value]) => ({
    name, value, domain: "127.0.0.1", path: "/", secure: true, httpOnly: true, sameSite: "Strict" as const,
  })));
  await page.setExtraHTTPHeaders(fixedDay);
  await page.emulateMedia({ reducedMotion: "reduce" });
  page.setDefaultTimeout(10_000);
  const headers = { ...fixedDay, Cookie: cookies.map(([name, value]) => `${name}=${value}`).join("; ") };
  async function api<T>(path: string, data?: object, status = 200): Promise<T> {
    const response = data
      ? await page.request.post(root + path, { data, headers: { ...headers, "X-Knowdom-Tablet": "1", "Idempotency-Key": randomUUID() } })
      : await page.request.get(root + path, { headers });
    try {
      if (response.status() !== status) {
        throw new Error(`${path} ${JSON.stringify(data)}: expected ${status}, got ${response.status()} ${await response.text()}`);
      }
      return await response.json();
    } finally {
      await response.dispose();
    }
  }
  async function lesson() {
    const home = await api<KidPracticeHome>("/practice/home");
    const { mission_id } = await api<{ mission_id: string }>("/missions/side", {
      practice_date: home.practice_date, latest_side_mission_id: home.side.latest_mission_id,
      selection: { mode: "mixed", minutes: 5 },
    }, 201);
    const path = `/missions/${mission_id}`;
    let progress = await api<MissionProgress>(`${path}/progress`);
    expect(progress.status).toBe("started");
    while (progress.prompt) {
      const { exercise_id, phase, parameters } = progress.prompt;
      const result = await api<NumericVerdict>(`${path}/exercises/${exercise_id}/attempts`,
        { phase, answer: solve(parameters), active_ms: 2000 }, 201);
      expect(result.verdict).toBe("correct");
      progress = result.progress;
    }
    expect(progress.status).toBe("completed");
    if (!progress.reward) throw new Error("Missing mission receipt");
    return progress.reward;
  }
  const read = async () => snapshot.parse(await api(valley));
  let state = await read();
  expect(state.balance).toBeGreaterThanOrEqual(1600);
  expect(state.owned).toEqual([]);
  expect(state.completed).toEqual({});
  const baseline = state.turn;
  let capped = 0;
  const log: string[] = [];

  function offer(action: Command["action"], target: string, choice = "") {
    const match = state.offers.find(({ command: c }) =>
      c.action === action && c.target === target && c.choice === choice);
    if (!match) throw new Error(`Missing ${action}:${target}:${choice} after ${log.slice(-5).join(", ")}`);
    return match;
  }
  function accepted(item: Offer, updated: Valley) {
    const { action, target, choice } = item.command;
    log.push(`${state.turn - baseline}: ${action}:${target}:${choice} (-${item.price})`);
    expect(updated.turn).toBe(state.turn);
    expect(updated.balance).toBe(state.balance - item.price);
    if (item.turns) {
      expect(updated.forecast).toContainEqual(expect.objectContaining({
        target: action === "outing" ? choice : target, due_turn: state.turn + item.turns,
      }));
    }
    state = updated;
  }
  async function act(action: Command["action"], target: string, choice = "") {
    const item = offer(action, target, choice);
    expect(item.blocked, `${action}:${target}:${choice} on turn ${state.turn}`).toBeNull();
    accepted(item, snapshot.parse(await api(valley, item.command)));
  }
  const plan = (target: string, choice = "") => act("campaign", target, choice);
  async function rejected(item: Offer, reason: string) {
    expect(await api(valley, item.command, 409)).toEqual({ code: reason });
    expect(await read()).toEqual(state);
  }
  async function advance(count = 1) {
    for (let i = 0; i < count; i++) {
      const reward = await lesson();
      const updated = await read();
      expect(updated.turn).toBe(state.turn + 1);
      expect(updated.balance).toBe(state.balance + reward.amount);
      expect(updated.balance).toBe(reward.balance_after);
      if (reward.amount === 0) capped++;
      state = updated;
      const lessonNumber = state.turn - baseline;
      if (route === "maker" && (lessonNumber === 1 || lessonNumber === 25)) {
        await open();
        await capture(`lesson-${lessonNumber}`);
      }
    }
  }
  async function travel(target: CampaignId, turns: number) {
    const previous = state.completed[target] ?? 0;
    await plan(target);
    expect(state.expedition).toEqual({ target, due_turn: state.turn + turns });
    await advance(turns);
    await plan(target, "collect");
    expect(state.completed).toMatchObject({ [target]: previous + 1 });
    expect(state.expedition).toBeNull();
  }
  const id = (name: string) => page.getByTestId(name);
  async function open() {
    await page.goto("/kid?lang=de");
    await id("kingdom-open").click();
    await expect(id("kingdom-map")).toBeVisible();
    await expect(id("kingdom-balance")).toContainText(state.balance.toLocaleString("de"));
  }
  async function site(target: ValleySite) {
    await id(`kingdom-map-${target}`).click();
    await expect(id("kingdom-preview")).toHaveAttribute("data-site", target);
  }
  async function project(target: CampaignId) {
    const preview = id("kingdom-preview");
    const card = preview.locator(`[data-project="${target}"]`);
    if (!await card.count()) await id(`campaign-project-${target}`).click();
    await expect(card).toBeVisible();
    await card.scrollIntoViewIfNeeded();
    return card;
  }
  async function capture(name: string, focus?: Locator) {
    const map = name === "restored-valley" || name === "finished-forest" || name.startsWith("lesson-");
    const phones = map ? [[320, 568], [360, 740], [430, 932]] : [];
    for (const [width, height] of [...phones, [390, 844], [1024, 800]]) {
      await page.setViewportSize({ width, height });
      await page.mouse.move(0, 0);
      if (name === "bat-care" || name === "bat-flight") {
        await expect(page.locator(".bat-scene")).toBeInViewport({ ratio: 1 });
      }
      if (map && width < 500) {
        const controls = page.locator(".kingdom-scene button, .town-regions button, .town-navigation button");
        await expect.poll(() => controls
          .evaluateAll(buttons => buttons.filter(button => {
            const { x, y, width, height } = button.getBoundingClientRect();
            return width < 48 || height < 48 || !button.contains(document.elementFromPoint(x + width / 2, y + height / 2));
          }).map(button => button.getAttribute("data-testid"))),
        { message: `${width}px: every map control needs a 48px target and a tappable center` }).toEqual([]);
      }
      if (name === "theatre-staging") {
        await expect(page.getByTestId("valley-campaign-theatre-collect")).toBeInViewport({ ratio: 1 });
      }
      await page.locator("img:visible").evaluateAll(images =>
        Promise.all(images.map(image => (image as HTMLImageElement).decode())));
      if (focus) {
        await focus.scrollIntoViewIfNeeded();
        await expect(focus).toBeInViewport();
      }
      expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(width);
      const path = info.outputPath(`runner-${route}-${name}-${width}.png`);
      await page.screenshot({ path, animations: "disabled" });
      await info.attach(`${route} ${name} ${width}`, { path, contentType: "image/png" });
    }
  }
  async function click(item: Offer, button: string) {
    const [response] = await Promise.all([
      page.waitForResponse(r => r.url().endsWith(root + valley) && r.request().method() === "POST"),
      id(button).click(),
    ]);
    expect(response.request().postDataJSON()).toEqual(item.command);
    expect(response.status()).toBe(200);
    accepted(item, snapshot.parse(await response.json()));
  }
  async function retryGarden() {
    const item = offer("restore", "garden");
    const garden = id("kingdom-map-garden");
    await site("garden");
    await expect(garden.locator("img").first()).toHaveAttribute("src", /garden-before/);
    await expect(id("kingdom-preview").locator(".town-preview-art img")).toHaveAttribute("src", /garden-before/);
    await capture("inspect-ruin");
    for (const [width, height] of [[1024, 800], [320, 568], [390, 844]]) {
      await page.setViewportSize({ width, height });
      await page.mouse.click(25, 80);
      await expect(id("kingdom-preview")).toHaveCount(0);
      await expect(garden).toHaveAttribute("data-owned", "false");
      expect(await read()).toEqual(state);
      await site("garden");
    }
    let key = "";
    await page.route(`**${root}${valley}`, async route => {
      const response = await route.fetch();
      expect(response.status()).toBe(200);
      expect(route.request().postDataJSON()).toEqual(item.command);
      key = route.request().headers()["idempotency-key"];
      // The write reached PostgreSQL, but its reply was unreadable.
      await route.fulfill({ json: null });
    }, { times: 1 });
    await id("kingdom-confirm").click();
    await expect(id("valley-retry-save")).toBeVisible();
    await page.reload();
    await id("kingdom-open").click();
    const replay = page.waitForRequest(r => r.url().endsWith(root + valley) && r.method() === "POST");
    await click(item, "valley-retry-save");
    expect((await replay).headers()["idempotency-key"]).toBe(key);
    await expect(id("valley-retry-save")).toHaveCount(0);
    await expect(id("kingdom-map-garden")).toHaveAttribute("data-owned", "true");
    expect(await read()).toEqual(state);
  }
  async function panorama() {
    await plan("panorama", "first");
    await open();
    await capture("sunlit-valley");
    const sky = async () => {
      await page.setViewportSize({ width: 390, height: 844 });
      await page.mouse.move(0, 0);
      return page.screenshot({ animations: "disabled", clip: { x: 5, y: 62, width: 380, height: 46 } });
    };
    const sunlight = await sky();
    await site("castle");
    await project("panorama");
    await click(offer("campaign", "panorama", "second"), "valley-campaign-panorama-second");
    await expect(id("kingdom-preview").locator(".town-preview-art [data-panorama=second]")).toBeAttached();
    await open();
    await expect(id("kingdom-map-castle").locator("[data-panorama=second]")).toBeVisible();
    expect((await sky()).equals(sunlight), "The sky above the castle must change after reload").toBe(false);
    await capture("moonlit-valley");
  }
  async function finish() {
    expect(await read()).toEqual(state);
    if (route === "maker") expect(capped).toBeGreaterThan(0);
    await info.attach(`${route} purchases and choices`, {
      body: `${log.join("\n")}\nCompleted missions: ${state.turn - baseline}, including ${capped} without Embers`,
      contentType: "text/plain",
    });
  }
  return { get state() { return state; }, offer, act, plan, rejected, advance, travel, id, open, panorama,
    site, project, capture, click, retryGarden, finish };
}

export type Campaign = Awaited<ReturnType<typeof fundedCampaign>>;
export async function studyWishes(c: Campaign) {
  await checkWish(c, "luminous", "lab");
  await c.act("restore", "lab");
  await c.act("research", "luminous_plants");
  await checkWish(c, "castle", "tower");
  await checkWish(c, "bat", "ranger_lodge");
  await checkWish(c, "luminous", "lab");
  expect(c.state.study?.target).toBe("luminous_plants");
  await c.rejected(c.offer("research", "invention"), "project_busy");
}

export async function checkWish(c: Campaign, wish: CampaignId, site: ValleySite) {
  const { study, crop } = c.state;
  if (wish === "castle") {
    await c.open();
    await c.id("kingdom-dock-sites").click();
    await c.id("campaign-category-places").click();
    await c.id("campaign-plan-place").click();
    await c.id("campaign-goal-castle").click();
    await c.click(c.offer("wish", wish), "valley-wish-castle");
  } else if (wish !== c.state.wish) await c.act("wish", wish);
  expect(c.state.study).toEqual(study);
  expect(c.state.crop).toEqual(crop);
  expect(c.state.next_step?.site).toBe(site);
  await c.open();
  await c.id("kingdom-dock-sites").click();
  const active = c.id("campaign-wish").locator('[aria-current="step"] button');
  await active.click();
  await expect(c.id("kingdom-preview")).toHaveAttribute("data-site", site);
  await c.id("kingdom-cancel").click();
  await expect(c.id("campaign-wish")).toBeVisible();
  if (wish !== "otter") await c.act("wish", "clear");
}

export async function study(c: Campaign, target: Discovery, turns: number) {
  await c.act("research", target);
  expect(c.state.study).toEqual({ target, due_turn: c.state.turn + turns });
  await c.advance(turns);
  expect(c.state.discoveries[target]).toBe(c.state.turn);
}

export async function meet(c: Campaign, pet: Pet, name: string) {
  await c.act("search", pet);
  await c.advance();
  await c.act("collect", pet);
  expect(c.state.encounters).toContain(pet);
  await c.act("welcome", pet, name);
  expect(c.state.beds[pet]?.name).toBe(name);
}

export async function previewNest(c: Campaign) {
  await c.open();
  await c.site("nest");
  await c.id("kingdom-preview").locator("details:has([data-testid=valley-style]) > summary").click();
  await c.id("valley-style").locator("summary").click();
  await c.id("valley-preview-upgrade").click();
  const preview = c.id("valley-style-preview").locator("img");
  await expect(preview).toHaveAttribute("src", /egg-nest-2/);
  const painting = await preview.getAttribute("src");
  await c.click(c.offer("upgrade", "nest"), "valley-upgrade-nest");
  const nest = c.id("kingdom-map-nest").locator("img");
  await expect(nest).toHaveAttribute("src", painting!);
  await c.open();
  await expect(nest).toHaveAttribute("src", painting!);
  await c.act("welcome", "dragon", "spark");
  await c.open();
  await expect(nest).toHaveAttribute("src", /\/nest-2/);
}

export async function previewLab(c: Campaign) {
  await c.open();
  await c.site("lab");
  const choices = c.id("kingdom-preview").locator("details:has(.campaign-upgrade)");
  await choices.locator(":scope > summary").click();
  await c.click(c.offer("shape", "lab", "second"), "valley-shape-lab-second");
  const preview = choices.locator(".campaign-upgrade img").first();
  await expect(preview).toBeVisible();
  await expect(preview).toHaveAttribute("src", /point-lab-3/);
  const painting = await preview.getAttribute("src");
  await c.click(c.offer("upgrade", "lab", "third"), "valley-upgrade-lab-third");
  const lab = c.id("kingdom-map-lab").locator(".kingdom-site-art").first();
  await expect(lab).toHaveAttribute("src", painting!);
  await c.open();
  await expect(lab).toHaveAttribute("src", painting!);
}
