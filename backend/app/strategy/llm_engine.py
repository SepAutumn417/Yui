"""
LLM 决策引擎

调用 LLM API 进行交易决策，支持多时间框架分析，解析返回结果为标准交易信号。
"""

from __future__ import annotations

import json
import re
from datetime import datetime
from typing import Optional

from loguru import logger
from openai import AsyncOpenAI

from app.config import get_settings
from app.execution.binance_client import get_binance_client
from app.market.analyzer import MarketAnalyzer, MarketSnapshot
from app.market.indicators import calculate_indicators
from app.models import AccountSnapshot, TradeSignal, OrderSide, PositionSide
from app.strategy.prompt_builder import SYSTEM_PROMPT, build_decision_prompt


class DecisionLog:
    """决策日志记录"""

    def __init__(self) -> None:
        self.timestamp: datetime = datetime.now()
        self.market_snapshot: Optional[dict] = None
        self.account_snapshot: Optional[dict] = None
        self.llm_request: str = ""
        self.llm_response: str = ""
        self.signal: Optional[TradeSignal] = None
        self.multi_tf_used: bool = False

    def to_dict(self) -> dict:
        return {
            "timestamp": self.timestamp.isoformat(),
            "signal": self.signal.model_dump() if self.signal else None,
            "llm_response": self.llm_response,
            "multi_tf_used": self.multi_tf_used,
        }


class LLMEngine:
    """LLM 交易决策引擎"""

    def __init__(self) -> None:
        settings = get_settings()
        self._client = AsyncOpenAI(api_key=settings.llm.api_key)
        self._model = settings.llm.model
        self._temperature = settings.llm.temperature
        self._max_tokens = settings.llm.max_tokens
        self._binance = get_binance_client()
        self._decision_logs: list[DecisionLog] = []

    @property
    def decision_logs(self) -> list[DecisionLog]:
        return self._decision_logs

    async def make_decision(
        self,
        market: MarketSnapshot,
        account: AccountSnapshot,
    ) -> TradeSignal:
        """
        调用 LLM 做出交易决策（含多时间框架分析）
        """
        log = DecisionLog()
        log.market_snapshot = market.model_dump()

        # 获取多时间框架数据
        multi_tf_data = await self._get_multi_timeframe_data(market.symbol)
        log.multi_tf_used = multi_tf_data is not None

        # 构建 Prompt
        user_prompt = build_decision_prompt(market, account, multi_tf_data)
        log.llm_request = user_prompt

        logger.info(f"正在请求 LLM 决策... ({self._model}, 多时间框架: {'是' if multi_tf_data else '否'})")

        try:
            response = await self._client.chat.completions.create(
                model=self._model,
                messages=[
                    {"role": "system", "content": SYSTEM_PROMPT},
                    {"role": "user", "content": user_prompt},
                ],
                temperature=self._temperature,
                max_tokens=self._max_tokens,
                response_format={"type": "json_object"},
            )

            content = response.choices[0].message.content
            log.llm_response = content
            logger.debug(f"LLM 原始响应: {content}")

            signal = self._parse_response(content, market.symbol)
            log.signal = signal

            logger.info(
                f"LLM 决策: {signal.action} | 置信度: {signal.confidence:.2f} | "
                f"理由: {signal.reason}"
            )

        except Exception as e:
            logger.error(f"LLM 调用失败: {e}")
            signal = TradeSignal(
                action="HOLD",
                symbol=market.symbol,
                confidence=0.0,
                reason=f"LLM 调用异常: {str(e)}",
            )
            log.signal = signal

        # 保存决策日志（保留最近 200 条）
        self._decision_logs.append(log)
        if len(self._decision_logs) > 200:
            self._decision_logs = self._decision_logs[-200:]

        return signal

    async def _get_multi_timeframe_data(self, symbol: str) -> Optional[dict]:
        """获取 4H 和日线的技术指标"""
        try:
            result = {}

            # 4小时 K 线
            klines_4h = await self._binance.get_klines(symbol, "4h", 100)
            if klines_4h and len(klines_4h) >= 20:
                result["4h"] = calculate_indicators(klines_4h)

            # 日线 K 线
            klines_1d = await self._binance.get_klines(symbol, "1d", 100)
            if klines_1d and len(klines_1d) >= 20:
                result["1d"] = calculate_indicators(klines_1d)

            return result if result else None

        except Exception as e:
            logger.warning(f"获取多时间框架数据失败: {e}")
            return None

    def _parse_response(self, content: str, symbol: str) -> TradeSignal:
        """解析 LLM 的 JSON 响应为 TradeSignal"""
        try:
            json_match = re.search(r"\{[\s\S]*\}", content)
            if not json_match:
                raise ValueError("未找到 JSON 内容")

            data = json.loads(json_match.group())

            action = data.get("action", "HOLD").upper()
            if action not in ("BUY", "SELL", "HOLD", "CLOSE"):
                action = "HOLD"

            side = None
            position_side = None
            if action == "BUY":
                side = OrderSide.BUY
                position_side = PositionSide.LONG
            elif action == "SELL":
                side = OrderSide.SELL
                position_side = PositionSide.SHORT

            return TradeSignal(
                action=action,
                symbol=symbol,
                side=side,
                position_side=position_side,
                confidence=min(max(float(data.get("confidence", 0)), 0), 1),
                reason=data.get("reason", ""),
                suggested_leverage=data.get("suggested_leverage"),
                suggested_stop_loss_pct=data.get("suggested_stop_loss_pct"),
                suggested_take_profit_pct=data.get("suggested_take_profit_pct"),
            )

        except (json.JSONDecodeError, ValueError, KeyError) as e:
            logger.warning(f"解析 LLM 响应失败: {e}，默认 HOLD")
            return TradeSignal(
                action="HOLD",
                symbol=symbol,
                confidence=0.0,
                reason=f"响应解析失败: {str(e)}",
            )

    def get_recent_logs(self, limit: int = 20) -> list[dict]:
        """获取最近的决策日志"""
        return [log.to_dict() for log in self._decision_logs[-limit:]]
