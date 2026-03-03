"""
币安客户端封装

提供对币安合约 API 的统一访问接口，支持测试网和主网切换。
"""

from __future__ import annotations

from datetime import datetime
from typing import Optional

from binance import AsyncClient, BinanceSocketManager
from loguru import logger

from app.config import get_settings
from app.models import (
    BalanceInfo,
    PositionInfo,
    AccountSnapshot,
    OrderRequest,
    OrderResult,
    OrderSide,
    OrderStatus,
    OrderType,
    PositionSide,
)


class BinanceClient:
    """币安合约 API 客户端"""

    def __init__(self) -> None:
        self._client: Optional[AsyncClient] = None
        self._socket_manager: Optional[BinanceSocketManager] = None

    @property
    def is_connected(self) -> bool:
        """判断客户端是否已连接且 Session 存活"""
        if self._client is None:
            return False
        if hasattr(self._client, "session") and self._client.session:
            return not self._client.session.closed
        return True

    async def connect(self) -> None:
        """初始化连接"""
        # 如果已经存在旧的且损坏的 client，先清理
        if self._client and not self.is_connected:
            try:
                await self._client.close_connection()
            except Exception:
                pass
            
        settings = get_settings()
        api_key, api_secret, is_testnet = settings.binance.get_active_credentials()
        self._client = await AsyncClient.create(
            api_key=api_key,
            api_secret=api_secret,
            testnet=is_testnet,
        )
        self._socket_manager = BinanceSocketManager(self._client)
        net = "测试网" if is_testnet else "主网"
        logger.info(f"币安客户端已连接 ({net})")
        net = "测试网" if settings.binance.testnet else "主网"
        logger.info(f"币安客户端已连接 ({net})")

    async def disconnect(self) -> None:
        """关闭连接"""
        if self._client:
            await self._client.close_connection()
            self._client = None
            logger.info("币安客户端已断开")

    @property
    def client(self) -> AsyncClient:
        if not self.is_connected:
            raise RuntimeError("币安客户端未初始化或 Session 已关闭，请先调用 connect()")
        return self._client  # type: ignore

    # ─────────────────── 账户信息 ───────────────────

    async def get_account_balance(self) -> BalanceInfo:
        """获取 USDT 余额"""
        balances = await self.client.futures_account_balance()
        for b in balances:
            if b["asset"] == "USDT":
                return BalanceInfo(
                    asset="USDT",
                    total_balance=float(b["balance"]),
                    available_balance=float(b["availableBalance"]),
                )
        return BalanceInfo()

    async def get_positions(self, symbol: Optional[str] = None) -> list[PositionInfo]:
        """获取持仓信息"""
        positions_data = await self.client.futures_position_information(
            symbol=symbol
        ) if symbol else await self.client.futures_position_information()

        positions = []
        for p in positions_data:
            qty = float(p.get("positionAmt", 0))
            if abs(qty) > 0:  # 只返回有仓位的
                positions.append(PositionInfo(
                    symbol=p.get("symbol", ""),
                    position_side=p.get("positionSide", "BOTH"),
                    quantity=qty,
                    entry_price=float(p.get("entryPrice", 0)),
                    mark_price=float(p.get("markPrice", 0)),
                    unrealized_pnl=float(p.get("unRealizedProfit", 0)),
                    leverage=int(p.get("leverage", 1)),
                    margin_type=p.get("marginType", "cross"),
                    liquidation_price=float(p.get("liquidationPrice", 0)),
                ))
        return positions

    async def get_account_snapshot(self) -> AccountSnapshot:
        """获取完整账户快照"""
        balance = await self.get_account_balance()
        positions = await self.get_positions()
        total_unrealized = sum(p.unrealized_pnl for p in positions)

        return AccountSnapshot(
            balance=balance,
            positions=positions,
            total_equity=balance.total_balance + total_unrealized,
        )

    # ─────────────────── 订单操作 ───────────────────

    async def place_order(self, request: OrderRequest) -> OrderResult:
        """下单"""
        settings = get_settings()

        # 设置杠杆
        try:
            await self.client.futures_change_leverage(
                symbol=request.symbol,
                leverage=request.leverage,
            )
        except Exception as e:
            logger.warning(f"设置杠杆失败: {e}")

        # 构建下单参数
        params = {
            "symbol": request.symbol,
            "side": request.side.value,
            "positionSide": request.position_side.value,
            "type": request.order_type.value,
            "quantity": request.quantity,
        }

        if request.order_type == OrderType.LIMIT:
            params["price"] = request.price
            params["timeInForce"] = "GTC"
        elif request.order_type in (OrderType.STOP_MARKET, OrderType.TAKE_PROFIT_MARKET):
            params["stopPrice"] = request.stop_price

        logger.info(f"下单: {request.side.value} {request.quantity} {request.symbol}")

        try:
            result = await self.client.futures_create_order(**params)
            return OrderResult(
                order_id=str(result["orderId"]),
                symbol=result["symbol"],
                side=OrderSide(result["side"]),
                position_side=PositionSide(result["positionSide"]),
                order_type=OrderType(result["type"]),
                quantity=float(result["origQty"]),
                filled_quantity=float(result.get("executedQty", 0)),
                price=float(result.get("price", 0)),
                avg_price=float(result.get("avgPrice", 0)),
                status=OrderStatus.FILLED if result["status"] == "FILLED" else OrderStatus.SUBMITTED,
                raw_response=result,
            )
        except Exception as e:
            logger.error(f"下单失败: {e}")
            return OrderResult(
                order_id="",
                symbol=request.symbol,
                side=request.side,
                position_side=request.position_side,
                order_type=request.order_type,
                quantity=request.quantity,
                status=OrderStatus.FAILED,
            )

    async def cancel_order(self, symbol: str, order_id: str) -> bool:
        """撤单"""
        try:
            await self.client.futures_cancel_order(
                symbol=symbol, orderId=order_id
            )
            logger.info(f"已撤单: {order_id}")
            return True
        except Exception as e:
            logger.error(f"撤单失败: {e}")
            return False

    async def get_symbol_price(self, symbol: str) -> float:
        """获取当前价格"""
        ticker = await self.client.futures_symbol_ticker(symbol=symbol)
        return float(ticker["price"])

    async def get_klines(
        self,
        symbol: str,
        interval: str = "1h",
        limit: int = 100,
    ) -> list[dict]:
        """获取 K 线数据"""
        klines = await self.client.futures_klines(
            symbol=symbol,
            interval=interval,
            limit=limit,
        )
        return [
            {
                "timestamp": k[0],
                "open": float(k[1]),
                "high": float(k[2]),
                "low": float(k[3]),
                "close": float(k[4]),
                "volume": float(k[5]),
                "close_time": k[6],
                "quote_volume": float(k[7]),
                "trades": k[8],
            }
            for k in klines
        ]

    async def get_funding_rate(self, symbol: str) -> float:
        """获取资金费率"""
        info = await self.client.futures_funding_rate(symbol=symbol, limit=1)
        if info:
            return float(info[-1]["fundingRate"])
        return 0.0


# 全局单例
_binance_client: Optional[BinanceClient] = None


def get_binance_client() -> BinanceClient:
    global _binance_client
    if _binance_client is None:
        _binance_client = BinanceClient()
    return _binance_client
