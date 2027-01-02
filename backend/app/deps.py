from functools import lru_cache
from typing import Annotated, TypeAlias

import chromadb
from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.database import get_db
from app.models import UserDB
from app.security import decode_access_token
from app.services.embeddings import get_embedder
from app.services.llm import LLMClient, create_llm_client
from app.services.vector_store import VectorStore, open_collection

# "A database session, provided by get_db"
DbSession: TypeAlias = Annotated[Session, Depends(get_db)]

# "The app settings, provided by get_settings"
SettingsDep: TypeAlias = Annotated[Settings, Depends(get_settings)]

# Reads "Authorization: Bearer <token>" from the request.
# tokenUrl tells /docs where to log in (this makes the Authorize button work).
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/auth/login")


def get_current_user(
    token: Annotated[str, Depends(oauth2_scheme)],
    db: DbSession,
) -> UserDB:
    """Turn the token into the logged-in user, or answer 401."""
    credentials_error = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )

    user_id = decode_access_token(token)
    if user_id is None:
        raise credentials_error  # fake, changed or expired token

    user = db.get(UserDB, user_id)
    if user is None:
        raise credentials_error  # valid token, but the user no longer exists

    return user


# "The logged-in user": add this to any endpoint to protect it
CurrentUser: TypeAlias = Annotated[UserDB, Depends(get_current_user)]


@lru_cache
def get_llm() -> LLMClient:
    """The AI client. Built once on first use, then shared by every request."""
    return create_llm_client(get_settings())


# "The AI client": add this to any endpoint that needs the AI
LLMDep: TypeAlias = Annotated[LLMClient, Depends(get_llm)]


@lru_cache
def get_vector_store() -> VectorStore:
    """ChromaDB, saved in settings.chroma_dir. Opened once, then shared."""
    client = chromadb.PersistentClient(path=str(get_settings().chroma_dir))
    return VectorStore(open_collection(client), get_embedder())


# "The vector store": add this to any endpoint that stores or searches chunks
VectorStoreDep: TypeAlias = Annotated[VectorStore, Depends(get_vector_store)]
