"""Dashboard 聚合接口。"""

from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, HTTPException

from lacopro.memory.store import Database

from ..schemas.dashboard import (
    ChainGraph,
    DashboardSummary,
    DashboardTimeline,
    ParsedPlan,
    PerformanceSeries,
    TranslationRequest,
    TranslationResponse,
)
from .alerts import get_database
from ...services.dashboard_service import (
    get_chain_snapshot,
    get_dashboard_summary,
    get_decision_timeline,
    get_performance_series,
)
from ...services.translation_service import translate_text, TranslationError

router = APIRouter(tags=["dashboard"])


@router.get("/dashboard/summary", response_model=DashboardSummary)
async def dashboard_summary(db: Database = Depends(get_database)) -> DashboardSummary:
    data = await get_dashboard_summary(db)
    return DashboardSummary.model_validate(data)


@router.get("/dashboard/timeline", response_model=DashboardTimeline)
async def dashboard_timeline(limit: int = 20, db: Database = Depends(get_database)) -> DashboardTimeline:
    data = await get_decision_timeline(db, limit=limit)
    return [ParsedPlan.model_validate(item) for item in data]


@router.get("/dashboard/performance", response_model=PerformanceSeries)
async def dashboard_performance(limit: int = 200, db: Database = Depends(get_database)) -> PerformanceSeries:
    data = await get_performance_series(db, limit=limit)
    return PerformanceSeries.model_validate(data)


@router.get("/dashboard/chain", response_model=Optional[ChainGraph])
async def dashboard_chain(db: Database = Depends(get_database)) -> Optional[ChainGraph]:
    data = await get_chain_snapshot(db)
    if data is None:
        return None
    return ChainGraph.model_validate(data)


@router.post("/dashboard/translate", response_model=TranslationResponse)
async def dashboard_translate(
    payload: TranslationRequest,
    db: Database = Depends(get_database),
) -> TranslationResponse:
    try:
        translated = await translate_text(
            payload.text.strip(),
            payload.target_lang,
            database=db,
        )
    except TranslationError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    return TranslationResponse(translation=translated)


__all__ = ["router"]
