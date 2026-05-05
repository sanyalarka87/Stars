from __future__ import annotations

from collections import Counter, defaultdict
from statistics import mean

from .data import aggregate_rating, get_store, lookup
from .models import Contract, Gap, Goal, Measure, MeasureCutpoint, Member, Provider, Rate


def star_for_rate(measure: Measure, rate: float) -> int:
    thresholds = measure.thresholds
    if measure.is_inverse:
        for star in [5, 4, 3, 2, 1]:
            if rate <= thresholds[star]:
                return star
        return 1
    for star in [5, 4, 3, 2, 1]:
        if rate >= thresholds[star]:
            return star
    return 1


def gap_to_next_star(measure: Measure, rate: float) -> float:
    current = star_for_rate(measure, rate)
    if current >= 5:
        return 0
    target = measure.thresholds[current + 1]
    return round(max(0, rate - target) if measure.is_inverse else max(0, target - rate), 4)


def predict_eoy_rate(rate: Rate, measure: Measure) -> float:
    trend = rate.current_rate - mean(rate.historical_rates)
    if measure.is_inverse:
        predicted = rate.current_rate - abs(trend * 0.35) - min(2.5, rate.gap_count / max(rate.denominator, 1) * 8.0)
    else:
        predicted = rate.current_rate + max(-1.5, trend * 0.35) + min(3.5, rate.gap_count / max(rate.denominator, 1) * 8.0)
    return round(max(1.0, min(99.0, predicted)), 2)


def _in_numeric_range(value: float, range_value: str | None) -> bool:
    if not range_value:
        return True
    low, _, high = range_value.partition("-")
    return float(low or 0) <= value <= float(high or 999)


def measure_rows(
    contract_id: str | None = None,
    plan_type_id: str | None = None,
    domain_id: str | None = None,
    search: str | None = None,
    star_range: str | None = None,
    rate_range: str | None = None,
) -> list[dict]:
    store = get_store()
    measures: list[Measure] = store["measures"]
    rates: list[Rate] = store["rates"]
    contracts_by_id: dict[str, Contract] = {c.id: c for c in store["contracts"]}

    if contract_id:
        rates = [r for r in rates if r.contract_id == contract_id]
    if plan_type_id:
        rates = [r for r in rates if contracts_by_id[r.contract_id].plan_type_id == plan_type_id]

    rows = []
    for rate in rates:
        measure = lookup(measures, rate.measure_id)
        domain = lookup(store["domains"], measure.domain_id)
        if domain_id and measure.domain_id != domain_id:
            continue
        if search and search.lower() not in f"{measure.name} {measure.measure_id}".lower():
            continue
        eoy_rate = predict_eoy_rate(rate, measure)
        star_rating = star_for_rate(measure, rate.current_rate)
        if not _in_numeric_range(star_rating, star_range) or not _in_numeric_range(rate.current_rate, rate_range):
            continue
        contract = contracts_by_id[rate.contract_id]
        rows.append(
            {
                "id": measure.id,
                "contract_id": rate.contract_id,
                "contract_name": contract.name,
                "plan_type_id": contract.plan_type_id,
                "measure_id": measure.measure_id,
                "name": measure.name,
                "domain": domain.name,
                "domain_id": domain.id,
                "weight": measure.weight,
                "denominator": rate.denominator,
                "data_source": measure.data_source,
                "current_rate": rate.current_rate,
                "eoy_rate": eoy_rate,
                "star_rating": star_rating,
                "predicted_star_rating": star_for_rate(measure, eoy_rate),
                "gap_count": rate.gap_count,
                "gap_to_next_star": gap_to_next_star(measure, rate.current_rate),
                "required_closures": int((gap_to_next_star(measure, rate.current_rate) / 100.0) * rate.denominator),
                "thresholds": measure.thresholds,
                "is_hedis": measure.is_hedis,
                "is_display": measure.is_display,
                "is_inverse": measure.is_inverse,
                "historical_rates": rate.historical_rates,
            }
        )
    return sorted(rows, key=lambda row: (row["star_rating"], -row["gap_count"]))


def dashboard_overview(contract_id: str | None = None, plan_type_id: str | None = None) -> dict:
    store = get_store()
    contracts: list[Contract] = store["contracts"]
    if contract_id:
        contracts = [c for c in contracts if c.id == contract_id]
    if plan_type_id:
        contracts = [c for c in contracts if c.plan_type_id == plan_type_id]
    contract_ids = {c.id for c in contracts}
    mapped_population = len([member for member in store["members"] if member.contract_id in contract_ids])

    rows = [row for row in measure_rows() if row["contract_id"] in contract_ids]
    domain_groups: dict[str, list[dict]] = defaultdict(list)
    for row in rows:
        domain_groups[row["domain"]].append(row)
    domain_summary = [
        {
            "domain": domain,
            "domain_id": values[0]["domain_id"],
            "current_star": aggregate_rating([row["star_rating"] for row in values]),
            "predicted_star": aggregate_rating([row["predicted_star_rating"] for row in values]),
            "gap_count": sum(row["gap_count"] for row in values),
            "measures": len(values),
        }
        for domain, values in domain_groups.items()
    ]
    current_star = aggregate_rating([item["current_star"] for item in domain_summary])
    predicted_star = aggregate_rating([item["predicted_star"] for item in domain_summary])
    at_risk = sorted(rows, key=lambda row: (-row["gap_to_next_star"], row["star_rating"]))[:5]
    return {
        "current_star": current_star,
        "predicted_star": predicted_star,
        "delta": round(predicted_star - current_star, 2),
        "mapped_population": mapped_population,
        "total_gaps": sum(row["gap_count"] for row in rows),
        "open_gaps": len([gap for gap in store["gaps"] if gap.contract_id in contract_ids and gap.status == "open"]),
        "contracts": [c for c in store["contracts"] if c.id in contract_ids],
        "plan_types": store["plans"],
        "domains": domain_summary,
        "impacting_measures": at_risk,
        "insights": [
            f"{at_risk[0]['name']} has the largest threshold gap and should be reviewed first." if at_risk else "No at-risk measures found.",
            f"Predicted EOY rating is {predicted_star}, a {predicted_star - current_star:+.1f} star movement from current performance.",
            "Provider and member drill-downs are available for every open gap measure.",
        ],
        "focus_measures": focus_measure_recommendations(contract_id=contract_id, plan_type_id=plan_type_id)[:5],
        "goals": goal_rows(contract_id=contract_id)[:4],
    }


def star_distribution(contract_id: str | None = None, plan_type_id: str | None = None) -> list[dict]:
    """Count unique measures per star bucket (1–5).

    When a measure appears across multiple contracts it may have different
    rates/stars.  We average its star ratings across contracts and round to
    the nearest integer so each of the 28 measures is counted exactly once.
    """
    rows = measure_rows(contract_id=contract_id, plan_type_id=plan_type_id)
    measure_stars: dict[str, list[int]] = {}
    for row in rows:
        measure_stars.setdefault(row["id"], []).append(int(row["star_rating"]))
    counts: dict[int, int] = {s: 0 for s in range(1, 6)}
    for stars in measure_stars.values():
        avg = round(sum(stars) / len(stars))
        avg = max(1, min(5, avg))
        counts[avg] += 1
    return [{"star": s, "count": c} for s, c in sorted(counts.items())]


def trend_data(contract_id: str | None = None, plan_type_id: str | None = None) -> list[dict]:
    rows = measure_rows(contract_id=contract_id, plan_type_id=plan_type_id)
    return [
        {"year": "2024", "star": aggregate_rating([star_for_rate(lookup(get_store()["measures"], row["id"]), row["historical_rates"][0]) for row in rows])},
        {"year": "2025", "star": aggregate_rating([star_for_rate(lookup(get_store()["measures"], row["id"]), row["historical_rates"][1]) for row in rows])},
        {"year": "2026", "star": aggregate_rating([row["star_rating"] for row in rows])},
        {"year": "EOY",  "star": aggregate_rating([row["predicted_star_rating"] for row in rows])},
    ]


def heatmap_data(contract_id: str | None = None, plan_type_id: str | None = None) -> list[dict]:
    return [
        {
            "domain": row["domain"],
            "measure": row["measure_id"],
            "severity": "high" if row["star_rating"] < 3 else "medium" if row["gap_to_next_star"] > 4 else "low",
            "gap_count": row["gap_count"],
        }
        for row in measure_rows(contract_id=contract_id, plan_type_id=plan_type_id)
    ]


def providers_for_measure(
    measure_id: str | None = None,
    geography: str | None = None,
    specialty: str | None = None,
    group_name: str | None = None,
    gap_status: str | None = None,
) -> list[dict]:
    store = get_store()
    providers: list[Provider] = store["providers"]
    gaps: list[Gap] = store["gaps"]
    if measure_id:
        gaps = [gap for gap in gaps if gap.measure_id == measure_id]
    target_status = gap_status or "open"
    counts = Counter(gap.provider_id for gap in gaps if gap.status == target_status)
    rows = []
    for provider in providers:
        if geography and provider.geography != geography:
            continue
        if specialty and provider.specialty != specialty:
            continue
        if group_name and provider.group_name != group_name:
            continue
        open_gaps = counts.get(provider.id, 0)
        if measure_id and open_gaps == 0:
            continue
        score = round(provider.closure_rate * 70 + open_gaps * 0.08, 2)
        rows.append(
            {
                **provider.model_dump(),
                "open_gaps": open_gaps,
                "ranking_score": score,
                "measure_impact": round(open_gaps * provider.closure_rate, 1),
            }
        )
    return sorted(rows, key=lambda row: row["ranking_score"], reverse=True)


def members_for_measure(
    measure_id: str | None = None,
    geography: str | None = None,
    risk_tier: str | None = None,
    contract_id: str | None = None,
    gap_status: str | None = None,
) -> list[dict]:
    store = get_store()
    members: list[Member] = store["members"]
    gaps: list[Gap] = store["gaps"]
    if measure_id:
        gaps = [gap for gap in gaps if gap.measure_id == measure_id]
    gap_groups: dict[str, list[Gap]] = defaultdict(list)
    for gap in gaps:
        if gap.status == (gap_status or "open"):
            gap_groups[gap.member_id].append(gap)
    rows = []
    for member in members:
        if geography and member.geography != geography:
            continue
        if contract_id and member.contract_id != contract_id:
            continue
        if risk_tier == "high" and member.risk_score < 0.7:
            continue
        if risk_tier == "medium" and not 0.4 <= member.risk_score < 0.7:
            continue
        if risk_tier == "low" and member.risk_score >= 0.4:
            continue
        member_gaps = gap_groups.get(member.id, [])
        if measure_id and not member_gaps:
            continue
        open_gaps = len(member_gaps)
        rows.append(
            {
                **member.model_dump(),
                "open_gaps": open_gaps,
                "impact_score": round(sum(gap.impact_score for gap in member_gaps), 2),
                "priority_score": round((1 - member.compliance_probability) * member.risk_score * max(open_gaps, 1), 3),
            }
        )
    return sorted(rows, key=lambda row: (row["open_gaps"], row["risk_score"]), reverse=True)


_INTERVENTION_BY_MEASURE: dict[str, str] = {
    "c01": "Mammography scheduling outreach + reminder campaigns",
    "c02": "Colorectal screening outreach + colonoscopy scheduling",
    "c03": "Flu vaccine reminders + clinic availability campaigns",
    "c04": "Physical health assessment + rehabilitation referral",
    "c05": "Mental health screening + behavioral health referral",
    "c06": "Physical activity program enrollment + wellness outreach",
    "c08": "Annual medication review + polypharmacy assessment",
    "c09": "Pain assessment integration + care plan update",
    "c10": "BMD test scheduling + bisphosphonate adherence checks",
    "c11": "Diabetic eye exam scheduling + reminder campaigns",
    "c12": "HbA1c outreach + endocrinology referral scheduling",
    "c13": "Kidney health evaluation outreach + lab order follow-up",
    "c14": "BP monitoring protocol + medication adherence calls",
    "c15": "Fall risk assessment + home safety evaluation",
    "c16": "Bladder health assessment + specialist referral",
    "c17": "Discharge follow-up calls + medication reconciliation",
    "c18": "Readmission risk assessment + 30-day follow-up protocol",
    "c19": "Statin adherence review + cardiovascular risk coaching",
    "c20": "Transition care management calls + care plan review",
    "c21": "Post-ED follow-up outreach + chronic condition monitoring",
    "c22": "Access barrier assessment + care navigation support",
    "c23": "Appointment scheduling optimization + wait-time reduction",
    "c24": "Customer service training + member feedback programs",
    "c25": "Quality improvement initiatives + member satisfaction programs",
    "c26": "Plan benefits communication + member engagement programs",
    "c27": "Care coordination enhancement + case management outreach",
    "d05": "Drug plan satisfaction surveys + pharmacy network review",
    "d06": "Prescription access programs + prior auth streamlining",
}

_DOMAIN_INTERVENTION_FALLBACK: dict[str, str] = {
    "chronic":           "Chronic disease management + medication adherence follow-up",
    "preventive":        "Preventive care outreach + screening appointment scheduling",
    "care_coordination": "Care coordination calls + transition management",
    "outcomes":          "Outcome improvement programs + health assessment",
    "experience":        "Member experience enhancement + service quality programs",
}


def focus_measure_recommendations(contract_id: str | None = None, plan_type_id: str | None = None) -> list[dict]:
    rows = measure_rows(contract_id=contract_id, plan_type_id=plan_type_id)
    provider_scores = providers_for_measure()
    avg_closure = mean([provider["closure_rate"] for provider in provider_scores]) if provider_scores else 0.65

    # First pass: score every row — avoid heavy per-measure lookups until we know the top candidates
    candidates: list[dict] = []
    for row in rows:
        closure_feasibility = min(0.95, avg_closure + min(0.2, row["gap_count"] / 50_000))
        impact_score = round((row["gap_to_next_star"] + 1.0) * row["weight"] * closure_feasibility * row["gap_count"], 2)
        if impact_score <= 0:
            continue
        candidates.append({
            **row,
            "impact_score": impact_score,
            "closure_feasibility": round(closure_feasibility, 3),
        })
    candidates = sorted(candidates, key=lambda r: r["impact_score"], reverse=True)

    # Second pass: enrich only the top candidates with provider/member drill-down
    recommendations: list[dict] = []
    for row in candidates:
        measure_providers = providers_for_measure(measure_id=row["id"])
        top_providers = [{"name": p["name"], "open_gaps": p["open_gaps"]} for p in measure_providers[:3]]

        measure_members = members_for_measure(measure_id=row["id"])
        high_impact_members = sum(1 for m in measure_members if m["risk_score"] >= 0.7)

        suggested_intervention = (
            _INTERVENTION_BY_MEASURE.get(row["id"])
            or _DOMAIN_INTERVENTION_FALLBACK.get(row["domain_id"], "Targeted outreach + gap closure program")
        )

        expected_uplift = round(row["closure_feasibility"] * 0.5, 1)

        recommendations.append({
            **row,
            "recommendation": (
                f"Prioritize {row['name']}: closing approximately {row['required_closures']} gaps "
                f"can move the measure toward the next Star threshold with {row['closure_feasibility']:.0%} feasibility."
            ),
            "top_providers": top_providers,
            "high_impact_members": high_impact_members,
            "suggested_intervention": suggested_intervention,
            "expected_uplift": expected_uplift,
        })
    return recommendations


def goal_status(goal: Goal) -> dict:
    row = next((item for item in measure_rows(contract_id=goal.contract_id) if item["id"] == goal.measure_id), None)
    contract = lookup(get_store()["contracts"], goal.contract_id)
    if not row:
        return {**goal.model_dump(), "progress": 0, "contract_name": contract.name if contract else "", "summary": "Measure not found for this goal."}
    if row["is_inverse"]:
        progress = min(1, max(0, (35.0 - row["current_rate"]) / max(1.0, 35.0 - goal.target_rate)))
        off_track = row["eoy_rate"] > goal.target_rate
    else:
        progress = min(1, max(0, row["current_rate"] / max(goal.target_rate, 1.0)))
        off_track = row["eoy_rate"] < goal.target_rate
    status = "off-track" if off_track and progress < 0.75 else "at-risk" if off_track else "on-track"
    return {
        **goal.model_dump(),
        "measure_name": row["name"],
        "contract_name": contract.name if contract else "",
        "current_rate": row["current_rate"],
        "eoy_rate": row["eoy_rate"],
        "progress": round(progress, 3),
        "status": status,
        "summary": f"{row['name']} is {status}; projected EOY score is {row['eoy_rate']:.1f} against a {goal.target_rate:.1f} target.",
    }


def goal_rows(contract_id: str | None = None) -> list[dict]:
    goals: list[Goal] = get_store()["goals"]
    if contract_id:
        goals = [goal for goal in goals if goal.contract_id == contract_id]
    return [goal_status(goal) for goal in goals]


def upsert_goal(goal: Goal) -> dict:
    store = get_store()
    goals: list[Goal] = store["goals"]
    existing_index = next((index for index, item in enumerate(goals) if item.id == goal.id), None)
    if existing_index is None:
        goals.append(goal)
    else:
        goals[existing_index] = goal
    return goal_status(goal)


def delete_goal(goal_id: str) -> bool:
    goals: list[Goal] = get_store()["goals"]
    before = len(goals)
    goals[:] = [goal for goal in goals if goal.id != goal_id]
    return len(goals) != before


def cutpoint_rows(
    measure_id: str | None = None,
    year: int | None = None,
) -> list[dict]:
    """Return cut points enriched with measure metadata, optionally filtered."""
    store = get_store()
    cutpoints: list[MeasureCutpoint] = store["cutpoints"]
    measures: list[Measure] = store["measures"]
    measure_meta = {m.id: m for m in measures}

    rows = []
    for cp in cutpoints:
        if measure_id and cp.measure_id != measure_id:
            continue
        if year and cp.year != year:
            continue
        m = measure_meta.get(cp.measure_id)
        rows.append({
            "id":           cp.id,
            "measure_id":   cp.measure_id,
            "measure_code": m.measure_id if m else cp.measure_id.upper(),
            "measure_name": m.name if m else "",
            "domain":       lookup(store["domains"], m.domain_id).name if m else "",
            "data_source":  m.data_source if m else "",
            "year":         cp.year,
            "star_1":       cp.star_1,
            "star_2":       cp.star_2,
            "star_3":       cp.star_3,
            "star_4":       cp.star_4,
            "star_5":       cp.star_5,
            "is_inverse":   cp.is_inverse,
        })
    # Sort by measure code then year for a consistent, readable response
    return sorted(rows, key=lambda r: (r["measure_code"], r["year"]))
