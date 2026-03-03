"""
币安 WebSocket 实时行情接收

提供 K 线、Ticker、深度数据的实时推送，并维护本地缓存。
"""

from __future__ import annotations

import asyncio
import json
from datetime import datetime
from typing import Any, Callable, Optional

from binance import AsyncClient, BinanceSocketManager
from loguru import logger

from app.config import get_settings
from app.execution.binance_client import get_binance_client


class KlineData:
    """K 线数据结构"""

    __slots__ = (
        "symbol", "interval", "open_time", "close_time",
        "open", "high", "low", "close", "volume",
        "quote_volume", "trades", "is_closed",
    )

    def __init__(self, data: dict | Any) -> None:
        if not data:
            data = {}
        k = data.get("k", data)
        self.symbol: str = k.get("s", "")
        self.interval: str = k.get("i", "")
        self.open_time: int = k.get("t", 0)
        self.close_time: int = k.get("T", 0)
        self.open: float = float(k.get("o", 0))
        self.high: float = float(k.get("h", 0))
        self.low: float = float(k.get("l", 0))
        self.close: float = float(k.get("c", 0))
        self.volume: float = float(k.get("v", 0))
        self.quote_volume: float = float(k.get("q", 0))
        self.trades: int = int(k.get("n", 0))
        self.is_closed: bool = k.get("x", False)

    def to_dict(self) -> dict:
        return {
            "symbol": self.symbol,
            "interval": self.interval,
            "open_time": self.open_time,
            "close_time": self.close_time,
            "open": self.open,
            "high": self.high,
            "low": self.low,
            "close": self.close,
            "volume": self.volume,
            "quote_volume": self.quote_volume,
            "trades": self.trades,
            "is_closed": self.is_closed,
        }


class TickerData:
    """24h Ticker 数据"""

    __slots__ = (
        "symbol", "price", "price_change_pct",
        "high", "low", "volume", "quote_volume",
    )

    def __init__(self, data: dict | Any) -> None:
        if not data:
            data = {}
        self.symbol: str = data.get("s", "")
        self.price: float = float(data.get("c", 0))
        self.price_change_pct: float = float(data.get("P", 0))
        self.high: float = float(data.get("h", 0))
        self.low: float = float(data.get("l", 0))
        self.volume: float = float(data.get("v", 0))
        self.quote_volume: float = float(data.get("q", 0))

    def to_dict(self) -> dict:
        return {
            "symbol": self.symbol,
            "price": self.price,
            "price_change_pct": self.price_change_pct,
            "high": self.high,
            "low": self.low,
            "volume": self.volume,
            "quote_volume": self.quote_volume,
        }


class MarketDataFeed:
    """
    币安 WebSocket 实时行情管理器

    功能：
    - 订阅 K 线、Ticker 流
    - 维护最新行情缓存
    - 通过回调通知订阅者
    """

    def __init__(self) -> None:
        self._binance = get_binance_client()
        self._socket_manager: Optional[BinanceSocketManager] = None
        self._running: bool = False
        self._tasks: list[asyncio.Task] = []

        # 行情缓存
        self._latest_kline: dict[str, KlineData] = {}        # symbol -> latest kline
        self._latest_ticker: dict[str, TickerData] = {}       # symbol -> latest ticker
        self._kline_history: dict[str, list[dict]] = {}       # symbol -> kline list
        self._latest_price: dict[str, float] = {}             # symbol -> price

        # 回调函数
        self._on_kline_callbacks: list[Callable] = []
        self._on_ticker_callbacks: list[Callable] = []

    # ─────────────────── 启动 / 停止 ───────────────────

    async def start(self, symbols: list[str] | None = None, intervals: list[str] | None = None) -> None:
        """启动数据流"""
        if self._running:
            logger.warning("DataFeed 已在运行中")
            return

        settings = get_settings()
        if symbols is None:
            symbols = [settings.trading.symbol.lower()]
        else:
            symbols = [s.lower() for s in symbols]

        if intervals is None:
            intervals = ["1m", "5m", "1h"]

        # 确保币安客户端已连接
        if not self._binance._client:
            await self._binance.connect()

        self._socket_manager = BinanceSocketManager(self._binance.client)
        self._running = True

        # 加载历史 K 线到缓存
        for symbol in symbols:
            await self._load_kline_history(symbol.upper())

        # 启动流
        for symbol in symbols:
            for interval in intervals:
                task = asyncio.create_task(
                    self._kline_stream(symbol, interval)
                )
                self._tasks.append(task)

            # Ticker 流
            task = asyncio.create_task(self._ticker_stream(symbol))
            self._tasks.append(task)

        logger.info(f"📡 DataFeed 已启动: symbols={symbols}, intervals={intervals}")

    async def stop(self) -> None:
        """停止数据流"""
        self._running = False
        for task in self._tasks:
            task.cancel()
            try:
                await task
            except asyncio.CancelledError:
                pass
        self._tasks.clear()
        logger.info("📡 DataFeed 已停止")

    # ─────────────────── 缓存访问 ───────────────────

    def get_latest_price(self, symbol: str) -> float:
        """获取最新价格"""
        return self._latest_price.get(symbol.upper(), 0.0)

    def get_latest_kline(self, symbol: str) -> Optional[KlineData]:
        """获取最新 K 线"""
        return self._latest_kline.get(symbol.upper())

    def get_latest_ticker(self, symbol: str) -> Optional[TickerData]:
        """获取最新 Ticker"""
        return self._latest_ticker.get(symbol.upper())

    def get_kline_history(self, symbol: str) -> list[dict]:
        """获取 K 线历史缓存（用于计算技术指标）"""
        return self._kline_history.get(symbol.upper(), [])

    # ─────────────────── 回调注册 ───────────────────

    def on_kline(self, callback: Callable) -> None:
        """注册 K 线更新回调"""
        self._on_kline_callbacks.append(callback)

    def on_ticker(self, callback: Callable) -> None:
        """注册 Ticker 更新回调"""
        self._on_ticker_callbacks.append(callback)

    # ─────────────────── 内部流处理 ───────────────────

    async def _load_kline_history(self, symbol: str, interval: str = "1h", limit: int = 100) -> None:
        """加载历史 K 线到缓存"""
        try:
            from typing import cast
            klines = cast(list[dict[str, Any]], await self._binance.get_klines(symbol, interval, limit))
            self._kline_history[symbol] = klines
            if klines:
                self._latest_price[symbol] = klines[-1]["close"]
            logger.info(f"已加载 {symbol} 历史K线: {len(klines)} 条")
        except Exception as e:
            logger.error(f"加载K线历史失败: {e}")

    async def _kline_stream(self, symbol: str, interval: str) -> None:
        """K 线 WebSocket 流"""
        symbol_upper = symbol.upper()

        while self._running:
            try:
                async with self._socket_manager.kline_futures_socket(
                    symbol=symbol, interval=interval
                ) as stream:
                    logger.info(f"K线流已连接: {symbol_upper} {interval}")
                    while self._running:
                        msg = await stream.recv()
                        if msg is None:
                            break

                        kline = KlineData(msg)
                        self._latest_kline[symbol_upper] = kline
                        self._latest_price[symbol_upper] = kline.close

                        # K 线收盘时更新历史
                        if kline.is_closed and interval == "1h":
                            self._append_to_history(symbol_upper, kline)

                        # 触发回调
                        for cb in self._on_kline_callbacks:
                            try:
                                await cb(kline) if asyncio.iscoroutinefunction(cb) else cb(kline)
                            except Exception as e:
                                logger.error(f"K线回调异常: {e}")

            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error(f"K线流异常 ({symbol_upper} {interval}): {e}")
                if self._running:
                    logger.info("5秒后重连...")
                    await asyncio.sleep(5)

    async def _ticker_stream(self, symbol: str) -> None:
        """Ticker WebSocket 流"""
        symbol_upper = symbol.upper()

        while self._running:
            try:
                async with self._socket_manager.symbol_ticker_futures_socket(
                    symbol=symbol
                ) as stream:
                    logger.info(f"Ticker流已连接: {symbol_upper}")
                    while self._running:
                        msg = await stream.recv()
                        if msg is None:
                            break

                        ticker = TickerData(msg)
                        self._latest_ticker[symbol_upper] = ticker
                        self._latest_price[symbol_upper] = ticker.price

                        for cb in self._on_ticker_callbacks:
                            try:
                                await cb(ticker) if asyncio.iscoroutinefunction(cb) else cb(ticker)
                            except Exception as e:
                                logger.error(f"Ticker回调异常: {e}")

            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error(f"Ticker流异常 ({symbol_upper}): {e}")
                if self._running:
                    logger.info("5秒后重连...")
                    await asyncio.sleep(5)

    def _append_to_history(self, symbol: str, kline: KlineData) -> None:
        """将收盘 K 线追加到历史缓存"""
        if symbol not in self._kline_history:
            self._kline_history[symbol] = []

        history: list[dict[str, Any]] = self._kline_history[symbol]
        new_bar = {
            "timestamp": kline.open_time,
            "open": kline.open,
            "high": kline.high,
            "low": kline.low,
            "close": kline.close,
            "volume": kline.volume,
            "close_time": kline.close_time,
            "quote_volume": kline.quote_volume,
            "trades": kline.trades,
        }

        # 如果最后一条的 timestamp 相同则替换，否则追加
        if history and history[-1]["timestamp"] == kline.open_time:
            history[-1] = new_bar
        else:
            history.append(new_bar)

        # 保持最多 200 条
        if len(history) > 200:
            from typing import cast
            self._kline_history[symbol] = cast(list[dict[str, Any]], history[-200:])


# 全局单例
_data_feed: Optional[MarketDataFeed] = None


def get_data_feed() -> MarketDataFeed:
    global _data_feed
    if _data_feed is None:
        _data_feed = MarketDataFeed()
    return _data_feed
