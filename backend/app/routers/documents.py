from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, UploadFile, status

from app.config import Settings, get_settings
from app.deps import CurrentUser, DbSession
from app.models import DocumentDB
from app.schemas import DocumentOut
from app.services.documents import build_chunks, display_name
from app.services.pdf import PdfError, extract_pages
from app.services.storage import new_stored_name, save_file

router = APIRouter(prefix="/documents", tags=["documents"])

# Every real PDF file starts with these 4 bytes
PDF_SIGNATURE = b"%PDF"

# Read uploads 1 MB at a time
READ_PIECE_BYTES = 1024 * 1024


def read_limited(file: UploadFile, max_bytes: int) -> bytes:
    """Read the upload piece by piece, and stop as soon as it is too big."""
    data = bytearray()
    while piece := file.file.read(READ_PIECE_BYTES):
        data.extend(piece)
        if len(data) > max_bytes:
            raise HTTPException(
                status_code=status.HTTP_413_CONTENT_TOO_LARGE,
                detail=f"File too large (max {max_bytes // (1024 * 1024)} MB)",
            )
    return bytes(data)


@router.post("", response_model=DocumentOut, status_code=status.HTTP_201_CREATED)
def upload_document(
    file: UploadFile,
    db: DbSession,
    user: CurrentUser,
    settings: Annotated[Settings, Depends(get_settings)],
) -> DocumentDB:
    # 1. Check the type the browser claims
    if file.content_type != "application/pdf":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Only PDF files are allowed",
        )

    # 2. Read the bytes, stopping early if the file is too big
    content = read_limited(file, settings.max_upload_mb * 1024 * 1024)

    # 3. Quick check: does it start like a PDF?
    if not content.startswith(PDF_SIGNATURE):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="File is not a valid PDF",
        )

    # 4. Real check: can we read its pages?
    try:
        pages = extract_pages(content)
    except PdfError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from None

    # 5. Split the pages into chunks
    chunks = build_chunks(pages)
    if not chunks:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No text found in this PDF (it may be a scanned image)",
        )

    # 6. Save the file under a random name, then the database rows
    stored_name = new_stored_name()
    path = save_file(settings.upload_dir, user.id, stored_name, content)

    document = DocumentDB(
        user_id=user.id,
        filename=display_name(file.filename),
        stored_name=stored_name,
        size_bytes=len(content),
        page_count=len(pages),
        chunks=chunks,
    )
    try:
        db.add(document)  # also adds every chunk (relationship cascade)
        db.commit()
    except Exception:
        db.rollback()
        path.unlink(missing_ok=True)  # don't leave a file without a database row
        raise

    db.refresh(document)
    return document
