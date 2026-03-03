'use client';

import { useState, useEffect, useCallback, useRef } from 'react';
import { agentAPI, accountAPI, riskAPI, tradeAPI, createMarketWS } from '@/lib/api';
import './dashboard.css';

interface AgentStatus {
  is_running: boolean;
  last_decision: any;
  last_decision_time: string | null;
  daily_pnl: number;
  daily_trade_count: number;
  consecutive_losses: number;
  total_trades: number;
  total_pnl: number;
  start_time: string | null;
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

// ─── Risk Config Modal ───
function RiskConfigModal({
  config,
  onSave,
  onClose,
}: {
  config: RiskConfig;
  onSave: (c: RiskConfig) => void;
  onClose: () => void;
}) {
  const [form, setForm] = useState<RiskConfig>(config);

  const fields: { key: keyof RiskConfig; label: string; step: number }[] = [
    { key: 'max_position_size_pct', label: '单笔最大仓位 (%)', step: 0.5 },
    { key: 'max_daily_loss_pct', label: '日最大亏损 (%)', step: 0.5 },
    { key: 'max_single_loss_pct', label: '单笔最大亏损 (%)', step: 0.5 },
    { key: 'stop_loss_pct', label: '默认止损 (%)', step: 0.5 },
    { key: 'take_profit_pct', label: '默认止盈 (%)', step: 0.5 },
    { key: 'max_leverage', label: '最大杠杆倍数', step: 1 },
    { key: 'cooldown_after_consecutive_losses', label: '连续亏损冷却阈值', step: 1 },
    { key: 'cooldown_minutes', label: '冷却时长 (分钟)', step: 5 },
  ];

  return (
    <div className="modal-overlay" onClick={onClose}>
      <div className="modal" onClick={(e) => e.stopPropagation()}>
        <h2 className="modal__title">🛡️ 风控参数配置</h2>
        {fields.map(({ key, label, step }) => (
          <div className="form-group" key={key}>
            <label>{label}</label>
            <input
              className="input"
              type="number"
              step={step}
              value={form[key]}
              onChange={(e) =>
                setForm({ ...form, [key]: parseFloat(e.target.value) || 0 })
              }
            />
          </div>
        ))}
        <div className="form-actions">
          <button className="btn btn--ghost" onClick={onClose}>取消</button>
          <button className="btn btn--primary" onClick={() => onSave(form)}>
            保存
          </button>
        </div>
      </div>
    </div>
  );
}

// ─── Main Dashboard ───
export default function Dashboard() {
  const [status, setStatus] = useState<AgentStatus | null>(null);
  const [balance, setBalance] = useState<any>(null);
  const [positions, setPositions] = useState<any[]>([]);
  const [decisionLogs, setDecisionLogs] = useState<any[]>([]);
  const [riskConfig, setRiskConfig] = useState<RiskConfig | null>(null);
  const [showRiskModal, setShowRiskModal] = useState(false);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [ticker, setTicker] = useState<any>(null);
  const wsRef = useRef<WebSocket | null>(null);

  // 获取数据
  const fetchData = useCallback(async () => {
    try {
      const [statusData, balanceData, posData, logData] = await Promise.allSettled([
        agentAPI.status(),
        accountAPI.balance(),
        accountAPI.positions(),
        tradeAPI.decisionLogs(20),
      ]);

      if (statusData.status === 'fulfilled') setStatus(statusData.value);
      if (balanceData.status === 'fulfilled') setBalance(balanceData.value);
      if (posData.status === 'fulfilled') setPositions(posData.value);
      if (logData.status === 'fulfilled') setDecisionLogs(logData.value);

      setError(null);
    } catch (err: any) {
      setError('无法连接后端服务');
    } finally {
      setLoading(false);
    }
  }, []);

  // 初始化
  useEffect(() => {
    fetchData();
    const interval = setInterval(fetchData, 5000);

    // WebSocket
    wsRef.current = createMarketWS((msg) => {
      if (msg.event === 'ticker') setTicker(msg.data);
      if (msg.event === 'decision') {
        setStatus((prev) =>
          prev ? { ...prev, last_decision: msg.data.signal } : prev
        );
        fetchData();
      }
    });

    return () => {
      clearInterval(interval);
      wsRef.current?.close();
    };
  }, [fetchData]);

  // Agent 控制
  const handleStart = async () => {
    try {
      await agentAPI.start();
      fetchData();
    } catch { setError('启动失败'); }
  };

  const handleStop = async () => {
    try {
      await agentAPI.stop();
      fetchData();
    } catch { setError('停止失败'); }
  };

  const handleExecuteOnce = async () => {
    try {
      const result = await agentAPI.executeOnce();
      setStatus(result);
      fetchData();
    } catch { setError('执行失败'); }
  };

  // 风控配置
  const handleOpenRisk = async () => {
    try {
      const config = await riskAPI.getConfig();
      setRiskConfig(config);
      setShowRiskModal(true);
    } catch { setError('加载风控配置失败'); }
  };

  const handleSaveRisk = async (config: RiskConfig) => {
    try {
      await riskAPI.updateConfig(config as any);
      setShowRiskModal(false);
    } catch { setError('保存失败'); }
  };

  const decision = status?.last_decision;
  const actionClass =
    decision?.action === 'BUY'
      ? 'buy'
      : decision?.action === 'SELL'
        ? 'sell'
        : 'hold';

  return (
    <div className="dashboard">
      {/* Header */}
      <header className="header">
        <div className="header__brand">
          <span className="header__logo">⚡ Yui</span>
          <div className="header__status">
            {status?.is_running ? (
              <>
                <span className="pulse-dot" />
                <span className="badge badge--green">运行中</span>
              </>
            ) : (
              <span className="badge badge--yellow">已停止</span>
            )}
          </div>
        </div>
        <div className="header__controls">
          <button className="btn btn--ghost" onClick={handleOpenRisk}>
            🛡️ 风控
          </button>
          <button className="btn btn--ghost" onClick={handleExecuteOnce}>
            ▶ 执行一次
          </button>
          {status?.is_running ? (
            <button className="btn btn--danger" onClick={handleStop}>
              ⏹ 停止
            </button>
          ) : (
            <button className="btn btn--primary" onClick={handleStart}>
              🚀 启动 Agent
            </button>
          )}
        </div>
      </header>

      {/* Error */}
      {error && (
        <div style={{ padding: '0 24px', paddingTop: 12 }}>
          <div className="badge badge--red" style={{ padding: '8px 16px', fontSize: 13 }}>
            ⚠ {error}
          </div>
        </div>
      )}

      <div className="main-grid">
        {/* Stats Row */}
        <div className="stats-row">
          <div className="card stat-card">
            <div className="stat-card__icon">💰</div>
            <div className="stat-value">
              {balance?.total_balance?.toFixed(2) ?? '---'}
            </div>
            <div className="stat-label">总余额 (USDT)</div>
          </div>
          <div className="card stat-card">
            <div className="stat-card__icon">📊</div>
            <div className={`stat-value ${(status?.daily_pnl ?? 0) >= 0 ? 'profit' : 'loss'}`}>
              {status?.daily_pnl !== undefined
                ? `${status.daily_pnl >= 0 ? '+' : ''}${status.daily_pnl.toFixed(2)}`
                : '---'}
            </div>
            <div className="stat-label">今日盈亏</div>
          </div>
          <div className="card stat-card">
            <div className="stat-card__icon">🔄</div>
            <div className="stat-value">{status?.daily_trade_count ?? 0}</div>
            <div className="stat-label">今日交易</div>
          </div>
          <div className="card stat-card">
            <div className="stat-card__icon">🏆</div>
            <div className={`stat-value ${(status?.total_pnl ?? 0) >= 0 ? 'profit' : 'loss'}`}>
              {status?.total_pnl !== undefined
                ? `${status.total_pnl >= 0 ? '+' : ''}${status.total_pnl.toFixed(2)}`
                : '---'}
            </div>
            <div className="stat-label">累计盈亏</div>
          </div>
          <div className="card stat-card">
            <div className="stat-card__icon">📈</div>
            <div className="stat-value" style={{ fontSize: 22 }}>
              {ticker?.price?.toFixed(2) ?? '---'}
            </div>
            <div className="stat-label">BTCUSDT 实时</div>
          </div>
        </div>

        {/* Decision Panel */}
        <div className="card decision-panel">
          <div className="card-header">
            <span className="card-title">🧠 AI 最新决策</span>
            {status?.last_decision_time && (
              <span style={{ fontSize: 11, color: 'var(--text-muted)' }}>
                {new Date(status.last_decision_time).toLocaleTimeString()}
              </span>
            )}
          </div>
          <div className="decision-content">
            {decision ? (
              <>
                <div className="decision-action">
                  <span className={`decision-action__label ${actionClass}`}>
                    {decision.action}
                  </span>
                  <span className="badge badge--blue">
                    置信度 {(decision.confidence * 100).toFixed(0)}%
                  </span>
                </div>
                <div style={{ marginBottom: 4 }}>
                  <div style={{ fontSize: 12, color: 'var(--text-muted)', marginBottom: 4 }}>
                    置信度
                  </div>
                  <div className="confidence-bar">
                    <div
                      className="confidence-bar__fill"
                      style={{ width: `${decision.confidence * 100}%` }}
                    />
                  </div>
                </div>
                <div className="decision-reason">
                  {decision.reason || '暂无分析'}
                </div>
              </>
            ) : (
              <div style={{ color: 'var(--text-muted)', padding: 20, textAlign: 'center' }}>
                尚无决策，启动 Agent 或手动执行一次
              </div>
            )}
          </div>
        </div>

        {/* Positions */}
        <div className="card positions-panel">
          <div className="card-header">
            <span className="card-title">📋 当前持仓</span>
            <span className="badge badge--blue">{positions.length} 个</span>
          </div>
          {positions.length > 0 ? (
            <table className="table">
              <thead>
                <tr>
                  <th>品种</th>
                  <th>方向</th>
                  <th>数量</th>
                  <th>入场价</th>
                  <th>盈亏</th>
                  <th>杠杆</th>
                </tr>
              </thead>
              <tbody>
                {positions.map((p: any, i: number) => (
                  <tr key={i}>
                    <td>{p.symbol}</td>
                    <td>
                      <span className={`badge ${p.position_side === 'LONG' ? 'badge--green' : 'badge--red'}`}>
                        {p.position_side === 'LONG' ? '多' : '空'}
                      </span>
                    </td>
                    <td>{Math.abs(p.quantity)}</td>
                    <td>{p.entry_price?.toFixed(2)}</td>
                    <td className={p.unrealized_pnl >= 0 ? 'profit' : 'loss'}>
                      {p.unrealized_pnl >= 0 ? '+' : ''}{p.unrealized_pnl?.toFixed(2)}
                    </td>
                    <td>{p.leverage}x</td>
                  </tr>
                ))}
              </tbody>
            </table>
          ) : (
            <div style={{ color: 'var(--text-muted)', padding: 24, textAlign: 'center' }}>
              暂无持仓
            </div>
          )}
        </div>

        {/* Decision Logs */}
        <div className="card log-panel">
          <div className="card-header">
            <span className="card-title">📝 决策日志</span>
            <span className="badge badge--blue">{status?.total_trades ?? 0} 笔</span>
          </div>
          <div className="log-list">
            {status?.recent_trades && status.recent_trades.length > 0 ? (
              [...status.recent_trades].reverse().map((t: any, i: number) => (
                <div
                  key={i}
                  className={`log-item log-item--${t.signal?.action?.toLowerCase() || 'hold'}`}
                >
                  <span className="log-item__time">
                    {t.created_at
                      ? new Date(t.created_at).toLocaleTimeString()
                      : '--:--'}
                  </span>
                  <span className={`log-item__action ${t.signal?.action === 'BUY' ? 'profit' : t.signal?.action === 'SELL' ? 'loss' : ''
                    }`}>
                    {t.signal?.action || '???'}
                  </span>
                  <span className="log-item__reason">
                    {t.signal?.reason || '无理由'}
                    {!t.risk_approved && t.risk_reject_reason && (
                      <span style={{ color: 'var(--accent-red)', marginLeft: 8 }}>
                        [拒绝: {t.risk_reject_reason}]
                      </span>
                    )}
                  </span>
                  <span className="log-item__confidence">
                    {t.signal?.confidence ? `${(t.signal.confidence * 100).toFixed(0)}%` : ''}
                  </span>
                </div>
              ))
            ) : (
              <div style={{ color: 'var(--text-muted)', padding: 24, textAlign: 'center' }}>
                暂无交易记录
              </div>
            )}
          </div>
        </div>
      </div>

      {/* Risk Config Modal */}
      {showRiskModal && riskConfig && (
        <RiskConfigModal
          config={riskConfig}
          onSave={handleSaveRisk}
          onClose={() => setShowRiskModal(false)}
        />
      )}
    </div>
  );
}
