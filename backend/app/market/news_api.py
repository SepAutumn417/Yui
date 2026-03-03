"""
新闻基本面与情绪流分析模块

封装 CryptoPanic API，获取特定加密货币的头条资讯。
带有本地内存缓存以避免超出 API 请求频率限制。
"""

import time
from typing import Any

import httpx
from loguru import logger

from app.config import get_settings


class NewsClient:
    """CryptoPanic 新闻拉取客户端"""

    def __init__(self) -> None:
        self.settings = get_settings().news
        # 缓存结构: { currency_name: (timestamp, list_of_news_dicts) }
        self._cache: dict[str, tuple[float, list[dict[str, Any]]]] = {}
        # 默认缓存 5 分钟
        self._cache_ttl: float = 300.0

    async def fetch_latest_news(self, symbol: str, limit: int = 5) -> list[dict[str, Any]]:
        """
        获取指定标的的新闻标题

        Args:
            symbol: 交易标的 (如 BTCUSDT)
            limit: 返回的最大新闻条数

        Returns:
            [{title: str, published_at: str, source: str}, ...]
        """
        # 未开启或没有填 API Key 时，优雅降级返回空
        if not self.settings.enable_news_analysis or not self.settings.cryptopanic_api_key:
            return []
            
        # 清理常见基础货币后缀提取核心代币名称 (如 BTCUSDT -> BTC)
        currency = symbol.replace("USDT", "").replace("BUSD", "")
        
        # 检查缓存是否过期
        now = time.time()
        if currency in self._cache:
            ts, cached_news = self._cache[currency]
            if now - ts < self._cache_ttl:
                return cached_news

        try:
            url = "https://cryptopanic.com/api/v1/posts/"
            params = {
                "auth_token": self.settings.cryptopanic_api_key,
                "currencies": currency,
                "filter": "hot",  # 优先获取热门/重要新闻
                "public": "true"
            }
            
            async with httpx.AsyncClient(timeout=10.0) as client:
                resp = await client.get(url, params=params)
                resp.raise_for_status()
                data = resp.json()
                
                results = []
                # 提取前 N 条数据
                for item in data.get("results", [])[:limit]:
                    results.append({
                        "title": item.get("title", ""),
                        "published_at": item.get("published_at", ""),
                        "source": item.get("source", {}).get("title", "Unknown")
                    })
                
                # 写入缓存
                self._cache[currency] = (now, results)
                
                if results:
                    logger.debug(f"已拉取 {currency} 新闻基本面: {len(results)} 条记录")
                
                return results
                
        except Exception as e:
            logger.warning(f"获取 {currency} 新闻数据失败: {e}")
            # 异常时返回空列表，不要阻塞交易进程
            return []

# 全局单例
news_client = NewsClient()
