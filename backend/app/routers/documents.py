from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, UploadFile, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.deps import CurrentUser, DbSession, SettingsDep, VectorStoreDep
from app.models import DocumentChunkDB, DocumentDB, UserDB
from app.schemas import ChunkOut, DocumentOut
from app.services.documents import build_chunks, display_name
from app.services.pdf import PdfError, extract_pages
from app.services.storage import delete_file, new_stored_name, save_file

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


def get_own_document(db: Session, user: UserDB, document_id: int) -> DocumentDB:
    """Load a document that belongs to this user, or answer 404."""
    document = db.scalar(
        select(DocumentDB).where(
            DocumentDB.id == document_id,
            DocumentDB.user_id == user.id,
        )
    )
    if document is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Document not found",
        )
    return document


@router.post("", response_model=DocumentOut, status_code=status.HTTP_201_CREATED)
def upload_document(
    file: UploadFile,
    db: DbSession,
    user: CurrentUser,
    settings: SettingsDep,
    vector_store: VectorStoreDep,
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

    # 6. Save the file under a random name
    stored_name = new_stored_name()
    path = save_file(settings.upload_dir, user.id, stored_name, content)

    document = DocumentDB(
        user_id=user.id,
        filename=display_name(file.filename),
        stored_name=stored_name,
        size_bytes=len(content),
        page_count=len(pages),
        chunk_count=len(chunks),
        chunks=chunks,
    )
    document_id = None
    try:
        db.add(document)  # also adds every chunk (relationship cascade)
        db.flush()  # sends the INSERTs so document.id exists, without committing
        document_id = document.id
        vector_store.add_chunks(user.id, document_id, chunks)
        db.commit()
    except Exception:
        db.rollback()
        path.unlink(missing_ok=True)  # don't leave a file without a database row
        if document_id is not None:
            vector_store.delete_document(document_id)  # nor vectors without one
        raise

    db.refresh(document)
    return document


@router.get("", response_model=list[DocumentOut])
def list_documents(
    db: DbSession,
    user: CurrentUser,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
) -> list[DocumentDB]:
    stmt = (
        select(DocumentDB)
        .where(DocumentDB.user_id == user.id)
        .order_by(DocumentDB.id.desc())
        .limit(limit)
    )
    return list(db.scalars(stmt))


@router.get("/{document_id}", response_model=DocumentOut)
def get_document(document_id: int, db: DbSession, user: CurrentUser) -> DocumentDB:
    return get_own_document(db, user, document_id)


@router.get("/{document_id}/chunks", response_model=list[ChunkOut])
def list_chunks(
    document_id: int,
    db: DbSession,
    user: CurrentUser,
    offset: Annotated[int, Query(ge=0)] = 0,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
) -> list[DocumentChunkDB]:
    document = get_own_document(db, user, document_id)  # 404 if not yours
    stmt = (
        select(DocumentChunkDB)
        .where(DocumentChunkDB.document_id == document.id)
        .order_by(DocumentChunkDB.chunk_index)
        .offset(offset)
        .limit(limit)
    )
    return list(db.scalars(stmt))


@router.delete("/{document_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_document(
    document_id: int,
    db: DbSession,
    user: CurrentUser,
    settings: SettingsDep,
    vector_store: VectorStoreDep,
) -> None:
    document = get_own_document(db, user, document_id)
    stored_name = document.stored_name

    # Database first: if this fails, the file is still there and nothing is lost
    db.delete(document)  # the chunks go too (ON DELETE CASCADE)
    db.commit()

    # Then the file on disk
    delete_file(settings.upload_dir, user.id, stored_name)
    vector_store.delete_document(document_id)
