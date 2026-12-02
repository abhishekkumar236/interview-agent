"""vector extension

Revision ID: 0004
Revises: 0003
Create Date: 2026-11-30

pgvector adds the `vector` column type and distance operators (<=> is cosine distance).
Needs a role allowed to create extensions (the Docker image's user is a superuser).
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0004"
down_revision: str | None = "0003"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")


def downgrade() -> None:
    op.execute("DROP EXTENSION IF EXISTS vector")
