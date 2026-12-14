import { z } from "zod";

import type { paths } from "./generated";
import { request } from "./onboarding";

type Upload = paths["/api/v1/kids/{kid_id}/documents"]["post"];
export type PhotoMediaType = keyof Upload["requestBody"]["content"];

const queued = z.strictObject({
  document_id: z.uuid(),
  photo_id: z.uuid(),
  status: z.literal("extraction_queued"),
});

export async function uploadApprovedPhoto(
  token: string,
  kidId: Upload["parameters"]["path"]["kid_id"],
  approved: { bytes: Blob; mediaType: PhotoMediaType; key: string },
): Promise<Upload["responses"][202]["content"]["application/json"]> {
  const approvalHeaders = {
    "Idempotency-Key": approved.key,
    "X-Photo-Attestation": "1",
  } satisfies Upload["parameters"]["header"];
  return queued.parse(await request(`/api/v1/kids/${encodeURIComponent(kidId)}/documents`, {
    method: "POST",
    redirect: "error",
    headers: {
      ...approvalHeaders,
      Authorization: `Bearer ${token}`,
      "Content-Type": approved.mediaType,
    },
    body: await approved.bytes.arrayBuffer(),
  }));
}
