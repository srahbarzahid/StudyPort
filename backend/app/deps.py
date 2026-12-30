from typing import Annotated, TypeAlias

from fastapi import Depends
from sqlalchemy.orm import Session

from app.database import get_db

# "A database session, provided by get_db"
DbSession: TypeAlias = Annotated[Session, Depends(get_db)]
