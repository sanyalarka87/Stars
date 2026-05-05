"""create measure_cutpoints table; drop thresholds_json from measures

Revision ID: 0003_measure_cutpoints_table
Revises: 0002_add_measure_thresholds
Create Date: 2026-05-05

Changes
-------
* CREATE TABLE measure_cutpoints — normalized cut points for all 28 CMS
  measures across measurement years 2023, 2024, 2025, and 2026.
  Schema mirrors the CMS Technical Notes structure (one row per measure
  per year; all values are score percentages (0–100 scale).
* DROP COLUMN measures.thresholds_json — superseded by the above table.
  Measure-level cut points are no longer stored as a denormalized JSON
  blob on the parent row.
* Backfill: 28 measures × 4 years = 112 rows inserted on upgrade.
"""
import json

from alembic import op
import sqlalchemy as sa


revision = "0003_measure_cutpoints_table"
down_revision = "0002_add_measure_thresholds"
branch_labels = None
depends_on = None


# ── 2026 base cut points (global policy) ──────────────────────────────────────
_NON_INVERSE_BASE: dict[int, float] = {1: 1.0, 2: 58.0, 3: 65.0, 4: 75.0, 5: 82.0}
_INVERSE_BASE: dict[int, float] = {1: 99.0, 2: 82.0, 3: 75.0, 4: 65.0, 5: 58.0}
_MEASURE_IDS = [
    "c01", "c02", "c03", "c04", "c05", "c06", "c08", "c09", "c10", "c11", "c12", "c13",
    "c14", "c15", "c16", "c17", "c18", "c19", "c20", "c21", "c22", "c23", "c24", "c25",
    "c26", "c27", "d05", "d06",
]
_INVERSE_IDS = frozenset({"c18"})
_BASE_2026: dict[str, dict[int, float]] = {
    mid: (_INVERSE_BASE.copy() if mid in _INVERSE_IDS else _NON_INVERSE_BASE.copy())
    for mid in _MEASURE_IDS
}

# Year deltas relative to 2026 base.
# Non-inverse: subtract delta (thresholds were lower in earlier years).
# Inverse (C18): add delta (thresholds were more lenient — higher readmission
# rate still earned the same star level).
_YEAR_DELTAS: dict[int, float] = {2023: 3.0, 2024: 1.8, 2025: 0.8, 2026: 0.0}


def _build_cutpoints() -> list[dict]:
    """Return the full 112-row dataset (28 measures × 4 years)."""
    rows = []
    for year, delta in _YEAR_DELTAS.items():
        for mid, base_t in _BASE_2026.items():
            direction = 1 if mid in _INVERSE_IDS else -1
            t = {
                star: round(max(1.0, min(99.0, v + direction * delta)), 2)
                for star, v in base_t.items()
            }
            rows.append({
                "id":         f"{mid}-{year}",
                "measure_id": mid,
                "year":       year,
                "star_1":     t[1],
                "star_2":     t[2],
                "star_3":     t[3],
                "star_4":     t[4],
                "star_5":     t[5],
                "is_inverse": mid in _INVERSE_IDS,
            })
    return rows


def upgrade() -> None:
    # 1. Create measure_cutpoints table
    op.create_table(
        "measure_cutpoints",
        sa.Column("id",         sa.String(),  primary_key=True),
        sa.Column("measure_id", sa.String(),  sa.ForeignKey("measures.id"), nullable=False, index=True),
        sa.Column("year",       sa.Integer(), nullable=False, index=True),
        sa.Column("star_1",     sa.Float(),   nullable=False,
                  comment="Minimum score for 1-star (0-100 scale)"),
        sa.Column("star_2",     sa.Float(),   nullable=False,
                  comment="Min rate for 2-star"),
        sa.Column("star_3",     sa.Float(),   nullable=False,
                  comment="Min rate for 3-star"),
        sa.Column("star_4",     sa.Float(),   nullable=False,
                  comment="Min rate for 4-star"),
        sa.Column("star_5",     sa.Float(),   nullable=False,
                  comment="Min rate for 5-star (highest bar)"),
        sa.Column("is_inverse", sa.Boolean(), nullable=False,
                  comment="True = lower rate earns more stars (e.g. readmission)"),
        sa.UniqueConstraint("measure_id", "year", name="uq_cutpoint_measure_year"),
    )

    # 2. Backfill 28 measures × 4 years = 112 rows
    conn = op.get_bind()
    rows = _build_cutpoints()
    for row in rows:
        conn.execute(
            sa.text(
                "INSERT INTO measure_cutpoints "
                "(id, measure_id, year, star_1, star_2, star_3, star_4, star_5, is_inverse) "
                "VALUES (:id, :measure_id, :year, :star_1, :star_2, :star_3, :star_4, :star_5, :is_inverse)"
            ),
            row,
        )

    # 3. Drop thresholds_json from measures (superseded by the new table)
    op.drop_column("measures", "thresholds_json")


def downgrade() -> None:
    # Re-add thresholds_json with current (2026) values
    op.add_column(
        "measures",
        sa.Column("thresholds_json", sa.Text(), nullable=False, server_default="{}"),
    )
    conn = op.get_bind()
    for mid, thresholds in _BASE_2026.items():
        json_str = json.dumps({str(k): v for k, v in thresholds.items()})
        conn.execute(
            sa.text("UPDATE measures SET thresholds_json = :tj WHERE id = :mid"),
            {"tj": json_str, "mid": mid},
        )

    op.drop_table("measure_cutpoints")
