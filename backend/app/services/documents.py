from app.models import DocumentChunkDB
from app.services.chunking import chunk_text
from app.services.pdf import PdfPage


def build_chunks(pages: list[PdfPage]) -> list[DocumentChunkDB]:
    """Chunk every page, numbering the chunks 0, 1, 2, ... across the document."""
    chunks: list[DocumentChunkDB] = []
    for page in pages:
        for content in chunk_text(page.text):
            chunks.append(
                DocumentChunkDB(
                    chunk_index=len(chunks),
                    page_number=page.number,
                    content=content,
                )
            )
    return chunks


def display_name(filename: str | None) -> str:
    """The uploaded file name without any folders, only for showing to the user."""
    name = (filename or "").replace("\\", "/").rsplit("/", 1)[-1].strip()
    return name[:255] or "document.pdf"
