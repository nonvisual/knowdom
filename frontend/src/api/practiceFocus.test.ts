import { afterEach, expect, test, vi } from "vitest";

import { readPracticeFocus, writePracticeFocus } from "./practiceFocus";
import { readWorksheet } from "./worksheetReview";

const kid = "00000000-0000-4000-8000-000000000001";
const document = "00000000-0000-4000-8000-000000000002";
const path = `/api/v1/kids/${kid}/practice-focus`;
const preview = {
  document_id: document, status: "awaiting_review", photo_status: "awaiting_parent_review",
  elapsed_seconds: 4, estimated_seconds: 40, draft_revision: 3, receipt: null,
  draft: { schema_version: "vision-extraction.v3", coverage: "incomplete", items: [], issues: ["missing_item"] },
  coverage_allows_confirmation: false, usable: [], conflicts: [],
};

afterEach(() => vi.unstubAllGlobals());

test("the parent selects displayed topics by document revision and clears with an empty object", async () => {
  const detected = ["multiplication", "division", "comparison", "hundreds", "thousands", "addition", "subtraction"];
  const chosen = ["division", "comparison", "addition", "subtraction"] as const;
  const fetch = vi.fn()
    .mockResolvedValueOnce(Response.json({ ...preview, topics: detected }))
    .mockResolvedValueOnce(Response.json({ topics: chosen }))
    .mockResolvedValueOnce(Response.json({ topics: chosen }))
    .mockResolvedValueOnce(Response.json({ topics: [] }));
  vi.stubGlobal("fetch", fetch);
  const worksheet = await readWorksheet("parent", document);
  expect(worksheet.topics).toEqual(detected);
  const selection = { document_id: worksheet.document_id, draft_revision: 3, topics: chosen } as const;
  expect(await writePracticeFocus("parent", kid, { ...selection, topics: [...selection.topics] }))
    .toEqual({ topics: chosen });
  const signal = new AbortController().signal;
  expect(await readPracticeFocus("parent", kid, signal)).toEqual({ topics: chosen });
  expect(await writePracticeFocus("parent", kid, null)).toEqual({ topics: [] });
  expect(fetch.mock.calls.slice(1)).toEqual([
    [path, { method: "PUT", cache: "no-store",
      headers: { Authorization: "Bearer parent", "Content-Type": "application/json" },
      body: JSON.stringify(selection) }],
    [path, { cache: "no-store", headers: { Authorization: "Bearer parent" }, signal }],
    [path, { method: "PUT", cache: "no-store",
      headers: { Authorization: "Bearer parent", "Content-Type": "application/json" }, body: "{}" }],
  ]);
});

test("unsupported preview or saved topics are rejected at the API boundary", async () => {
  vi.stubGlobal("fetch", vi.fn()
    .mockResolvedValueOnce(Response.json({ ...preview, topics: ["rounding"] }))
    .mockResolvedValueOnce(Response.json({ topics: ["rounding"] })));
  await expect(readWorksheet("parent", document)).rejects.toThrow();
  await expect(readPracticeFocus("parent", kid)).rejects.toThrow();
});

test("expired worksheet writes and lost parent credentials stay distinguishable", async () => {
  vi.stubGlobal("fetch", vi.fn()
    .mockResolvedValueOnce(Response.json({ code: "photo_expired" }, { status: 410 }))
    .mockResolvedValueOnce(Response.json({ code: "unauthorized" }, { status: 401 })));
  await expect(writePracticeFocus("parent", kid, { document_id: document, draft_revision: 3, topics: ["division"] }))
    .rejects.toMatchObject({ status: 410, code: "photo_expired" });
  await expect(readPracticeFocus("parent", kid)).rejects.toMatchObject({ status: 401 });
});
