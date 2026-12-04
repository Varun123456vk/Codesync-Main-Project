"""Add folder support, parent_dir, file_type, file_size, storage_path, and mime_type to files.

Revision ID: f8a1c3d5e902
Revises: b4d9f1c2e780
Create Date: 2026-12-04 12:02:00.000000
"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa

revision: str = "f8a1c3d5e902"
down_revision: Union[str, None] = "b4d9f1c2e780"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("files", sa.Column("parent_dir", sa.String(length=500), nullable=False, server_default=""))
    op.add_column("files", sa.Column("file_type", sa.String(length=20), nullable=False, server_default="text"))
    op.add_column("files", sa.Column("file_size", sa.Integer(), nullable=False, server_default="0"))
    op.add_column("files", sa.Column("storage_path", sa.String(length=600), nullable=True))
    op.add_column("files", sa.Column("mime_type", sa.String(length=120), nullable=True))
    op.execute(
        """
        UPDATE files
        SET
            parent_dir = CASE
                WHEN position('/' in path) > 0 THEN regexp_replace(path, '/[^/]+$', '')
                ELSE ''
            END,
            file_size = octet_length(coalesce(content, ''))
        """
    )


def downgrade() -> None:
    op.drop_column("files", "mime_type")
    op.drop_column("files", "storage_path")
    op.drop_column("files", "file_size")
    op.drop_column("files", "file_type")
    op.drop_column("files", "parent_dir")
