"""手动命令请求/响应模型。"""

from __future__ import annotations

from typing import Any, Dict, Optional

from pydantic import BaseModel, Field, field_validator

from lacopro.agent.events import EventPriority


class ManualCommandIn(BaseModel):
    command: str = Field(..., min_length=1, description="命令名称")
    parameters: Dict[str, Any] = Field(default_factory=dict, description="命令参数")
    priority: Optional[EventPriority] = Field(
        default=None,
        description="可选优先级，支持 CRITICAL/HIGH/NORMAL/LOW 或整数值",
    )
    source: str = Field(default="api.manual", description="事件来源标识")

    @field_validator("priority", mode="before")
    @classmethod
    def _normalize_priority(cls, value: Any) -> Any:
        if value is None or isinstance(value, EventPriority):
            return value
        if isinstance(value, (int, float)):
            try:
                return EventPriority(int(value))
            except ValueError as exc:  # noqa: PERF203
                raise ValueError("invalid priority value") from exc
        if isinstance(value, str):
            candidate = value.strip().upper()
            try:
                return EventPriority[candidate]
            except KeyError:
                try:
                    return EventPriority(int(candidate))
                except ValueError as exc:  # noqa: PERF203
                    raise ValueError("invalid priority value") from exc
        raise ValueError("invalid priority value")


class ManualCommandOut(BaseModel):
    event_id: str = Field(..., description="事件唯一标识")
    priority: int = Field(..., description="入队优先级")
    queued: bool = Field(True, description="是否成功入队")


__all__ = ["ManualCommandIn", "ManualCommandOut"]
