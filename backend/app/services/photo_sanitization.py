from io import BytesIO

from PIL import Image, ImageOps

MAX_UPLOAD_BYTES = 10 * 1024 * 1024
MAX_PIXELS = 16_000_000
FORMATS = {"image/png": "PNG", "image/webp": "WEBP"}


class UnsafePhoto(ValueError):
    pass


def sanitize_photo(content: bytes, media_type: str) -> bytes:
    image_format = FORMATS.get(media_type)
    if not content or len(content) > MAX_UPLOAD_BYTES or image_format is None:
        raise UnsafePhoto
    try:
        with Image.open(BytesIO(content), formats=[image_format]) as image:
            if image.width * image.height > MAX_PIXELS or getattr(image, "n_frames", 1) != 1:
                raise UnsafePhoto
            image.verify()
        with Image.open(BytesIO(content), formats=[image_format]) as image:
            pixels = ImageOps.exif_transpose(image).convert("RGBA")
            clean = Image.new("RGB", pixels.size, "white")
            clean.paste(pixels, mask=pixels.getchannel("A"))
            output = BytesIO()
            if image_format == "WEBP":
                clean.save(output, format=image_format, lossless=True)
            else:
                clean.save(output, format=image_format)
    except (OSError, ValueError, SyntaxError, Image.DecompressionBombError) as error:
        raise UnsafePhoto from error
    if output.tell() > MAX_UPLOAD_BYTES:
        raise UnsafePhoto
    return output.getvalue()
