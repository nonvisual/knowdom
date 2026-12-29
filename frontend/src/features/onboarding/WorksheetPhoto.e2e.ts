import { readFile } from "node:fs/promises";
import { crc32 } from "node:zlib";

import { expect, test } from "../../shared/browserProof";

const worksheet = new URL("../../../../docs/fixtures/m1-a4-single-error/worksheet.png", import.meta.url);

function withExif(png: Buffer): Buffer {
  const orientation = Buffer.from("49492a0008000000010012010300010000000100000000000000", "hex");
  const chunk = Buffer.concat([Buffer.alloc(4), Buffer.from("eXIf"), orientation, Buffer.alloc(4)]);
  chunk.writeUInt32BE(orientation.length);
  chunk.writeUInt32BE(crc32(chunk.subarray(4, -4)), chunk.length - 4);
  const afterHeader = 8 + 12 + png.readUInt32BE(8);
  return Buffer.concat([png.subarray(0, afterHeader), chunk, png.subarray(afterHeader)]);
}

function pngChunks(png: Buffer): string[] {
  const names: string[] = [];
  for (let offset = 8; offset < png.length; offset += 12 + png.readUInt32BE(offset)) {
    names.push(png.toString("ascii", offset + 4, offset + 8));
  }
  return names;
}

test("a parent only sends the exact locally approved preview @F-001", async ({ page }, testInfo) => {
  const { KNOWDOM_TEST_PARENT_EMAIL: email, KNOWDOM_TEST_PARENT_PASSWORD: password } = process.env;
  if (!email || !password) throw new Error("Missing synthetic parent fixture");

  await page.goto("/?lang=en");
  await page.getByLabel("Email").fill(email);
  await page.getByLabel("Password").fill(password);
  await page.getByRole("button", { name: "Sign in" }).click();
  await page.getByRole("radio", { name: "Cloudwood" }).check();
  await page.getByRole("checkbox", { name: /I confirm/ }).check();
  await page.getByRole("button", { name: "Accept plan and create profile" }).click();
  await page.getByRole("button", { name: "Worksheets" }).click();

  const choose = page.getByLabel("Take or choose a worksheet photo");
  const preview = page.getByRole("img", { name: "Worksheet photo to approve" });
  const approve = page.getByRole("button", { name: "Approve and upload" });
  const attest = page.getByRole("checkbox", { name: /whole page is visible and legible/ });
  await expect(choose).toBeVisible();
  await expect(page.getByText("Knowdom is choosing from Grade 4 topics.")).toBeVisible();
  const requests: string[] = [];
  page.on("request", (request) => {
    if (/^https?:/.test(request.url())) requests.push(request.url());
  });

  const identifierImage = await page.evaluate(() => {
    const canvas = document.createElement("canvas");
    canvas.width = 500;
    canvas.height = 180;
    const pixels = canvas.getContext("2d");
    if (!pixels) throw new Error("Canvas unavailable");
    pixels.fillStyle = "white";
    pixels.fillRect(0, 0, canvas.width, canvas.height);
    pixels.fillStyle = "black";
    pixels.font = "22px sans-serif";
    pixels.fillText("SYNTHETIC NAME: TEST STUDENT", 15, 50);
    pixels.fillText("12 + 8 = 21", 15, 100);
    return canvas.toDataURL("image/png");
  });
  const unsuitable = {
    name: "synthetic-identifier.png",
    mimeType: "image/png",
    buffer: withExif(Buffer.from(identifierImage.split(",")[1], "base64")),
  };
  await choose.setInputFiles(unsuitable);
  await expect(approve).toBeDisabled();
  await attest.check();
  await expect(approve).toBeEnabled();
  await page.getByRole("button", { name: "Retake photo" }).click();
  await expect(preview).toHaveCount(0);
  expect(requests).toEqual([]);

  await choose.setInputFiles(unsuitable);
  await expect(attest).not.toBeChecked();
  await page.getByRole("button", { name: "Stop without uploading" }).click();
  await expect(page.getByRole("status")).toHaveText("Photo discarded from this device.");
  await expect(preview).toHaveCount(0);
  await page.screenshot({ path: testInfo.outputPath("worksheet-stopped.png") });
  expect(requests).toEqual([]);

  await page.getByRole("button", { name: "Choose a new photo" }).click();
  await choose.setInputFiles({
    name: "broken.png", mimeType: "image/png", buffer: Buffer.from("not an image"),
  });
  await expect(page.getByRole("alert")).toContainText("This photo could not be prepared.");
  await expect(preview).toHaveCount(0);
  expect(requests).toEqual([]);

  const source = withExif(await readFile(worksheet));
  expect(pngChunks(source)).toContain("eXIf");
  await choose.setInputFiles({ name: "worksheet.png", mimeType: "image/png", buffer: source });
  await expect(preview).toBeVisible();
  await preview.evaluate((image: HTMLImageElement) => image.decode());
  await expect(attest).not.toBeChecked();
  await expect(approve).toBeDisabled();
  const previewSource = await preview.getAttribute("src");
  if (!previewSource?.startsWith("data:image/png;base64,")) {
    throw new Error("Expected a locally encoded PNG preview");
  }
  const approvedBytes = Buffer.from(previewSource.split(",")[1], "base64");
  expect(pngChunks(approvedBytes)).not.toContain("eXIf");
  expect(approvedBytes).not.toEqual(source);
  await page.screenshot({ path: testInfo.outputPath("worksheet-preview.png"), fullPage: true });
  await attest.check();
  expect(requests).toEqual([]);

  const upload = page.waitForResponse((response) =>
    response.request().method() === "POST" && response.url().endsWith("/documents"));
  await approve.click();
  const response = await upload;
  expect(response.status()).toBe(202);
  const uploaded = await response.json();
  expect(uploaded).toMatchObject({
    status: "extraction_queued", document_id: expect.any(String), photo_id: expect.any(String),
  });
  expect(response.request().postDataBuffer()).toEqual(approvedBytes);
  expect(response.request().headers()).toMatchObject({
    "content-type": "image/png", "x-photo-attestation": "1",
  });
  await expect(page.getByRole("status")).toHaveText("Photo uploaded and queued for processing.");
  await expect(preview).toHaveCount(0);
  await expect(page.getByRole("progressbar")).toBeVisible();
  await expect(page.getByText(/About \d+ seconds left/)).toBeVisible();
  const statusUrl = new URL(`/api/v1/documents/${uploaded.document_id}`, response.url()).href;
  expect(requests[0]).toBe(response.url());
  expect(requests.length).toBeGreaterThan(1);
  expect(requests.slice(1).every((url) => url === statusUrl)).toBe(true);
  await page.screenshot({ path: testInfo.outputPath("worksheet-queued.png") });
});
