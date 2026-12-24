from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from io import BytesIO
from typing import Any, Callable, Optional

import fitz

from app.config.settings import (
    get_pdf_max_pages,
    get_pdf_ocr_batch_size,
    get_pdf_ocr_dpi,
)
from app.utils.logging_config import get_logger
from app.utils.metrics import track_duration

logger = get_logger("services.pdf")

MAX_PDF_PAGES = 20  # Kept for backwards compatibility; runtime uses get_pdf_max_pages()
_MIN_EMBEDDED_TEXT_CHARS = 25


@dataclass
class PDFExtractionResult:
    """Structured outcome of PDF extraction with explicit page coverage metadata."""

    text: str
    total_pages: int
    processed_pages: list[int] = field(default_factory=list)
    skipped_pages: list[int] = field(default_factory=list)
    empty_pages: list[int] = field(default_factory=list)
    blank_pages: list[int] = field(default_factory=list)
    scanned_empty_pages: list[int] = field(default_factory=list)
    failed_pages: list[int] = field(default_factory=list)
    scanned_pages: list[int] = field(default_factory=list)
    is_truncated: bool = False
    is_scanned_pdf: bool = False

    def to_metadata(self) -> dict[str, Any]:
        is_incomplete = bool(self.skipped_pages or self.failed_pages or self.scanned_empty_pages)
        return {
            "total_pages": self.total_pages,
            "processed_pages": list(self.processed_pages),
            "processed_page_count": len(self.processed_pages),
            "skipped_pages": list(self.skipped_pages),
            "empty_pages": list(self.empty_pages),
            "blank_pages": list(self.blank_pages),
            "scanned_empty_pages": list(self.scanned_empty_pages),
            "failed_pages": list(self.failed_pages),
            "scanned_pages": list(self.scanned_pages),
            "is_truncated": self.is_truncated,
            "is_scanned_pdf": self.is_scanned_pdf,
            "is_incomplete": is_incomplete,
        }


def extract_pdf_text(pdf_path: str, max_pages: Optional[int] = None) -> str:
    """Extract embedded text from a PDF file safely with page boundaries preserved."""
    limit = max_pages if max_pages is not None else get_pdf_max_pages()
    with fitz.open(pdf_path) as document:
        total = len(document)
        pages_to_read = min(total, limit)
        ordered: list[str] = []
        for idx in range(pages_to_read):
            content = (document[idx].get_text("text") or "").strip()
            if not content:
                continue
            if total > 1:
                ordered.append(f"[Page {idx + 1}]\n{content}")
            else:
                ordered.append(content)
    return "\n\n".join(ordered).strip()


def _run_ocr_batch(
    batch: list[tuple[int, bytes]],
    ocr_fn: Callable[..., str],
    page_texts: dict[int, str],
    failed_pages: list[int],
    scanned_empty_pages: list[int],
) -> None:
    if not batch:
        return

    def _ocr_page(item: tuple[int, bytes]) -> tuple[int, str, bool]:
        p_idx, img_bytes = item
        try:
            ocr_text = ocr_fn(img_bytes, mime_type="image/jpeg")
            return p_idx, (ocr_text or "").strip(), False
        except Exception as exc:
            logger.warning("Scanned PDF page %d OCR failed: %s", p_idx + 1, type(exc).__name__)
            return p_idx, "", True

    max_workers = min(3, len(batch))
    if max_workers == 1:
        results = [_ocr_page(batch[0])]
    else:
        with ThreadPoolExecutor(max_workers=max_workers) as pool:
            results = list(pool.map(_ocr_page, batch))

    for p_idx, txt, had_error in results:
        if had_error:
            failed_pages.append(p_idx + 1)
        elif txt:
            page_texts[p_idx] = txt
        else:
            scanned_empty_pages.append(p_idx + 1)


def extract_pdf_with_metadata(
    pdf_bytes: bytes,
    ocr_fn: Optional[Callable[..., str]] = None,
    *,
    max_pages: Optional[int] = None,
) -> PDFExtractionResult:
    """
    Extract text from PDF bytes while tracking exact page coverage, skipped/empty/failed
    pages, and scanned vs text-based PDFs (including mixed PDFs). Distinguishes genuinely
    blank pages from scanned/visual pages where OCR returned no text.
    """
    limit = max_pages if max_pages is not None else get_pdf_max_pages()
    batch_size = get_pdf_ocr_batch_size()
    dpi = get_pdf_ocr_dpi()

    page_texts: dict[int, str] = {}
    blank_pages: list[int] = []
    scanned_empty_pages: list[int] = []
    failed_pages: list[int] = []
    scanned_pages: list[int] = []
    skipped_pages: list[int] = []
    total_pages = 0
    embedded_text_pages = 0
    pending_batch: list[tuple[int, bytes]] = []

    with track_duration("pdf_extract"):
        with fitz.open(stream=BytesIO(pdf_bytes), filetype="pdf") as document:
            total_pages = len(document)
            pages_to_process = min(total_pages, limit)
            if total_pages > pages_to_process:
                skipped_pages = list(range(pages_to_process + 1, total_pages + 1))
                logger.warning(
                    "PDF has %d pages; processing first %d (skipping %d page(s)).",
                    total_pages,
                    pages_to_process,
                    len(skipped_pages),
                )

            for idx in range(pages_to_process):
                try:
                    page = document[idx]
                    text = (page.get_text("text") or "").strip()
                except Exception as exc:
                    logger.warning("PDF page %d text extraction failed: %s", idx + 1, type(exc).__name__)
                    failed_pages.append(idx + 1)
                    continue

                if len(text) >= _MIN_EMBEDDED_TEXT_CHARS:
                    page_texts[idx] = text
                    embedded_text_pages += 1
                    continue

                has_visuals = False
                try:
                    has_visuals = bool(page.get_images(full=True) or page.get_drawings())
                except Exception:
                    has_visuals = False

                if has_visuals and ocr_fn is not None:
                    scanned_pages.append(idx + 1)
                    try:
                        pix = page.get_pixmap(dpi=dpi)
                        img_bytes = pix.tobytes("jpeg")
                        del pix
                        pending_batch.append((idx, img_bytes))
                    except Exception as exc:
                        logger.warning("Scanned PDF page %d render failed: %s", idx + 1, type(exc).__name__)
                        failed_pages.append(idx + 1)
                        continue

                    if len(pending_batch) >= batch_size:
                        logger.info(
                            "Running OCR batch on %d scanned PDF page(s)", len(pending_batch)
                        )
                        _run_ocr_batch(
                            pending_batch, ocr_fn, page_texts, failed_pages, scanned_empty_pages
                        )
                        pending_batch.clear()
                elif text:
                    # Keep short embedded text (e.g., cover or short footnote) rather than losing it
                    page_texts[idx] = text
                    embedded_text_pages += 1
                elif has_visuals:
                    # Visual/scanned page without an OCR function cannot be marked extracted
                    scanned_pages.append(idx + 1)
                    scanned_empty_pages.append(idx + 1)
                else:
                    # Genuinely blank page (no embedded text, no images, no drawings)
                    blank_pages.append(idx + 1)

    if pending_batch and ocr_fn is not None:
        logger.info("Running final OCR batch on %d scanned PDF page(s)", len(pending_batch))
        _run_ocr_batch(pending_batch, ocr_fn, page_texts, failed_pages, scanned_empty_pages)
        pending_batch.clear()

    processed_pages = [idx + 1 for idx in sorted(page_texts.keys())]
    ordered_pages: list[str] = []
    for idx in sorted(page_texts.keys()):
        content = page_texts[idx]
        if not content:
            continue
        if total_pages > 1:
            ordered_pages.append(f"[Page {idx + 1}]\n{content}")
        else:
            ordered_pages.append(content)

    sorted_blank = sorted(set(blank_pages))
    sorted_scanned_empty = sorted(set(scanned_empty_pages))
    sorted_empty = sorted(set(sorted_blank + sorted_scanned_empty))
    is_scanned_pdf = bool(scanned_pages) and embedded_text_pages == 0
    return PDFExtractionResult(
        text="\n\n".join(ordered_pages).strip(),
        total_pages=total_pages,
        processed_pages=processed_pages,
        skipped_pages=skipped_pages,
        empty_pages=sorted_empty,
        blank_pages=sorted_blank,
        scanned_empty_pages=sorted_scanned_empty,
        failed_pages=sorted(set(failed_pages)),
        scanned_pages=sorted(set(scanned_pages)),
        is_truncated=bool(skipped_pages),
        is_scanned_pdf=is_scanned_pdf,
    )


def extract_pdf_text_from_bytes(pdf_bytes: bytes, ocr_fn=None) -> str:
    """
    Backwards-compatible wrapper returning extracted text with page boundaries preserved.
    Use extract_pdf_with_metadata() when page coverage metadata is needed.
    """
    return extract_pdf_with_metadata(pdf_bytes, ocr_fn=ocr_fn).text
