import { writeFile } from "node:fs/promises";

import { test as base } from "@playwright/test";

export { expect } from "@playwright/test";

export const test = base.extend<{ browserProof: void }>({
  browserProof: [async ({ context }, use, testInfo) => {
    const errors: string[] = [];
    context.on("console", (message) => {
      if (message.type() === "error") errors.push(`console.error: ${message.text()}`);
    });
    context.on("weberror", (event) => errors.push(`page error: ${event.error().message}`));

    await use();

    if (errors.length || testInfo.status !== "passed") {
      if (errors.length) {
        await testInfo.attach("browser-errors", {
          body: errors.join("\n"),
          contentType: "text/plain",
        });
      }
      for (const [index, page] of context.pages().entries()) {
        const path = testInfo.outputPath(`dom-${index}.html`);
        await writeFile(path, await page.content(), "utf8");
        await testInfo.attach("DOM snapshot", { path, contentType: "text/html" });
      }
    }
    if (errors.length) throw new Error(`Browser errors detected:\n${errors.join("\n")}`);
  }, { auto: true }],
});
