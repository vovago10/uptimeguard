import { vi } from 'vitest';

export const USERS = {
  admin: { id: 1, email: 'admin@uptimeguard.local', fullName: 'Інженер з моніторингу', role: 'devops', avatar: null },
  devops: { id: 2, email: 'devops@uptimeguard.local', fullName: 'DevOps-інженер', role: 'devops', avatar: null },
};

const SERVER = {
  id: 'SRV-WEB-01', name: 'Основний сайт', ip: '10.0.0.10', url: 'https://example.com', type: 'Nginx', status: 'up',
  uptime: 99.95, latency: 120, err4xx: 0.5, err5xx: 0.1, cpu: 42, ram: 63, lastSeen: '2026-12-12T13:00:00',
  environment: 'prod', tags: ['сайт'], agentStatus: 'online', agentLastSeen: '2026-12-12T13:00:00',
  sslExpiresAt: null, sslDaysLeft: null,
};

const point = (i, extra = {}) => ({
  timestamp: `2026-12-12T${String(i).padStart(2, '0')}:00:00`, label: `${String(i).padStart(2, '0')}:00`,
  responseTimeMs: 120, errorCount: 2, activeConnections: 10, available: true, anomaly: false, errorAnomaly: false, ...extra,
});
const METRICS = Array.from({ length: 20 }, (_, i) => point(i, i >= 18 ? { responseTimeMs: 600, anomaly: true } : {}));
const SYSTEM = Array.from({ length: 10 }, (_, i) => ({
  timestamp: `2026-12-12T${String(i).padStart(2, '0')}:00:00`, label: `${String(i).padStart(2, '0')}:00`,
  cpu: i === 9 ? 88 : 30, ram: 55, cpuAnomaly: i === 9, ramAnomaly: false,
}));
const CONFIG = {
  maxLatency: 300, maxErrorRate: 1, slaTarget: 99.9, checkInterval: 60, telegram: true, email: true,
  expectedCodes: '200-399', keyword: null, timeout: 10, retriesBeforeDown: 2, maxCpu: 90, maxRam: 90,
  anomalyDetection: true, anomalySensitivity: 3, telegramChat: null, alertEmail: null,
};
const ALERTS = [
  { id: 2, serverId: 'SRV-WEB-01', severity: 'WARNING', message: 'Аномалія: SRV-WEB-01: latency 600 мс — незвично для сервера (зазвичай ≈ 120 мс, z = 9,5)',
    channel: 'Telegram', time: '18:00', sent: false, status: 'not_configured', error: null },
  { id: 1, serverId: 'SRV-WEB-01', severity: 'CRITICAL', message: 'SRV-WEB-01 недоступний (Down)',
    channel: 'Email', time: '10:00', sent: true, status: 'sent', error: null },
];
const LOGS = [
  { id: 1, ts: '2026-12-12T13:01:00', ip: '10.0.0.5', method: 'GET', path: '/', status: 200, bytes: 100, responseTimeMs: 12, userAgent: 'curl', raw: 'r1' },
  { id: 2, ts: '2026-12-12T13:02:00', ip: '10.0.0.6', method: 'POST', path: '/api/pay', status: 500, bytes: 10, responseTimeMs: 900, userAgent: 'curl', raw: 'r2' },
];

const json = (status, body) => Promise.resolve(new Response(body === null ? null : JSON.stringify(body),
  { status, headers: { 'Content-Type': 'application/json' } }));

export function installFakeApi({ role = null, routes = {} } = {}) {
  const calls = [];
  if (role) localStorage.setItem('ug_token', `token-${role}`);
  const fetchMock = vi.fn((input, init = {}) => {
    const url = new URL(String(input), 'http://localhost');
    const method = (init.method || 'GET').toUpperCase();
    const path = url.pathname.replace(/^\/api/, '');
    const body = init.body && typeof init.body === 'string' && init.headers?.['Content-Type']?.includes('json') ? JSON.parse(init.body) : init.body;
    const auth = init.headers?.Authorization;
    calls.push({ method, path, query: Object.fromEntries(url.searchParams), body, auth });
    const key = `${method} ${path}`;
    const who = auth?.replace('Bearer token-', '');
    for (const [pattern, handler] of Object.entries(routes)) {
      const [m, p] = pattern.split(' ');
      if (m === method && new RegExp(`^${p}$`).test(path)) return json(...handler(body, url));
    }
    if (key === 'POST /auth/login') {
      const u = Object.values(USERS).find((x) => x.email === body.email);
      const key2 = Object.keys(USERS).find((k) => USERS[k] === u);
      const ok = u && body.password === `${key2}123`;
      return ok ? json(200, { token: `token-${key2}`, user: u }) : json(401, { detail: 'Неправильний email або пароль' });
    }
    if (!auth || !USERS[who]) return json(401, { detail: 'Потрібен вхід' });
    if (key === 'GET /auth/telegram') return json(200, { configured: false, linked: false, bot: null });
    if (key === 'GET /auth/me') return json(200, USERS[who]);
    if (key === 'GET /servers') return json(200, [SERVER]);
    if (key === `GET /servers/${SERVER.id}`) return json(200, SERVER);
    if (/^GET \/servers\/[^/]+\/metrics$/.test(key)) return json(200, METRICS);
    if (/^GET \/servers\/[^/]+\/system$/.test(key)) return json(200, SYSTEM);
    if (/^GET \/servers\/[^/]+\/config$/.test(key)) return json(200, CONFIG);
    if (/^GET \/servers\/[^/]+\/channels$/.test(key)) return json(200, { telegram: false, email: false, telegramChat: null, alertEmail: USERS[who].email });
    if (/^GET \/servers\/[^/]+\/logs$/.test(key)) {
      const st = url.searchParams.get('status');
      const items = LOGS.filter((l) => !st || String(l.status)[0] === st[0]);
      return json(200, { items, total: items.length, page: 1, pages: 1, pageSize: 50 });
    }
    if (/^GET \/servers\/[^/]+\/ml\/anomaly$/.test(key)) return json(200, { model: { state: 'learning', rows: 30, need: 120, features: [] }, latest: null, history: [] });
    if (/^GET \/servers\/[^/]+\/ml\/forecast$/.test(key)) return json(200, { items: [], windowMin: 30, minR2: 0.6 });
    if (/^GET \/servers\/[^/]+\/ml\/log-clusters$/.test(key)) return json(200, { total: 0, hours: 24, clusters: [] });
    if (key === 'GET /alerts') return json(200, ALERTS);
    if (key === 'GET /incidents') return json(200, []);
    return json(404, { detail: `Немає імітації для ${key}` });
  });
  vi.stubGlobal('fetch', fetchMock);
  return calls;
}
