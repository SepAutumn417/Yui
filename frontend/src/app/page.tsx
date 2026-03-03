'use client';

import { useState, useEffect, useCallback, useRef } from 'react';
import { motion, AnimatePresence } from 'framer-motion';
import { Activity, Shield, Play, Square, Settings, TrendingUp, TrendingDown, Clock, Wallet, BarChart3, Database, Newspaper, Zap } from 'lucide-react';
import { agentAPI, accountAPI, riskAPI, tradeAPI, networkAPI, newsAPI, createMarketWS } from '@/lib/api';

// --- Types ---
interface AgentStatus {
  is_running: boolean;
  last_decision: any;
  last_decision_time: string | null;
  daily_pnl: number;
  daily_trade_count: number;
  total_trades: number;
  total_pnl: number;
  recent_trades: any[];
}

interface RiskConfig {
  max_position_size_pct: number;
  max_daily_loss_pct: number;
  max_single_loss_pct: number;
  stop_loss_pct: number;
  take_profit_pct: number;
  max_leverage: number;
  cooldown_after_consecutive_losses: number;
  cooldown_minutes: number;
}

// --- Components ---
const StatCard = ({ title, value, icon: Icon, trend, prefix = "", suffix = "" }: any) => (
  <motion.div
    initial={{ opacity: 0, y: 20 }}
    animate={{ opacity: 1, y: 0 }}
    className="bg-glass rounded-2xl p-6 flex flex-col gap-4 relative overflow-hidden group hover:card-glow transition-all duration-300"
  >
    <div className="absolute top-0 right-0 w-32 h-32 bg-primary/10 rounded-full blur-3xl -mr-10 -mt-10 transition-transform group-hover:scale-150" />
    <div className="flex justify-between items-center z-10">
      <span className="text-muted-foreground font-medium text-sm tracking-widest uppercase">{title}</span>
      <div className="p-2 bg-primary/10 rounded-xl text-primary">
        <Icon size={20} />
      </div>
    </div>
    <div className="z-10 flex items-baseline gap-2">
      <span className={`text-3xl font-bold tracking-tight font-mono ${trend === 'up' ? 'text-green-500 text-glow' : trend === 'down' ? 'text-red-500' : 'text-foreground'}`}>
        {prefix}{value}{suffix}
      </span>
    </div>
  </motion.div>
);

const RiskModal = ({ config, onSave, onClose }: any) => {
  const [form, setForm] = useState(config);

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 backdrop-blur-sm p-4">
      <motion.div
        initial={{ opacity: 0, scale: 0.95 }}
        animate={{ opacity: 1, scale: 1 }}
        className="bg-zinc-900 border border-white/10 rounded-3xl p-8 w-full max-w-xl shadow-2xl overflow-hidden relative"
      >
        <div className="absolute top-0 left-0 w-full h-1 bg-gradient-to-r from-blue-500 via-cyan-400 to-transparent" />
        <div className="flex items-center gap-3 mb-8">
          <Shield className="text-cyan-400" size={28} />
          <h2 className="text-2xl font-bold text-white tracking-wide">风控引擎配置</h2>
        </div>

        <div className="grid grid-cols-2 gap-6">
          {Object.entries({
            max_position_size_pct: ['最大仓位 (%)', 0.5],
            max_daily_loss_pct: ['日最大回撤 (%)', 0.5],
            max_single_loss_pct: ['单笔止损极限 (%)', 0.5],
            stop_loss_pct: ['默认止损 (%)', 0.5],
            take_profit_pct: ['默认止盈 (%)', 0.5],
            max_leverage: ['最高杠杆 (x)', 1],
            cooldown_after_consecutive_losses: ['连亏冷却阈值 (次)', 1],
            cooldown_minutes: ['冷却时长 (分钟)', 5],
          }).map(([key, [label, step]]) => (
            <div key={key} className="space-y-2">
              <label className="text-xs text-zinc-400 uppercase tracking-wider">{label}</label>
              <input
                type="number"
                step={step as number}
                value={form[key]}
                onChange={(e) => setForm({ ...form, [key]: parseFloat(e.target.value) || 0 })}
                className="w-full bg-zinc-950/50 border border-white/10 rounded-xl p-3 text-white font-mono focus:border-cyan-400 focus:ring-1 focus:ring-cyan-400 outline-none transition-all"
              />
            </div>
          ))}
        </div>

        <div className="mt-10 flex justify-end gap-4">
          <button onClick={onClose} className="px-6 py-2.5 rounded-xl text-zinc-400 hover:text-white hover:bg-white/5 transition-colors">
            取消
          </button>
          <button
            onClick={() => onSave(form)}
            className="px-6 py-2.5 rounded-xl bg-gradient-to-r from-cyan-500 to-blue-600 text-white font-semibold shadow-lg shadow-blue-500/25 hover:shadow-blue-500/40 transition-all hover:scale-[1.02] active:scale-95"
          >
            保存配置
          </button>
        </div>
      </motion.div>
    </div>
  );
};

export default function Dashboard() {
  const [status, setStatus] = useState<AgentStatus | null>(null);
  const [balance, setBalance] = useState<any>(null);
  const [positions, setPositions] = useState<any[]>([]);
  const [riskConfig, setRiskConfig] = useState<RiskConfig | null>(null);
  const [showRiskModal, setShowRiskModal] = useState(false);
  const [ticker, setTicker] = useState<any>(null);
  const [error, setError] = useState<string | null>(null);
  const [isTestnet, setIsTestnet] = useState<boolean>(false);
  const [newsDigest, setNewsDigest] = useState<any>(null);
  const [newsList, setNewsList] = useState<any[]>([]);
  const wsRef = useRef<WebSocket | null>(null);

  const fetchData = useCallback(async () => {
    try {
      const [statusRes, balRes, posRes, netRes] = await Promise.allSettled([
        agentAPI.status(),
        accountAPI.balance(),
        accountAPI.positions(),
        import('@/lib/api').then(m => m.networkAPI.get())
      ]);
      if (statusRes.status === 'fulfilled') setStatus(statusRes.value);
      if (balRes.status === 'fulfilled') setBalance(balRes.value);
      if (posRes.status === 'fulfilled') setPositions(posRes.value);
      if (netRes.status === 'fulfilled') setIsTestnet(netRes.value.testnet);

      // 新闻情报拉取 (低优先级，异常不阻塞)
      try {
        const [digestRes, newsRes] = await Promise.allSettled([
          newsAPI.getDigest(),
          newsAPI.getNews(),
        ]);
        if (digestRes.status === 'fulfilled') setNewsDigest(digestRes.value);
        if (newsRes.status === 'fulfilled') setNewsList(newsRes.value);
      } catch { }

      setError(null);
    } catch {
      setError('无法连接核心服务节点');
    }
  }, []);

  useEffect(() => {
    fetchData();
    const interval = setInterval(fetchData, 5000);

    wsRef.current = createMarketWS((msg) => {
      if (msg.event === 'ticker') setTicker(msg.data);
      if (msg.event === 'decision') {
        setStatus(prev => prev ? { ...prev, last_decision: msg.data.signal } : prev);
        fetchData();
      }
    });

    return () => {
      clearInterval(interval);
      wsRef.current?.close();
    };
  }, [fetchData]);

  const decision = status?.last_decision;
  const isRunning = status?.is_running;

  return (
    <div className="min-h-screen bg-[#050505] text-zinc-100 selection:bg-cyan-500/30">
      {/* Dynamic Background */}
      <div className="fixed inset-0 bg-[radial-gradient(ellipse_80%_80%_at_50%_-20%,rgba(56,189,248,0.1),rgba(255,255,255,0))] pointer-events-none" />

      {/* Header */}
      <header className="sticky top-0 z-40 backdrop-blur-xl bg-black/40 border-b border-white/5">
        <div className="max-w-[1600px] mx-auto px-6 h-20 flex items-center justify-between">
          <div className="flex items-center gap-6">
            <div className="flex items-center gap-3">
              <div className="w-10 h-10 rounded-xl bg-gradient-to-br from-cyan-400 to-blue-600 flex items-center justify-center shadow-lg shadow-blue-500/20">
                <Activity className="text-white" />
              </div>
              <div>
                <h1 className="text-xl font-bold tracking-tight text-transparent bg-clip-text bg-gradient-to-r from-white to-zinc-400">Yui Terminal</h1>
                <div className="flex items-center gap-2 mt-0.5">
                  <span className="relative flex h-2 w-2">
                    {isRunning && <span className="animate-ping absolute inline-flex h-full w-full rounded-full bg-emerald-400 opacity-75"></span>}
                    <span className={`relative inline-flex rounded-full h-2 w-2 ${isRunning ? 'bg-emerald-500' : 'bg-zinc-600'}`}></span>
                  </span>
                  <span className="text-xs text-zinc-500 uppercase tracking-widest font-semibold">
                    {isRunning ? 'System Active' : 'System Offline'}
                  </span>
                </div>
              </div>
            </div>
          </div>

          <div className="flex items-center gap-4">
            {error && (
              <span className="text-sm text-red-400 bg-red-400/10 px-4 py-2 rounded-full font-medium border border-red-400/20 flex items-center gap-2">
                <span className="w-2 h-2 rounded-full bg-red-400 animate-pulse" />
                {error}
              </span>
            )}

            {/* Network Toggle Button */}
            <button
              onClick={() => {
                const targetTestnet = !isTestnet;
                networkAPI.switch(targetTestnet)
                  .then(() => {
                    setIsTestnet(targetTestnet);
                    fetchData();
                  })
                  .catch((err: any) => setError('网络切换失败: ' + err.message));
              }}
              className={`px-3 py-1.5 rounded-lg border text-xs font-bold tracking-wider uppercase flex items-center gap-2 transition-all ${isTestnet
                ? 'bg-yellow-500/10 text-yellow-500 border-yellow-500/30 hover:bg-yellow-500/20'
                : 'bg-emerald-500/10 text-emerald-500 border-emerald-500/30 hover:bg-emerald-500/20'
                }`}
              title="点击切换主网/测试网"
            >
              <Database size={14} />
              {isTestnet ? 'Testnet' : 'Mainnet'}
            </button>

            <button
              onClick={async () => {
                const cfg = await riskAPI.getConfig();
                setRiskConfig(cfg);
                setShowRiskModal(true);
              }}
              className="p-2.5 rounded-xl bg-white/5 border border-white/10 text-zinc-400 hover:text-cyan-400 hover:border-cyan-400/30 transition-all"
              title="风控设置"
            >
              <Shield size={20} />
            </button>
            <button
              onClick={() => agentAPI.executeOnce().then(fetchData).catch((err: any) => setError('手动执行失败: ' + err.message))}
              className="px-5 py-2.5 rounded-xl bg-white/5 border border-white/10 text-zinc-300 hover:bg-white/10 transition-all font-medium flex items-center gap-2"
            >
              <Settings size={18} />
              手动执行
            </button>
            <button
              onClick={() => isRunning
                ? agentAPI.stop().then(fetchData).catch((err: any) => setError('停机失败: ' + err.message))
                : agentAPI.start().then(fetchData).catch((err: any) => setError('启动失败: ' + err.message))}
              className={`px-6 py-2.5 rounded-xl font-semibold flex items-center gap-2 transition-all shadow-lg ${isRunning
                ? 'bg-red-500/10 text-red-500 border border-red-500/30 hover:bg-red-500/20 shadow-red-500/10'
                : 'bg-emerald-500/10 text-emerald-500 border border-emerald-500/30 hover:bg-emerald-500/20 shadow-emerald-500/10'
                }`}
            >
              {isRunning ? <><Square size={16} fill="currentColor" /> 紧急停机</> : <><Play size={16} fill="currentColor" /> 启动引擎</>}
            </button>
          </div>
        </div>
      </header>

      {/* Main Content */}
      <main className="max-w-[1600px] mx-auto px-6 py-8 relative z-10 w-full">

        {/* Top Stats Grid */}
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-6 mb-8">
          <StatCard
            title="总资产权益"
            value={balance?.total_balance?.toFixed(2) ?? '0.00'}
            icon={Wallet}
            suffix=" USDT"
          />
          <StatCard
            title="今日净盈亏"
            value={Math.abs(status?.daily_pnl ?? 0).toFixed(2)}
            icon={TrendIcon(status?.daily_pnl)}
            trend={status?.daily_pnl && status.daily_pnl >= 0 ? 'up' : 'down'}
            prefix={status?.daily_pnl && status.daily_pnl >= 0 ? '+' : '-'}
            suffix=" USDT"
          />
          <StatCard
            title="累计胜率/笔数"
            value={`${status?.total_trades ?? 0}`}
            icon={BarChart3}
            suffix=" Txs"
          />
          <StatCard
            title="BTC 引擎行情"
            value={ticker?.price?.toFixed(1) ?? '---'}
            icon={Activity}
          />
        </div>

        <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
          {/* AI Decision Hub */}
          <div className="lg:col-span-1 space-y-6">
            <div className="bg-glass rounded-3xl p-8 border border-white/5 relative overflow-hidden h-[400px] flex flex-col">
              <div className="absolute top-0 right-0 w-64 h-64 bg-primary/5 rounded-full blur-3xl" />
              <div className="flex items-center justify-between mb-8">
                <h2 className="text-lg font-bold text-white flex items-center gap-2">
                  <Database className="text-cyan-400" size={20} />
                  AI 决策核芯
                </h2>
                {status?.last_decision_time && (
                  <span className="text-xs font-mono text-zinc-500 flex items-center gap-1.5">
                    <Clock size={12} />
                    {new Date(status.last_decision_time).toLocaleTimeString()}
                  </span>
                )}
              </div>

              {decision ? (
                <div className="flex-1 flex flex-col justify-center">
                  <div className="text-center mb-8">
                    <motion.div
                      key={decision.action}
                      initial={{ scale: 0.8, opacity: 0 }}
                      animate={{ scale: 1, opacity: 1 }}
                      className={`inline-block px-10 py-4 rounded-2xl border ${decision.action === 'BUY' ? 'bg-emerald-500/10 border-emerald-500/30 text-emerald-400' :
                        decision.action === 'SELL' ? 'bg-red-500/10 border-red-500/30 text-red-400' :
                          'bg-zinc-800/50 border-white/10 text-zinc-300'
                        }`}
                    >
                      <span className="text-5xl font-black tracking-widest font-mono shadow-sm">
                        {decision.action}
                      </span>
                    </motion.div>
                  </div>

                  <div className="space-y-6">
                    <div>
                      <div className="flex justify-between text-xs uppercase tracking-wider text-zinc-500 font-semibold mb-2">
                        <span>决策置信度</span>
                        <span className="text-cyan-400">{(decision.confidence * 100).toFixed(0)}%</span>
                      </div>
                      <div className="h-2 w-full bg-zinc-900 rounded-full overflow-hidden border border-white/5">
                        <motion.div
                          initial={{ width: 0 }}
                          animate={{ width: `${decision.confidence * 100}%` }}
                          className="h-full bg-gradient-to-r from-blue-600 to-cyan-400 rounded-full"
                        />
                      </div>
                    </div>

                    <div className="bg-zinc-950/50 rounded-xl p-4 border border-white/5 relative">
                      <div className="absolute left-0 top-0 bottom-0 w-1 bg-cyan-500 rounded-l-xl" />
                      <p className="text-sm text-zinc-300 leading-relaxed font-mono">
                        {decision.reason || "AI 引擎无特别说明，基于当前多维度特征判定。"}
                      </p>
                    </div>
                  </div>
                </div>
              ) : (
                <div className="flex-1 flex flex-col items-center justify-center text-zinc-600">
                  <Activity size={48} className="mb-4 opacity-50" />
                  <p>引擎怠速中，等待触发</p>
                </div>
              )}
            </div>
          </div>

          {/* Active Positions & Logs */}
          <div className="lg:col-span-2 space-y-6">
            <div className="bg-glass rounded-3xl border border-white/5 overflow-hidden">
              <div className="p-6 border-b border-white/5 flex items-center justify-between">
                <h3 className="text-lg font-bold">流动性头寸</h3>
                <span className="px-3 py-1 rounded-full bg-cyan-500/10 text-cyan-400 text-xs font-semibold border border-cyan-500/20">
                  Active: {positions.length}
                </span>
              </div>
              <div className="overflow-x-auto">
                <table className="w-full text-left font-mono">
                  <thead className="bg-black/20 text-xs uppercase tracking-wider text-zinc-500">
                    <tr>
                      <th className="px-6 py-4 font-semibold">Symbol</th>
                      <th className="px-6 py-4 font-semibold">Side</th>
                      <th className="px-6 py-4 font-semibold text-right">Size</th>
                      <th className="px-6 py-4 font-semibold text-right">Entry</th>
                      <th className="px-6 py-4 font-semibold text-right">uPnL</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-white/5 text-sm">
                    {positions.length > 0 ? positions.map((p, i) => (
                      <tr key={i} className="hover:bg-white/[0.02] transition-colors">
                        <td className="px-6 py-4 font-bold text-white">{p.symbol}</td>
                        <td className="px-6 py-4">
                          <span className={`px-2 py-1 rounded-md text-xs font-bold ${p.position_side === 'LONG' ? 'bg-emerald-500/20 text-emerald-400' : 'bg-red-500/20 text-red-400'
                            }`}>
                            {p.position_side} {p.leverage}x
                          </span>
                        </td>
                        <td className="px-6 py-4 text-right">{Math.abs(p.quantity)}</td>
                        <td className="px-6 py-4 text-right text-zinc-400">{p.entry_price?.toFixed(2)}</td>
                        <td className={`px-6 py-4 text-right font-bold ${p.unrealized_pnl >= 0 ? 'text-emerald-400' : 'text-red-400'}`}>
                          {p.unrealized_pnl >= 0 ? '+' : ''}{p.unrealized_pnl?.toFixed(2)}
                        </td>
                      </tr>
                    )) : (
                      <tr>
                        <td colSpan={5} className="px-6 py-12 text-center text-zinc-600">无活跃仓位</td>
                      </tr>
                    )}
                  </tbody>
                </table>
              </div>
            </div>

            <div className="bg-glass rounded-3xl border border-white/5 overflow-hidden">
              <div className="p-6 border-b border-white/5">
                <h3 className="text-lg font-bold">决策流水账账本</h3>
              </div>
              <div className="p-4 max-h-[300px] overflow-y-auto space-y-2">
                {status?.recent_trades && status.recent_trades.length > 0 ? (
                  [...status.recent_trades].reverse().map((t, i) => (
                    <div key={i} className={`p-4 rounded-xl border flex items-start gap-4 transition-all hover:bg-white/[0.02] ${t.signal?.action === 'BUY' ? 'border-emerald-500/10 bg-emerald-500/5' :
                      t.signal?.action === 'SELL' ? 'border-red-500/10 bg-red-500/5' :
                        'border-white/5 bg-zinc-900/50'
                      }`}>
                      <div className="mt-0.5 text-xs font-mono text-zinc-500 whitespace-nowrap">
                        {t.created_at ? new Date(t.created_at).toLocaleTimeString() : '--:--'}
                      </div>
                      <div className={`font-mono font-bold w-12 ${t.signal?.action === 'BUY' ? 'text-emerald-400' : t.signal?.action === 'SELL' ? 'text-red-400' : 'text-zinc-500'
                        }`}>
                        {t.signal?.action || 'HOLD'}
                      </div>
                      <div className="flex-1 text-sm text-zinc-300 font-mono">
                        {t.signal?.reason || '系统级持有'}
                        {!t.risk_approved && (
                          <span className="block mt-1 text-red-400 text-xs">
                            <Shield className="inline w-3 h-3 mr-1" />风控拦截: {t.risk_reject_reason}
                          </span>
                        )}
                      </div>
                    </div>
                  ))
                ) : (
                  <div className="py-8 text-center text-zinc-600">暂无决策流水</div>
                )}
              </div>
            </div>
          </div>
        </div>

        {/* 📰 全球市场情报面板 */}
        <div className="max-w-[1600px] mx-auto px-6 pb-10">
          <div className="bg-glass rounded-3xl border border-white/5 overflow-hidden">
            <div className="p-6 border-b border-white/5 flex items-center justify-between">
              <h3 className="text-lg font-bold flex items-center gap-2">
                <Newspaper className="text-amber-400" size={20} />
                全球市场情报
              </h3>
              {newsDigest?.analyzed_at && (
                <span className="text-xs font-mono text-zinc-500 flex items-center gap-1">
                  <Clock size={12} />
                  {new Date(newsDigest.analyzed_at).toLocaleTimeString()}
                </span>
              )}
            </div>

            {newsDigest?.summary ? (
              <div className="p-6 space-y-4">
                {/* 情绪评分 */}
                <div className="flex items-center gap-3">
                  <span className="text-xs uppercase tracking-wider text-zinc-500 font-semibold">市场情绪</span>
                  <span className={`px-2 py-0.5 rounded-md text-xs font-bold ${newsDigest.sentiment_label === '利好' ? 'bg-emerald-500/20 text-emerald-400' :
                      newsDigest.sentiment_label === '利空' ? 'bg-red-500/20 text-red-400' :
                        'bg-zinc-700/50 text-zinc-400'
                    }`}>
                    {newsDigest.sentiment_label} ({newsDigest.sentiment_score > 0 ? '+' : ''}{newsDigest.sentiment_score?.toFixed(2)})
                  </span>
                  <span className="text-xs text-zinc-600">({newsDigest.raw_news_count} 条源数据)</span>
                </div>

                {/* 情绪色条 */}
                <div className="h-2 w-full bg-zinc-900 rounded-full overflow-hidden border border-white/5 relative">
                  <div className="absolute inset-0 flex">
                    <div className="w-1/2 bg-gradient-to-r from-red-600/30 to-transparent" />
                    <div className="w-1/2 bg-gradient-to-l from-emerald-600/30 to-transparent" />
                  </div>
                  <motion.div
                    className="absolute top-0 h-full w-1 bg-white rounded-full shadow-lg shadow-white/50"
                    initial={{ left: '50%' }}
                    animate={{ left: `${50 + (newsDigest.sentiment_score || 0) * 50}%` }}
                  />
                </div>

                {/* 关键事件标签 */}
                {newsDigest.key_events?.length > 0 && (
                  <div className="flex flex-wrap gap-2">
                    {newsDigest.key_events.map((evt: string, i: number) => (
                      <span key={i} className="px-2 py-1 rounded-lg text-xs font-mono bg-amber-500/10 text-amber-400 border border-amber-500/20 flex items-center gap-1">
                        <Zap size={10} /> {evt}
                      </span>
                    ))}
                  </div>
                )}

                {/* 情报摘要 */}
                <p className="text-sm text-zinc-300 font-mono leading-relaxed border-l-2 border-cyan-500/30 pl-4">
                  {newsDigest.summary}
                </p>

                {/* 原始新闻列表 */}
                {newsList.length > 0 && (
                  <div className="mt-4 space-y-1 max-h-[200px] overflow-y-auto">
                    <div className="text-xs uppercase tracking-wider text-zinc-600 mb-2">相关新闻源 ({newsList.length})</div>
                    {newsList.map((n: any, i: number) => (
                      <div key={i} className="flex items-start gap-2 py-1.5 text-xs border-b border-white/[0.03] last:border-0">
                        <span className={`shrink-0 px-1.5 py-0.5 rounded text-[10px] font-bold ${n.category === 'crypto' ? 'bg-cyan-500/15 text-cyan-400' :
                            n.category === 'macro' ? 'bg-blue-500/15 text-blue-400' :
                              n.category === 'regulation' ? 'bg-purple-500/15 text-purple-400' :
                                'bg-zinc-700/50 text-zinc-400'
                          }`}>
                          {n.category === 'crypto' ? '🪙' : n.category === 'macro' ? '🏦' : n.category === 'regulation' ? '🏛️' : '🌍'}
                        </span>
                        <span className="text-zinc-300 flex-1">{n.title}</span>
                        <span className="text-zinc-600 shrink-0">{n.source}</span>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            ) : (
              <div className="py-8 text-center text-zinc-600">情报智能体正在收集全球资讯...</div>
            )}
          </div>
        </div>
      </main>

      <AnimatePresence>
        {showRiskModal && riskConfig && (
          <RiskModal
            config={riskConfig}
            onSave={async (config: RiskConfig) => {
              await riskAPI.updateConfig(config as any);
              setShowRiskModal(false);
            }}
            onClose={() => setShowRiskModal(false)}
          />
        )}
      </AnimatePresence>
    </div>
  );
}

function TrendIcon(val: number | undefined | null) {
  if (val === undefined || val === null) return Activity;
  return val >= 0 ? TrendingUp : TrendingDown;
}
