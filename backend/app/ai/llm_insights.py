from functools import lru_cache

from app.services import dashboard_overview


@lru_cache(maxsize=128)
def cached_dashboard_insights(plan_id: str | None = None, contract_id: str | None = None) -> list[str]:
    """LLM-ready insight facade.

    The prototype returns deterministic insight text so it works without API keys.
    A production deployment can swap this for OpenAI/Azure OpenAI calls.
    """
    return dashboard_overview(plan_id=plan_id, contract_id=contract_id)["insights"]
