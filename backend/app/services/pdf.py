from dataclasses import dataclass
from io import BytesIO

from pypdf import PdfReader
from pypdf.errors import PdfReadError


class PdfError(Exception):
    """The file can't be read as a PDF."""


@dataclass(frozen=True)
class PdfPage:
    number: int  # 1 for the first page, like in a PDF viewer
    text: str


def extract_pages(data: bytes) -> list[PdfPage]:
    """Read a PDF from bytes and return the text of every page."""
    try:
        reader = PdfReader(BytesIO(data))
    except (PdfReadError, ValueError) as exc:
        raise PdfError("File is not a readable PDF") from exc

    if reader.is_encrypted:
        raise PdfError("Password-protected PDFs are not supported")

    try:
        return [
            PdfPage(number=number, text=page.extract_text() or "")
            for number, page in enumerate(reader.pages, start=1)
        ]
    except (PdfReadError, ValueError, KeyError) as exc:
        raise PdfError("File is not a readable PDF") from exc
