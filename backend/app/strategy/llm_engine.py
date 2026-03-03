"""
LLM 决策引擎

调用 LLM API 进行交易决策，解析返回结果为标准交易信号。
"""

from __future__ import annotations

import json
import re
from typing import Optional

from loguru import logger
from openai import AsyncOpenAI

from app.config import get_settings
from app.market.analyzer import MarketSnapshot
from app.models import AccountSnapshot, TradeSignal, OrderSide, PositionSide
from app.strategy.prompt_builder import SYSTEM_PROMPT, build_decision_prompt


class LLMEngine:
    """LLM 交易决策引擎"""

    def __init__(self) -> None:
        settings = get_settings()
        self._client = AsyncOpenAI(api_key=settings.llm.api_key)
        self._model = settings.llm.model
        self._temperature = settings.llm.temperature
        self._max_tokens = settings.llm.max_tokens

    async def make_decision(
        self,
        market: MarketSnapshot,
        account: AccountSnapshot,
    ) -> TradeSignal:
        """
        调用 LLM 做出交易决策

        Returns:
            TradeSignal: 标准化交易信号
        """
        user_prompt = build_decision_prompt(market, account)

        logger.info(f"正在请求 LLM 决策... ({self._model})")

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
            logger.debug(f"LLM 原始响应: {content}")

            signal = self._parse_response(content, market.symbol)
            logger.info(
                f"LLM 决策: {signal.action} | 置信度: {signal.confidence:.2f} | "
                f"理由: {signal.reason}"
            )
            return signal

        except Exception as e:
            logger.error(f"LLM 调用失败: {e}")
            return TradeSignal(
                action="HOLD",
                symbol=market.symbol,
                confidence=0.0,
                reason=f"LLM 调用异常: {str(e)}",
            )

    def _parse_response(self, content: str, symbol: str) -> TradeSignal:
        """解析 LLM 的 JSON 响应为 TradeSignal"""
        try:
            # 尝试提取 JSON（处理 LLM 可能返回 markdown 代码块的情况）
            json_match = re.search(r"\{[\s\S]*\}", content)
            if not json_match:
                raise ValueError("未找到 JSON 内容")

            data = json.loads(json_match.group())

            action = data.get("action", "HOLD").upper()
            if action not in ("BUY", "SELL", "HOLD", "CLOSE"):
                action = "HOLD"

            # 确定订单方向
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
