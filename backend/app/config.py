"""
配置管理模块

从 .env 文件和 YAML 配置文件加载所有系统配置。
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Literal

import yaml
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


# 项目根目录
ROOT_DIR = Path(__file__).resolve().parent.parent.parent
CONFIGS_DIR = ROOT_DIR / "configs"
DATA_DIR = ROOT_DIR / "data"


class BinanceConfig(BaseSettings):
    """币安 API 配置"""

    model_config = SettingsConfigDict(env_prefix="BINANCE_")

    testnet: bool = False

    # 主网密钥
    api_key: str = ""
    api_secret: str = ""

    # 测试网密钥
    testnet_api_key: str = ""
    testnet_api_secret: str = ""

    def get_active_credentials(self) -> tuple[str, str, bool]:
        """获取当前网络环境的 (API_KEY, API_SECRET, IS_TESTNET)"""
        if self.testnet:
            return self.testnet_api_key, self.testnet_api_secret, True
        return self.api_key, self.api_secret, False


class LLMConfig(BaseSettings):
    """LLM API 配置 — 支持 OpenAI / DeepSeek / MiniMax"""

    model_config = SettingsConfigDict(env_prefix="LLM_")

    # 当前使用的提供商
    provider: Literal["openai", "deepseek", "minimax"] = "deepseek"
    temperature: float = 0.3
    max_tokens: int = 4096

    # OpenAI
    openai_api_key: str = ""
    openai_model: str = "gpt-4o"
    openai_base_url: str = "https://api.openai.com/v1"

    # DeepSeek
    deepseek_api_key: str = ""
    deepseek_model: str = "deepseek-chat"
    deepseek_base_url: str = "https://api.deepseek.com"

    # MiniMax
    minimax_api_key: str = ""
    minimax_model: str = "MiniMax-Text-01"
    minimax_base_url: str = "https://api.minimax.chat/v1"

    def get_active_config(self) -> dict:
        """获取当前提供商的 API 配置"""
        providers = {
            "openai": {
                "api_key": self.openai_api_key,
                "model": self.openai_model,
                "base_url": self.openai_base_url,
            },
            "deepseek": {
                "api_key": self.deepseek_api_key,
                "model": self.deepseek_model,
                "base_url": self.deepseek_base_url,
            },
            "minimax": {
                "api_key": self.minimax_api_key,
                "model": self.minimax_model,
                "base_url": self.minimax_base_url,
            },
        }
        return providers[self.provider]


class NewsConfig(BaseSettings):
    """新闻情报系统配置"""

    model_config = SettingsConfigDict(env_prefix="NEWS_")

    # 是否启用新闻情报分析
    enable_news_analysis: bool = True
    # RSS 拉取间隔 (秒)
    rss_fetch_interval_seconds: int = 300
    # 是否启用情报智能体 (LLM 分析摘要)
    intelligence_enabled: bool = True
    # 情报智能体分析间隔 (秒)，避免频繁调用 LLM
    intelligence_interval_seconds: int = 600


class AppConfig(BaseSettings):
    """应用配置"""

    model_config = SettingsConfigDict(env_prefix="APP_")

    env: Literal["development", "production"] = "development"
    host: str = "0.0.0.0"
    port: int = 8000
    log_level: str = "INFO"


class TradingConfig:
    """交易参数配置（从 YAML 加载）"""

    def __init__(self) -> None:
        self.symbol: str = "BTCUSDT"
        self.leverage: int = 10
        self.margin_type: str = "CROSSED"
        self.trade_interval_seconds: int = 60
        self.max_open_positions: int = 3
        self._load_from_yaml()

    def _load_from_yaml(self) -> None:
        config_file = CONFIGS_DIR / "trading.yaml"
        if config_file.exists():
            with open(config_file, "r", encoding="utf-8") as f:
                data = yaml.safe_load(f) or {}
            for key, value in data.items():
                if hasattr(self, key):
                    setattr(self, key, value)


class RiskConfig:
    """风控参数配置（从 YAML 加载，用户可通过 Web 编辑）"""

    def __init__(self) -> None:
        # 默认风控参数
        self.max_position_size_pct: float = 10.0       # 单笔最大仓位占比 (%)
        self.max_daily_loss_pct: float = 5.0            # 日最大亏损占比 (%)
        self.max_single_loss_pct: float = 2.0           # 单笔最大亏损占比 (%)
        self.stop_loss_pct: float = 1.5                 # 默认止损比例 (%)
        self.take_profit_pct: float = 3.0               # 默认止盈比例 (%)
        self.max_leverage: int = 20                     # 最大杠杆倍数
        self.cooldown_after_consecutive_losses: int = 3 # 连续亏损次数后冷却
        self.cooldown_minutes: int = 30                 # 冷却时长 (分钟)
        self._load_from_yaml()

    def _load_from_yaml(self) -> None:
        config_file = CONFIGS_DIR / "risk.yaml"
        if config_file.exists():
            with open(config_file, "r", encoding="utf-8") as f:
                data = yaml.safe_load(f) or {}
            for key, value in data.items():
                if hasattr(self, key):
                    setattr(self, key, value)

    def save_to_yaml(self) -> None:
        """保存当前配置到 YAML 文件（供 Web 编辑后持久化）"""
        config_file = CONFIGS_DIR / "risk.yaml"
        config_file.parent.mkdir(parents=True, exist_ok=True)
        data = {
            k: v for k, v in self.__dict__.items() if not k.startswith("_")
        }
        with open(config_file, "w", encoding="utf-8") as f:
            yaml.dump(data, f, default_flow_style=False, allow_unicode=True)

    def update(self, **kwargs) -> None:
        """更新风控参数并持久化"""
        for key, value in kwargs.items():
            if hasattr(self, key) and not key.startswith("_"):
                setattr(self, key, value)
        self.save_to_yaml()


class Settings:
    """全局设置 — 聚合所有配置"""

    _instance: Settings | None = None

    def __init__(self) -> None:
        from dotenv import load_dotenv
        load_dotenv(ROOT_DIR / ".env")

        self.app = AppConfig()
        self.binance = BinanceConfig()
        self.llm = LLMConfig()
        self.trading = TradingConfig()
        self.risk = RiskConfig()
        self.news = NewsConfig()

    @classmethod
    def get(cls) -> Settings:
        """单例获取"""
        if cls._instance is None:
            cls._instance = cls()
        return cls._instance


def get_settings() -> Settings:
    """FastAPI 依赖注入用"""
    return Settings.get()
