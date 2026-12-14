import { expect, test } from "../../shared/browserProof";

test("a parent consents, creates a profile and returns to the photo prompt @F-005", async ({
  page,
}, testInfo) => {
  const { KNOWDOM_TEST_PARENT_EMAIL: email, KNOWDOM_TEST_PARENT_PASSWORD: password } = process.env;
  if (!email || !password) throw new Error("Missing synthetic parent fixture");

  await page.goto("/");
  await expect(page.getByRole("heading", { name: "Eltern anmelden" })).toBeVisible();
  await page.screenshot({ path: testInfo.outputPath("onboarding-sign-in.png") });
  await page.getByLabel("E-Mail").fill(email);
  await page.getByLabel("Passwort").fill(password);
  await page.getByRole("button", { name: "Anmelden" }).click();
  await expect(page.getByRole("heading", { name: "Kinderprofil erstellen" })).toBeVisible();
  await page.getByRole("radio", { name: "Wolkenwald" }).check();
  const consent = page.getByRole("checkbox");
  await expect(consent).not.toBeChecked();
  await page.getByRole("button", { name: "Profil erstellen" }).click();
  await expect(page.getByRole("heading", { name: "Kinderprofil erstellen" })).toBeVisible();
  await page.screenshot({ path: testInfo.outputPath("onboarding-consent.png") });
  await consent.check();
  await page.getByRole("button", { name: "Profil erstellen" }).click();

  await expect(page.getByRole("heading", { name: "Fotografiere dein erstes Arbeitsblatt" })).toBeVisible();
  await expect(page.getByText("Wolkenwald")).toBeVisible();
  await page.reload();
  await expect(page.getByRole("heading", { name: "Fotografiere dein erstes Arbeitsblatt" })).toBeVisible();
  await expect(page.getByText("Wolkenwald")).toBeVisible();
  await page.screenshot({ path: testInfo.outputPath("onboarding-photo-prompt.png") });
  await page.goto("/?lang=en");
  await expect(page.getByRole("heading", { name: "Take your first schoolwork photo" })).toBeVisible();
  await expect(page.getByText("Cloudwood")).toBeVisible();
  await page.setViewportSize({ width: 390, height: 844 });
  const prompt = page.getByRole("heading", { name: "Take your first schoolwork photo" });
  await expect(prompt).toBeInViewport();
  await page.screenshot({ path: testInfo.outputPath("onboarding-mobile.png") });
});
