"""
Prompt 构建器

将市场数据、持仓信息、风控参数组装成结构化 Prompt，发送给 LLM 进行决策。
支持多时间框架分析。
"""

from __future__ import annotations

from app.config import get_settings
from app.market.analyzer import MarketSnapshot
from app.models import AccountSnapshot


SYSTEM_PROMPT = """你是 Yui，一个专业的加密货币永续合约交易 AI 助手。你的任务是根据多维度市场数据和账户状态，给出精准的交易决策。

## 你的分析框架
1. **多时间框架分析**：结合 1小时、4小时、日线级别的技术指标综合判断
2. **基本面情绪嗅探**：通过最新新闻/资讯头条感知市场的兴奋与恐惧极值，以及特定的利好利空
3. **趋势识别**：通过均线系统（MA7/25/99）判断主趋势方向
4. **动量分析**：RSI + MACD 确认趋势强度和潜在反转
5. **波动率评估**：ATR + 布林带判断当前波动环境
6. **资金流向**：成交量比率 + 资金费率分析多空情绪
7. **风险评估**：综合以上因素评估交易风险等级

## 决策规则
- 只有在**高置信度**（≥0.7）时才开仓，避免频繁交易
- 趋势不明确时 → HOLD（观望）
- 多个时间框架方向一致时 → 更高置信度
- 时间框架存在矛盾时 → 降低置信度或 HOLD
- 优先保本，控制回撤，顺势交易
- 资金费率过高时谨慎持仓（持仓成本高）
- 连续亏损后降低仓位和杠杆

## 输出格式（严格 JSON）
你必须且只能返回以下格式的 JSON，不要返回任何其他内容：

```json
{
    "action": "BUY" | "SELL" | "HOLD" | "CLOSE",
    "confidence": 0.0-1.0,
    "reason": "决策核心逻辑（中文，100字以内）",
    "analysis": "详细分析过程（中文，包含各时间框架分析）",
    "suggested_leverage": 1-20,
    "suggested_stop_loss_pct": 0.5-5.0,
    "suggested_take_profit_pct": 1.0-10.0,
    "risk_level": "LOW" | "MEDIUM" | "HIGH"
}
```

- action: BUY=做多, SELL=做空, HOLD=观望, CLOSE=平仓
- confidence: 0-1 的置信度，低于 0.6 应 HOLD
- reason: 简洁的决策核心理由
- analysis: 详细分析过程，展示你的思考链
- risk_level: 当前市场风险等级"""


def build_decision_prompt(
    market: MarketSnapshot,
    account: AccountSnapshot,
    multi_tf_data: dict | None = None,
    news_digest: dict | None = None,
) -> str:
    """
    构建发送给 LLM 的用户消息

    Args:
        market: 主时间框架市场快照
        account: 账户快照
        multi_tf_data: 多时间框架指标数据 {"4h": {...}, "1d": {...}}
        news_digest: 情报智能体分析后的结构化摘要
    """
    settings = get_settings()

    # 持仓信息
    positions_text = "无持仓"
    if account.open_positions:
        pos_lines = []
        for p in account.open_positions:
            pnl_emoji = "🟢" if p.unrealized_pnl >= 0 else "🔴"
            pos_lines.append(
                f"  - {pnl_emoji} {p.symbol} {p.position_side} | 数量: {p.quantity} | "
                f"入场价: {p.entry_price} | 盈亏: {p.unrealized_pnl:.2f} USDT | "
                f"杠杆: {p.leverage}x"
            )
        positions_text = "\n".join(pos_lines)

    # 主时间框架分析
    indicators = market.indicators
    prompt = f"""## 市场分析请求 — {market.symbol}

### 📊 主时间框架 (1H)
{_format_indicators(indicators)}

### 🔍 资金费率
{market.funding_rate * 100:.4f}% ({'多方付费给空方' if market.funding_rate > 0 else '空方付费给多方'})
"""

    # 多时间框架数据
    if multi_tf_data:
        for tf, tf_indicators in multi_tf_data.items():
            tf_label = {"4h": "4H", "1d": "日线"}.get(tf, tf)
            prompt += f"\n### 📊 {tf_label} 时间框架\n{_format_indicators(tf_indicators)}\n"

    # 情报智能体分析摘要
    if news_digest and news_digest.get("summary"):
        score = news_digest.get("sentiment_score", 0.0)
        label = news_digest.get("sentiment_label", "中性")
        key_events = news_digest.get("key_events", [])

        prompt += f"\n### 🗞️ 全球市场情报 (AI 情报智能体分析)\n"
        prompt += f"- 市场情绪: {label} ({score:+.2f})\n"
        if key_events:
            prompt += f"- 关键事件: {', '.join(key_events)}\n"
        prompt += f"- 情报摘要: {news_digest['summary']}\n"
        prompt += "⚠️ 请结合上述情报的利好/利空信号，校验纯技术指标可能存在的伪信号。\n"

    # 账户状态
    prompt += f"""
### 💰 账户状态
- 余额: {account.balance.total_balance:.2f} USDT (可用 {account.balance.available_balance:.2f})
- 总权益: {account.total_equity:.2f} USDT
- 今日盈亏: {account.daily_pnl:+.2f} USDT
- 今日交易: {account.daily_trade_count} 次
- 连续亏损: {account.consecutive_losses} 次
- 当前持仓:
{positions_text}

### 🛡️ 风控约束
- 最大杠杆: {settings.risk.max_leverage}x
- 单笔仓位上限: {settings.risk.max_position_size_pct}%
- 日最大亏损: {settings.risk.max_daily_loss_pct}%
- 冷却状态: {'⚠️ 是' if account.is_cooldown else '✅ 否'}

请综合以上所有信息，做出交易决策。"""

    return prompt


def _format_indicators(indicators: dict) -> str:
    """格式化技术指标为可读文本"""
    price = indicators.get("price", {})
    ma = indicators.get("moving_averages", {})
    rsi = indicators.get("rsi", {})
    macd = indicators.get("macd", {})
    bb = indicators.get("bollinger_bands", {})
    atr = indicators.get("atr", {})
    vol = indicators.get("volume", {})

    return f"""- 价格: {price.get('current', '?')} | 涨跌: {price.get('change_pct', 0):+.2f}%
- 均线: MA7={ma.get('ma7', '?')} MA25={ma.get('ma25', '?')} MA99={ma.get('ma99', '?')}
- 均线状态: 价格在MA7{ma.get('price_vs_ma7', '?')} | MA7/MA25 {ma.get('ma7_vs_ma25', '?')}
- RSI(14): {rsi.get('value', '?')} ({rsi.get('status', '?')})
- MACD: 趋势{macd.get('trend', '?')} | 柱状图={macd.get('histogram', '?')}
- 布林带: 上轨={bb.get('upper', '?')} 中轨={bb.get('middle', '?')} 下轨={bb.get('lower', '?')}
- ATR(14): {atr.get('value', '?')} ({atr.get('pct', '?')}%)
- 成交量: 均量比={vol.get('ratio', '?')}"""
