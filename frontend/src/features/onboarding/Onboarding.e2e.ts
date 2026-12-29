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
  const consent = page.getByRole("checkbox", { name: /Ich bestätige/ });
  const setupDays = page.getByRole("group", { name: "Verfügbare Übungstage" });
  const accept = page.getByRole("button", { name: "Plan annehmen und Profil erstellen" });
  const preview = page.getByRole("region", { name: "Planvorschau" });
  await expect(setupDays.getByRole("checkbox", { checked: true })).toHaveCount(7);
  await expect(page.getByLabel("Übungsdauer")).toHaveValue("10");
  await expect(page.getByText(/Für den Start empfehlen wir 10 Minuten/)).toBeVisible();
  await expect(preview.getByRole("listitem")).toHaveCount(7);
  await setupDays.getByRole("checkbox", { name: "Sonntag" }).uncheck();
  const budget = page.getByLabel("Verfügbare Zeit pro Übungstag (Minuten)");
  await budget.fill("4");
  await expect(accept).toBeDisabled();
  await expect(page.getByRole("alert")).toContainText("Gib eine ganze Zahl");
  await budget.fill("8");
  await expect(page.getByLabel("Übungsdauer")).toHaveValue("5");
  await expect(page.getByLabel("Übungsdauer").getByRole("option")).toHaveCount(1);
  await expect(preview.getByRole("listitem")).toHaveText([
    "Montag · 5 Minuten", "Dienstag · 5 Minuten", "Mittwoch · 5 Minuten",
    "Donnerstag · 5 Minuten", "Freitag · 5 Minuten", "Samstag · 5 Minuten",
  ]);
  await page.screenshot({ path: testInfo.outputPath("family-plan-setup-de.png"), fullPage: true });
  await expect(consent).not.toBeChecked();
  await accept.click();
  await expect(page.getByRole("heading", { name: "Kinderprofil erstellen" })).toBeVisible();
  await page.screenshot({ path: testInfo.outputPath("onboarding-consent.png") });
  await consent.check();
  await accept.click();

  await expect(page.getByRole("heading", { name: "Übersicht" })).toBeVisible();
  await expect(page.getByRole("heading", { name: "Was lernt die Klasse gerade?" })).toBeVisible();
  await expect(page.getByRole("button", { name: "Ein Arbeitsblatt fotografieren" })).toBeVisible();
  await page.getByRole("button", { name: "Knowdom auswählen lassen" }).click();
  await expect(page.getByText(/Wolkenwald/)).toBeVisible();
  await expect(page.getByLabel("Übungsdauer")).toHaveValue("5");
  await expect(page.getByRole("checkbox", { name: "Sonntag" })).not.toBeChecked();
  await page.screenshot({ path: testInfo.outputPath("daily-routine-parent-de.png") });
  await page.reload();
  await expect(page.getByRole("heading", { name: "Übersicht" })).toBeVisible();
  await page.getByRole("button", { name: "Arbeitsblätter" }).click();
  await expect(page.locator("input[type=file]")).toBeVisible();
  await page.screenshot({ path: testInfo.outputPath("onboarding-photo-prompt.png") });
  await page.goto("/?lang=en");
  await page.getByRole("button", { name: "Settings" }).click();
  await expect(page.getByText(/Cloudwood/)).toBeVisible();
  const routine = page.getByRole("region", { name: "Practice routine" });
  await expect(routine.getByLabel("Practice length")).toHaveValue("5");
  const practiceDays = routine.getByRole("checkbox");
  const save = routine.getByRole("button", { name: "Save practice routine" });
  for (const day of await practiceDays.all()) await day.uncheck();
  await expect(save).toBeDisabled();
  await expect(routine.getByRole("alert")).toHaveText("Choose at least one practice day and a practice length.");
  for (const day of await practiceDays.all()) await day.check();
  await routine.getByLabel("Time available per practice day (minutes)").fill("12");
  await routine.getByLabel("Practice length").selectOption("10");
  await expect(routine.getByRole("region", { name: "Plan preview" }).getByRole("listitem")).toHaveCount(7);
  await save.click();
  await expect(routine.getByRole("status")).toHaveText("Practice routine saved.");
  await page.reload();
  await page.getByRole("button", { name: "Settings" }).click();
  await expect(routine.getByLabel("Practice length")).toHaveValue("10");
  await expect(routine.getByRole("checkbox", { checked: true })).toHaveCount(7);
  await page.screenshot({ path: testInfo.outputPath("daily-routine-parent-en.png") });
  await page.getByRole("button", { name: "Worksheets" }).click();
  await page.setViewportSize({ width: 390, height: 844 });
  const prompt = page.getByRole("heading", { name: "Worksheets" });
  await expect(prompt).toBeInViewport();
  await page.screenshot({ path: testInfo.outputPath("onboarding-mobile.png") });
  await proveDailyLesson(page, testInfo);
});

test("the parent sees and decides on shorter practice after unfinished missions @F-005", async ({
  page,
}, testInfo) => {
  const { KNOWDOM_TEST_PLAN_EMAIL: email, KNOWDOM_TEST_PLAN_PASSWORD: password,
    KNOWDOM_TEST_PLAN_KID: kid } = process.env;
  if (!email || !password || !kid) throw new Error("Missing synthetic family plan history");
  await page.goto("/?lang=en");
  await page.getByLabel("Email").fill(email);
  await page.getByLabel("Password").fill(password);
  await page.getByRole("button", { name: "Sign in" }).click();
  await page.getByRole("button", { name: "Settings" }).click();
  const routine = page.getByRole("region", { name: "Practice routine" });
  await expect(routine.getByText(/Your saved plan is 15 minutes/)).toBeVisible();
  await expect(routine.getByText(/2 of the last 3 main missions on earlier days were not finished/)).toBeVisible();
  await expect(routine.getByLabel("Practice length")).toHaveValue("10");
  await expect(routine.getByRole("region", { name: "Plan preview" }).getByRole("listitem")).toHaveText([
    "Tuesday · 10 minutes", "Thursday · 10 minutes", "Saturday · 10 minutes",
  ]);
  await routine.screenshot({ path: testInfo.outputPath("family-plan-evidence-en.png") });
  await page.getByRole("button", { name: "Deutsch" }).click();
  const german = page.getByRole("region", { name: "Übungsroutine" });
  await expect(german.getByText(/2 der letzten 3 Hauptmissionen an früheren Tagen wurden nicht beendet/)).toBeVisible();
  await expect(german.getByRole("region", { name: "Planvorschau" }).getByRole("listitem")).toHaveText([
    "Dienstag · 10 Minuten", "Donnerstag · 10 Minuten", "Samstag · 10 Minuten",
  ]);
  await german.screenshot({ path: testInfo.outputPath("family-plan-evidence-de.png") });
  await page.reload();
  await page.getByRole("button", { name: "Einstellungen" }).click();
  await expect(german.getByText(/gespeicherter Plan sieht 15 Minuten/)).toBeVisible();
  const path = `**/kids/${kid}/practice-plan`;
  // Simulate one malformed reply without sending a write. The retry uses the real API.
  await page.route(path, async (route) => {
    expect(route.request().method()).toBe("PUT");
    await route.fulfill({ json: null });
  }, { times: 1 });
  const save = german.getByRole("button", { name: "Übungsroutine speichern" });
  await save.click();
  await expect(german.getByRole("alert")).toContainText("konnte nicht gespeichert werden");
  await expect(german.getByText(/gespeicherter Plan sieht 15 Minuten/)).toBeVisible();
  await save.click();
  await expect(german.getByRole("status")).toHaveText("Übungsroutine gespeichert.");
  await expect(german.getByText(/gespeicherter Plan sieht 10 Minuten/)).toBeVisible();
  await expect(german.getByText(/Hauptmissionen an früheren Tagen/)).toHaveCount(0);
  await page.reload();
  await page.getByRole("button", { name: "Einstellungen" }).click();
  await expect(german.getByLabel("Übungsdauer")).toHaveValue("10");
  await expect(german.getByLabel("Verfügbare Zeit pro Übungstag (Minuten)")).toHaveValue("20");
});
