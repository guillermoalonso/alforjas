"""frase, equipaje y metricas

Revision ID: c3a9d1f4e752
Revises: 468850ee51f2
Create Date: 2026-12-17

Con viajes anteriores, ejecuta `alforjas recompute` después de migrar: sus métricas nacen vacías.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "c3a9d1f4e752"
down_revision: str | Sequence[str] | None = "468850ee51f2"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # El valor por defecto en la BD solo hace falta para las filas que ya existen: luego lo pone la app.
    for table, column in (
        ("trip", sa.Column("quote", sa.String(500), nullable=False, server_default="")),
        ("trip", sa.Column("packing", postgresql.JSONB(), nullable=False, server_default="[]")),
        ("stage", sa.Column("activity", sa.String(50), nullable=False, server_default="")),
    ):
        op.add_column(table, column)
        op.alter_column(table, column.name, server_default=None)
    op.add_column("stage", sa.Column("metrics", postgresql.JSONB(), nullable=True))


def downgrade() -> None:
    op.drop_column("stage", "metrics")
    op.drop_column("stage", "activity")
    op.drop_column("trip", "packing")
    op.drop_column("trip", "quote")
