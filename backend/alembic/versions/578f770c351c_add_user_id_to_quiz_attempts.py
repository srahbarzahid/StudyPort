"""add user_id to quiz_attempts

Revision ID: 578f770c351c
Revises: a55e004dc127
Create Date: 2026-12-30 11:28:31.497002

"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "578f770c351c"
down_revision: str | Sequence[str] | None = "a55e004dc127"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

FK_NAME = "fk_quiz_attempts_user_id_users"


def upgrade() -> None:
    """Upgrade schema."""
    # 1. Add the column as nullable first, so existing rows are allowed
    op.add_column("quiz_attempts", sa.Column("user_id", sa.Integer(), nullable=True))

    # 2. Give old attempts (made before accounts existed) to the oldest user
    op.execute(
        "UPDATE quiz_attempts SET user_id = (SELECT min(id) FROM users) "
        "WHERE user_id IS NULL"
    )

    # 3. If there were no users at all, old rows have no owner: remove them
    op.execute("DELETE FROM quiz_attempts WHERE user_id IS NULL")

    # 4. Now every row has an owner, so the column can be required
    op.alter_column("quiz_attempts", "user_id", nullable=False)

    op.create_index(
        op.f("ix_quiz_attempts_user_id"), "quiz_attempts", ["user_id"], unique=False
    )
    op.create_foreign_key(
        FK_NAME,
        "quiz_attempts",
        "users",
        ["user_id"],
        ["id"],
        ondelete="CASCADE",
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_constraint(FK_NAME, "quiz_attempts", type_="foreignkey")
    op.drop_index(op.f("ix_quiz_attempts_user_id"), table_name="quiz_attempts")
    op.drop_column("quiz_attempts", "user_id")
