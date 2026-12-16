"""Create MATCHLY's initial relational schema.

Revision ID: 20261216_0001
Revises:
"""

from alembic import op

from app.database import models  # noqa: F401
from app.database.session import Base

revision = "20261216_0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    Base.metadata.create_all(bind=op.get_bind(), checkfirst=True)


def downgrade() -> None:
    Base.metadata.drop_all(bind=op.get_bind())
