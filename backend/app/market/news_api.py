"""
全域新闻情报聚合与智能分析模块

核心组件：
  - RSSCollector: 异步批量爬取全球 RSS/Atom Feed
  - NewsIntelligenceAgent: 内置 LLM 情报分析智能体，筛选、打分、摘要
"""

from __future__ import annotations

import asyncio
import time
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import httpx
from loguru import logger
from openai import AsyncOpenAI

from app.config import get_settings, CONFIGS_DIR


# ─────────────────── 数据结构 ───────────────────

@dataclass
class NewsItem:
    """单条新闻"""
    title: str
    source: str
    category: str  # crypto / macro / regulation / geopolitics
    published_at: str = ""
    link: str = ""

    def to_dict(self) -> dict[str, str]:
        return {
            "title": self.title,
            "source": self.source,
            "category": self.category,
            "published_at": self.published_at,
            "link": self.link,
        }


@dataclass
class NewsDigest:
    """情报智能体分析后的结构化摘要"""
    summary: str = ""                         # 100-200 字精炼摘要
    sentiment_score: float = 0.0              # -1.0 (极度利空) ~ +1.0 (极度利好)
    sentiment_label: str = "中性"              # 利好 / 利空 / 中性
    key_events: list[str] = field(default_factory=list)  # 关键事件标签
    categories_hit: list[str] = field(default_factory=list)
    raw_news_count: int = 0
    analyzed_at: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "summary": self.summary,
            "sentiment_score": self.sentiment_score,
            "sentiment_label": self.sentiment_label,
            "key_events": self.key_events,
            "categories_hit": self.categories_hit,
            "raw_news_count": self.raw_news_count,
            "analyzed_at": self.analyzed_at,
        }


# ─────────────────── YAML 加载 ───────────────────

def _load_news_config() -> dict[str, Any]:
    """从 configs/news.yaml 加载 RSS 源和关键词"""
    config_file = CONFIGS_DIR / "news.yaml"
    if not config_file.exists():
        logger.warning("news.yaml 不存在，使用空配置")
        return {"rss_sources": [], "symbol_keywords": {}}
    import yaml
    with open(config_file, "r", encoding="utf-8") as f:
        return yaml.safe_load(f) or {}


# ─────────────────── RSS 爬取器 ───────────────────

class RSSCollector:
    """异步并发 RSS/Atom 爬取器"""

    def __init__(self) -> None:
        self._cache: list[NewsItem] = []
        self._cache_ts: float = 0.0
        self._settings = get_settings().news

    async def fetch_all(self) -> list[NewsItem]:
        """拉取所有 RSS 源的最新文章，带有 TTL 缓存"""
        now = time.time()
        if self._cache and (now - self._cache_ts) < self._settings.rss_fetch_interval_seconds:
            return self._cache

        config = _load_news_config()
        sources = config.get("rss_sources", [])
        if not sources:
            return []

        all_items: list[NewsItem] = []
        async with httpx.AsyncClient(timeout=15.0, follow_redirects=True) as client:
            tasks = [self._fetch_one(client, src) for src in sources]
            results = await asyncio.gather(*tasks, return_exceptions=True)
            for result in results:
                if isinstance(result, list):
                    all_items.extend(result)

        # 按发布时间倒排
        all_items.sort(key=lambda x: x.published_at, reverse=True)

        self._cache = all_items
        self._cache_ts = now
        logger.info(f"🗞️ RSS 全域拉取完成: {len(all_items)} 条新闻 (来自 {len(sources)} 个源)")
        return all_items

    async def _fetch_one(self, client: httpx.AsyncClient, source: dict) -> list[NewsItem]:
        """拉取单个 RSS 源"""
        name = source.get("name", "Unknown")
        url = source.get("url", "")
        category = source.get("category", "other")

        if not url:
            return []

        try:
            headers = {
                "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Yui-Trading-Bot/1.0"
            }
            resp = await client.get(url, headers=headers)
            resp.raise_for_status()
            return self._parse_feed(resp.text, name, category)
        except Exception as e:
            logger.debug(f"RSS 拉取失败 [{name}]: {e}")
            return []

    def _parse_feed(self, xml_text: str, source_name: str, category: str) -> list[NewsItem]:
        """解析 RSS/Atom XML，提取标题和发布时间"""
        items: list[NewsItem] = []
        try:
            root = ET.fromstring(xml_text)
        except ET.ParseError:
            return items

        # 尝试识别 Atom 命名空间
        ns = {"atom": "http://www.w3.org/2005/Atom"}

        # RSS 2.0 格式: <channel><item>
        for item_el in root.findall(".//item"):
            title = self._get_text(item_el, "title")
            if not title:
                continue
            items.append(NewsItem(
                title=title.strip(),
                source=source_name,
                category=category,
                published_at=self._get_text(item_el, "pubDate") or "",
                link=self._get_text(item_el, "link") or "",
            ))

        # Atom 格式: <entry>
        if not items:
            for entry_el in root.findall(".//atom:entry", ns):
                title = self._get_text(entry_el, "atom:title", ns)
                if not title:
                    continue
                # Atom 的 published 或 updated
                pub = self._get_text(entry_el, "atom:published", ns)
                if not pub:
                    pub = self._get_text(entry_el, "atom:updated", ns)
                link_el = entry_el.find("atom:link", ns)
                link = link_el.get("href", "") if link_el is not None else ""
                items.append(NewsItem(
                    title=title.strip(),
                    source=source_name,
                    category=category,
                    published_at=pub or "",
                    link=link,
                ))

        return items[:20]  # 每个源最多取 20 条，避免冗余

    @staticmethod
    def _get_text(el: ET.Element, tag: str, ns: dict | None = None) -> str:
        """安全获取 XML Element 的文本内容"""
        child = el.find(tag, ns) if ns else el.find(tag)
        return child.text if child is not None and child.text else ""

    def filter_by_symbol(self, items: list[NewsItem], symbol: str) -> list[NewsItem]:
        """通过关键词匹配筛选出与指定标的相关的新闻"""
        config = _load_news_config()
        keyword_map = config.get("symbol_keywords", {})

        # 提取当前标的和全局关键词列表
        currency = symbol.replace("USDT", "").replace("BUSD", "")
        keywords = [kw.lower() for kw in keyword_map.get(currency, [])]
        global_keywords = [kw.lower() for kw in keyword_map.get("_global", [])]
        all_keywords = keywords + global_keywords

        if not all_keywords:
            return items  # 没有配置关键词则全量返回

        matched: list[NewsItem] = []
        for item in items:
            title_lower = item.title.lower()
            if any(kw in title_lower for kw in all_keywords):
                matched.append(item)

        return matched


# ─────────────────── 情报分析智能体 ───────────────────

INTELLIGENCE_SYSTEM_PROMPT = """你是 Yui 系统的全球宏观情报分析师。你的职责是分析一批来自全球主流财经、加密行业、央行、地缘政治的新闻标题，并产出一份给量化交易系统使用的情报简报。

## 你的分析维度
1. **关联性判断**：哪些新闻真正可能影响加密货币市场价格
2. **情绪评估**：当前整体市场情绪偏向（极度恐慌 ↔ 极度贪婪）
3. **关键事件识别**：提取最具影响力的 2-5 个关键事件标签
4. **分类识别**：监管政策、货币政策、地缘冲突、行业动态、技术分析等

## 输出格式（严格 JSON）
你必须且只能返回以下格式的 JSON：
```json
{
    "summary": "100-200 字的精炼市场情报摘要（中文）",
    "sentiment_score": -1.0 到 1.0 之间的浮点数,
    "sentiment_label": "利好" | "利空" | "中性",
    "key_events": ["关键事件1", "关键事件2", ...],
    "categories_hit": ["regulation", "monetary_policy", "geopolitics", "industry", ...]
}
```

- sentiment_score: -1.0=极度利空, 0=中性, 1.0=极度利好
- 如果新闻太少或全部无关，返回中性评估
- summary 必须聚焦于对加密货币价格的潜在影响"""


class NewsIntelligenceAgent:
    """新闻情报分析智能体 — 使用 LLM 进行筛选、打分和摘要"""

    def __init__(self) -> None:
        self._settings = get_settings()
        # 缓存: {symbol: (timestamp, NewsDigest)}
        self._digest_cache: dict[str, tuple[float, NewsDigest]] = {}

    def _get_llm_client(self) -> tuple[AsyncOpenAI, str]:
        """获取当前活跃的 LLM 客户端"""
        llm_cfg = self._settings.llm
        active = llm_cfg.get_active_config()
        client = AsyncOpenAI(
            api_key=active["api_key"],
            base_url=active["base_url"],
        )
        return client, active["model"]

    async def analyze(self, news_items: list[NewsItem], symbol: str) -> NewsDigest:
        """
        对原始新闻使用 LLM 进行情报分析

        Args:
            news_items: 经过关键词筛选后的新闻列表
            symbol: 当前分析的交易标的

        Returns:
            NewsDigest 结构化情报简报
        """
        from datetime import datetime

        news_cfg = self._settings.news

        # 检查缓存
        now = time.time()
        if symbol in self._digest_cache:
            ts, cached = self._digest_cache[symbol]
            if (now - ts) < news_cfg.intelligence_interval_seconds:
                return cached

        # 情报智能体关闭时返回空摘要
        if not news_cfg.intelligence_enabled:
            return NewsDigest()

        # 无新闻时也返回空摘要
        if not news_items:
            return NewsDigest(
                summary="当前无相关新闻资讯。",
                sentiment_label="中性",
                analyzed_at=datetime.now().isoformat(),
            )

        # 构建新闻列表文本（最多 30 条）
        news_text = ""
        for i, item in enumerate(news_items[:30], 1):
            cat_label = {"crypto": "加密", "macro": "宏观", "regulation": "监管", "geopolitics": "地缘"}.get(item.category, item.category)
            news_text += f"{i}. [{cat_label}][{item.source}] {item.title}\n"

        user_prompt = f"""请分析以下 {len(news_items[:30])} 条全球新闻标题，评估它们对 {symbol} 加密货币交易的综合影响：

{news_text}

请根据指令输出 JSON 格式的情报分析。"""

        try:
            client, model = self._get_llm_client()
            response = await client.chat.completions.create(
                model=model,
                messages=[
                    {"role": "system", "content": INTELLIGENCE_SYSTEM_PROMPT},
                    {"role": "user", "content": user_prompt},
                ],
                temperature=0.3,
                max_tokens=1024,
                response_format={"type": "json_object"},
            )

            content = response.choices[0].message.content or "{}"

            import json
            data = json.loads(content)

            digest = NewsDigest(
                summary=data.get("summary", ""),
                sentiment_score=float(data.get("sentiment_score", 0.0)),
                sentiment_label=data.get("sentiment_label", "中性"),
                key_events=data.get("key_events", []),
                categories_hit=data.get("categories_hit", []),
                raw_news_count=len(news_items),
                analyzed_at=datetime.now().isoformat(),
            )

            # 写入缓存
            self._digest_cache[symbol] = (now, digest)

            logger.info(
                f"🧠 情报智能体分析完成 [{symbol}]: "
                f"情绪={digest.sentiment_label}({digest.sentiment_score:+.2f}) | "
                f"关键事件={digest.key_events}"
            )
            return digest

        except Exception as e:
            logger.warning(f"情报智能体分析失败: {e}")
            return NewsDigest(
                summary=f"情报分析异常: {str(e)}",
                sentiment_label="中性",
                analyzed_at=datetime.now().isoformat(),
            )


# ─────────────────── 对外统一接口 ───────────────────

class NewsService:
    """新闻情报服务 — 统一对外接口"""

    def __init__(self) -> None:
        self._collector = RSSCollector()
        self._agent = NewsIntelligenceAgent()

    async def fetch_latest_news(self, symbol: str, limit: int = 10) -> list[dict[str, Any]]:
        """获取经过关键词过滤的原始新闻列表"""
        settings = get_settings().news
        if not settings.enable_news_analysis:
            return []

        all_news = await self._collector.fetch_all()
        filtered = self._collector.filter_by_symbol(all_news, symbol)
        return [item.to_dict() for item in filtered[:limit]]

    async def get_intelligence_digest(self, symbol: str) -> dict[str, Any]:
        """获取情报智能体分析摘要"""
        settings = get_settings().news
        if not settings.enable_news_analysis:
            return NewsDigest().to_dict()

        all_news = await self._collector.fetch_all()
        filtered = self._collector.filter_by_symbol(all_news, symbol)
        digest = await self._agent.analyze(filtered, symbol)
        return digest.to_dict()

    async def get_all_raw_news(self, limit: int = 50) -> list[dict[str, Any]]:
        """获取全部原始新闻（不过滤），供前端展示"""
        all_news = await self._collector.fetch_all()
        return [item.to_dict() for item in all_news[:limit]]


# 全局单例
news_service = NewsService()
