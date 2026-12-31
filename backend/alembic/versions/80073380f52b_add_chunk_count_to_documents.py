"""add chunk_count to documents

Revision ID: 80073380f52b
Revises: 1f3df11148f8
Create Date: 2026-12-31 10:40:20.403162

"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "80073380f52b"
down_revision: str | Sequence[str] | None = "1f3df11148f8"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    # 1. Add the column as nullable first, so existing rows are allowed
    op.add_column("documents", sa.Column("chunk_count", sa.Integer(), nullable=True))

    # 2. Fill it in for documents uploaded before this migration
    op.execute(
        "UPDATE documents SET chunk_count = ("
        "SELECT count(*) FROM document_chunks "
        "WHERE document_chunks.document_id = documents.id)"
    )

    # 3. Now every row has a value, so the column can be required
    op.alter_column("documents", "chunk_count", nullable=False)


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column("documents", "chunk_count")
