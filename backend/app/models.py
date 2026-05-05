from enum import Enum
from pydantic import BaseModel


class UserRole(str, Enum):
    admin = "Admin"
    analyst = "Analyst"
    care_manager = "Care Manager"
    executive = "Executive"


class User(BaseModel):
    id: str
    name: str
    email: str
    role: UserRole
    password: str


class Plan(BaseModel):
    """MA Plan Type — one of: MA Part A & B, Part C (MA), Part D (PDP)."""
    id: str
    name: str
    part: str  # "AB", "C", or "D"


class Contract(BaseModel):
    id: str
    contract_id: str   # CMS contract number e.g. H1001
    name: str
    year: int
    plan_type_id: str  # references Plan.id


class Domain(BaseModel):
    id: str
    name: str
    part: str
    weight: float


class Measure(BaseModel):
    id: str
    domain_id: str
    measure_id: str
    name: str
    weight: float
    data_source: str
    is_hedis: bool
    is_display: bool
    is_inverse: bool
    thresholds: dict[int, float]


class Rate(BaseModel):
    id: str
    measure_id: str
    contract_id: str
    year: int
    current_rate: float
    numerator: int
    denominator: int
    historical_rates: list[float]
    gap_count: int


class Provider(BaseModel):
    id: str
    npi: str
    name: str
    specialty: str
    group_name: str
    geography: str
    closure_rate: float
    attributed_members: int


class Member(BaseModel):
    id: str
    member_id: str
    name: str
    age: int
    gender: str
    geography: str
    risk_score: float
    compliance_probability: float
    provider_id: str
    contract_id: str


class Gap(BaseModel):
    id: str
    measure_id: str
    member_id: str
    provider_id: str
    contract_id: str
    status: str
    closure_probability: float
    impact_score: float


class StarRating(BaseModel):
    id: str
    level: str
    entity_id: str
    measure_id: str | None
    year: int
    rating: float
    predicted_rating: float
    gap_to_next: float


class Goal(BaseModel):
    id: str
    measure_id: str
    contract_id: str
    target_rate: float
    target_star: float
    status: str
    year: int


class MeasureCutpoint(BaseModel):
    """CMS star-rating cut points for one measure in one measurement year.

    All values are score percentages (0–100). For inverse measures
    (e.g. Plan All-Cause Readmission) a LOWER rate is better, so star_5
    carries the smallest value and star_1 the largest.
    """
    id: str           # "{measure_id}-{year}"
    measure_id: str   # FK → Measure.id  (lower-case CMS code, e.g. "c14")
    year: int
    star_1: float
    star_2: float
    star_3: float
    star_4: float
    star_5: float
    is_inverse: bool
