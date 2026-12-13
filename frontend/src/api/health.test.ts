import { describe, expect, it } from "vitest";

import { readHealth } from "./health";

const baseUrl = new URL("https://knowdom.example");

describe("health client", () => {
  it("requests and validates the health payload", async () => {
    const health = await readHealth(baseUrl, async (url) => {
      expect(String(url)).toBe("https://knowdom.example/health");
      return Response.json({ status: "ok" });
    });
    expect(health).toEqual({ status: "ok" });
  });

  it("rejects unexpected data and a failed request", async () => {
    await expect(readHealth(baseUrl, async () => Response.json({ status: "other" }))).rejects.toThrow();
    await expect(readHealth(baseUrl, async () => new Response(null, { status: 503 }))).rejects.toThrow("HTTP 503");
  });
});
