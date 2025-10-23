"""数据存储工具。"""

from __future__ import annotations

from contextlib import asynccontextmanager
from datetime import datetime
from typing import Any, AsyncIterator, Dict, List, Optional

from sqlalchemy.ext.asyncio import create_async_engine
from sqlmodel.ext.asyncio.session import AsyncSession
from sqlmodel import select

from .models import (
    PortfolioSnapshotRecord,
    SQLModel,
    TradeLog,
    RiskAlertRecord,
    TradingPlanRecord,
    TranslationCacheRecord,
)


class Database:
    def __init__(self, url: str = "sqlite+aiosqlite:///./lacopro.db") -> None:
        self.engine = create_async_engine(url, echo=False)

    @asynccontextmanager
    async def session(self) -> AsyncIterator[AsyncSession]:
        async with AsyncSession(self.engine, expire_on_commit=False) as session:
            yield session

    async def init_db(self) -> None:
        async with self.engine.begin() as conn:
            await conn.run_sync(SQLModel.metadata.create_all)

    async def log_trade(
        self,
        *,
        symbol: str,
        side: str,
        quantity: float,
        price: float,
        mode: str,
        order_id: Optional[str],
        raw: Optional[Dict[str, object]] = None,
    ) -> TradeLog:
        async with self.session() as session:
            record = TradeLog(
                symbol=symbol,
                side=side,
                quantity=quantity,
                price=price,
                mode=mode,
                order_id=order_id,
                raw=raw,
            )
            session.add(record)
            await session.commit()
            await session.refresh(record)
            return record

    async def record_snapshot(
        self,
        *,
        total_equity: float,
        cash_balance: float,
        positions_count: int,
        balances_count: int,
        raw: Optional[Dict[str, object]] = None,
    ) -> PortfolioSnapshotRecord:
        async with self.session() as session:
            record = PortfolioSnapshotRecord(
                total_equity=total_equity,
                cash_balance=cash_balance,
                positions_count=positions_count,
                balances_count=balances_count,
                raw=raw,
            )
            session.add(record)
            await session.commit()
            await session.refresh(record)
            return record

    async def log_trading_plan(
        self,
        *,
        summary: str,
        plan: Dict[str, Any],
        source_event_id: Optional[str] = None,
    ) -> TradingPlanRecord:
        async with self.session() as session:
            record = TradingPlanRecord(
                summary=summary,
                plan=plan,
                source_event_id=source_event_id,
            )
            session.add(record)
            await session.commit()
            await session.refresh(record)
            return record

    async def log_risk_alert(
        self,
        *,
        rule_id: str,
        severity: str,
        message: str,
        details: Optional[Dict[str, Any]] = None,
        delivered: bool = True,
    ) -> RiskAlertRecord:
        async with self.session() as session:
            record = RiskAlertRecord(
                rule_id=rule_id,
                severity=severity,
                message=message,
                details=details,
                delivered=delivered,
            )
            session.add(record)
            await session.commit()
            await session.refresh(record)
            return record

    async def fetch_recent_risk_alerts(self, limit: int = 10) -> List[RiskAlertRecord]:
        async with self.session() as session:
            result = await session.exec(
                select(RiskAlertRecord)
                .order_by(RiskAlertRecord.created_at.desc())
                .limit(limit)
            )
            return list(result.all())

    async def get_translation(self, text_hash: str) -> Optional[TranslationCacheRecord]:
        async with self.session() as session:
            result = await session.exec(
                select(TranslationCacheRecord).where(TranslationCacheRecord.text_hash == text_hash)
            )
            return result.first()

    async def upsert_translation(
        self,
        *,
        text_hash: str,
        source_text: str,
        target_lang: str,
        translated_text: str,
    ) -> TranslationCacheRecord:
        async with self.session() as session:
            result = await session.exec(
                select(TranslationCacheRecord).where(TranslationCacheRecord.text_hash == text_hash)
            )
            record = result.first()
            if record:
                record.source_text = source_text
                record.target_lang = target_lang
                record.translated_text = translated_text
                record.updated_at = datetime.utcnow()
            else:
                record = TranslationCacheRecord(
                    text_hash=text_hash,
                    source_text=source_text,
                    target_lang=target_lang,
                    translated_text=translated_text,
                )
                session.add(record)
            await session.commit()
            await session.refresh(record)
            return record
