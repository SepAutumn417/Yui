"""
市场分析模块 — 技术指标计算
"""

from __future__ import annotations

from typing import Optional

import pandas as pd
import pandas_ta as ta
from loguru import logger


def calculate_indicators(klines: list[dict]) -> dict:
    """
    根据 K 线数据计算多维度技术指标

    返回一个结构化的指标字典，供 LLM 分析使用。
    """
    df = pd.DataFrame(klines)
    df.columns = ["timestamp", "open", "high", "low", "close", "volume",
                   "close_time", "quote_volume", "trades"]

    result = {}

    # 移动平均线
    df["ma7"] = ta.sma(df["close"], length=7)
    df["ma25"] = ta.sma(df["close"], length=25)
    df["ma99"] = ta.sma(df["close"], length=99)
    df["ema12"] = ta.ema(df["close"], length=12)
    df["ema26"] = ta.ema(df["close"], length=26)

    latest = df.iloc[-1]

    result["moving_averages"] = {
        "ma7": round(latest["ma7"], 2) if pd.notna(latest["ma7"]) else None,
        "ma25": round(latest["ma25"], 2) if pd.notna(latest["ma25"]) else None,
        "ma99": round(latest["ma99"], 2) if pd.notna(latest["ma99"]) else None,
        "ema12": round(latest["ema12"], 2) if pd.notna(latest["ema12"]) else None,
        "ema26": round(latest["ema26"], 2) if pd.notna(latest["ema26"]) else None,
        "price_vs_ma7": "上方" if latest["close"] > (latest["ma7"] or 0) else "下方",
        "price_vs_ma25": "上方" if latest["close"] > (latest["ma25"] or 0) else "下方",
        "ma7_vs_ma25": "金叉" if (latest["ma7"] or 0) > (latest["ma25"] or 0) else "死叉",
    }

    # RSI
    rsi = ta.rsi(df["close"], length=14)
    result["rsi"] = {
        "value": round(rsi.iloc[-1], 2) if rsi is not None and pd.notna(rsi.iloc[-1]) else None,
        "status": _rsi_status(rsi.iloc[-1]) if rsi is not None and pd.notna(rsi.iloc[-1]) else "未知",
    }

    # MACD
    macd_df = ta.macd(df["close"])
    if macd_df is not None:
        macd_latest = macd_df.iloc[-1]
        result["macd"] = {
            "macd": round(macd_latest.iloc[0], 4),
            "signal": round(macd_latest.iloc[1], 4),
            "histogram": round(macd_latest.iloc[2], 4),
            "trend": "看涨" if macd_latest.iloc[2] > 0 else "看跌",
        }

    # 布林带
    bbands = ta.bbands(df["close"], length=20)
    if bbands is not None:
        bb_latest = bbands.iloc[-1]
        result["bollinger_bands"] = {
            "upper": round(bb_latest.iloc[0], 2),
            "middle": round(bb_latest.iloc[1], 2),
            "lower": round(bb_latest.iloc[2], 2),
            "bandwidth": round(bb_latest.iloc[3], 4) if len(bb_latest) > 3 else None,
        }

    # ATR (平均真实波幅)
    atr = ta.atr(df["high"], df["low"], df["close"], length=14)
    if atr is not None and pd.notna(atr.iloc[-1]):
        result["atr"] = {
            "value": round(atr.iloc[-1], 2),
            "pct": round(atr.iloc[-1] / latest["close"] * 100, 4),
        }

    # 成交量分析
    vol_sma = ta.sma(df["volume"], length=20)
    result["volume"] = {
        "current": round(latest["volume"], 2),
        "avg_20": round(vol_sma.iloc[-1], 2) if vol_sma is not None and pd.notna(vol_sma.iloc[-1]) else None,
        "ratio": round(latest["volume"] / vol_sma.iloc[-1], 2) if vol_sma is not None and vol_sma.iloc[-1] > 0 else None,
    }

    # 价格信息
    result["price"] = {
        "current": round(latest["close"], 2),
        "open": round(latest["open"], 2),
        "high": round(latest["high"], 2),
        "low": round(latest["low"], 2),
        "change_pct": round((latest["close"] - latest["open"]) / latest["open"] * 100, 4),
    }

    return result


def _rsi_status(rsi_value: float) -> str:
    if rsi_value >= 70:
        return "超买"
    elif rsi_value <= 30:
        return "超卖"
    elif rsi_value >= 60:
        return "偏强"
    elif rsi_value <= 40:
        return "偏弱"
    return "中性"
