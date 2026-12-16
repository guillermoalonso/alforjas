"""indice de busqueda

Revision ID: 468850ee51f2
Revises: 8801c7438af5
Create Date: 2026-12-16

La tabla nace vacía: con datos anteriores, ejecuta `alforjas reindex` después de migrar.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from pgvector.sqlalchemy import Vector
from sqlalchemy.dialects import postgresql

revision: str = "468850ee51f2"
down_revision: str | Sequence[str] | None = "8801c7438af5"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")
    op.create_table(
        "search_chunk",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("trip_id", sa.Integer(), nullable=False),
        sa.Column("poi_id", sa.Integer(), nullable=True),
        sa.Column("heading", sa.String(length=200), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("keywords", sa.String(length=100), nullable=False),
        sa.Column("embedding", Vector(384), nullable=True),
        sa.Column(
            "tsv",
            postgresql.TSVECTOR(),
            sa.Computed(
                "to_tsvector('spanish', heading || ' ' || keywords || ' ' || content)", persisted=True
            ),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["poi_id"], ["poi.id"], name=op.f("fk_search_chunk_poi_id_poi"), ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["trip_id"], ["trip.id"], name=op.f("fk_search_chunk_trip_id_trip"), ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_search_chunk")),
    )
    op.create_index(op.f("ix_search_chunk_trip_id"), "search_chunk", ["trip_id"])
    op.create_index(op.f("ix_search_chunk_poi_id"), "search_chunk", ["poi_id"])
    op.create_index("ix_search_chunk_tsv", "search_chunk", ["tsv"], postgresql_using="gin")
    op.create_index(
        "ix_search_chunk_embedding",
        "search_chunk",
        ["embedding"],
        postgresql_using="hnsw",
        postgresql_ops={"embedding": "vector_cosine_ops"},
    )


def downgrade() -> None:
    op.drop_table("search_chunk")  # se lleva sus índices; la extensión se queda
