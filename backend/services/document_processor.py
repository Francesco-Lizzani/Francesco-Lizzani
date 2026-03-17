"""Document processing service for extracting text from multiple formats."""

from __future__ import annotations

import io
import logging
from pathlib import Path

logger = logging.getLogger(__name__)

SUPPORTED_EXTENSIONS = {
    ".pdf", ".doc", ".docx", ".txt", ".rtf",
    ".xls", ".xlsx", ".csv",
    ".jpg", ".jpeg", ".png", ".tiff", ".bmp",
    ".odt", ".ods",
    ".html", ".htm",
    ".md",
    ".eml", ".msg",
}


async def extract_text(file_content: bytes, filename: str) -> str:
    """Extract text from uploaded document based on file extension."""
    ext = Path(filename).suffix.lower()

    try:
        if ext == ".pdf":
            return _extract_pdf(file_content)
        elif ext in (".doc", ".docx"):
            return _extract_docx(file_content)
        elif ext in (".xls", ".xlsx"):
            return _extract_xlsx(file_content)
        elif ext in (".txt", ".md", ".csv", ".rtf", ".html", ".htm"):
            return _extract_text_plain(file_content)
        elif ext in (".jpg", ".jpeg", ".png", ".tiff", ".bmp"):
            return _extract_image_ocr(file_content)
        else:
            return _extract_text_plain(file_content)
    except Exception as e:
        logger.error("Error extracting text from %s: %s", filename, e)
        return f"[Errore nell'estrazione del testo da {filename}: {str(e)}]"


def _extract_pdf(content: bytes) -> str:
    """Extract text from PDF files."""
    try:
        from PyPDF2 import PdfReader
        reader = PdfReader(io.BytesIO(content))
        text_parts = []
        for i, page in enumerate(reader.pages):
            page_text = page.extract_text() or ""
            if page_text.strip():
                text_parts.append(f"--- Pagina {i + 1} ---\n{page_text}")
        if not text_parts:
            return "[PDF senza testo estraibile - potrebbe richiedere OCR]"
        return "\n\n".join(text_parts)
    except ImportError:
        return "[Libreria PyPDF2 non disponibile]"


def _extract_docx(content: bytes) -> str:
    """Extract text from Word documents."""
    try:
        from docx import Document
        doc = Document(io.BytesIO(content))
        paragraphs = [p.text for p in doc.paragraphs if p.text.strip()]
        if not paragraphs:
            return "[Documento Word vuoto]"
        return "\n\n".join(paragraphs)
    except ImportError:
        return "[Libreria python-docx non disponibile]"


def _extract_xlsx(content: bytes) -> str:
    """Extract text from Excel files."""
    try:
        from openpyxl import load_workbook
        wb = load_workbook(io.BytesIO(content), read_only=True, data_only=True)
        text_parts = []
        for sheet_name in wb.sheetnames:
            ws = wb[sheet_name]
            text_parts.append(f"--- Foglio: {sheet_name} ---")
            for row in ws.iter_rows(values_only=True):
                row_text = " | ".join(
                    str(cell) for cell in row if cell is not None
                )
                if row_text.strip():
                    text_parts.append(row_text)
        wb.close()
        return "\n".join(text_parts) if text_parts else "[Foglio Excel vuoto]"
    except ImportError:
        return "[Libreria openpyxl non disponibile]"


def _extract_text_plain(content: bytes) -> str:
    """Extract text from plain text files."""
    for encoding in ("utf-8", "latin-1", "cp1252"):
        try:
            return content.decode(encoding)
        except (UnicodeDecodeError, ValueError):
            continue
    return content.decode("utf-8", errors="replace")


def _extract_image_ocr(content: bytes) -> str:
    """Extract text from images using OCR."""
    try:
        from PIL import Image
        import pytesseract

        image = Image.open(io.BytesIO(content))
        text = pytesseract.image_to_string(image, lang="ita")
        if not text.strip():
            return "[Immagine senza testo riconoscibile tramite OCR]"
        return text
    except ImportError:
        return "[Librerie PIL/pytesseract non disponibili per OCR]"
    except Exception as e:
        return f"[Errore OCR: {str(e)}]"


def get_supported_formats() -> list[str]:
    """Return list of supported file extensions."""
    return sorted(SUPPORTED_EXTENSIONS)
