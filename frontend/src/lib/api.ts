const API_BASE = process.env.NEXT_PUBLIC_API_URL || 'http://localhost:8000';

export async function fetchAPI(path: string, options?: RequestInit) {
    const res = await fetch(`${API_BASE}${path}`, {
        ...options,
        headers: {
            'Content-Type': 'application/json',
            ...options?.headers,
        },
    });
    if (!res.ok) {
        let errDetail = `API Error: ${res.status}`;
        try {
            const errData = await res.json();
            if (errData.detail) errDetail = errData.detail;
        } catch { } // ignore JSON parse errors
        throw new Error(errDetail);
    }
    return res.json();
}

// Agent 控制
export const agentAPI = {
    start: () => fetchAPI('/api/agent/start', { method: 'POST' }),
    stop: () => fetchAPI('/api/agent/stop', { method: 'POST' }),
    status: () => fetchAPI('/api/agent/status'),
    executeOnce: () => fetchAPI('/api/agent/execute-once', { method: 'POST' }),
};

// 网络环境
export const networkAPI = {
    get: () => fetchAPI('/api/network'),
    switch: (testnet: boolean) => fetchAPI('/api/network', {
        method: 'PUT',
        body: JSON.stringify({ testnet }),
    }),
};

// 账户
export const accountAPI = {
    balance: () => fetchAPI('/api/account/balance'),
    positions: () => fetchAPI('/api/account/positions'),
    snapshot: () => fetchAPI('/api/account/snapshot'),
};

// 市场
export const marketAPI = {
    price: (symbol: string) => fetchAPI(`/api/market/price/${symbol}`),
    snapshot: (symbol: string) => fetchAPI(`/api/market/snapshot/${symbol}`),
    realtime: (symbol: string) => fetchAPI(`/api/market/realtime/${symbol}`),
};

// 风控
export const riskAPI = {
    getConfig: () => fetchAPI('/api/risk/config'),
    updateConfig: (config: Record<string, number>) =>
        fetchAPI('/api/risk/config', {
            method: 'PUT',
            body: JSON.stringify(config),
        }),
};

// 交易历史 & 日志
export const tradeAPI = {
    history: (limit = 50) => fetchAPI(`/api/trades/history?limit=${limit}`),
    decisionLogs: (limit = 50) => fetchAPI(`/api/decisions/logs?limit=${limit}`),
};

// 新闻情报
export const newsAPI = {
    getNews: (symbol = 'BTCUSDT', limit = 20) => fetchAPI(`/api/news?symbol=${symbol}&limit=${limit}`),
    getDigest: (symbol = 'BTCUSDT') => fetchAPI(`/api/news/digest?symbol=${symbol}`),
    getAll: (limit = 50) => fetchAPI(`/api/news/all?limit=${limit}`),
};

// WebSocket 连接
export function createMarketWS(onMessage: (data: any) => void): WebSocket | null {
    const wsBase = API_BASE.replace('http', 'ws');
    try {
        const ws = new WebSocket(`${wsBase}/ws/market`);
        ws.onmessage = (event) => {
            const data = JSON.parse(event.data);
            onMessage(data);
        };
        ws.onerror = (err) => console.error('WebSocket error:', err);
        return ws;
    } catch {
        console.error('WebSocket connection failed');
        return null;
    }
}
