"""initial schema

Revision ID: 0001_initial_schema
Revises:
Create Date: 2026-04-30
"""
from alembic import op
import sqlalchemy as sa

revision = "0001_initial_schema"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table("contracts", sa.Column("id", sa.String(), primary_key=True), sa.Column("contract_id", sa.String(), unique=True), sa.Column("name", sa.String()), sa.Column("year", sa.Integer()))
    op.create_table("domains", sa.Column("id", sa.String(), primary_key=True), sa.Column("name", sa.String()), sa.Column("part", sa.String()), sa.Column("weight", sa.Float()))
    op.create_table("providers", sa.Column("id", sa.String(), primary_key=True), sa.Column("npi", sa.String(), unique=True), sa.Column("name", sa.String()), sa.Column("specialty", sa.String()), sa.Column("group_name", sa.String()), sa.Column("geography", sa.String()), sa.Column("closure_rate", sa.Float()), sa.Column("attributed_members", sa.Integer()))
    op.create_table("plans", sa.Column("id", sa.String(), primary_key=True), sa.Column("contract_id", sa.String(), sa.ForeignKey("contracts.id")), sa.Column("plan_id", sa.String(), unique=True), sa.Column("name", sa.String()), sa.Column("geography", sa.String()), sa.Column("segment", sa.String()))
    op.create_table("measures", sa.Column("id", sa.String(), primary_key=True), sa.Column("domain_id", sa.String(), sa.ForeignKey("domains.id")), sa.Column("measure_id", sa.String(), unique=True), sa.Column("name", sa.String()), sa.Column("weight", sa.Float()), sa.Column("is_hedis", sa.Boolean()), sa.Column("is_display", sa.Boolean()), sa.Column("is_inverse", sa.Boolean()))
    op.create_table("members", sa.Column("id", sa.String(), primary_key=True), sa.Column("member_id", sa.String(), unique=True), sa.Column("name", sa.String()), sa.Column("age", sa.Integer()), sa.Column("gender", sa.String()), sa.Column("geography", sa.String()), sa.Column("risk_score", sa.Float()), sa.Column("compliance_probability", sa.Float()), sa.Column("provider_id", sa.String(), sa.ForeignKey("providers.id")), sa.Column("plan_id", sa.String(), sa.ForeignKey("plans.id")))
    op.create_table("rates", sa.Column("id", sa.String(), primary_key=True), sa.Column("measure_id", sa.String(), sa.ForeignKey("measures.id")), sa.Column("plan_id", sa.String(), sa.ForeignKey("plans.id")), sa.Column("year", sa.Integer()), sa.Column("current_rate", sa.Float()), sa.Column("eoy_predicted_rate", sa.Float()), sa.Column("numerator", sa.Integer()), sa.Column("denominator", sa.Integer()))
    op.create_table("gaps", sa.Column("id", sa.String(), primary_key=True), sa.Column("measure_id", sa.String(), sa.ForeignKey("measures.id")), sa.Column("member_id", sa.String(), sa.ForeignKey("members.id")), sa.Column("provider_id", sa.String(), sa.ForeignKey("providers.id")), sa.Column("plan_id", sa.String(), sa.ForeignKey("plans.id")), sa.Column("status", sa.String()), sa.Column("closure_probability", sa.Float()), sa.Column("impact_score", sa.Float()))
    op.create_table("star_ratings", sa.Column("id", sa.String(), primary_key=True), sa.Column("level", sa.String()), sa.Column("entity_id", sa.String()), sa.Column("measure_id", sa.String(), nullable=True), sa.Column("year", sa.Integer()), sa.Column("rating", sa.Float()), sa.Column("predicted_rating", sa.Float()), sa.Column("gap_to_next", sa.Float()))
    op.create_table("goals", sa.Column("id", sa.String(), primary_key=True), sa.Column("measure_id", sa.String(), sa.ForeignKey("measures.id")), sa.Column("plan_id", sa.String(), sa.ForeignKey("plans.id")), sa.Column("target_rate", sa.Float()), sa.Column("target_star", sa.Float()), sa.Column("status", sa.String()), sa.Column("year", sa.Integer()))


def downgrade() -> None:
    for table in ["goals", "star_ratings", "gaps", "rates", "members", "measures", "plans", "providers", "domains", "contracts"]:
        op.drop_table(table)
