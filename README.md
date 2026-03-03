<div align="center">

# 🤖 Yui Terminal <br> AI-Powered Perpetual Futures Trading System

[![Python Version](https://img.shields.io/badge/python-3.11+-blue.svg)](https://www.python.org/downloads/)
[![Next.js](https://img.shields.io/badge/Next.js-14-black)](https://nextjs.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.100+-green)](https://fastapi.tiangolo.com/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)

*A personal, highly-customizable autonomous trading agent driven by Large Language Models.*

[📖 中文文档](README.md) · [🐛 报告 Bug](https://github.com/wdf4/Yui/issues) · [✨ 提出新特性](https://github.com/wdf4/Yui/issues)

</div>

---

## 📖 项目简介

**Yui** 是一个专注于加密货币永续合约（Perpetual Futures）的个人专属 AI 交易终端。不同于传统的依靠写死规则或网格策略的交易机器人，Yui 将市场的判断权交给了**大语言模型 (LLM)**。

系统通过实时高频并发接收 Binance WebSockets 的行情数据（K线、Ticker、深度），在本地计算均线、RSI、MACD、布林带等数十种技术指标，最后结合用户预设的资金风控阈值，作为上下文（Context）输入给 DeepSeek、OpenAI 等大模型。由 AI 智能体跨时间框架（如 1m, 5m, 1h, 1d）执行缜密的市场趋势推演，并自主产生买卖 (LONG/SHORT/HOLD) 的实盘操作。

## ✨ 核心特性

- **🧠 纯 LLM 智能内核**：内置高度定制的 Prompt 引擎，支持对接所有主流的大语言模型，依托海量实时技术指标进行深度的多维度交易决策分析。
- **📰 全域新闻情报智能体**：自建 RSS 聚合引擎，并发抓取美联储、CNBC、CoinDesk 等 9 大权威信源的实时资讯，交由**二级 LLM 情报智能体**执行新闻降噪、情绪评分 (-1.0~+1.0)、关键事件提取与宏观研判摘要，结果自动注入主交易模型的决策上下文。
- **🌐 零感网络热切换**：支持跨 Binance 主网 (Mainnet) 与测试网 (Testnet) 的无缝热切换，独立隔离两套 API 密钥，保障资金安全的同时兼顾策略低成本试错。
- **⚡ 超低延迟行情处理**：构建于强类型的异步 WebSocket 之上，并发拉取多个标的行情（不再受限且容易超出配额的轮询 API），确保决策依据永远是秒级最新的。
- **🛡️ 多维风控与不可变账本**：具备严谨的持仓检测与止损限制；基于本地 SQLite 构建高并发安全账本，落盘所有交易流水、收益异动与长文本 AI 决策日记。
- **🖥️ 赛博朋克极客看板**：基于 Next.js 与 Tailwind CSS v4 打造响应式暗黑科技风 Dashboard。一屏即可掌控总体资产、个币浮盈缩影、技术面解读、全球市场情报以及 AI 代理的心跳状态。

---

## 🏗️ 系统架构图

Yui 采用现代化、异步驱动的前后端分离架构设计。

```mermaid
graph TD
    UI["🖥️ Next.js Web 看板"] <-->|REST API| API("⚡ FastAPI 网关")
    
    subgraph News_Intel ["📰 全域新闻情报层"]
        RSS["🗞️ RSS 聚合引擎"] -->|9大信源并发| Intelligence["🤖 情报智能体 LLM"]
    end

    subgraph AI_Core ["🧠 AI 智能体核心层"]
        API --> Coordinator["🧠 协调器 Coordinator"]
        Coordinator --> Market["📈 市场数据流 / WebSockets"]
        Coordinator --> Indicators["📐 技术指标计算引擎"]
        Intelligence -->|情报摘要注入| LLM["💬 主决策模型 DeepSeek/OpenAI"]
        Coordinator --> LLM
        Coordinator --> Risk["🛡️ 风控与资金管理"]
        Coordinator --> Execution["💸 执行引擎 / Binance Client"]
    end
    
    Coordinator -->|异步写入| DB[("🗄️ SQLite 账本")]
    Execution <-->|API / WS| Binance["⛓️ 币安交易所"]
    Intelligence --> API
```

## 🚀 快速部署与启动

### 环境依赖
- **Python 3.11+**
- **Node.js 18+** (推荐使用 v20 LTS)
- **Git**

### 1. 克隆代码与配置环境变量

```bash
git clone https://github.com/wdf4/Yui.git
cd Yui

# 从模板创建全局环境变量文件
cp .env.example .env
```
🚨 **请使用文本编辑器打开 `.env` 文件，仔细填入以下必填项：**
- 你的 Binance 主网与测试网 API Keys (须开通合约交易权限)
- 你偏好的 LLM 的 API Base URL 与密钥 (如 DeepSeek, OpenAI)

### 2. 启动核心后端引擎 (Backend)

我们推荐使用 Python 虚拟环境来隔离项目依赖。

```bash
cd backend
python -m venv .venv

# 激活虚拟环境 
# Windows 操作:
.venv\Scripts\activate
# Mac / Linux 操作:
# source .venv/bin/activate

# 安装所有运行和开发依赖
pip install -e ".[dev]"

# 启动异步高并发服务器
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

### 3. 启动前台监控看板 (Frontend)

开启一个新的终端窗口（保持后端一直在运行）。

```bash
cd frontend

# 安装 Node 依赖包
npm install

# 启动 Next.js 前台服务器
npm run dev
```

启动成功后，浏览器打开 [http://localhost:3000](http://localhost:3000) 即可进入 Yui Terminal 监控控制台。

---

## 🛠️ 项目文件结构

```text
Yui/
├── backend/                  # Python 后端引擎
│   ├── app/
│   │   ├── agent/            # 🤖 Coordinator 核心调度与热切控制器
│   │   ├── market/           # 📊 WS 流与技术指标计算中心
│   │   │   ├── data_feed.py  #     WebSocket K线 / Ticker 实时流
│   │   │   ├── indicators.py #     MA / RSI / MACD / BB / ATR 指标库
│   │   │   └── news_api.py   #     📰 RSS 聚合 + LLM 情报智能体
│   │   ├── strategy/         # 🧠 组装行情与对接大模型的 Prompt 引擎
│   │   ├── risk/             # 🛡️ 软硬仓位与定额风控管理
│   │   ├── execution/        # ⚡ 订单创建及与 Binance 通信模块
│   │   ├── models/           # 📦 Pydantic 数据规范与响应模型
│   │   └── api/              # 🔌 端点路由定义群
│   └── database.py           # 🗄️ SQLite 数据持久层连接
│
├── frontend/                 # Next.js 交互终端
│   ├── src/app/
│   │   ├── page.tsx          # 仪表总览入口 (含全球情报面板)
│   │   ├── globals.css       # 全局科技风 Tailwind 主题与指令设定
│   │   └── dashboard.css     # CSS 独立微件配置
│   └── src/lib/api.ts        # 钩子及封装的统一接口通信层
│
├── configs/                  # 高级 YAML 配置
│   ├── trading.yaml          #     交易标的、杠杆率、滑点等策略参数
│   ├── risk.yaml             #     风控阈值与止损策略
│   └── news.yaml             #     📰 RSS 信源列表与关键词映射
└── data/                     # 存放 SQLite 数据库文件 (由系统自动建立)
```

---

## 📋 版本迭代日志

| 版本 | 日期 | 更新内容 |
|------|------|----------|
| v0.1 | 2026-03-03 | 🏗️ 基础框架搭建：FastAPI 后端 + Binance WebSocket 行情 + 技术指标引擎 |
| v0.2 | 2026-03-03 | 🧠 LLM 多时间框架决策引擎 + SQLite 数据持久化 + Agent 协调器整合 |
| v0.3 | 2026-03-03 | 🖥️ Next.js 赛博朋克 Web 监控看板上线 |
| v0.4 | 2026-03-03 | 🌐 主网 / 测试网无缝热切换 + 双密钥隔离管理 |
| v0.5 | 2026-03-03 | 🔧 Hotfix: 测试网 KeyError + Binance WebSocket 合约监听接口修复 |
| **v0.6** | **2026-03-03** | **📰 全域新闻情报智能体上线** |

### v0.6 — 全域新闻情报智能体 (最新)

本版本是一次重大的架构升级，引入了**完全自托管**的全球新闻情报聚合与 AI 分析系统，替代了原本对第三方 API 的依赖。

#### 🆕 新增功能
- **自建 RSS 聚合引擎 (`RSSCollector`)**：并发抓取 9 大权威信源（美联储、CNBC、CoinDesk、CoinTelegraph、Reuters、BBC World 等），覆盖加密货币、宏观经济、央行政策、地缘政治四大维度
- **LLM 情报智能体 (`NewsIntelligenceAgent`)**：独立的二级 LLM 对原始新闻执行降噪过滤、情绪评分 (-1.0 ~ +1.0)、关键事件提取与结构化摘要生成
- **交易决策融合**：情报摘要自动注入主决策模型的 Prompt 上下文，使 AI 在技术分析基础上同时感知宏观环境的利好/利空信号
- **前端「📰 全球市场情报」面板**：实时展示情绪评分色条、关键事件标签、AI 情报摘要及分类新闻源列表
- **新增 3 个 API 端点**：`GET /api/news`、`GET /api/news/digest`、`GET /api/news/all`
- **可配置信源管理**：通过 `configs/news.yaml` 灵活增删 RSS 源与标的关键词映射

#### 🔧 改动文件
| 文件 | 变更类型 | 说明 |
|------|----------|------|
| `configs/news.yaml` | 🆕 新增 | RSS 信源配置与关键词映射 |
| `backend/app/market/news_api.py` | 重构 | 三层架构：RSSCollector + NewsIntelligenceAgent + NewsService |
| `backend/app/config.py` | 修改 | 移除第三方 Key，新增 RSS 间隔与智能体开关参数 |
| `backend/app/strategy/llm_engine.py` | 修改 | 对接 `news_service.get_intelligence_digest()` |
| `backend/app/strategy/prompt_builder.py` | 修改 | 接收 `NewsDigest` 结构化摘要替代原始新闻列表 |
| `backend/app/api/routes.py` | 修改 | 新增 3 个新闻情报 API 路由 |
| `frontend/src/lib/api.ts` | 修改 | 新增 `newsAPI` 调用方法 |
| `frontend/src/app/page.tsx` | 修改 | 新增全球市场情报聚合展示面板 |

---

## 🤝 贡献指南

欢迎提出 Issues 和拉取 PR！我们非常欢迎任何关于新策略引擎、更多技术指标算法以及 UI 优化的支持。

1. Fork 本项目
2. 创建您的特性分支 (`git checkout -b feature/AmazingFeature`)
3. 提交您的修改 (`git commit -m 'feat: Add some AmazingFeature'`)
4. 推送到分支 (`git push origin feature/AmazingFeature`)
5. 开启一个 Pull Request

---

## 📄 开源协议

本项目基于 [MIT License](LICENSE) 协议开源。

## ⚠️ 严正声明 (Disclaimer)

本项目及一切配套代码仅限用于**量化技术交流、LLM 智能体探索验证以及个人学习测试**。

加密货币及相关衍生品（尤其是永续合约）交易具备**极其高昂的本金亏损风险**。虚拟市场变幻莫测，任何 LLM 的预测均有产生幻觉致使误操作的可能。
**作者绝不对任何直接或间接使用本系统造成的一切经济损失或法律追责承担任何明示或暗示的责任**。请在投入真实资金前，务必在 Testnet 中进行详尽彻底的稳定测试！
