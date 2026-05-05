from __future__ import annotations

import csv
import io
from uuid import uuid4

from fastapi import Depends, FastAPI, HTTPException, Query, Response
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from .auth import authenticate, create_access_token, get_current_user, public_user, require_roles
from .data import get_store, lookup
from .models import Goal, User
from .services import (
    cutpoint_rows,
    dashboard_overview,
    delete_goal,
    focus_measure_recommendations,
    goal_rows,
    heatmap_data,
    measure_rows,
    members_for_measure,
    providers_for_measure,
    star_distribution,
    trend_data,
    upsert_goal,
)

app = FastAPI(title="PERFORM+ Star Analytics API", version="1.0.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


class LoginRequest(BaseModel):
    email: str
    password: str


class SavedFilterRequest(BaseModel):
    name: str
    scope: str
    filters: dict


class GoalRequest(BaseModel):
    measure_id: str
    contract_id: str
    target_rate: float
    target_star: float = 4.0
    year: int = 2026


@app.get("/api/health")
def health() -> dict:
    return {"status": "ok", "service": "PERFORM+ Star Analytics"}


@app.post("/api/auth/login")
def login(payload: LoginRequest) -> dict:
    user = authenticate(payload.email, payload.password)
    if not user:
        raise HTTPException(status_code=401, detail="Invalid credentials")
    return {"access_token": create_access_token(user.id), "token_type": "bearer", "user": public_user(user)}


@app.get("/api/auth/me")
def me(user: User = Depends(get_current_user)) -> dict:
    return public_user(user)


@app.get("/api/reference")
def reference_data() -> dict:
    store = get_store()
    return {
        "contracts": [c.model_dump() for c in store["contracts"]],
        "plan_types": [p.model_dump() for p in store["plans"]],
        "domains": [d.model_dump() for d in store["domains"]],
        "measures": [
            {
                "id": m.id,
                "measure_id": m.measure_id,
                "name": m.name,
                "domain_id": m.domain_id,
                "data_source": m.data_source,
            }
            for m in store["measures"]
        ],
    }


@app.get("/api/dashboard/overview")
def dashboard(contract_id: str | None = None, plan_type_id: str | None = None) -> dict:
    return dashboard_overview(contract_id=contract_id, plan_type_id=plan_type_id)


@app.get("/api/dashboard/contract/{contract_id}")
def dashboard_contract(contract_id: str) -> dict:
    return dashboard_overview(contract_id=contract_id)


@app.get("/api/dashboard/trends")
def dashboard_trends(contract_id: str | None = None, plan_type_id: str | None = None) -> list[dict]:
    return trend_data(contract_id=contract_id, plan_type_id=plan_type_id)


@app.get("/api/dashboard/heatmap")
def dashboard_heatmap(contract_id: str | None = None, plan_type_id: str | None = None) -> list[dict]:
    return heatmap_data(contract_id=contract_id, plan_type_id=plan_type_id)


@app.get("/api/dashboard/star-distribution")
def dashboard_star_distribution(contract_id: str | None = None, plan_type_id: str | None = None) -> list[dict]:
    return star_distribution(contract_id=contract_id, plan_type_id=plan_type_id)


@app.get("/api/predictions/insights")
def prediction_insights(contract_id: str | None = None, plan_type_id: str | None = None) -> dict:
    overview = dashboard_overview(contract_id=contract_id, plan_type_id=plan_type_id)
    return {
        "items": [
            {"type": "dashboard", "severity": "medium", "message": insight}
            for insight in overview["insights"]
        ]
    }


@app.get("/api/measures")
def measures(
    contract_id: str | None = None,
    plan_type_id: str | None = None,
    domain_id: str | None = None,
    search: str | None = None,
    classification: str | None = None,
    star_range: str | None = None,
    rate_range: str | None = None,
    limit: int = Query(200, le=500),
) -> dict:
    rows = measure_rows(
        contract_id=contract_id,
        plan_type_id=plan_type_id,
        domain_id=domain_id,
        search=search,
        star_range=star_range,
        rate_range=rate_range,
    )
    if classification == "hedis":
        rows = [row for row in rows if row["is_hedis"]]
    elif classification == "non-hedis":
        rows = [row for row in rows if not row["is_hedis"]]
    elif classification == "display":
        rows = [row for row in rows if row["is_display"]]
    elif classification == "inverse":
        rows = [row for row in rows if row["is_inverse"]]
    return {"items": rows[:limit], "total": len(rows)}


@app.get("/api/measures/classification")
def measure_classification() -> dict:
    return {
        "items": [
            {"id": "hedis", "label": "HEDIS"},
            {"id": "non-hedis", "label": "Non-HEDIS"},
            {"id": "display", "label": "Display"},
            {"id": "inverse", "label": "Inverse"},
        ]
    }


@app.get("/api/measures/focus-recommendations")
def focus_recommendations(
    contract_id: str | None = None,
    plan_type_id: str | None = None,
    limit: int = Query(10, le=50),
) -> dict:
    rows = focus_measure_recommendations(contract_id=contract_id, plan_type_id=plan_type_id)
    return {"items": rows[:limit], "total": len(rows)}


@app.get("/api/measures/{measure_id}")
def measure_detail(measure_id: str, contract_id: str | None = None) -> dict:
    rows = [row for row in measure_rows(contract_id=contract_id) if row["id"] == measure_id]
    if not rows:
        raise HTTPException(status_code=404, detail="Measure not found")
    detail = rows[0]
    detail["providers"] = providers_for_measure(measure_id)[:10]
    detail["members"] = members_for_measure(measure_id)[:10]
    return detail


@app.get("/api/measures/{measure_id}/providers")
def measure_providers(measure_id: str) -> dict:
    rows = providers_for_measure(measure_id)
    return {"items": rows, "total": len(rows)}


@app.get("/api/measures/{measure_id}/members")
def measure_members(measure_id: str) -> dict:
    rows = members_for_measure(measure_id)
    return {"items": rows, "total": len(rows)}


@app.get("/api/providers")
def providers(
    specialty: str | None = None,
    geography: str | None = None,
    group_name: str | None = None,
    gap_status: str | None = None,
    limit: int = Query(100, le=500),
) -> dict:
    rows = providers_for_measure(specialty=specialty, geography=geography, group_name=group_name, gap_status=gap_status)
    return {"items": rows[:limit], "total": len(rows)}


@app.get("/api/providers/leaderboard")
def provider_leaderboard() -> dict:
    rows = providers_for_measure()[:10]
    return {"items": rows}


@app.get("/api/providers/{provider_id}")
def provider_detail(provider_id: str) -> dict:
    row = next((p for p in providers_for_measure() if p["id"] == provider_id), None)
    if not row:
        raise HTTPException(status_code=404, detail="Provider not found")
    store = get_store()
    row["members"] = [m for m in store["members"] if m.provider_id == provider_id][:20]
    row["gaps"] = [g for g in store["gaps"] if g.provider_id == provider_id and g.status == "open"][:50]
    return row


@app.get("/api/providers/{provider_id}/gaps")
def provider_gaps(provider_id: str, gap_status: str | None = None) -> dict:
    gaps = [g for g in get_store()["gaps"] if g.provider_id == provider_id and (not gap_status or g.status == gap_status)]
    return {"items": gaps[:500], "total": len(gaps)}


@app.get("/api/members")
def members(
    geography: str | None = None,
    risk_tier: str | None = None,
    contract_id: str | None = None,
    gap_status: str | None = None,
    limit: int = Query(100, le=500),
) -> dict:
    rows = members_for_measure(geography=geography, risk_tier=risk_tier, contract_id=contract_id, gap_status=gap_status)
    return {"items": rows[:limit], "total": len(rows)}


@app.get("/api/members/{member_id}")
def member_detail(member_id: str) -> dict:
    store = get_store()
    member = lookup(store["members"], member_id)
    if not member:
        raise HTTPException(status_code=404, detail="Member not found")
    provider = lookup(store["providers"], member.provider_id)
    gaps = [gap for gap in store["gaps"] if gap.member_id == member_id]
    return {**member.model_dump(), "provider": provider, "gaps": gaps}


@app.get("/api/members/{member_id}/gaps")
def member_gaps(member_id: str, gap_status: str | None = None) -> dict:
    gaps = [g for g in get_store()["gaps"] if g.member_id == member_id and (not gap_status or g.status == gap_status)]
    return {"items": gaps[:500], "total": len(gaps)}


@app.get("/api/predictions/eoy/{contract_id}")
def eoy_prediction(contract_id: str) -> dict:
    overview = dashboard_overview(contract_id=contract_id)
    return {
        "contract_id": contract_id,
        "current_star": overview["current_star"],
        "predicted_star": overview["predicted_star"],
        "confidence": 0.86,
        "drivers": overview["impacting_measures"][:3],
    }


@app.get("/api/cutpoints")
def list_cutpoints(
    measure_id: str | None = None,
    year: int | None = None,
) -> dict:
    rows = cutpoint_rows(measure_id=measure_id, year=year)
    return {"items": rows, "total": len(rows)}


@app.get("/api/goals")
def list_goals(contract_id: str | None = None) -> dict:
    rows = goal_rows(contract_id=contract_id)
    return {"items": rows, "total": len(rows)}


@app.post("/api/goals")
def create_goal(payload: GoalRequest, _: User = Depends(require_roles("Admin", "Analyst"))) -> dict:
    goal = Goal(
        id=f"goal-{uuid4().hex[:8]}",
        measure_id=payload.measure_id,
        contract_id=payload.contract_id,
        target_rate=payload.target_rate,
        target_star=payload.target_star,
        status="on-track",
        year=payload.year,
    )
    return upsert_goal(goal)


@app.put("/api/goals/{goal_id}")
def update_goal(goal_id: str, payload: GoalRequest, _: User = Depends(require_roles("Admin", "Analyst"))) -> dict:
    goal = Goal(
        id=goal_id,
        measure_id=payload.measure_id,
        contract_id=payload.contract_id,
        target_rate=payload.target_rate,
        target_star=payload.target_star,
        status="on-track",
        year=payload.year,
    )
    return upsert_goal(goal)


@app.delete("/api/goals/{goal_id}")
def remove_goal(goal_id: str, _: User = Depends(require_roles("Admin"))) -> dict:
    if not delete_goal(goal_id):
        raise HTTPException(status_code=404, detail="Goal not found")
    return {"deleted": True}


SAVED_FILTERS: list[dict] = []


@app.get("/api/filters/saved")
def saved_filters(scope: str | None = None) -> dict:
    rows = [item for item in SAVED_FILTERS if not scope or item["scope"] == scope]
    return {"items": rows, "total": len(rows)}


@app.post("/api/filters/save")
def save_filter(payload: SavedFilterRequest) -> dict:
    item = {"id": f"filter-{uuid4().hex[:8]}", **payload.model_dump()}
    SAVED_FILTERS.append(item)
    return item


@app.get("/api/export/{resource}.csv")
def export_csv(resource: str) -> Response:
    resource_map = {
        "measures":  measure_rows(),
        "providers": providers_for_measure(),
        "members":   members_for_measure()[:500],
        "goals":     goal_rows(),
    }
    rows = resource_map.get(resource)
    if rows is None:
        raise HTTPException(status_code=404, detail="Export resource not found")
    stream = io.StringIO()
    writer = csv.DictWriter(stream, fieldnames=list(rows[0].keys()) if rows else ["empty"], extrasaction="ignore")
    writer.writeheader()
    writer.writerows(rows)
    return Response(content=stream.getvalue(), media_type="text/csv", headers={"Content-Disposition": f"attachment; filename={resource}.csv"})


@app.get("/api/reports/dashboard.pdf")
def dashboard_pdf_report(contract_id: str | None = None) -> Response:
    overview = dashboard_overview(contract_id=contract_id)
    content = (
        "%PDF-1.4\n"
        f"PERFORM+ Star Analytics Dashboard Report\nCurrent Star: {overview['current_star']}\n"
        f"Predicted EOY Star: {overview['predicted_star']}\nOpen Gaps: {overview['open_gaps']}\n%%EOF"
    )
    return Response(content=content.encode("utf-8"), media_type="application/pdf")
