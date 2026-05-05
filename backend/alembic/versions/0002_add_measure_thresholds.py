"""add thresholds_json and data_source to measures; align weights

Revision ID: 0002_add_measure_thresholds
Revises: 0001_initial_schema
Create Date: 2026-05-05

Changes
-------
* measures.thresholds_json (TEXT NOT NULL) — CMS 2026 star-rating cut points
  per measure, stored as a JSON object keyed by star level 1–5.
* measures.data_source (VARCHAR) — originally missing from the initial DDL
  (present in ORM model and Pydantic schema but omitted from migration 0001).
* measures.weight — back-populated with CMS 2026 values via UPDATE statements
  so the database stays consistent with the in-memory store.

Note: thresholds_json is added with a default of '{}' so the ALTER TABLE is
safe against existing rows; the UPDATE below fills correct values afterwards.
"""
import json

from alembic import op
import sqlalchemy as sa


revision = "0002_add_measure_thresholds"
down_revision = "0001_initial_schema"
branch_labels = None
depends_on = None


# Global star-policy bands.
_NON_INVERSE_THRESHOLDS: dict[int, float] = {1: 1.0, 2: 58.0, 3: 65.0, 4: 75.0, 5: 82.0}
_INVERSE_THRESHOLDS: dict[int, float] = {1: 99.0, 2: 82.0, 3: 75.0, 4: 65.0, 5: 58.0}
_INVERSE_MEASURE_IDS = frozenset({"c18"})
_MEASURE_IDS = [
    "c01", "c02", "c03", "c04", "c05", "c06", "c08", "c09", "c10", "c11", "c12", "c13",
    "c14", "c15", "c16", "c17", "c18", "c19", "c20", "c21", "c22", "c23", "c24", "c25",
    "c26", "c27", "d05", "d06",
]
_THRESHOLDS: dict[str, dict[int, float]] = {
    mid: (_INVERSE_THRESHOLDS.copy() if mid in _INVERSE_MEASURE_IDS else _NON_INVERSE_THRESHOLDS.copy())
    for mid in _MEASURE_IDS
}

# CMS 2026 measure weights — mirrors CMS_MEASURE_WEIGHTS in app/data.py
_WEIGHTS: dict[str, float] = {
    "c01": 3.0, "c02": 3.0, "c03": 1.0, "c04": 3.0, "c05": 3.0,
    "c06": 1.0, "c08": 1.0, "c09": 1.0, "c10": 1.0, "c11": 3.0,
    "c12": 3.0, "c13": 3.0, "c14": 3.0, "c15": 1.0, "c16": 1.0,
    "c17": 1.0, "c18": 3.0, "c19": 3.0, "c20": 1.0, "c21": 1.0,
    "c22": 1.5, "c23": 1.5, "c24": 1.5, "c25": 1.5, "c26": 1.5,
    "c27": 1.5, "d05": 1.5, "d06": 1.5,
}


def upgrade() -> None:
    # 1. Add thresholds_json column (default empty JSON object for safety)
    op.add_column(
        "measures",
        sa.Column("thresholds_json", sa.Text(), nullable=False, server_default="{}"),
    )

    # 2. Add data_source column if absent (omitted from migration 0001)
    op.add_column(
        "measures",
        sa.Column("data_source", sa.String(), nullable=False, server_default="HEDIS"),
    )

    # 3. Backfill thresholds_json and weight for all 28 CMS measures
    conn = op.get_bind()
    for measure_id, thresholds in _THRESHOLDS.items():
        # Store integer keys as strings because JSON object keys must be strings
        json_str = json.dumps({str(k): v for k, v in thresholds.items()})
        weight = _WEIGHTS[measure_id]
        conn.execute(
            sa.text(
                "UPDATE measures SET thresholds_json = :tj, weight = :w WHERE id = :mid"
            ),
            {"tj": json_str, "w": weight, "mid": measure_id},
        )


def downgrade() -> None:
    op.drop_column("measures", "thresholds_json")
    op.drop_column("measures", "data_source")
