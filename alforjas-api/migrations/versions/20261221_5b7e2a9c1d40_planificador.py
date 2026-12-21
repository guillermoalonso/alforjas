"""planificador de etapas

Revision ID: 5b7e2a9c1d40
Revises: c3a9d1f4e752
Create Date: 2026-12-21

Tabla nueva: no toca nada de lo que ya existe, así que el código anterior sigue funcionando.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "5b7e2a9c1d40"
down_revision: str | Sequence[str] | None = "c3a9d1f4e752"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "plan",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("source_filename", sa.String(length=300), nullable=False),
        sa.Column("points", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("distance_km", sa.Float(), nullable=False),
        sa.Column("elevation_gain_m", sa.Float(), nullable=False),
        sa.Column("cuts", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("start_date", sa.Date(), nullable=True),
        sa.Column("adults", sa.SmallInteger(), nullable=False),
        sa.Column("rooms", sa.SmallInteger(), nullable=False),
        sa.Column("waypoints", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("waypoint_kinds", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("max_distance_m", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("adults BETWEEN 1 AND 30", name=op.f("ck_plan_adults_range")),
        sa.CheckConstraint("rooms BETWEEN 1 AND 30", name=op.f("ck_plan_rooms_range")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_plan")),
    )


def downgrade() -> None:
    op.drop_table("plan")
