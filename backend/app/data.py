from __future__ import annotations

import random
from functools import lru_cache
from statistics import mean

from .models import Contract, Domain, Gap, Goal, Measure, MeasureCutpoint, Member, Plan, Provider, Rate, User, UserRole


# Tuple: (measure_id, name, domain_id, data_source, is_hedis, is_display, is_inverse)
CMS_MEASURES = [
    ("C01", "Breast Cancer Screening",                                                        "preventive",        "HEDIS",     True,  False, False),
    ("C02", "Colorectal Cancer Screening",                                                    "preventive",        "HEDIS",     True,  False, False),
    ("C03", "Annual Flu Vaccine",                                                             "preventive",        "CAHPS",     False, True,  False),
    ("C04", "Improving or Maintaining Physical Health",                                       "outcomes",          "HOS",       False, True,  False),
    ("C05", "Improving or Maintaining Mental Health",                                         "outcomes",          "HOS",       False, True,  False),
    ("C06", "Monitoring Physical Activity",                                                   "preventive",        "HEDIS-HOS", True,  True,  False),
    ("C08", "Care for Older Adults \u2013 Medication Review",                                 "care_coordination", "HEDIS",     True,  False, False),
    ("C09", "Care for Older Adults \u2013 Pain Assessment",                                   "care_coordination", "HEDIS",     True,  False, False),
    ("C10", "Osteoporosis Management in Women who had a Fracture",                            "chronic",           "HEDIS",     True,  False, False),
    ("C11", "Diabetes Care \u2013 Eye Exam",                                                  "chronic",           "HEDIS",     True,  False, False),
    ("C12", "Diabetes Care \u2013 Blood Sugar Controlled",                                    "chronic",           "HEDIS",     True,  False, False),
    ("C13", "Kidney Health Evaluation for Patients with Diabetes",                            "chronic",           "HEDIS",     True,  False, False),
    ("C14", "Controlling Blood Pressure",                                                     "chronic",           "HEDIS",     True,  False, False),
    ("C15", "Reducing the Risk of Falling",                                                   "outcomes",          "HEDIS-HOS", True,  True,  False),
    ("C16", "Improving Bladder Control",                                                      "outcomes",          "HEDIS-HOS", True,  True,  False),
    ("C17", "Medication Reconciliation Post-Discharge",                                       "care_coordination", "HEDIS",     True,  False, False),
    ("C18", "Plan All-Cause Readmission",                                                     "outcomes",          "HEDIS",     True,  False, True),
    ("C19", "Statin Therapy for Patients with Cardiovascular Disease",                        "chronic",           "HEDIS",     True,  False, False),
    ("C20", "Transitions of Care",                                                            "care_coordination", "HEDIS",     True,  False, False),
    ("C21", "Follow-up after ED Visit for People with Multiple High-Risk Chronic Conditions", "care_coordination", "HEDIS",     True,  False, False),
    ("C22", "Getting Needed Care",                                                            "experience",        "CAHPS",     False, True,  False),
    ("C23", "Getting Appointments and Care Quickly",                                          "experience",        "CAHPS",     False, True,  False),
    ("C24", "Customer Service",                                                               "experience",        "CAHPS",     False, True,  False),
    ("C25", "Rating of Health Care Quality",                                                  "experience",        "CAHPS",     False, True,  False),
    ("C26", "Rating of Health Plan",                                                          "experience",        "CAHPS",     False, True,  False),
    ("C27", "Care Coordination",                                                              "experience",        "CAHPS",     False, True,  False),
    ("D05", "Rating of Drug Plan",                                                            "experience",        "CAHPS",     False, True,  False),
    ("D06", "Getting Needed Prescription Drugs",                                              "experience",        "CAHPS",     False, True,  False),
]

# ── CMS star-rating cut points — normalized, multi-year ──────────────────────
#
# _CMS_BASE_2026 holds the authoritative 2026 cut points used by this app.
# All values are score percentages on a 0–100 scale (not 0–1 proportions).
#
# For non-inverse measures: rate >= cutoff[n] → at least n stars.
# For C18 (inverse — lower readmission is better): rate <= cutoff[n] → ≥ n stars,
# so star_5 holds the smallest value.
#
# CMS recalculates cut points each year using a clustering algorithm on actual
# plan performance.  _apply_year_delta() models that drift: going back in time
# thresholds were slightly lower (non-inverse) / higher (inverse), reflecting
# a period when the national average was not yet as high.
#
# Year deltas (absolute score-point shift from 2026 base):
#   2023 → 3.0   2024 → 1.8   2025 → 0.8   2026 → 0.0
#
# Requested global star bands:
# - 1 star: score < 58
# - 2 star: 58 to <65
# - 3 star: 65 to <75
# - 4 star: 75 to <=82
# - 5 star: > 82
#
# Runtime classifier uses ">= threshold" checks for non-inverse and "<= threshold"
# for inverse measures. We therefore store lower bounds for non-inverse and
# mirrored upper bounds for inverse (C18) so banding is applied consistently.
_BASE_NON_INVERSE_BANDS: dict[int, float] = {1: 1.0, 2: 58.0, 3: 65.0, 4: 75.0, 5: 82.0}
_BASE_INVERSE_BANDS: dict[int, float] = {1: 99.0, 2: 82.0, 3: 75.0, 4: 65.0, 5: 58.0}

_CMS_BASE_2026: dict[str, dict[int, float]] = {
    code.lower(): (_BASE_INVERSE_BANDS.copy() if is_inverse else _BASE_NON_INVERSE_BANDS.copy())
    for code, _name, _domain_id, _data_source, _is_hedis, _is_display, is_inverse in CMS_MEASURES
}

# C18 is the only inverse measure; its thresholds drift in the opposite direction.
_INVERSE_MEASURE_IDS: frozenset[str] = frozenset({"c18"})


def _apply_year_delta(base: dict[str, dict[int, float]], delta: float) -> dict[str, dict[int, float]]:
    """Shift every cut point by ±delta to model historical CMS clustering drift.

    Non-inverse measures: subtract delta (thresholds were lower / easier in
    earlier years as national performance was not yet as high).
    Inverse measure C18: add delta (thresholds were slightly more lenient, i.e.
    a higher readmission rate still earned the same star level).
    Values are clamped to [1.0, 99.0].
    """
    result: dict[str, dict[int, float]] = {}
    for mid, thresholds in base.items():
        direction = 1 if mid in _INVERSE_MEASURE_IDS else -1
        result[mid] = {
            star: round(max(1.0, min(99.0, v + direction * delta)), 2)
            for star, v in thresholds.items()
        }
    return result


# Multi-year CMS cut points (2023–2026).
# 2026 values are the authoritative base; prior years are generated by the
# clustering-drift helper above.
CMS_CUTPOINTS: dict[int, dict[str, dict[int, float]]] = {
    2023: _apply_year_delta(_CMS_BASE_2026, 3.0),
    2024: _apply_year_delta(_CMS_BASE_2026, 1.8),
    2025: _apply_year_delta(_CMS_BASE_2026, 0.8),
    2026: _CMS_BASE_2026,
}

# Convenience alias used by services.py (current analysis year = 2026)
CMS_THRESHOLDS = CMS_CUTPOINTS[2026]

# ── Seeding rate ranges (min, max) per measure ────────────────────────────────
# Keep generated rates near policy bands so all star levels can appear.
CMS_RATE_RANGES: dict[str, tuple[float, float]] = {
    code.lower(): ((52.0, 90.0) if is_inverse else (50.0, 90.0))
    for code, _name, _domain_id, _data_source, _is_hedis, _is_display, is_inverse in CMS_MEASURES
}

# ── CMS 2026 measure weights ──────────────────────────────────────────────────
# Triple-weighted (3.0): high-impact clinical + safety measures per CMS policy.
# Double-weighted (1.5): CAHPS member-experience composites.
# Standard    (1.0): administrative and access measures.
CMS_MEASURE_WEIGHTS: dict[str, float] = {
    "c01": 3.0,  # Breast Cancer Screening           — triple-weighted prevention
    "c02": 3.0,  # Colorectal Cancer Screening        — triple-weighted prevention
    "c03": 1.0,  # Annual Flu Vaccine
    "c04": 3.0,  # Improving Physical Health          — triple-weighted outcomes
    "c05": 3.0,  # Improving Mental Health            — triple-weighted outcomes
    "c06": 1.0,  # Monitoring Physical Activity
    "c08": 1.0,  # COA – Medication Review
    "c09": 1.0,  # COA – Pain Assessment
    "c10": 1.0,  # Osteoporosis Management
    "c11": 3.0,  # Diabetes – Eye Exam                — triple-weighted diabetes
    "c12": 3.0,  # Diabetes – Blood Sugar             — triple-weighted diabetes
    "c13": 3.0,  # Kidney Health Evaluation           — triple-weighted diabetes
    "c14": 3.0,  # Controlling Blood Pressure         — triple-weighted
    "c15": 1.0,  # Reducing Risk of Falling
    "c16": 1.0,  # Improving Bladder Control
    "c17": 1.0,  # Medication Reconciliation
    "c18": 3.0,  # Plan All-Cause Readmission         — triple-weighted safety
    "c19": 3.0,  # Statin Therapy – CVD               — triple-weighted
    "c20": 1.0,  # Transitions of Care
    "c21": 1.0,  # Follow-up after ED Visit
    "c22": 1.5,  # Getting Needed Care                — CAHPS double-weighted
    "c23": 1.5,  # Getting Appointments Quickly       — CAHPS double-weighted
    "c24": 1.5,  # Customer Service                   — CAHPS double-weighted
    "c25": 1.5,  # Rating of Health Care Quality      — CAHPS double-weighted
    "c26": 1.5,  # Rating of Health Plan              — CAHPS double-weighted
    "c27": 1.5,  # Care Coordination (CAHPS)          — CAHPS double-weighted
    "d05": 1.5,  # Rating of Drug Plan                — CAHPS double-weighted
    "d06": 1.5,  # Getting Needed Prescription Drugs  — CAHPS double-weighted
}

# Measures that apply to each plan type
# Part A&B and Part C contracts → all C-series measures
# Part D contracts → D-series measures only
C_SERIES_IDS = {code.lower() for code, *_ in CMS_MEASURES if not code.startswith("D")}
D_SERIES_IDS = {code.lower() for code, *_ in CMS_MEASURES if code.startswith("D")}

PLAN_TYPE_MEASURE_IDS: dict[str, set[str]] = {
    "plan-partab": C_SERIES_IDS,
    "plan-partc":  C_SERIES_IDS,
    "plan-partd":  D_SERIES_IDS,
}


@lru_cache(maxsize=1)
def get_store() -> dict[str, list]:
    random.seed(42)

    # ── Plan types ──────────────────────────────────────────────────────────
    plan_types = [
        Plan(id="plan-partab", name="MA Part A & B",                 part="AB"),
        Plan(id="plan-partc",  name="Part C \u2013 Medicare Advantage", part="C"),
        Plan(id="plan-partd",  name="Part D \u2013 Prescription Drug",  part="D"),
    ]

    # ── Contracts (5 under one health plan organisation) ────────────────────
    contracts = [
        Contract(id="contract-h1001", contract_id="H1001", name="Northeast Medicare Advantage",  year=2026, plan_type_id="plan-partc"),
        Contract(id="contract-h1002", contract_id="H1002", name="Midwest Medicare Advantage",    year=2026, plan_type_id="plan-partab"),
        Contract(id="contract-h1003", contract_id="H1003", name="Southern Medicare Advantage",   year=2026, plan_type_id="plan-partab"),
        Contract(id="contract-h1004", contract_id="H1004", name="National Drug Benefit Plan",    year=2026, plan_type_id="plan-partd"),
        Contract(id="contract-h1005", contract_id="H1005", name="Western Medicare Advantage",    year=2026, plan_type_id="plan-partc"),
    ]

    # ── Domains ─────────────────────────────────────────────────────────────
    domains = [
        Domain(id="preventive",        name="Preventive Care",       part="C", weight=1.0),
        Domain(id="chronic",           name="Chronic Conditions",    part="C", weight=3.0),
        Domain(id="care_coordination", name="Care Coordination",     part="C", weight=2.0),
        Domain(id="outcomes",          name="Outcomes",              part="C", weight=3.0),
        Domain(id="experience",        name="Member Experience",     part="C", weight=2.0),
    ]

    # ── Measures ─────────────────────────────────────────────────────────────
    measures = [
        Measure(
            id=code.lower(),
            domain_id=domain_id,
            measure_id=code,
            name=name,
            weight=CMS_MEASURE_WEIGHTS[code.lower()],
            data_source=data_source,
            is_hedis=is_hedis,
            is_display=is_display,
            is_inverse=is_inverse,
            # Runtime thresholds always come from the current-year (2026) cut points.
            # Historical years are stored in the measure_cutpoints collection below.
            thresholds=CMS_CUTPOINTS[2026][code.lower()],
        )
        for code, name, domain_id, data_source, is_hedis, is_display, is_inverse in CMS_MEASURES
    ]
    measure_by_id = {m.id: m for m in measures}

    # ── Measure cutpoints (2023–2026, one row per measure per year) ───────────
    cutpoints: list[MeasureCutpoint] = []
    for year, year_data in CMS_CUTPOINTS.items():
        for code, *rest in CMS_MEASURES:
            is_inv = rest[-1]   # last element of CMS_MEASURES tuple is is_inverse
            mid = code.lower()
            t = year_data[mid]
            cutpoints.append(
                MeasureCutpoint(
                    id=f"{mid}-{year}",
                    measure_id=mid,
                    year=year,
                    star_1=t[1],
                    star_2=t[2],
                    star_3=t[3],
                    star_4=t[4],
                    star_5=t[5],
                    is_inverse=is_inv,
                )
            )

    # ── Providers ────────────────────────────────────────────────────────────
    specialties = ["Primary Care", "Cardiology", "Endocrinology", "Oncology", "Pharmacy"]
    geographies = ["Northeast", "Midwest", "South", "West"]
    providers = [
        Provider(
            id=f"provider-{i}",
            npi=f"190000{i:05}",
            name=f"Dr. Provider {i}",
            specialty=specialties[i % len(specialties)],
            group_name=f"Care Group {(i % 8) + 1}",
            geography=geographies[i % len(geographies)],
            closure_rate=round(random.uniform(0.48, 0.92), 3),
            attributed_members=random.randint(120, 900),
        )
        for i in range(1, 501)
    ]

    # ── Members (50 K, distributed across 5 contracts) ────────────────────
    members = [
        Member(
            id=f"member-{i}",
            member_id=f"M{i:06}",
            name=f"Member {i}",
            age=random.randint(45, 89),
            gender=random.choice(["Female", "Male", "Other"]),
            geography=geographies[i % len(geographies)],
            risk_score=round(random.uniform(0.1, 0.98), 3),
            compliance_probability=round(random.uniform(0.25, 0.95), 3),
            provider_id=providers[i % len(providers)].id,
            contract_id=contracts[i % len(contracts)].id,
        )
        for i in range(1, 50001)
    ]

    # ── Rates (contract × applicable measures) ───────────────────────────
    # Baselines are drawn from per-measure realistic ranges so that
    # simulated star distributions reflect national MA plan performance.
    rates: list[Rate] = []
    for contract in contracts:
        eligible_ids = PLAN_TYPE_MEASURE_IDS[contract.plan_type_id]
        for measure in measures:
            if measure.id not in eligible_ids:
                continue
            rate_min, rate_max = CMS_RATE_RANGES[measure.id]
            baseline = random.uniform(rate_min, rate_max)
            denominator = random.randint(900, 5200)
            numerator = round((baseline / 100.0) * denominator)
            current_rate = round((numerator / max(denominator, 1)) * 100.0, 2)
            historical = [max(1.0, min(99.0, baseline + random.uniform(-6.0, 4.0))) for _ in range(2)]
            # Gap count: members not yet meeting the measure target.
            # Non-inverse: compliant members are numerator, so remaining gaps are denominator - numerator.
            # Inverse (e.g. C18): numerator is the adverse-event count itself, so those are the gaps.
            gap_count = numerator if measure.is_inverse else max(0, denominator - numerator)
            rates.append(
                Rate(
                    id=f"rate-{contract.id}-{measure.id}",
                    measure_id=measure.id,
                    contract_id=contract.id,
                    year=2026,
                    current_rate=current_rate,
                    numerator=numerator,
                    denominator=denominator,
                    historical_rates=[round(v, 2) for v in historical],
                    gap_count=gap_count,
                )
            )

    # ── Gaps (120 K, tied to member's contract) ───────────────────────────
    members_by_id = {m.id: m for m in members}
    gaps: list[Gap] = []
    for i in range(1, 120001):
        member = members[i % len(members)]
        # pick a measure that is valid for this member's contract
        eligible = list(PLAN_TYPE_MEASURE_IDS[
            next(c for c in contracts if c.id == member.contract_id).plan_type_id
        ])
        measure = measure_by_id[eligible[i % len(eligible)]]
        provider = providers[i % len(providers)]
        probability = round((member.compliance_probability + provider.closure_rate) / 2, 3)
        gaps.append(
            Gap(
                id=f"gap-{i}",
                measure_id=measure.id,
                member_id=member.id,
                provider_id=provider.id,
                contract_id=member.contract_id,
                status="closed" if random.random() < probability * 0.35 else "open",
                closure_probability=probability,
                impact_score=round(probability * measure.weight * random.uniform(0.6, 1.4), 3),
            )
        )

    # ── Users ─────────────────────────────────────────────────────────────
    users = [
        User(id="u-admin",    name="Admin User",      email="admin@perform.local",     role=UserRole.admin,        password="password"),
        User(id="u-analyst",  name="Quality Analyst", email="analyst@perform.local",   role=UserRole.analyst,      password="password"),
        User(id="u-care",     name="Care Manager",    email="care@perform.local",      role=UserRole.care_manager, password="password"),
        User(id="u-exec",     name="Executive User",  email="executive@perform.local", role=UserRole.executive,    password="password"),
    ]

    # ── Goals (seeded, one per measure slot cycling through contracts) ────
    goals = [
        Goal(
            id=f"goal-{i}",
            measure_id=measures[i % len(measures)].id,
            contract_id=contracts[i % len(contracts)].id,
            target_rate=86.0 if not measures[i % len(measures)].is_inverse else 9.0,
            target_star=4.0,
            status="at-risk" if i % 3 == 0 else "on-track",
            year=2026,
        )
        for i in range(1, 9)
    ]

    return {
        "plans":     plan_types,
        "contracts": contracts,
        "domains":   domains,
        "measures":  measures,
        "cutpoints": cutpoints,
        "providers": providers,
        "members":   members,
        "rates":     rates,
        "gaps":      gaps,
        "users":     users,
        "goals":     goals,
    }


def lookup(items: list, item_id: str):
    return next((item for item in items if item.id == item_id), None)


def aggregate_rating(values: list[float]) -> float:
    if not values:
        return 0
    return round(mean(values) * 2) / 2
