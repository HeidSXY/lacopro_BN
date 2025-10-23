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
