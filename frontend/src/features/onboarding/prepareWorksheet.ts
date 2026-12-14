import type { PhotoMediaType } from "../../api/photoUpload";

export const worksheetImageTypes = ["image/jpeg", "image/png", "image/webp"];
const maxBytes = 10 * 1024 * 1024;
const maxPixels = 16_000_000;

function encode(canvas: HTMLCanvasElement, type: PhotoMediaType): Promise<Blob | null> {
  return new Promise((resolve) => canvas.toBlob(resolve, type, 0.95));
}

function previewSource(bytes: Blob): Promise<string> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(String(reader.result));
    reader.onerror = () => reject(reader.error);
    reader.readAsDataURL(bytes);
  });
}

export async function prepareWorksheet(file: File) {
  if (!worksheetImageTypes.includes(file.type)) throw new Error("Unsupported worksheet image");

  const bitmap = await createImageBitmap(file);
  const canvas = document.createElement("canvas");
  try {
    if (bitmap.width * bitmap.height > maxPixels) throw new Error("Worksheet image is too large");
    canvas.width = bitmap.width;
    canvas.height = bitmap.height;
    const pixels = canvas.getContext("2d", { alpha: false });
    if (!pixels) throw new Error("Worksheet canvas is unavailable");
    pixels.fillStyle = "white";
    pixels.fillRect(0, 0, canvas.width, canvas.height);
    pixels.drawImage(bitmap, 0, 0);
  } finally {
    bitmap.close();
  }

  let mediaType: PhotoMediaType = "image/png";
  let bytes = await encode(canvas, mediaType);
  if (bytes && bytes.size > maxBytes) {
    mediaType = "image/webp";
    bytes = await encode(canvas, mediaType);
  }
  if (!bytes || bytes.type !== mediaType || bytes.size > maxBytes) {
    throw new Error("Cannot encode a supported worksheet image");
  }
  return { bytes, mediaType, preview: await previewSource(bytes), key: crypto.randomUUID() };
}
