"""
数据库管理模块

使用 SQLAlchemy + aiosqlite 持久化交易记录和决策日志。
"""

from __future__ import annotations

import json
from datetime import datetime
from typing import Optional

from sqlalchemy import Column, Integer, String, Float, Boolean, Text, DateTime, create_engine
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession, async_sessionmaker
from sqlalchemy.orm import DeclarativeBase
from loguru import logger

from app.config import DATA_DIR


# 数据库文件路径
DB_PATH = DATA_DIR / "db" / "yui.db"
DB_URL = f"sqlite+aiosqlite:///{DB_PATH}"


class Base(DeclarativeBase):
    pass


class TradeRecordDB(Base):
    """交易记录表"""
    __tablename__ = "trade_records"

    id = Column(Integer, primary_key=True, autoincrement=True)
    symbol = Column(String(20), nullable=False)
    action = Column(String(10), nullable=False)       # BUY/SELL/HOLD/CLOSE
    confidence = Column(Float, default=0.0)
    reason = Column(Text, default="")
    side = Column(String(10))                          # BUY/SELL
    position_side = Column(String(10))                 # LONG/SHORT
    risk_approved = Column(Boolean, default=False)
    risk_reject_reason = Column(Text)
    order_id = Column(String(50))
    order_status = Column(String(20))
    quantity = Column(Float, default=0.0)
    price = Column(Float, default=0.0)
    pnl = Column(Float, default=0.0)
    leverage = Column(Integer, default=1)
    created_at = Column(DateTime, default=datetime.now)


class DecisionLogDB(Base):
    """AI 决策日志表"""
    __tablename__ = "decision_logs"

    id = Column(Integer, primary_key=True, autoincrement=True)
    symbol = Column(String(20), nullable=False)
    action = Column(String(10), nullable=False)
    confidence = Column(Float, default=0.0)
    reason = Column(Text, default="")
    analysis = Column(Text, default="")
    risk_level = Column(String(10), default="MEDIUM")
    llm_response_raw = Column(Text, default="")
    multi_tf_used = Column(Boolean, default=False)
    created_at = Column(DateTime, default=datetime.now)


# 引擎和会话
_engine = None
_session_factory = None


async def init_db() -> None:
    """初始化数据库（创建表）"""
    global _engine, _session_factory

    DB_PATH.parent.mkdir(parents=True, exist_ok=True)

    _engine = create_async_engine(DB_URL, echo=False)
    _session_factory = async_sessionmaker(_engine, class_=AsyncSession, expire_on_commit=False)

    async with _engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    logger.info(f"数据库已初始化: {DB_PATH}")


async def get_session() -> AsyncSession:
    """获取数据库会话"""
    if _session_factory is None:
        await init_db()
    return _session_factory()


async def save_trade_record(
    signal,
    risk_approved: bool,
    risk_reason: str = "",
    order_result=None,
    pnl: float = 0.0,
) -> None:
    """保存交易记录"""
    session = await get_session()
    try:
        record = TradeRecordDB(
            symbol=signal.symbol,
            action=signal.action,
            confidence=signal.confidence,
            reason=signal.reason,
            side=signal.side.value if signal.side else None,
            position_side=signal.position_side.value if signal.position_side else None,
            risk_approved=risk_approved,
            risk_reject_reason=risk_reason if not risk_approved else None,
            order_id=order_result.order_id if order_result else None,
            order_status=order_result.status.value if order_result else None,
            quantity=order_result.quantity if order_result else 0,
            price=order_result.avg_price if order_result else 0,
            pnl=pnl,
            leverage=signal.suggested_leverage or 1,
        )
        session.add(record)
        await session.commit()
    except Exception as e:
        logger.error(f"保存交易记录失败: {e}")
        await session.rollback()
    finally:
        await session.close()


async def save_decision_log(
    signal,
    llm_response: str = "",
    multi_tf_used: bool = False,
) -> None:
    """保存决策日志"""
    session = await get_session()
    try:
        log = DecisionLogDB(
            symbol=signal.symbol,
            action=signal.action,
            confidence=signal.confidence,
            reason=signal.reason,
            llm_response_raw=llm_response,
            multi_tf_used=multi_tf_used,
        )
        session.add(log)
        await session.commit()
    except Exception as e:
        logger.error(f"保存决策日志失败: {e}")
        await session.rollback()
    finally:
        await session.close()


async def get_trade_history(limit: int = 50) -> list[dict]:
    """查询交易历史"""
    session = await get_session()
    try:
        from sqlalchemy import select
        stmt = select(TradeRecordDB).order_by(TradeRecordDB.id.desc()).limit(limit)
        result = await session.execute(stmt)
        records = result.scalars().all()
        return [
            {
                "id": r.id,
                "symbol": r.symbol,
                "action": r.action,
                "confidence": r.confidence,
                "reason": r.reason,
                "risk_approved": r.risk_approved,
                "order_id": r.order_id,
                "quantity": r.quantity,
                "price": r.price,
                "pnl": r.pnl,
                "created_at": r.created_at.isoformat() if r.created_at else None,
            }
            for r in records
        ]
    finally:
        await session.close()


async def get_decision_logs(limit: int = 50) -> list[dict]:
    """查询决策日志"""
    session = await get_session()
    try:
        from sqlalchemy import select
        stmt = select(DecisionLogDB).order_by(DecisionLogDB.id.desc()).limit(limit)
        result = await session.execute(stmt)
        logs = result.scalars().all()
        return [
            {
                "id": l.id,
                "symbol": l.symbol,
                "action": l.action,
                "confidence": l.confidence,
                "reason": l.reason,
                "risk_level": l.risk_level,
                "multi_tf_used": l.multi_tf_used,
                "created_at": l.created_at.isoformat() if l.created_at else None,
            }
            for l in logs
        ]
    finally:
        await session.close()
