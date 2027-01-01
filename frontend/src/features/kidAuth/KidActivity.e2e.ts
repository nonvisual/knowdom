import { randomUUID } from "node:crypto";
import { expect, test } from "../../shared/browserProof";
import { fixtureValley } from "../../shared/fixtures/valley";
import { practiceHome } from "../../shared/practiceSlotsProof";

test("interaction keeps the open valley through the old deadline, then idle locks it @F-010", async ({ page }) => {
  const start = Date.parse("2027-01-01T10:00:00Z");
  const minute = 60_000;
  await page.clock.install({ time: start });
  const session = { status: "unlocked", kid_id: randomUUID(), session_id: randomUUID() };
  const until = (minutes: number) => ({ ...session, expires_at: new Date(start + minutes * minute).toISOString() });
  let reports = 0;
  await page.route("**/api/v1/kid/session", (route) => route.fulfill({ json: until(30) }));
  await page.route("**/api/v1/kid/activity", (route) => {
    expect(route.request().method()).toBe("POST");
    expect(route.request().headers()["x-knowdom-tablet"]).toBe("1");
    expect(route.request().postDataJSON()).toEqual({ session_id: session.session_id });
    reports++;
    return route.fulfill({ json: until(50) });
  });
  await page.route("**/api/v1/kid/practice/home", (route) => route.fulfill({ json: practiceHome() }));
  await page.route("**/api/v1/kid/treasury", (route) => route.fulfill({ json: { balance: 5 } }));
  await page.route("**/api/v1/kid/kingdom/valley", (route) =>
    route.fulfill({ json: { ...fixtureValley(5), introduced: true } }));
  await page.goto("/kid?lang=en");
  const open = page.getByTestId("kingdom-open");
  await expect(open).toBeVisible();
  await page.clock.fastForward(20 * minute);
  expect(reports).toBe(0);
  await open.click();
  const map = page.getByTestId("kingdom-map");
  await expect(map).toBeVisible();
  await expect.poll(() => reports).toBe(1);
  await page.clock.fastForward(29 * minute);
  await expect(map).toBeVisible();
  await page.clock.fastForward(minute + 1000);
  await expect(page.getByRole("heading", { name: "Child sign-in" })).toBeVisible();
  expect(reports).toBe(1);
});
