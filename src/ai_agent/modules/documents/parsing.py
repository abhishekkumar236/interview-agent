import io
import logging
import re
import zipfile
from collections.abc import Callable

import docx
from pypdf import PdfReader

from ai_agent.modules.documents.errors import UnreadableDocumentError

logger = logging.getLogger(__name__)

PDF = "application/pdf"
DOCX = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
TEXT = "text/plain"


class DocumentParser:
    """
    Recognises a file's type from its bytes and takes the plain text out of it.
    Files come from users, so every limit here is also a defence against hostile files.
    """

    # A 5 MB DOCX that unzips to more than this is a "zip bomb", not a resume.
    _MAX_DOCX_UNZIPPED_BYTES = 50 * 1024 * 1024

    def __init__(self, max_pages: int, max_chars: int) -> None:
        self._max_pages = max_pages
        self._max_chars = max_chars

    def content_type(self, data: bytes) -> str | None:
        """
        By the first bytes, never the file name, which anyone can fake.
        b"%PDF-1.7 ..." -> "application/pdf"; a PNG -> None (unsupported)
        """
        if data.startswith(b"%PDF-"):
            return PDF
        if data.startswith(
            b"PK\x03\x04"
        ):  # a ZIP; a .docx is a ZIP with word/document.xml
            return DOCX if self._is_docx(data) else None
        try:
            decoded = data.decode("utf-8-sig")
        except UnicodeDecodeError:
            return None
        return TEXT if "\x00" not in decoded else None

    def extract_text(self, data: bytes, content_type: str) -> str:
        """CPU-heavy for big PDFs: call it in a worker thread. Raises UnreadableDocumentError."""
        readers: dict[str, Callable[[bytes], str]] = {
            PDF: self._pdf_text,
            DOCX: self._docx_text,
            TEXT: lambda raw: raw.decode("utf-8-sig"),
        }
        text = self._normalise(readers[content_type](data))
        if not text:  # e.g. a scanned PDF: pages are images, with no text in them
            raise UnreadableDocumentError("no_text_found")
        if len(text) > self._max_chars:
            raise UnreadableDocumentError("text_too_long")
        return text

    def _pdf_text(self, data: bytes) -> str:
        try:
            reader = PdfReader(io.BytesIO(data))
            # Many "encrypted" PDFs only restrict printing and open with an empty password.
            if reader.is_encrypted and not reader.decrypt(""):
                raise UnreadableDocumentError("encrypted_file")
            if len(reader.pages) > self._max_pages:
                raise UnreadableDocumentError("too_many_pages")
            return "\n\n".join(page.extract_text() or "" for page in reader.pages)
        except UnreadableDocumentError:
            raise
        except Exception as exc:  # pypdf raises many types on broken files
            logger.info("pdf could not be read", extra={"error": type(exc).__name__})
            raise UnreadableDocumentError("corrupt_file") from exc

    def _docx_text(self, data: bytes) -> str:
        try:
            with zipfile.ZipFile(io.BytesIO(data)) as archive:
                unzipped = sum(item.file_size for item in archive.infolist())
            if unzipped > self._MAX_DOCX_UNZIPPED_BYTES:
                raise UnreadableDocumentError("corrupt_file")
            document = docx.Document(io.BytesIO(data))
        except UnreadableDocumentError:
            raise
        except Exception as exc:
            logger.info("docx could not be read", extra={"error": type(exc).__name__})
            raise UnreadableDocumentError("corrupt_file") from exc

        parts = [paragraph.text for paragraph in document.paragraphs]
        for table in document.tables:  # skills and dates are often laid out in tables
            for row in table.rows:
                parts.append(" | ".join(cell.text for cell in row.cells))
        return "\n".join(parts)

    def _is_docx(self, data: bytes) -> bool:
        try:
            with zipfile.ZipFile(io.BytesIO(data)) as archive:
                return "word/document.xml" in archive.namelist()
        except zipfile.BadZipFile:
            return False

    def _normalise(self, text: str) -> str:
        """
        "Asha\\x00 Rao\\r\\n\\r\\n\\r\\n  Sales   lead " -> "Asha Rao\\n\\nSales lead"
        NUL characters are removed because Postgres can't store them in text columns.
        """
        text = text.replace("\x00", "").replace("\r\n", "\n").replace("\r", "\n")
        lines = [re.sub(r"[ \t\f\v]+", " ", line).strip() for line in text.split("\n")]
        return re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip()
