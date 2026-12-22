from concurrent.futures import ThreadPoolExecutor
from io import BytesIO
import fitz

from app.utils.logging_config import get_logger
from app.utils.metrics import track_duration

logger = get_logger("services.pdf")

MAX_PDF_PAGES = 20


def extract_pdf_text(pdf_path: str) -> str:
    """Extract embedded text from a PDF file safely."""
    with fitz.open(pdf_path) as document:
        pages = [page.get_text("text") for page in document[:MAX_PDF_PAGES]]
    return "\n\n".join(p.strip() for p in pages if p and p.strip())


def extract_pdf_text_from_bytes(pdf_bytes: bytes, ocr_fn=None) -> str:
    """
    Extract text from PDF bytes. Falls back to rendering scanned pages and
    running ocr_fn(image_bytes, mime_type) concurrently while preserving page order.
    """
    page_texts: dict[int, str] = {}
    scanned_renders: list[tuple[int, bytes]] = []

    with track_duration("ocr"):
        with fitz.open(stream=BytesIO(pdf_bytes), filetype="pdf") as document:
            total_pages = min(len(document), MAX_PDF_PAGES)
            for idx in range(total_pages):
                page = document[idx]
                text = (page.get_text("text") or "").strip()
                if len(text) >= 25:
                    page_texts[idx] = text
                elif (page.get_images(full=True) or page.get_drawings()) and ocr_fn is not None:
                    try:
                        # Render at 160 DPI JPEG for fast OCR without losing medical text clarity
                        pix = document[idx].get_pixmap(dpi=160)
                        scanned_renders.append((idx, pix.tobytes("jpeg")))
                    except Exception as exc:
                        logger.warning("Scanned PDF page %d render failed: %s", idx + 1, type(exc).__name__)

        if scanned_renders and ocr_fn is not None:
            logger.info("Running concurrent OCR on %d scanned PDF page(s)", len(scanned_renders))

            def _ocr_page(item: tuple[int, bytes]) -> tuple[int, str]:
                p_idx, img_bytes = item
                try:
                    ocr_text = ocr_fn(img_bytes, mime_type="image/jpeg")
                    return p_idx, (ocr_text or "").strip()
                except Exception as exc:
                    logger.warning("Scanned PDF page %d OCR failed: %s", p_idx + 1, type(exc).__name__)
                    return p_idx, ""

            max_workers = min(3, len(scanned_renders))
            if max_workers == 1:
                p_idx, txt = _ocr_page(scanned_renders[0])
                if txt:
                    page_texts[p_idx] = txt
            else:
                with ThreadPoolExecutor(max_workers=max_workers) as pool:
                    for p_idx, txt in pool.map(_ocr_page, scanned_renders):
                        if txt:
                            page_texts[p_idx] = txt

    ordered_pages: list[str] = []
    for idx in sorted(page_texts.keys()):
        content = page_texts[idx]
        if not content:
            continue
        if len(page_texts) > 1:
            ordered_pages.append(f"[Page {idx + 1}]\n{content}")
        else:
            ordered_pages.append(content)

    return "\n\n".join(ordered_pages).strip()
