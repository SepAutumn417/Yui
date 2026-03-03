"""
WebSocket 端点

提供实时数据推送给前端看板：K线、Ticker、交易决策等。
"""

from __future__ import annotations

from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from loguru import logger

from app.agent import get_agent
from app.market import get_data_feed

ws_router = APIRouter(tags=["websocket"])


@ws_router.websocket("/ws/market")
async def market_websocket(websocket: WebSocket):
    """
    市场数据 WebSocket 端点

    前端连接后自动接收：
    - kline: 实时K线更新
    - ticker: 实时价格更新
    - decision: AI 决策事件
    - trade: 交易执行结果
    """
    await websocket.accept()
    agent = get_agent()
    agent.add_ws_subscriber(websocket)
    logger.info("前端 WebSocket 已连接")

    try:
        # 发送当前状态作为初始数据
        await websocket.send_json({
            "event": "connected",
            "data": {
                "agent_status": agent.state.to_dict(),
                "message": "WebSocket 连接成功",
            }
        })

        # 持续等待前端消息（保持连接活跃）
        while True:
            data = await websocket.receive_text()
            # 可以处理前端发来的指令
            if data == "ping":
                await websocket.send_json({"event": "pong", "data": {}})
            elif data == "status":
                await websocket.send_json({
                    "event": "status",
                    "data": agent.state.to_dict(),
                })

    except WebSocketDisconnect:
        logger.info("前端 WebSocket 已断开")
    except Exception as e:
        logger.error(f"WebSocket 异常: {e}")
    finally:
        agent.remove_ws_subscriber(websocket)


@ws_router.websocket("/ws/klines/{symbol}")
async def klines_websocket(websocket: WebSocket, symbol: str = "BTCUSDT"):
    """
    单品种 K 线 WebSocket 端点

    只推送指定品种的 K 线数据，用于 TradingView 图表。
    """
    await websocket.accept()
    data_feed = get_data_feed()
    logger.info(f"K线 WebSocket 已连接: {symbol}")

    # 发送历史 K 线
    history = data_feed.get_kline_history(symbol.upper())
    if history:
        await websocket.send_json({
            "event": "kline_history",
            "data": history[-100:],  # 最近100条
        })

    # 注册回调持续推送
    import asyncio
    queue: asyncio.Queue = asyncio.Queue()

    async def on_kline(kline):
        if kline.symbol == symbol.upper():
            await queue.put(kline.to_dict())

    data_feed.on_kline(on_kline)

    try:
        while True:
            try:
                kline_data = await asyncio.wait_for(queue.get(), timeout=30)
                await websocket.send_json({
                    "event": "kline",
                    "data": kline_data,
                })
            except asyncio.TimeoutError:
                # 发送心跳
                await websocket.send_json({"event": "heartbeat", "data": {}})
    except WebSocketDisconnect:
        logger.info(f"K线 WebSocket 已断开: {symbol}")
    except Exception as e:
        logger.error(f"K线 WebSocket 异常: {e}")
    finally:
        if on_kline in data_feed._on_kline_callbacks:
            data_feed._on_kline_callbacks.remove(on_kline)
