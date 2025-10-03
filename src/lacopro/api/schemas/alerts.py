"""风险告警 API 模型。"""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict


class RiskAlertOut(BaseModel):
    id: int
    rule_id: str
    severity: str
    message: str
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


__all__ = ["RiskAlertOut"]
