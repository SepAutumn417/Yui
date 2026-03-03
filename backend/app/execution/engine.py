"""
订单执行引擎

负责接收交易指令，通过币安客户端执行订单，并管理止损止盈。
"""

from __future__ import annotations

from datetime import datetime
from typing import Optional

from loguru import logger

from app.config import get_settings
from app.execution.binance_client import get_binance_client
from app.models import (
    TradeSignal,
    OrderRequest,
    OrderResult,
    OrderSide,
    OrderType,
    PositionSide,
    OrderStatus,
)


class ExecutionEngine:
    """订单执行引擎"""

    def __init__(self) -> None:
        self._client = get_binance_client()

    async def execute_signal(self, signal: TradeSignal) -> Optional[OrderResult]:
        """
        将交易信号转化为订单并执行

        处理流程：
        1. 解析信号 → 构建订单请求
        2. 执行主订单
        3. 设置止损止盈（如有）
        """
        if signal.action == "HOLD":
            logger.info("信号为 HOLD，不执行操作")
            return None

        if signal.action == "CLOSE":
            return await self._close_position(signal.symbol, signal.side)

        # 计算下单数量
        quantity = await self._calculate_quantity(signal)
        if quantity <= 0:
            logger.warning("计算仓位为 0，跳过执行")
            return None

        # 确定持仓方向
        position_side = PositionSide.LONG if signal.action == "BUY" else PositionSide.SHORT
        order_side = OrderSide.BUY if signal.action == "BUY" else OrderSide.SELL

        # 构建订单
        request = OrderRequest(
            symbol=signal.symbol,
            side=order_side,
            position_side=position_side,
            order_type=OrderType.MARKET,
            quantity=quantity,
            leverage=signal.suggested_leverage or get_settings().trading.leverage,
        )

        # 执行主订单
        result = await self._client.place_order(request)

        if result.status in (OrderStatus.FILLED, OrderStatus.SUBMITTED):
            logger.info(
                f"✅ 订单执行成功: {signal.action} {quantity} {signal.symbol} "
                f"| 订单号: {result.order_id}"
            )
            # 设置止损止盈
            await self._set_stop_loss_take_profit(signal, result)
        else:
            logger.error(f"❌ 订单执行失败: {result.status}")

        return result

    async def _calculate_quantity(self, signal: TradeSignal) -> float:
        """根据账户余额和风控参数计算下单数量"""
        settings = get_settings()
        snapshot = await self._client.get_account_snapshot()
        price = await self._client.get_symbol_price(signal.symbol)

        # 可用余额的一定百分比
        position_pct = settings.risk.max_position_size_pct / 100.0
        usable_balance = snapshot.balance.available_balance * position_pct
        leverage = signal.suggested_leverage or settings.trading.leverage

        # 计算合约数量（考虑杠杆）
        notional = usable_balance * leverage
        quantity = notional / price

        # 取整到合理精度（BTC 一般3位小数）
        quantity = round(quantity, 3)
        return quantity

    async def _close_position(
        self, symbol: str, side: Optional[OrderSide]
    ) -> Optional[OrderResult]:
        """平仓"""
        positions = await self._client.get_positions(symbol)
        results = []

        for pos in positions:
            if not pos.is_open:
                continue

            # 平仓方向与持仓方向相反
            if pos.quantity > 0:
                close_side = OrderSide.SELL
                pos_side = PositionSide.LONG
            else:
                close_side = OrderSide.BUY
                pos_side = PositionSide.SHORT

            request = OrderRequest(
                symbol=symbol,
                side=close_side,
                position_side=pos_side,
                order_type=OrderType.MARKET,
                quantity=abs(pos.quantity),
            )
            result = await self._client.place_order(request)
            results.append(result)
            logger.info(f"平仓: {symbol} {pos_side.value} {abs(pos.quantity)}")

        return results[-1] if results else None

    async def _set_stop_loss_take_profit(
        self, signal: TradeSignal, order: OrderResult
    ) -> None:
        """为已成交订单设置止损止盈"""
        settings = get_settings()
        price = order.avg_price or await self._client.get_symbol_price(signal.symbol)

        sl_pct = signal.suggested_stop_loss_pct or settings.risk.stop_loss_pct
        tp_pct = signal.suggested_take_profit_pct or settings.risk.take_profit_pct

        if signal.action == "BUY":
            sl_price = round(price * (1 - sl_pct / 100), 2)
            tp_price = round(price * (1 + tp_pct / 100), 2)
            sl_side = OrderSide.SELL
            pos_side = PositionSide.LONG
        else:
            sl_price = round(price * (1 + sl_pct / 100), 2)
            tp_price = round(price * (1 - tp_pct / 100), 2)
            sl_side = OrderSide.BUY
            pos_side = PositionSide.SHORT

        # 止损单
        try:
            sl_request = OrderRequest(
                symbol=signal.symbol,
                side=sl_side,
                position_side=pos_side,
                order_type=OrderType.STOP_MARKET,
                quantity=order.filled_quantity or order.quantity,
                stop_price=sl_price,
            )
            await self._client.place_order(sl_request)
            logger.info(f"🛡️ 止损已设置: {sl_price}")
        except Exception as e:
            logger.error(f"设置止损失败: {e}")

        # 止盈单
        try:
            tp_request = OrderRequest(
                symbol=signal.symbol,
                side=sl_side,
                position_side=pos_side,
                order_type=OrderType.TAKE_PROFIT_MARKET,
                quantity=order.filled_quantity or order.quantity,
                stop_price=tp_price,
            )
            await self._client.place_order(tp_request)
            logger.info(f"🎯 止盈已设置: {tp_price}")
        except Exception as e:
            logger.error(f"设置止盈失败: {e}")
