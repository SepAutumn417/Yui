"""
数据模型 — 账户相关
"""

from __future__ import annotations

from datetime import datetime
from typing import Optional

from pydantic import BaseModel, Field


class BalanceInfo(BaseModel):
    """账户余额"""
    asset: str = "USDT"
    total_balance: float = 0.0
    available_balance: float = 0.0
    unrealized_pnl: float = 0.0
    margin_balance: float = 0.0
    updated_at: datetime = Field(default_factory=datetime.now)


class PositionInfo(BaseModel):
    """持仓信息"""
    symbol: str
    position_side: str         # LONG / SHORT
    quantity: float = 0.0      # 持仓数量
    entry_price: float = 0.0   # 开仓均价
    mark_price: float = 0.0    # 标记价格
    unrealized_pnl: float = 0.0
    leverage: int = 1
    margin_type: str = "cross"
    liquidation_price: float = 0.0
    updated_at: datetime = Field(default_factory=datetime.now)

    @property
    def is_open(self) -> bool:
        return abs(self.quantity) > 0

    @property
    def notional_value(self) -> float:
        return abs(self.quantity * self.mark_price)


class AccountSnapshot(BaseModel):
    """账户状态快照 — 提供给 AI Agent 的完整状态"""
    balance: BalanceInfo = Field(default_factory=BalanceInfo)
    positions: list[PositionInfo] = Field(default_factory=list)
    total_equity: float = 0.0
    daily_pnl: float = 0.0
    daily_trade_count: int = 0
    consecutive_losses: int = 0
    is_cooldown: bool = False
    cooldown_until: Optional[datetime] = None
    updated_at: datetime = Field(default_factory=datetime.now)

    @property
    def open_positions(self) -> list[PositionInfo]:
        return [p for p in self.positions if p.is_open]

    @property
    def has_open_positions(self) -> bool:
        return len(self.open_positions) > 0
