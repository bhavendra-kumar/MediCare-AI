from io import BytesIO
from PIL import Image, ImageOps

from app.utils.logging_config import get_logger

logger = get_logger("utils.image")


def optimize_image_bytes_for_ai(
    image_bytes: bytes,
    mime_type: str = "image/jpeg",
    *,
    max_dimension: int = 1600,
    jpeg_quality: int = 85,
) -> tuple[bytes, str]:
    """
    Downscale oversized images and normalize EXIF orientation before Vision/Gemini calls.
    Reduces payload size and latency without sacrificing diagnostic readability.
    """
    if not image_bytes:
        return image_bytes, mime_type

    try:
        with Image.open(BytesIO(image_bytes)) as img:
            img = ImageOps.exif_transpose(img)
            width, height = img.size
            needs_resize = max(width, height) > max_dimension
            is_large_payload = len(image_bytes) > 650_000

            if not needs_resize and not is_large_payload:
                return image_bytes, mime_type

            if needs_resize:
                scale = max_dimension / float(max(width, height))
                new_size = (max(1, int(width * scale)), max(1, int(height * scale)))
                img = img.resize(new_size, Image.Resampling.LANCZOS)

            if img.mode not in ("RGB", "L"):
                img = img.convert("RGB")

            out = BytesIO()
            img.save(out, format="JPEG", quality=jpeg_quality, optimize=True)
            optimized = out.getvalue()
            if len(optimized) < len(image_bytes) or needs_resize:
                return optimized, "image/jpeg"
    except Exception as exc:
        logger.debug("Image optimization skipped: %s", type(exc).__name__)

    return image_bytes, mime_type
