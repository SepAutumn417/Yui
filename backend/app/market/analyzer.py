"""
市场分析器

整合行情数据和技术指标，生成标准化的市场状态快照供 LLM 决策。
"""

from __future__ import annotations

from datetime import datetime
from typing import Optional

from loguru import logger
from pydantic import BaseModel, Field

from app.execution.binance_client import get_binance_client
from app.market.indicators import calculate_indicators


class MarketSnapshot(BaseModel):
    """市场状态快照 — 提供给 LLM 的完整市场信息"""
    symbol: str
    timestamp: datetime = Field(default_factory=datetime.now)
    price: dict = Field(default_factory=dict)
    indicators: dict = Field(default_factory=dict)
    funding_rate: float = 0.0
    market_summary: str = ""


class MarketAnalyzer:
    """市场分析器"""

    def __init__(self) -> None:
        self._client = get_binance_client()

    async def get_market_snapshot(
        self,
        symbol: str = "BTCUSDT",
        kline_interval: str = "1h",
        kline_limit: int = 100,
    ) -> MarketSnapshot:
        """
        生成市场状态快照

        包含：当前价格、技术指标、资金费率、市场概述
        """
        # 获取 K 线数据
        klines = await self._client.get_klines(
            symbol=symbol,
            interval=kline_interval,
            limit=kline_limit,
        )

        # 计算技术指标
        indicators = calculate_indicators(klines)

        # 获取资金费率
        funding_rate = await self._client.get_funding_rate(symbol)

        # 生成市场概述
        summary = self._generate_summary(indicators, funding_rate)

        return MarketSnapshot(
            symbol=symbol,
            price=indicators.get("price", {}),
            indicators=indicators,
            funding_rate=funding_rate,
            market_summary=summary,
        )

    def _generate_summary(self, indicators: dict, funding_rate: float) -> str:
        """生成简洁的市场概述文本"""
        parts = []

        # 价格趋势
        price = indicators.get("price", {})
        change = price.get("change_pct", 0)
        direction = "上涨" if change > 0 else "下跌"
        parts.append(f"当前价格 {price.get('current', '?')}，本周期{direction} {abs(change):.2f}%")

        # 均线状态
        ma = indicators.get("moving_averages", {})
        parts.append(f"短期均线{ma.get('price_vs_ma7', '?')}，MA7/MA25 {ma.get('ma7_vs_ma25', '?')}")

        # RSI
        rsi = indicators.get("rsi", {})
        parts.append(f"RSI={rsi.get('value', '?')} ({rsi.get('status', '?')})")

        # MACD
        macd = indicators.get("macd", {})
        parts.append(f"MACD趋势{macd.get('trend', '?')}")

        # 资金费率
        fr_pct = funding_rate * 100
        fr_status = "多方付费" if funding_rate > 0 else "空方付费"
        parts.append(f"资金费率 {fr_pct:.4f}% ({fr_status})")

        return " | ".join(parts)
