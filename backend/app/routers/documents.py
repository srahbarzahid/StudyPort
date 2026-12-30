from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, UploadFile, status

from app.config import Settings, get_settings
from app.schemas import DocumentUploadResponse
from app.services.chunking import chunk_text
from app.services.pdf import PdfError, extract_pages

router = APIRouter(prefix="/documents", tags=["documents"])

# Every real PDF file starts with these 4 bytes
PDF_SIGNATURE = b"%PDF"


@router.post("", response_model=DocumentUploadResponse)
async def upload_document(
    file: UploadFile,
    settings: Annotated[Settings, Depends(get_settings)],
) -> DocumentUploadResponse:
    # 1. Check the type the browser claims
    if file.content_type != "application/pdf":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Only PDF files are allowed",
        )

    # 2. Read the uploaded bytes
    content = await file.read()

    # 3. Check the size
    max_bytes = settings.max_upload_mb * 1024 * 1024
    if len(content) > max_bytes:
        raise HTTPException(
            status_code=status.HTTP_413_CONTENT_TOO_LARGE,
            detail=f"File too large (max {settings.max_upload_mb} MB)",
        )

    # 4. Quick check: does it start like a PDF?
    if not content.startswith(PDF_SIGNATURE):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="File is not a valid PDF",
        )

    # 5. Real check: can we actually read its pages?
    try:
        pages = extract_pages(content)
    except PdfError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from None

    # 6. Split every page into chunks
    chunk_count = sum(len(chunk_text(page.text)) for page in pages)
    if chunk_count == 0:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No text found in this PDF (it may be a scanned image)",
        )

    # Part 4 will save the file and its chunks here
    return DocumentUploadResponse(
        filename=file.filename or "unknown.pdf",
        size_bytes=len(content),
        page_count=len(pages),
        chunk_count=chunk_count,
        status="processed",
    )
