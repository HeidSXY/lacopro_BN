"""Dashboard 相关响应模型。"""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field


class ChainLink(BaseModel):
    source: str
    target: str
    label: Optional[str] = None


class ChainNode(BaseModel):
    id: str
    label: str
    type: str
    detail: Optional[str] = None


class ChainGraph(BaseModel):
    nodes: List[ChainNode] = Field(default_factory=list)
    links: List[ChainLink] = Field(default_factory=list)


class DecisionMetadata(BaseModel):
    action: Optional[str]
    symbol: Optional[str]
    confidence: float = 0.0
    risk_level: Optional[str] = None


class LLMMetadata(BaseModel):
    provider: Optional[str]
    model: Optional[str]
    rounds: Optional[int]


class ParsedPlan(BaseModel):
    id: Optional[int]
    created_at: Optional[str]
    summary: Optional[str]
    trades: List[Dict[str, Any]] = Field(default_factory=list)
    steps: List[Dict[str, Any]] = Field(default_factory=list)
    metadata: Dict[str, Any] = Field(default_factory=dict)
    decision: DecisionMetadata = Field(default_factory=DecisionMetadata)
    llm: LLMMetadata = Field(default_factory=LLMMetadata)
    chain: ChainGraph = Field(default_factory=ChainGraph)


class DashboardTotals(BaseModel):
    decisions: int
    trade_decisions: int
    hold_decisions: int
    executed_trades: int
    risk_alerts: int


class DashboardConfidence(BaseModel):
    average: float
    samples: int


class PortfolioOverview(BaseModel):
    total_equity: Optional[float]
    cash_balance: Optional[float]
    positions: Optional[int]
    captured_at: Optional[str]


class ModelDistribution(BaseModel):
    favorite: Optional[str]
    distribution: Dict[str, int] = Field(default_factory=dict)


class DashboardSummary(BaseModel):
    meta: Dict[str, Any]
    totals: DashboardTotals
    confidence: DashboardConfidence
    latest_plan: Optional[ParsedPlan]
    portfolio: PortfolioOverview
    models: ModelDistribution


class EquityPoint(BaseModel):
    time: Optional[str]
    equity: Optional[float]
    cash: Optional[float]
    positions: Optional[int]


class TradePoint(BaseModel):
    time: Optional[str]
    symbol: Optional[str]
    side: Optional[str]
    quantity: Optional[float]
    price: Optional[float]
    mode: Optional[str]


class AlertPoint(BaseModel):
    time: Optional[str]
    rule_id: Optional[str]
    severity: Optional[str]
    message: Optional[str]


class PerformanceSeries(BaseModel):
    equity_curve: List[EquityPoint] = Field(default_factory=list)
    trades: List[TradePoint] = Field(default_factory=list)
    alerts: List[AlertPoint] = Field(default_factory=list)


DashboardTimeline = List[ParsedPlan]


class TranslationRequest(BaseModel):
    text: str
    target_lang: str = Field(default="en", pattern="^(en|zh)$")


class TranslationResponse(BaseModel):
    translation: str
    fallback: bool = False


__all__ = [
    "DashboardSummary",
    "DashboardTimeline",
    "PerformanceSeries",
    "ChainGraph",
]
