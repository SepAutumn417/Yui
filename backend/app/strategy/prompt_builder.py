"""
Prompt 构建器

将市场数据、持仓信息、风控参数组装成结构化 Prompt，发送给 LLM 进行决策。
"""

from __future__ import annotations

from app.config import get_settings
from app.market.analyzer import MarketSnapshot
from app.models import AccountSnapshot


SYSTEM_PROMPT = """你是一个专业的加密货币永续合约交易 AI 助手。你的任务是根据市场数据和账户状态，给出精准的交易决策。

## 你的职责
1. 分析市场技术指标，判断趋势方向和强度
2. 结合资金费率、成交量等微观结构数据
3. 考虑当前持仓状况和风控限制
4. 给出明确的交易指令

## 决策规则
- 只有在**高置信度**时才开仓，避免频繁交易
- 优先保本，控制回撤
- 顺势交易，不抄底摸顶
- 注意资金费率对持仓成本的影响
- 当市场方向不明确时，建议 HOLD（观望）

## 输出格式（严格 JSON）
你必须且只能返回以下格式的 JSON，不要返回任何其他内容：

```json
{
    "action": "BUY" | "SELL" | "HOLD" | "CLOSE",
    "confidence": 0.0-1.0,
    "reason": "决策理由（中文）",
    "suggested_leverage": 1-20,
    "suggested_stop_loss_pct": 0.5-5.0,
    "suggested_take_profit_pct": 1.0-10.0
}
```

- action: BUY=做多, SELL=做空, HOLD=观望不操作, CLOSE=平掉当前仓位
- confidence: 0-1 之间的置信度，低于 0.6 建议 HOLD
- reason: 用中文简述决策的核心逻辑
- suggested_leverage: 建议杠杆倍数
- suggested_stop_loss_pct: 建议止损百分比
- suggested_take_profit_pct: 建议止盈百分比"""


def build_decision_prompt(
    market: MarketSnapshot,
    account: AccountSnapshot,
) -> str:
    """构建发送给 LLM 的用户消息"""
    settings = get_settings()

    # 持仓信息
    positions_text = "无持仓"
    if account.open_positions:
        pos_lines = []
        for p in account.open_positions:
            pos_lines.append(
                f"  - {p.symbol} {p.position_side} | 数量: {p.quantity} | "
                f"入场价: {p.entry_price} | 当前盈亏: {p.unrealized_pnl:.2f} USDT"
            )
        positions_text = "\n".join(pos_lines)

    prompt = f"""## 当前市场状况 — {market.symbol}

### 市场概述
{market.market_summary}

### 技术指标详情
- **价格**: 当前 {market.price.get('current', '?')} | 开盘 {market.price.get('open', '?')} | 最高 {market.price.get('high', '?')} | 最低 {market.price.get('low', '?')}
- **涨跌幅**: {market.price.get('change_pct', 0):.2f}%
- **均线**: MA7={market.indicators.get('moving_averages', {}).get('ma7', '?')} | MA25={market.indicators.get('moving_averages', {}).get('ma25', '?')} | MA99={market.indicators.get('moving_averages', {}).get('ma99', '?')}
- **RSI(14)**: {market.indicators.get('rsi', {}).get('value', '?')} ({market.indicators.get('rsi', {}).get('status', '?')})
- **MACD**: 趋势{market.indicators.get('macd', {}).get('trend', '?')} | 柱状图={market.indicators.get('macd', {}).get('histogram', '?')}
- **布林带**: 上轨={market.indicators.get('bollinger_bands', {}).get('upper', '?')} | 中轨={market.indicators.get('bollinger_bands', {}).get('middle', '?')} | 下轨={market.indicators.get('bollinger_bands', {}).get('lower', '?')}
- **ATR(14)**: {market.indicators.get('atr', {}).get('value', '?')} ({market.indicators.get('atr', {}).get('pct', '?')}%)
- **成交量**: 当前={market.indicators.get('volume', {}).get('current', '?')} | 均量比={market.indicators.get('volume', {}).get('ratio', '?')}
- **资金费率**: {market.funding_rate * 100:.4f}%

### 账户状态
- **余额**: {account.balance.total_balance:.2f} USDT (可用 {account.balance.available_balance:.2f} USDT)
- **总权益**: {account.total_equity:.2f} USDT
- **今日盈亏**: {account.daily_pnl:.2f} USDT
- **今日交易次数**: {account.daily_trade_count}
- **连续亏损次数**: {account.consecutive_losses}
- **当前持仓**:
{positions_text}

### 风控限制
- 最大杠杆: {settings.risk.max_leverage}x
- 单笔仓位上限: {settings.risk.max_position_size_pct}%
- 日最大亏损: {settings.risk.max_daily_loss_pct}%
- 冷却状态: {'是' if account.is_cooldown else '否'}

请根据以上信息做出交易决策。"""

    return prompt
