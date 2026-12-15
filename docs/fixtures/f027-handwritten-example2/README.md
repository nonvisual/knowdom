# Handwritten worksheet benchmark

The maintainer supplied and approved `worksheet.png` for repository use. It was
made from `example2`: a photo of handwritten work on an AI-generated worksheet.
The photo was rotated using its orientation tag, re-encoded without camera or
location metadata, and resized to 1050 × 1400 pixels. Neither the original JPEG
nor the publisher's worksheet from `example1` is included.

`reference.v1.json` pins the photo bytes and records the 16 written answers and
visible crosses in Part 6. GPT-6.2 Sol drafted the reference from the image and
checked it against a close-up. `null` for a mark means no cross beside the answer
line; a cross is recorded even if the arithmetic is correct. The earlier sections,
scratch work, and drawings are visible but are outside the scored region.

With the same [local Ollama setup](../../../README.md#real-local-worksheet-extraction-opt-in),
run from the repository root:

```sh
KNOWDOM_OLLAMA_PORT=11435 uv run --locked knowdom compare-worksheet
```

Set `KNOWDOM_OLLAMA_MODEL` to compare a different installed vision model. The report
includes the model identity, exact answer and mark counts, and each mismatch.
The command exits nonzero for a mismatch or invalid output. It does not run in
CI (local inference is opt-in), and it measures transcription quality without
the app's single-addition upload and review flow.
