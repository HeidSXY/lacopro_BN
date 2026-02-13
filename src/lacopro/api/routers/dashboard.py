"""Dashboard 聚合接口。"""

from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.exc import DatabaseError, OperationalError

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
async def dashboard_summary(
    lite: bool = True,
    fast: bool = True,
    db: Database = Depends(get_database),
) -> DashboardSummary:
    try:
        data = await get_dashboard_summary(db, lite=lite, fast=fast)
        return DashboardSummary.model_validate(data)
    except (OperationalError, DatabaseError) as e:
        if "database is locked" in str(e):
            raise HTTPException(status_code=503, detail="数据库繁忙，请稍后重试 (Database busy, please retry)")
        raise HTTPException(status_code=500, detail=f"数据库错误: {str(e)}")


@router.get("/dashboard/timeline", response_model=DashboardTimeline)
async def dashboard_timeline(
    limit: int = 20,
    lite: bool = True,
    fast: bool = True,
    db: Database = Depends(get_database),
) -> DashboardTimeline:
    try:
        data = await get_decision_timeline(db, limit=limit, lite=lite, fast=fast)
        return [ParsedPlan.model_validate(item) for item in data]
    except (OperationalError, DatabaseError) as e:
        if "database is locked" in str(e):
            raise HTTPException(status_code=503, detail="数据库繁忙，请稍后重试 (Database busy, please retry)")
        raise HTTPException(status_code=500, detail=f"数据库错误: {str(e)}")


@router.get("/dashboard/performance", response_model=PerformanceSeries)
async def dashboard_performance(
    limit: int = 200,
    lite: bool = True,
    fast: bool = True,
    db: Database = Depends(get_database),
) -> PerformanceSeries:
    try:
        data = await get_performance_series(db, limit=limit, lite=lite, fast=fast)
        return PerformanceSeries.model_validate(data)
    except (OperationalError, DatabaseError) as e:
        if "database is locked" in str(e):
            raise HTTPException(status_code=503, detail="数据库繁忙，请稍后重试 (Database busy, please retry)")
        raise HTTPException(status_code=500, detail=f"数据库错误: {str(e)}")


@router.get("/dashboard/chain", response_model=Optional[ChainGraph])
async def dashboard_chain(
    lite: bool = True,
    fast: bool = True,
    db: Database = Depends(get_database),
) -> Optional[ChainGraph]:
    try:
        data = await get_chain_snapshot(db, lite=lite, fast=fast)
        if data is None:
            return None
        return ChainGraph.model_validate(data)
    except (OperationalError, DatabaseError) as e:
        if "database is locked" in str(e):
            raise HTTPException(status_code=503, detail="数据库繁忙，请稍后重试 (Database busy, please retry)")
        raise HTTPException(status_code=500, detail=f"数据库错误: {str(e)}")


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
        # 发生翻译异常时返回原文，并标记 fallback，避免前端反复报错
        return TranslationResponse(translation=payload.text, fallback=True)
    return TranslationResponse(translation=translated, fallback=False)


__all__ = ["router"]
