from datetime import datetime
from typing import Any, ClassVar

from sqlalchemy import DateTime, MetaData
from sqlalchemy.orm import DeclarativeBase

# Predictable constraint names, so migrations can refer to them:
# unique email on users -> "uq_users_email"; profiles.user_id -> users.id -> "fk_profiles_user_id_users"
NAMING_CONVENTION = {
    "ix": "ix_%(column_0_label)s",
    "uq": "uq_%(table_name)s_%(column_0_N_name)s",  # every column: uq_documents_user_id_kind_sha256
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}


class Base(DeclarativeBase):
    """Parent of every table class. Each module defines its tables in its own models.py."""

    metadata = MetaData(naming_convention=NAMING_CONVENTION)
    # Every datetime column stores a time zone (timestamptz); we only ever write UTC.
    type_annotation_map: ClassVar[dict[Any, Any]] = {datetime: DateTime(timezone=True)}
