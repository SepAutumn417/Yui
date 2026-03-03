"""
AI Agent 协调器

系统核心，协调 DataFeed、市场分析、LLM 决策、风控审查、订单执行的完整交易循环。
"""

from __future__ import annotations

import asyncio
from datetime import datetime
from typing import Optional

from loguru import logger

from app.config import get_settings
from app.execution import ExecutionEngine, get_binance_client
from app.market import MarketAnalyzer, get_data_feed
from app.models import AccountSnapshot, TradeSignal, TradeRecord
from app.risk import RiskManager
from app.strategy import LLMEngine


class AgentState:
    """Agent 运行状态"""

    def __init__(self) -> None:
        self.is_running: bool = False
        self.last_decision: Optional[TradeSignal] = None
        self.last_decision_time: Optional[datetime] = None
        self.trade_history: list[TradeRecord] = []
        self.daily_pnl: float = 0.0
        self.daily_trade_count: int = 0
        self.consecutive_losses: int = 0
        self.total_trades: int = 0
        self.total_pnl: float = 0.0
        self.start_time: Optional[datetime] = None

    def to_dict(self) -> dict:
        return {
            "is_running": self.is_running,
            "last_decision": self.last_decision.model_dump() if self.last_decision else None,
            "last_decision_time": self.last_decision_time.isoformat() if self.last_decision_time else None,
            "daily_pnl": self.daily_pnl,
            "daily_trade_count": self.daily_trade_count,
            "consecutive_losses": self.consecutive_losses,
            "total_trades": self.total_trades,
            "total_pnl": self.total_pnl,
            "start_time": self.start_time.isoformat() if self.start_time else None,
            "recent_trades": [
                t.model_dump() for t in self.trade_history[-10:]
            ],
        }


class AgentCoordinator:
    """AI Agent 协调器 — 交易主循环"""

    def __init__(self) -> None:
        self.state = AgentState()
        self._market = MarketAnalyzer()
        self._llm = LLMEngine()
        self._risk = RiskManager()
        self._executor = ExecutionEngine()
        self._binance = get_binance_client()
        self._data_feed = get_data_feed()
        self._loop_task: Optional[asyncio.Task] = None

        # WebSocket 订阅者（前端实时推送用）
        self._ws_subscribers: list = []

    async def start(self) -> None:
        """启动 Agent 交易循环"""
        if self.state.is_running:
            logger.warning("Agent 已在运行中")
            return

        # 连接币安
        await self._binance.connect()

        # 启动 DataFeed
        settings = get_settings()
        await self._data_feed.start(
            symbols=[settings.trading.symbol],
            intervals=["1m", "5m", "1h"],
        )

        # 注入 DataFeed 到分析器
        self._market.set_data_feed(self._data_feed)

        # 注册行情回调（推送给前端）
        self._data_feed.on_kline(self._on_kline_update)
        self._data_feed.on_ticker(self._on_ticker_update)

        self.state.is_running = True
        self.state.start_time = datetime.now()
        self._loop_task = asyncio.create_task(self._trading_loop())
        logger.info("🚀 Agent 已启动（含实时行情流）")

    async def stop(self) -> None:
        """停止 Agent"""
        self.state.is_running = False
        if self._loop_task:
            self._loop_task.cancel()
            try:
                await self._loop_task
            except asyncio.CancelledError:
                pass
        await self._data_feed.stop()
        await self._binance.disconnect()
        logger.info("⏹️ Agent 已停止")

    async def switch_network(self, testnet: bool) -> None:
        """运行中切换交易网络 (主网/测试网)"""
        settings = get_settings()
        if settings.binance.testnet == testnet:
            return

        logger.info(f"🔄 正在切换币安网络至: {'测试网' if testnet else '主网'}")
        
        # 1. 保存到配置
        settings.binance.testnet = testnet
        try:
            from dotenv import set_key
            from app.config import ROOT_DIR
            set_key(str(ROOT_DIR / ".env"), "BINANCE_TESTNET", str(testnet).lower())
        except Exception as e:
            logger.error(f"无法保存网络配置到 .env: {e}")

        # 2. 清理现有连接
        was_running = self.state.is_running
        if was_running:
            await self.stop()
        else:
            await self._data_feed.stop()
            await self._binance.disconnect()

        # 3. 重新建立基础连接
        await self._binance.connect()

        # 4. 如果之前在运行，则恢复运行
        if was_running:
            await self.start()

    # ─────────────────── WS 订阅管理 ───────────────────

    def add_ws_subscriber(self, ws) -> None:
        """添加前端 WebSocket 订阅者"""
        self._ws_subscribers.append(ws)

    def remove_ws_subscriber(self, ws) -> None:
        """移除前端 WebSocket 订阅者"""
        if ws in self._ws_subscribers:
            self._ws_subscribers.remove(ws)

    async def _broadcast_to_subscribers(self, event: str, data: dict) -> None:
        """向所有前端 WS 订阅者广播"""
        import json
        message = json.dumps({"event": event, "data": data}, default=str)
        dead = []
        for ws in self._ws_subscribers:
            try:
                await ws.send_text(message)
            except Exception:
                dead.append(ws)
        for ws in dead:
            self.remove_ws_subscriber(ws)

    # ─────────────────── 行情回调 ───────────────────

    async def _on_kline_update(self, kline) -> None:
        """K 线更新回调 — 推送给前端"""
        await self._broadcast_to_subscribers("kline", kline.to_dict())

    async def _on_ticker_update(self, ticker) -> None:
        """Ticker 更新回调 — 推送给前端"""
        await self._broadcast_to_subscribers("ticker", ticker.to_dict())

    # ─────────────────── 交易循环 ───────────────────

    async def _trading_loop(self) -> None:
        """交易主循环"""
        settings = get_settings()
        interval = settings.trading.trade_interval_seconds

        while self.state.is_running:
            try:
                await self._execute_one_cycle()
            except Exception as e:
                logger.error(f"交易循环异常: {e}")

            await asyncio.sleep(interval)

    async def _execute_one_cycle(self) -> None:
        """执行一个完整的交易决策周期"""
        settings = get_settings()
        symbol = settings.trading.symbol

        logger.info(f"━━━ 开始新的决策周期 [{symbol}] ━━━")

        # 1. 获取市场快照
        market = await self._market.get_market_snapshot(symbol)
        logger.info(f"📊 市场({market.data_source}): {market.market_summary}")

        # 2. 获取账户状态
        account = await self._binance.get_account_snapshot()
        account.daily_pnl = self.state.daily_pnl
        account.daily_trade_count = self.state.daily_trade_count
        account.consecutive_losses = self.state.consecutive_losses

        # 3. LLM 决策
        signal = await self._llm.make_decision(market, account)
        self.state.last_decision = signal
        self.state.last_decision_time = datetime.now()

        # 4. 风控审查
        risk_result = self._risk.check(signal, account)

        record = TradeRecord(
            signal=signal,
            risk_approved=risk_result.approved,
            risk_reject_reason=risk_result.reason if not risk_result.approved else None,
        )

        # 推送决策事件给前端
        await self._broadcast_to_subscribers("decision", {
            "signal": signal.model_dump(),
            "risk_approved": risk_result.approved,
            "risk_reason": risk_result.reason,
        })

        # 持久化决策日志
        try:
            from app.database import save_trade_record, save_decision_log
            await save_decision_log(signal)
        except Exception as e:
            logger.warning(f"保存决策日志失败: {e}")

        if not risk_result.approved:
            logger.warning(f"🛡️ 风控拒绝: {risk_result.reason}")
            self.state.trade_history.append(record)
            # 持久化被拒绝的记录
            try:
                await save_trade_record(signal, False, risk_result.reason)
            except Exception as e:
                logger.warning(f"保存交易记录失败: {e}")
            return

        # 5. 执行订单
        if signal.action != "HOLD":
            result = await self._executor.execute_signal(signal)
            record.order = result
            self.state.daily_trade_count += 1
            self.state.total_trades += 1

            if result and result.realized_pnl != 0:
                self.state.daily_pnl += result.realized_pnl
                self.state.total_pnl += result.realized_pnl
                record.pnl = result.realized_pnl

                if result.realized_pnl < 0:
                    self.state.consecutive_losses += 1
                else:
                    self.state.consecutive_losses = 0

            # 推送交易结果
            if result:
                await self._broadcast_to_subscribers("trade", result.model_dump())

            # 持久化交易记录
            try:
                await save_trade_record(
                    signal, True, "",
                    order_result=result,
                    pnl=record.pnl,
                )
            except Exception as e:
                logger.warning(f"保存交易记录失败: {e}")

        self.state.trade_history.append(record)
        logger.info("━━━ 决策周期结束 ━━━\n")

    async def execute_once(self) -> dict:
        """手动执行一次决策（API 调用）"""
        if not self._binance.is_connected:
            await self._binance.connect()
        await self._execute_one_cycle()
        return self.state.to_dict()


# 全局单例
_agent: Optional[AgentCoordinator] = None


def get_agent() -> AgentCoordinator:
    global _agent
    if _agent is None:
        _agent = AgentCoordinator()
    return _agent
