"""
Yui — 币安永续合约 AI 交易终端

FastAPI 应用入口
"""

from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from loguru import logger

from app.api.routes import router
from app.api.websocket import ws_router
from app.config import get_settings


@asynccontextmanager
async def lifespan(app: FastAPI):
    """应用生命周期管理"""
    settings = get_settings()
    logger.info(f"🤖 Yui 交易终端启动中... (环境: {settings.app.env})")

    # 创建数据目录
    from app.config import DATA_DIR
    (DATA_DIR / "db").mkdir(parents=True, exist_ok=True)
    (DATA_DIR / "logs").mkdir(parents=True, exist_ok=True)

    # 初始化数据库
    from app.database import init_db
    await init_db()

    yield

    # 关闭时停止 Agent
    from app.agent import get_agent
    agent = get_agent()
    if agent.state.is_running:
        await agent.stop()
    logger.info("🤖 Yui 交易终端已关闭")


app = FastAPI(
    title="Yui Trading Terminal",
    description="币安永续合约 AI 交易终端 API",
    version="0.1.0",
    lifespan=lifespan,
)

# CORS 配置（允许前端跨域访问）
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:3000",
        "http://127.0.0.1:3000",
        "http://0.0.0.0:3000",
        "*" # 开发阶段暂时允许所有跨域
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# 注册路由
app.include_router(router)
app.include_router(ws_router)


@app.get("/")
async def root():
    return {
        "name": "Yui Trading Terminal",
        "version": "0.1.0",
        "status": "running",
    }


@app.get("/health")
async def health_check():
    return {"status": "healthy"}
