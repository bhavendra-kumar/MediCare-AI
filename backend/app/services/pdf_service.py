from io import BytesIO
import fitz

from app.utils.logging_config import get_logger

logger = get_logger("services.pdf")

MAX_PDF_PAGES = 20


def extract_pdf_text(pdf_path: str) -> str:
    """Extract embedded text from a PDF file safely."""
    with fitz.open(pdf_path) as document:
        pages = [page.get_text("text") for page in document[:MAX_PDF_PAGES]]
    return "\n\n".join(p.strip() for p in pages if p and p.strip())


def extract_pdf_text_from_bytes(pdf_bytes: bytes, ocr_fn=None) -> str:
    """
    Extract text from PDF bytes. Falls back to rendering scanned pages as PNG
    and calling ocr_fn(image_bytes, mime_type) when embedded text is missing.
    """
    extracted_pages: list[str] = []
    scanned_indices: list[int] = []

    with fitz.open(stream=BytesIO(pdf_bytes), filetype="pdf") as document:
        total_pages = min(len(document), MAX_PDF_PAGES)
        for idx in range(total_pages):
            page = document[idx]
            text = (page.get_text("text") or "").strip()
            if len(text) >= 25:
                extracted_pages.append(text)
            elif page.get_images(full=True) or page.get_drawings():
                scanned_indices.append(idx)

        if scanned_indices and ocr_fn is not None:
            logger.info("Running OCR on %d scanned PDF page(s)", len(scanned_indices))
            for idx in scanned_indices:
                try:
                    pix = document[idx].get_pixmap(dpi=180)
                    ocr_text = ocr_fn(pix.tobytes("png"), mime_type="image/png")
                    if ocr_text and ocr_text.strip():
                        extracted_pages.append(ocr_text.strip())
                except Exception as exc:
                    logger.warning("Scanned PDF page %d OCR failed: %s", idx + 1, type(exc).__name__)

    return "\n\n".join(extracted_pages).strip()
