import { expect, test } from "../../shared/browserProof";

test("the restored prior frontend reopens saved progress after downgrade @F-003-rollback", async ({
  page,
}, testInfo) => {
  const { KNOWDOM_TEST_PARENT_EMAIL: email, KNOWDOM_TEST_PARENT_PASSWORD: password } = process.env;
  if (!email || !password) throw new Error("Missing synthetic rollback parent fixture");
  await page.goto("/?lang=de");
  await page.getByLabel("E-Mail").fill(email);
  await page.getByLabel("Passwort").fill(password);
  await page.getByRole("button", { name: "Anmelden", exact: true }).click();
  const progress = page.getByRole("region", { name: /Übungsfortschritt/ });
  const celebration = progress.getByText(/Feiern: 24 Aufgaben/);
  await expect(celebration).toBeVisible();
  const response = page.waitForResponse((result) => result.url().includes("/documents/progress?") && result.ok());
  await page.reload();
  const payload = await (await response).json();
  expect(payload).toMatchObject({ updating: false, observations: expect.any(Array), through_sequence: 2 });
  expect(payload).not.toHaveProperty("advice");
  expect(payload).not.toHaveProperty("through_mission_id");
  expect(payload).not.toHaveProperty("tomorrow");
  await expect(celebration).toBeVisible();
  await expect(page.getByRole("heading", { name: "Letzte Übungseinheit" })).toBeVisible();
  await page.getByRole("button", { name: "Übungsverlauf", exact: true }).click();
  await expect(page.getByRole("region", { name: "Gespeicherte Fortschrittsberichte" })).toHaveCount(0);
  await page.getByRole("button", { name: "Übersicht", exact: true }).click();
  await expect(celebration).toBeVisible();
  await page.screenshot({ path: testInfo.outputPath("dashboard-restored-prior-release.png") });
});
