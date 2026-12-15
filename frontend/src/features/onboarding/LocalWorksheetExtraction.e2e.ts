import { test } from "../../shared/browserProof";
import { reviewLocalWorksheet } from "../../shared/localWorksheetProof";

test("Ollama transcribes the written answer and red cross into parent review @F-027-ollama", async ({ page }, testInfo) => {
  test.setTimeout(300_000);
  const { KNOWDOM_TEST_PARENT_EMAIL: email, KNOWDOM_TEST_PARENT_PASSWORD: password } = process.env;
  if (!email || !password) throw new Error("Missing synthetic parent fixture");
  await page.goto("/?lang=en");
  await page.getByLabel("Email").fill(email);
  await page.getByLabel("Password").fill(password);
  await page.getByRole("button", { name: "Sign in" }).click();
  await page.getByRole("radio", { name: "Cloudwood" }).check();
  await page.getByRole("checkbox").check();
  await page.getByRole("button", { name: "Create profile" }).click();
  await page.getByRole("button", { name: "Worksheets" }).click();
  await reviewLocalWorksheet(page, testInfo);
});
