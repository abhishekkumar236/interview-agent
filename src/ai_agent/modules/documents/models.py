from datetime import datetime
from uuid import UUID

from pgvector.sqlalchemy import Vector
from sqlalchemy import (
    CheckConstraint,
    ForeignKey,
    Index,
    Integer,
    LargeBinary,
    SmallInteger,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy import text as sql_text
from sqlalchemy.orm import Mapped, mapped_column

from ai_agent.db.base import Base

# Fixed by migration 0006. Changing it means a new migration and embedding every chunk again.
EMBEDDING_DIMENSIONS = 768


class Document(Base):
    """
    An uploaded resume or job description. The row is also its own processing job:
    the worker claims rows that are due (see DocumentRepository.claim_next).

    Queries:
    - list a user's documents (each page view): the unique index starts with user_id;
      a user has a handful of documents, so sorting them is cheap.
    - get one by id for its owner (each request): primary key.
    - worker claims the next due job (about once a second per worker):
      partial index ix_documents_due, which only holds unfinished rows.
    """

    __tablename__ = "documents"
    __table_args__ = (
        # The same file uploaded twice as the same kind is one document.
        UniqueConstraint("user_id", "kind", "sha256"),
        CheckConstraint("kind IN ('resume', 'job_description')", name="kind"),
        CheckConstraint(
            "status IN ('pending', 'processing', 'ready', 'failed')", name="status"
        ),
        Index(
            "ix_documents_due",
            "next_attempt_at",
            postgresql_where=sql_text("status IN ('pending', 'processing')"),
        ),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, server_default=func.uuidv7())
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    kind: Mapped[str] = mapped_column(String(20))  # resume | job_description
    title: Mapped[str] = mapped_column(String(200))
    filename: Mapped[str | None] = mapped_column(String(255))  # None for pasted text
    content_type: Mapped[str] = mapped_column(String(100))  # detected from the bytes
    size_bytes: Mapped[int] = mapped_column(Integer)
    sha256: Mapped[bytes] = mapped_column(LargeBinary(32))

    # pending -> processing -> ready | failed (processing can go back to pending to retry)
    status: Mapped[str] = mapped_column(String(20), server_default="pending")
    failure_code: Mapped[str | None] = mapped_column(String(50))  # e.g. no_text_found
    text: Mapped[str | None] = mapped_column(Text)  # the extracted text, once ready
    chunk_count: Mapped[int | None] = mapped_column(Integer)

    # Queue fields. While processing, next_attempt_at is the end of the worker's lease:
    # if the worker dies, the job becomes due again then.
    attempts: Mapped[int] = mapped_column(SmallInteger, server_default="0")
    next_attempt_at: Mapped[datetime] = mapped_column(server_default=func.now())

    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    processed_at: Mapped[datetime | None]

    @property
    def storage_key(self) -> str:
        """Where the original file is kept: documents/<user id>/<document id>"""
        return f"documents/{self.user_id}/{self.id}"


class DocumentChunk(Base):
    """
    A piece of a document's text and its embedding.

    Query: the chunks of one or two documents closest to a question (every search).
    The unique index finds a document's chunks (a resume has ~5-20), then Postgres
    sorts just those by exact distance. No vector index (HNSW): see decision D15.
    """

    __tablename__ = "document_chunks"
    __table_args__ = (UniqueConstraint("document_id", "ordinal"),)

    id: Mapped[UUID] = mapped_column(primary_key=True, server_default=func.uuidv7())
    document_id: Mapped[UUID] = mapped_column(
        ForeignKey("documents.id", ondelete="CASCADE")
    )
    # Position in the document: 0, 1, 2...
    ordinal: Mapped[int] = mapped_column(Integer)
    text: Mapped[str] = mapped_column(Text)
    embedding: Mapped[list[float]] = mapped_column(Vector(EMBEDDING_DIMENSIONS))
