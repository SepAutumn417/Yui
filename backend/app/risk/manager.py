"""
风控管理器

执行所有风控检查，决定交易信号是否允许执行。
"""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Optional

from loguru import logger

from app.config import get_settings
from app.models import AccountSnapshot, TradeSignal


class RiskCheckResult:
    """风控检查结果"""

    def __init__(self, approved: bool, reason: str = "") -> None:
        self.approved = approved
        self.reason = reason

    def __bool__(self) -> bool:
        return self.approved


class RiskManager:
    """风控管理器"""

    def __init__(self) -> None:
        self._settings = get_settings()

    def check(self, signal: TradeSignal, account: AccountSnapshot) -> RiskCheckResult:
        """
        综合风控检查

        依次检查：
        1. 冷却期
        2. 日亏损限制
        3. 置信度门槛
        4. 杠杆限制
        5. 持仓数量限制
        """
        if signal.action == "HOLD":
            return RiskCheckResult(True, "观望信号，无需风控")

        # 1. 冷却期检查
        if account.is_cooldown:
            return RiskCheckResult(
                False,
                f"处于冷却期，至 {account.cooldown_until}",
            )

        # 2. 连续亏损检查
        risk = self._settings.risk
        if account.consecutive_losses >= risk.cooldown_after_consecutive_losses:
            return RiskCheckResult(
                False,
                f"连续亏损 {account.consecutive_losses} 次，触发冷却机制",
            )

        # 3. 日亏损限制
        if account.balance.total_balance > 0:
            daily_loss_pct = abs(account.daily_pnl) / account.balance.total_balance * 100
            if account.daily_pnl < 0 and daily_loss_pct >= risk.max_daily_loss_pct:
                return RiskCheckResult(
                    False,
                    f"日亏损已达 {daily_loss_pct:.2f}%，超过限制 {risk.max_daily_loss_pct}%",
                )

        # 4. 置信度门槛
        if signal.confidence < 0.6:
            return RiskCheckResult(
                False,
                f"置信度 {signal.confidence:.2f} 低于阈值 0.6",
            )

        # 5. 杠杆限制
        if signal.suggested_leverage and signal.suggested_leverage > risk.max_leverage:
            logger.warning(
                f"杠杆 {signal.suggested_leverage}x 超过限制 {risk.max_leverage}x，将使用最大杠杆"
            )
            signal.suggested_leverage = risk.max_leverage

        # 6. 最大持仓数量
        if signal.action in ("BUY", "SELL"):
            open_count = len(account.open_positions)
            if open_count >= self._settings.trading.max_open_positions:
                return RiskCheckResult(
                    False,
                    f"当前持仓 {open_count} 已达上限 {self._settings.trading.max_open_positions}",
                )

        logger.info(f"✅ 风控通过: {signal.action} {signal.symbol}")
        return RiskCheckResult(True, "所有检查通过")

    def reload_config(self) -> None:
        """重新加载风控配置（Web 编辑后调用）"""
        self._settings = get_settings()
        # 强制重新创建 Settings 单例以加载最新 YAML
        from app.config import Settings
        Settings._instance = None
        self._settings = get_settings()
        logger.info("风控配置已重新加载")
