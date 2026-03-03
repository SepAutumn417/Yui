"""
REST API 路由

提供给前端看板和外部调用的 HTTP API。
"""

from __future__ import annotations

from fastapi import APIRouter, HTTPException
from loguru import logger

from app.agent import get_agent
from app.config import get_settings
from app.execution import get_binance_client
from app.market import get_data_feed

router = APIRouter(prefix="/api", tags=["trading"])


# ─────────────────── Agent 控制 ───────────────────

@router.post("/agent/start")
async def start_agent():
    """启动 AI Agent"""
    agent = get_agent()
    await agent.start()
    return {"status": "started", "message": "Agent 已启动"}


@router.post("/agent/stop")
async def stop_agent():
    """停止 AI Agent"""
    agent = get_agent()
    await agent.stop()
    return {"status": "stopped", "message": "Agent 已停止"}


@router.get("/agent/status")
async def get_agent_status():
    """获取 Agent 运行状态"""
    agent = get_agent()
    return agent.state.to_dict()


@router.post("/agent/execute-once")
async def execute_once():
    """手动执行一次交易决策"""
    try:
        agent = get_agent()
        result = await agent.execute_once()
        return result
    except Exception as e:
        logger.error(f"执行决策失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


# ─────────────────── 账户信息 ───────────────────

@router.get("/account/balance")
async def get_balance():
    """获取账户余额"""
    try:
        client = get_binance_client()
        if not client.is_connected:
            await client.connect()
        balance = await client.get_account_balance()
        return balance.model_dump()
    except Exception as e:
        logger.error(f"获取账户余额失败: {e}")
        from app.models import BalanceInfo
        return BalanceInfo().model_dump()


@router.get("/account/positions")
async def get_positions():
    """获取当前持仓"""
    try:
        client = get_binance_client()
        if not client.is_connected:
            await client.connect()
        positions = await client.get_positions()
        return [p.model_dump() for p in positions]
    except Exception as e:
        logger.error(f"获取持仓失败: {e}")
        return []


@router.get("/account/snapshot")
async def get_account_snapshot():
    """获取完整账户快照"""
    try:
        client = get_binance_client()
        if not client.is_connected:
            await client.connect()
        snapshot = await client.get_account_snapshot()
        return snapshot.model_dump()
    except Exception as e:
        logger.error(f"获取账户快照失败: {e}")
        from app.models import AccountSnapshot
        return AccountSnapshot().model_dump()


# ─────────────────── 市场数据 ───────────────────

@router.get("/market/price/{symbol}")
async def get_price(symbol: str = "BTCUSDT"):
    """获取当前价格"""
    client = get_binance_client()
    if not client._client:
        await client.connect()
    price = await client.get_symbol_price(symbol)
    return {"symbol": symbol, "price": price}


@router.get("/market/snapshot/{symbol}")
async def get_market_snapshot(symbol: str = "BTCUSDT"):
    """获取市场状态快照"""
    from app.market import MarketAnalyzer
    analyzer = MarketAnalyzer()
    # 尝试注入 DataFeed
    data_feed = get_data_feed()
    analyzer.set_data_feed(data_feed)
    snapshot = await analyzer.get_market_snapshot(symbol)
    return snapshot.model_dump()


@router.get("/market/realtime/{symbol}")
async def get_realtime_data(symbol: str = "BTCUSDT"):
    """获取 DataFeed 实时缓存数据"""
    data_feed = get_data_feed()
    kline = data_feed.get_latest_kline(symbol.upper())
    ticker = data_feed.get_latest_ticker(symbol.upper())
    return {
        "symbol": symbol.upper(),
        "price": data_feed.get_latest_price(symbol.upper()),
        "latest_kline": kline.to_dict() if kline else None,
        "latest_ticker": ticker.to_dict() if ticker else None,
        "kline_history_count": len(data_feed.get_kline_history(symbol.upper())),
    }


# ─────────────────── 风控配置 ───────────────────

@router.get("/risk/config")
async def get_risk_config():
    """获取当前风控参数"""
    settings = get_settings()
    risk = settings.risk
    return {
        k: v for k, v in risk.__dict__.items()
        if not k.startswith("_")
    }


@router.put("/risk/config")
async def update_risk_config(config: dict):
    """更新风控参数"""
    settings = get_settings()
    settings.risk.update(**config)
    # 通知风控管理器重新加载
    agent = get_agent()
    agent._risk.reload_config()
    return {"status": "updated", "config": config}


# ─────────────────── 网络环境切换 ───────────────────

@router.get("/network")
async def get_network():
    """获取当前网络配置"""
    settings = get_settings()
    return {
        "testnet": settings.binance.testnet,
        "label": "测试网" if settings.binance.testnet else "主网"
    }

@router.put("/network")
async def switch_network(payload: dict):
    """切换主网/测试网"""
    testnet = payload.get("testnet", False)
    agent = get_agent()
    try:
        await agent.switch_network(testnet)
        return {"status": "success", "testnet": testnet}
    except Exception as e:
        logger.error(f"网络切换失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


# ─────────────────── LLM 提供商 ───────────────────

@router.get("/llm/provider")
async def get_llm_provider():
    """获取当前 LLM 提供商信息"""
    agent = get_agent()
    return agent._llm.get_provider_info()


@router.put("/llm/provider/{provider}")
async def switch_llm_provider(provider: str):
    """切换 LLM 提供商 (openai / deepseek / minimax)"""
    agent = get_agent()
    try:
        result = agent._llm.switch_provider(provider)
        return {"status": "switched", **result}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


# ─────────────────── 新闻情报 ───────────────────

@router.get("/news")
async def get_news(symbol: str = "BTCUSDT", limit: int = 20):
    """获取经过关键词过滤的原始新闻列表"""
    from app.market.news_api import news_service
    try:
        return await news_service.fetch_latest_news(symbol, limit)
    except Exception as e:
        logger.error(f"获取新闻失败: {e}")
        return []


@router.get("/news/digest")
async def get_news_digest(symbol: str = "BTCUSDT"):
    """获取情报智能体的分析摘要"""
    from app.market.news_api import news_service
    try:
        return await news_service.get_intelligence_digest(symbol)
    except Exception as e:
        logger.error(f"获取情报摘要失败: {e}")
        return {"summary": "", "sentiment_score": 0.0, "sentiment_label": "中性", "key_events": [], "categories_hit": [], "raw_news_count": 0}


@router.get("/news/all")
async def get_all_news(limit: int = 50):
    """获取全部原始新闻（不过滤）"""
    from app.market.news_api import news_service
    try:
        return await news_service.get_all_raw_news(limit)
    except Exception as e:
        logger.error(f"获取全量新闻失败: {e}")
        return []


# ─────────────────── 交易历史 ───────────────────

@router.get("/trades/history")
async def get_trade_history(limit: int = 50, source: str = "memory"):
    """获取交易历史 (source: memory=内存, db=数据库)"""
    if source == "db":
        from app.database import get_trade_history as db_history
        return await db_history(limit)
    agent = get_agent()
    trades = agent.state.trade_history[-limit:]
    return [t.model_dump() for t in trades]


@router.get("/decisions/logs")
async def get_decision_logs(limit: int = 50, source: str = "memory"):
    """获取 AI 决策日志"""
    if source == "db":
        from app.database import get_decision_logs as db_logs
        return await db_logs(limit)
    agent = get_agent()
    return agent._llm.get_recent_logs(limit)
