"""风险告警查询接口。"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request

from lacopro.memory.store import Database

from ..schemas.alerts import RiskAlertOut

router = APIRouter(tags=["alerts"])


async def get_database(request: Request) -> Database:
    # 优先使用 app.state 中注入的实例
    database = getattr(request.app.state, "database", None)
    if database is None:
        database = Database()
        request.app.state.database = database
    return database


@router.get("/alerts", response_model=list[RiskAlertOut])
async def list_risk_alerts(limit: int = 20, db: Database = Depends(get_database)) -> list[RiskAlertOut]:
    if limit <= 0:
        raise HTTPException(status_code=400, detail="limit must be positive")
    records = await db.fetch_recent_risk_alerts(limit=limit)
    return [RiskAlertOut.model_validate(record) for record in records]


__all__ = ["router"]
