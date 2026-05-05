from sqlalchemy import Boolean, Float, ForeignKey, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .database import Base


class PlanORM(Base):
    """MA Plan Type (Part A&B / Part C / Part D)."""
    __tablename__ = "plans"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    name: Mapped[str] = mapped_column(String)
    part: Mapped[str] = mapped_column(String, index=True)  # "AB", "C", "D"
    contracts: Mapped[list["ContractORM"]] = relationship(back_populates="plan_type")


class ContractORM(Base):
    __tablename__ = "contracts"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    contract_id: Mapped[str] = mapped_column(String, unique=True, index=True)
    name: Mapped[str] = mapped_column(String)
    year: Mapped[int] = mapped_column(Integer)
    plan_type_id: Mapped[str] = mapped_column(ForeignKey("plans.id"), index=True)
    plan_type: Mapped[PlanORM] = relationship(back_populates="contracts")


class DomainORM(Base):
    __tablename__ = "domains"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    name: Mapped[str] = mapped_column(String)
    part: Mapped[str] = mapped_column(String)
    weight: Mapped[float] = mapped_column(Float)


class MeasureORM(Base):
    __tablename__ = "measures"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    domain_id: Mapped[str] = mapped_column(ForeignKey("domains.id"), index=True)
    measure_id: Mapped[str] = mapped_column(String, unique=True, index=True)
    name: Mapped[str] = mapped_column(String)
    weight: Mapped[float] = mapped_column(Float)
    data_source: Mapped[str] = mapped_column(String)
    is_hedis: Mapped[bool] = mapped_column(Boolean)
    is_display: Mapped[bool] = mapped_column(Boolean)
    is_inverse: Mapped[bool] = mapped_column(Boolean)
    cutpoints: Mapped[list["MeasureCutpointORM"]] = relationship(back_populates="measure")


class ProviderORM(Base):
    __tablename__ = "providers"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    npi: Mapped[str] = mapped_column(String, unique=True, index=True)
    name: Mapped[str] = mapped_column(String)
    specialty: Mapped[str] = mapped_column(String, index=True)
    group_name: Mapped[str] = mapped_column(String, index=True)
    geography: Mapped[str] = mapped_column(String, index=True)
    closure_rate: Mapped[float] = mapped_column(Float)
    attributed_members: Mapped[int] = mapped_column(Integer)


class MemberORM(Base):
    __tablename__ = "members"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    member_id: Mapped[str] = mapped_column(String, unique=True, index=True)
    name: Mapped[str] = mapped_column(String)
    age: Mapped[int] = mapped_column(Integer)
    gender: Mapped[str] = mapped_column(String)
    geography: Mapped[str] = mapped_column(String, index=True)
    risk_score: Mapped[float] = mapped_column(Float)
    compliance_probability: Mapped[float] = mapped_column(Float)
    provider_id: Mapped[str] = mapped_column(ForeignKey("providers.id"), index=True)
    contract_id: Mapped[str] = mapped_column(ForeignKey("contracts.id"), index=True)


class RateORM(Base):
    __tablename__ = "rates"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    measure_id: Mapped[str] = mapped_column(ForeignKey("measures.id"), index=True)
    contract_id: Mapped[str] = mapped_column(ForeignKey("contracts.id"), index=True)
    year: Mapped[int] = mapped_column(Integer)
    current_rate: Mapped[float] = mapped_column(Float)
    eoy_predicted_rate: Mapped[float] = mapped_column(Float)
    numerator: Mapped[int] = mapped_column(Integer)
    denominator: Mapped[int] = mapped_column(Integer)


class GapORM(Base):
    __tablename__ = "gaps"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    measure_id: Mapped[str] = mapped_column(ForeignKey("measures.id"), index=True)
    member_id: Mapped[str] = mapped_column(ForeignKey("members.id"), index=True)
    provider_id: Mapped[str] = mapped_column(ForeignKey("providers.id"), index=True)
    contract_id: Mapped[str] = mapped_column(ForeignKey("contracts.id"), index=True)
    status: Mapped[str] = mapped_column(String, index=True)
    closure_probability: Mapped[float] = mapped_column(Float)
    impact_score: Mapped[float] = mapped_column(Float)


class StarRatingORM(Base):
    __tablename__ = "star_ratings"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    level: Mapped[str] = mapped_column(String, index=True)
    entity_id: Mapped[str] = mapped_column(String, index=True)
    measure_id: Mapped[str | None] = mapped_column(String, nullable=True, index=True)
    year: Mapped[int] = mapped_column(Integer)
    rating: Mapped[float] = mapped_column(Float)
    predicted_rating: Mapped[float] = mapped_column(Float)
    gap_to_next: Mapped[float] = mapped_column(Float)


class GoalORM(Base):
    __tablename__ = "goals"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    measure_id: Mapped[str] = mapped_column(ForeignKey("measures.id"), index=True)
    contract_id: Mapped[str] = mapped_column(ForeignKey("contracts.id"), index=True)
    target_rate: Mapped[float] = mapped_column(Float)
    target_star: Mapped[float] = mapped_column(Float)
    status: Mapped[str] = mapped_column(String, index=True)
    year: Mapped[int] = mapped_column(Integer)


class MeasureCutpointORM(Base):
    """Normalized CMS star-rating cut points: one row per measure per year."""
    __tablename__ = "measure_cutpoints"
    __table_args__ = (UniqueConstraint("measure_id", "year", name="uq_cutpoint_measure_year"),)

    id: Mapped[str] = mapped_column(String, primary_key=True)          # "{measure_id}-{year}"
    measure_id: Mapped[str] = mapped_column(ForeignKey("measures.id"), index=True)
    year: Mapped[int] = mapped_column(Integer, index=True)
    star_1: Mapped[float] = mapped_column(Float, comment="Minimum score for 1-star (0-100 scale)")
    star_2: Mapped[float] = mapped_column(Float, comment="Min rate for 2-star")
    star_3: Mapped[float] = mapped_column(Float, comment="Min rate for 3-star")
    star_4: Mapped[float] = mapped_column(Float, comment="Min rate for 4-star")
    star_5: Mapped[float] = mapped_column(Float, comment="Min rate for 5-star")
    is_inverse: Mapped[bool] = mapped_column(Boolean, comment="True = lower rate is better")
    measure: Mapped[MeasureORM] = relationship(back_populates="cutpoints")
