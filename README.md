# 🤖 Yui — 币安永续合约 AI 交易终端

个人专属的虚拟货币永续合约 AI 交易系统。核心是一个 AI 智能体（Agent），基于 LLM 自主分析市场、制定策略、执行交易、管理风险。

## ✨ 特性

- **纯 LLM 决策**：调用大语言模型进行市场分析和交易决策
- **实时行情**：通过 WebSocket 接收币安实时市场数据
- **智能风控**：用户可配置的风控规则引擎
- **自动执行**：全自动下单、止损止盈管理
- **Web 看板**：实时监控交易状态、收益曲线、AI 决策日志

## 🏗️ 技术栈

| 模块 | 技术 |
|------|------|
| 后端 | Python 3.12+ / FastAPI |
| 交易所 | python-binance |
| LLM | OpenAI / Claude API |
| 数据库 | SQLite |
| 前端 | Next.js |

## 🚀 快速开始

### 1. 安装依赖

```bash
cd backend
python -m venv .venv
.venv\Scripts\activate   # Windows
pip install -e ".[dev]"
```

### 2. 配置环境变量

复制 `.env.example` 为 `.env`，填入你的 API Keys：

```bash
cp .env.example .env
```

### 3. 启动后端

```bash
cd backend
uvicorn app.main:app --reload
```

### 4. 启动前端

```bash
cd frontend
npm install
npm run dev
```

## 📁 项目结构

```
Yui/
├── backend/          # Python 后端
│   └── app/
│       ├── agent/    # AI Agent 核心
│       ├── market/   # 市场数据
│       ├── strategy/ # LLM 决策
│       ├── risk/     # 风控管理
│       ├── execution/# 订单执行
│       └── api/      # REST API
├── frontend/         # Next.js 看板
├── configs/          # 配置文件
└── data/             # 本地数据
```

## ⚠️ 免责声明

本项目仅供个人学习和研究使用。加密货币交易具有高风险，请谨慎使用。
