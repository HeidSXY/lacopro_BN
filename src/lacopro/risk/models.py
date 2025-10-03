"""风控模型定义。"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Any, Dict


class RiskSeverity(str, Enum):
    """风险级别枚举。"""

    INFO = "info"
    WARNING = "warning"
    CRITICAL = "critical"


@dataclass
class RiskAlert:
    """单条风控告警。"""

    rule_id: str
    severity: RiskSeverity
    message: str
    details: Dict[str, Any] = field(default_factory=dict)
    created_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))


__all__ = ["RiskSeverity", "RiskAlert"]
