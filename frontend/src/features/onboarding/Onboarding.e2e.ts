import { expect, test } from "../../shared/browserProof";
import { proveDailyLesson } from "./dailyLessonProof";

test("a parent consents, creates a profile and returns to the dashboard @F-005", async ({
  page,
}, testInfo) => {
  test.setTimeout(90_000);
  const { KNOWDOM_TEST_PARENT_EMAIL: email, KNOWDOM_TEST_PARENT_PASSWORD: password } = process.env;
  if (!email || !password) throw new Error("Missing synthetic parent fixture");

  await page.goto("/");
  await expect(page.getByRole("heading", { name: "Eltern anmelden" })).toBeVisible();
  await page.screenshot({ path: testInfo.outputPath("onboarding-sign-in.png") });
  await page.getByLabel("E-Mail").fill(email);
  await page.getByLabel("Passwort").fill(password);
  await page.getByRole("button", { name: "Anmelden" }).click();
  await expect(page.getByRole("heading", { name: "Kinderprofil erstellen" })).toBeVisible();
  await expect(page.getByText(/4\. Klasse.*ohne Arbeitsblatt/)).toBeVisible();
  await page.getByRole("radio", { name: "Wolkenwald" }).check();
  const consent = page.getByRole("checkbox");
  await expect(consent).not.toBeChecked();
  await page.getByRole("button", { name: "Profil erstellen" }).click();
  await expect(page.getByRole("heading", { name: "Kinderprofil erstellen" })).toBeVisible();
  await page.screenshot({ path: testInfo.outputPath("onboarding-consent.png") });
  await consent.check();
  await page.getByRole("button", { name: "Profil erstellen" }).click();

  await expect(page.getByRole("heading", { name: "Übersicht" })).toBeVisible();
  await expect(page.getByRole("heading", { name: "Was lernt die Klasse gerade?" })).toBeVisible();
  await expect(page.getByRole("button", { name: "Ein Arbeitsblatt fotografieren" })).toBeVisible();
  await page.getByRole("button", { name: "Knowdom auswählen lassen" }).click();
  await expect(page.getByText(/Wolkenwald/)).toBeVisible();
  await page.reload();
  await expect(page.getByRole("heading", { name: "Übersicht" })).toBeVisible();
  await page.getByRole("button", { name: "Arbeitsblätter" }).click();
  await expect(page.locator("input[type=file]")).toBeVisible();
  await page.screenshot({ path: testInfo.outputPath("onboarding-photo-prompt.png") });
  await page.goto("/?lang=en");
  await page.getByRole("button", { name: "Settings" }).click();
  await expect(page.getByText(/Cloudwood/)).toBeVisible();
  await page.getByRole("button", { name: "Worksheets" }).click();
  await page.setViewportSize({ width: 390, height: 844 });
  const prompt = page.getByRole("heading", { name: "Worksheets" });
  await expect(prompt).toBeInViewport();
  await page.screenshot({ path: testInfo.outputPath("onboarding-mobile.png") });
  await proveDailyLesson(page, testInfo);
});
