"""
数据模型 — 交易相关
"""

from __future__ import annotations

from datetime import datetime
from enum import Enum
from typing import Optional

from pydantic import BaseModel, Field


class OrderSide(str, Enum):
    """订单方向"""
    BUY = "BUY"
    SELL = "SELL"


class OrderType(str, Enum):
    """订单类型"""
    MARKET = "MARKET"
    LIMIT = "LIMIT"
    STOP_MARKET = "STOP_MARKET"
    TAKE_PROFIT_MARKET = "TAKE_PROFIT_MARKET"


class PositionSide(str, Enum):
    """持仓方向"""
    LONG = "LONG"
    SHORT = "SHORT"
    BOTH = "BOTH"


class OrderStatus(str, Enum):
    """订单状态"""
    PENDING = "PENDING"
    SUBMITTED = "SUBMITTED"
    FILLED = "FILLED"
    PARTIALLY_FILLED = "PARTIALLY_FILLED"
    CANCELLED = "CANCELLED"
    REJECTED = "REJECTED"
    FAILED = "FAILED"


class TradeSignal(BaseModel):
    """交易信号 — LLM 决策输出"""
    action: str = Field(..., description="BUY / SELL / HOLD / CLOSE")
    symbol: str = Field(default="BTCUSDT")
    side: Optional[OrderSide] = None
    position_side: Optional[PositionSide] = None
    confidence: float = Field(default=0.0, ge=0.0, le=1.0, description="信号置信度 0-1")
    reason: str = Field(default="", description="决策理由")
    suggested_leverage: Optional[int] = None
    suggested_stop_loss_pct: Optional[float] = None
    suggested_take_profit_pct: Optional[float] = None
    created_at: datetime = Field(default_factory=datetime.now)


class OrderRequest(BaseModel):
    """下单请求"""
    symbol: str
    side: OrderSide
    position_side: PositionSide
    order_type: OrderType = OrderType.MARKET
    quantity: float
    price: Optional[float] = None
    stop_price: Optional[float] = None
    leverage: int = 10


class OrderResult(BaseModel):
    """订单执行结果"""
    order_id: str
    symbol: str
    side: OrderSide
    position_side: PositionSide
    order_type: OrderType
    quantity: float
    filled_quantity: float = 0.0
    price: float = 0.0
    avg_price: float = 0.0
    status: OrderStatus
    commission: float = 0.0
    realized_pnl: float = 0.0
    created_at: datetime = Field(default_factory=datetime.now)
    updated_at: datetime = Field(default_factory=datetime.now)
    raw_response: Optional[dict] = None


class TradeRecord(BaseModel):
    """交易记录 — 持久化存储"""
    id: Optional[int] = None
    signal: TradeSignal
    order: Optional[OrderResult] = None
    risk_approved: bool = False
    risk_reject_reason: Optional[str] = None
    pnl: float = 0.0
    created_at: datetime = Field(default_factory=datetime.now)
