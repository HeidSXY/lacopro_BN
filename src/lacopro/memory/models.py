"""内存层 ORM 模型。"""

from __future__ import annotations

from datetime import datetime
from typing import Optional

from sqlmodel import JSON, Column, DateTime, Field, SQLModel


class TradeLog(SQLModel, table=True):
    __tablename__ = "trade_logs"

    id: Optional[int] = Field(default=None, primary_key=True)
    symbol: str
    side: str
    quantity: float
    price: float
    mode: str = Field(default="dry_run")
    executed_at: datetime = Field(default_factory=datetime.utcnow)
    order_id: Optional[str] = None
    raw: Optional[dict] = Field(default=None, sa_column=Column(JSON))


class PortfolioSnapshotRecord(SQLModel, table=True):
    __tablename__ = "portfolio_snapshots"

    id: Optional[int] = Field(default=None, primary_key=True)
    total_equity: float
    cash_balance: float
    positions_count: int
    balances_count: int
    captured_at: datetime = Field(default_factory=datetime.utcnow)
    raw: Optional[dict] = Field(default=None, sa_column=Column(JSON))


class RiskAlertRecord(SQLModel, table=True):
    __tablename__ = "risk_alerts"

    id: Optional[int] = Field(default=None, primary_key=True)
    rule_id: str
    severity: str
    message: str
    details: Optional[dict] = Field(default=None, sa_column=Column(JSON))
    delivered: bool = Field(default=True)
    created_at: datetime = Field(default_factory=datetime.utcnow, index=True)


class TradingPlanRecord(SQLModel, table=True):
    __tablename__ = "trading_plans"

    id: Optional[int] = Field(default=None, primary_key=True)
    summary: str
    plan: dict = Field(sa_column=Column(JSON))
    created_at: datetime = Field(default_factory=datetime.utcnow, index=True)
    source_event_id: Optional[str] = None


class TranslationCacheRecord(SQLModel, table=True):
    __tablename__ = "translation_cache"

    id: Optional[int] = Field(default=None, primary_key=True)
    text_hash: str = Field(index=True, unique=True)
    source_text: str
    target_lang: str
    translated_text: str
    updated_at: datetime = Field(default_factory=datetime.utcnow, index=True)


class DecisionDiagnosisRecord(SQLModel, table=True):
    """记录Agent对其决策的自我诊断"""
    __tablename__ = "decision_diagnoses"

    id: Optional[int] = Field(default=None, primary_key=True)
    decision_id: int = Field(index=True)  # 对应trading_plans的id
    diagnosis: dict = Field(sa_column=Column(JSON))  # 诊断结果JSON
    created_at: datetime = Field(default_factory=datetime.utcnow, index=True)


class ProposalOptionRecord(SQLModel, table=True):
    """记录Agent生成的多个决策方案选项"""
    __tablename__ = "proposal_options"

    id: Optional[int] = Field(default=None, primary_key=True)
    decision_id: int = Field(index=True)  # 对应trading_plans的id
    proposal_id: int  # 方案在该决策中的序号(1,2,3...)
    name: str  # 方案名称
    action: str  # BUY/SELL/HOLD/REBALANCE
    description: Optional[str] = None
    evaluation_score: Optional[float] = None  # 评估得分
    was_selected: bool = False  # 是否被选中
    details: dict = Field(sa_column=Column(JSON))  # 完整的方案细节
    created_at: datetime = Field(default_factory=datetime.utcnow, index=True)
