
export const servers = [
  { id: 'SRV-WEB-01', name: 'Основний сайт', ip: '10.0.0.15', type: 'Nginx', status: 'up', uptime: 99.95, latency: 182, err4xx: 1.2, err5xx: 0.08, cpu: 41, ram: 63, environment: 'prod', tags: ['сайт', 'frontend'], agentStatus: 'online' },
  { id: 'SRV-WEB-02', name: 'API-шлюз', ip: '10.0.0.16', type: 'Nginx', status: 'warning', uptime: 99.41, latency: 486, err4xx: 2.7, err5xx: 0.9, cpu: 78, ram: 81, environment: 'prod', tags: ['api', 'gateway'], agentStatus: 'online' },
  { id: 'SRV-WEB-03', name: 'Особистий кабінет', ip: '10.0.0.21', type: 'Apache', status: 'up', uptime: 99.87, latency: 240, err4xx: 0.9, err5xx: 0.12, cpu: 35, ram: 52, environment: 'stage', tags: ['кабінет'], agentStatus: 'offline' },
  { id: 'SRV-WEB-04', name: 'Корпоративний портал', ip: '10.0.0.30', type: 'IIS', status: 'down', uptime: 97.12, latency: 0, err4xx: 0, err5xx: 12.4, cpu: 0, ram: 0, environment: 'prod', tags: ['портал', 'windows'], agentStatus: 'none' },
];

export const serverConfigs = {
  'SRV-WEB-01': { maxLatency: 300, maxErrorRate: 1.0, slaTarget: 99.9, checkInterval: 60, telegram: true, email: true },
  'SRV-WEB-02': { maxLatency: 400, maxErrorRate: 1.0, slaTarget: 99.5, checkInterval: 30, telegram: true, email: false },
  'SRV-WEB-03': { maxLatency: 350, maxErrorRate: 1.5, slaTarget: 99.5, checkInterval: 60, telegram: false, email: true },
  'SRV-WEB-04': { maxLatency: 500, maxErrorRate: 2.0, slaTarget: 99.0, checkInterval: 120, telegram: true, email: true },
};

function seeded(seed) {
  let s = seed;
  return () => {
    s = (s * 9301 + 49297) % 233280;
    return s / 233280;
  };
}

export function metricPoints(serverId, hours = 24) {
  const base = servers.find((s) => s.id === serverId) ?? servers[0];
  const rnd = seeded(serverId.charCodeAt(serverId.length - 1) * 97);
  const now = new Date();
  return Array.from({ length: hours }, (_, i) => {
    const t = new Date(now.getTime() - (hours - 1 - i) * 3600 * 1000);
    const down = base.status === 'down' && i >= hours - 3;
    const spike = base.status === 'warning' && (i === 15 || i === 16);
    return {
      timestamp: t,
      label: `${String(t.getHours()).padStart(2, '0')}:00`,
      responseTimeMs: down ? 0 : Math.round((base.latency || 220) * (0.75 + rnd() * 0.5) * (spike ? 2.1 : 1)),
      errorCount: down ? 120 : Math.round(rnd() * 6 + (spike ? 40 : 0)),
      activeConnections: down ? 0 : Math.round(150 + rnd() * 300),
      available: !down,
    };
  });
}

export const incidents = [
  { id: 1, serverId: 'SRV-WEB-04', start: '2026-12-12 03:12', end: null, duration: 'триває', cause: 'Сервер не відповідає (timeout), 503', severity: 'CRITICAL' },
  { id: 2, serverId: 'SRV-WEB-02', start: '2026-12-11 15:40', end: '2026-12-11 16:05', duration: '25 хв', cause: 'Latency 1020 мс > порогу 400 мс', severity: 'WARNING' },
  { id: 3, serverId: 'SRV-WEB-01', start: '2026-12-08 22:10', end: '2026-12-08 22:16', duration: '6 хв', cause: 'Перезапуск Nginx після оновлення', severity: 'WARNING' },
  { id: 4, serverId: 'SRV-WEB-03', start: '2026-12-05 09:31', end: '2026-12-05 09:49', duration: '18 хв', cause: 'HTTP 5xx 4,1 % > порогу 1,5 %', severity: 'CRITICAL' },
  { id: 5, serverId: 'SRV-WEB-02', start: '2026-12-02 11:02', end: '2026-12-02 11:14', duration: '12 хв', cause: 'CPU 98 %, черга запитів', severity: 'WARNING' },
];

export const alerts = [
  { id: 101, serverId: 'SRV-WEB-04', severity: 'CRITICAL', message: 'SRV-WEB-04 недоступний (Down/Unreachable) понад 3 год', channel: 'Telegram', time: '03:15', sent: true },
  { id: 102, serverId: 'SRV-WEB-02', severity: 'WARNING', message: 'Latency 486 мс перевищує поріг 400 мс', channel: 'Telegram', time: '06:40', sent: true },
  { id: 103, serverId: 'SRV-WEB-02', severity: 'WARNING', message: 'HTTP 5xx 0,9 % — наближення до порогу 1 %', channel: 'Email', time: '06:42', sent: false },
];

export const reports = {
  'SRV-WEB-01': { periodHours: 720, uptime: 99.95, mtbf: 240, mttr: 6, incidents: 3, errorRate: 0.31, avgLatency: 182, p95Latency: 290 },
  'SRV-WEB-02': { periodHours: 720, uptime: 99.41, mtbf: 144, mttr: 21, incidents: 5, errorRate: 1.12, avgLatency: 486, p95Latency: 910 },
  'SRV-WEB-03': { periodHours: 720, uptime: 99.87, mtbf: 360, mttr: 18, incidents: 2, errorRate: 0.42, avgLatency: 240, p95Latency: 380 },
  'SRV-WEB-04': { periodHours: 720, uptime: 97.12, mtbf: 96, mttr: 74, incidents: 7, errorRate: 3.8, avgLatency: 510, p95Latency: 1300 },
};

export const defaultConfig = { maxLatency: 300, maxErrorRate: 1.0, slaTarget: 99.9, checkInterval: 60, telegram: true, email: true,
  expectedCodes: '200-399', keyword: null, timeout: 10, retriesBeforeDown: 2, maxCpu: 90, maxRam: 90,
  anomalyDetection: true, anomalySensitivity: 3, telegramChat: null, alertEmail: null };
export const emptyReport = { periodHours: 720, uptime: 100, mtbf: null, mttr: null, incidents: 0, errorRate: 0, avgLatency: 0, p95Latency: 0 };

const DEMO_USERS = [
  { id: 1, email: 'admin@uptimeguard.local', password: 'admin123', fullName: 'Інженер з моніторингу', role: 'devops' },
  { id: 2, email: 'devops@uptimeguard.local', password: 'devops123', fullName: 'DevOps-інженер', role: 'devops' },
];
const strip = ({ password, ...u }) => u; // eslint-disable-line no-unused-vars
const wait = (v) => new Promise((r) => setTimeout(() => r(v), 150));

export function mockLogin(email, password) {
  const u = DEMO_USERS.find((x) => x.email === email.trim().toLowerCase() && x.password === password);
  if (!u) return Promise.reject(new Error('Неправильний email або пароль'));
  localStorage.setItem('ug_mock_user', JSON.stringify(strip(u)));
  return wait({ token: `mock-${u.id}`, user: strip(u) });
}
export function mockRegister({ email, fullName }) {
  const user = { id: Date.now(), email, fullName, role: 'devops' };
  localStorage.setItem('ug_mock_user', JSON.stringify(user));
  return wait({ token: `mock-${user.id}`, user });
}
export function mockMe() {
  const u = localStorage.getItem('ug_mock_user');
  return u ? wait(JSON.parse(u)) : Promise.reject(new Error('Потрібно увійти'));
}
export function mockProfile(patch) {
  const u = { ...JSON.parse(localStorage.getItem('ug_mock_user') || '{}'), ...patch };
  localStorage.setItem('ug_mock_user', JSON.stringify(u));
  return wait(u);
}
export function mockPassword(current, next) {
  const me = JSON.parse(localStorage.getItem('ug_mock_user') || '{}');
  const u = DEMO_USERS.find((x) => x.id === me.id);
  if (u && u.password !== current) return Promise.reject(new Error('Поточний пароль неправильний'));
  if (u) u.password = next;
  return wait({ token: `mock-${me.id}-${Date.now()}`, user: me });
}
export function mockAvatar(file) {
  return new Promise((resolve) => {
    const r = new FileReader();
    r.onload = () => resolve(mockProfile({ avatar: r.result }));
    r.readAsDataURL(file);
  });
}

const keys = {};
export function mockConnection(id, rotate = false) {
  if (!keys[id] || rotate) keys[id] = Math.random().toString(36).slice(2) + Math.random().toString(36).slice(2);
  const s = servers.find((x) => x.id === id) ?? {};
  return { serverId: id, name: s.name, type: s.type, url: s.url ?? null, apiKey: keys[id], logsEndpoint: `/api/servers/${id}/logs`, healthCheck: !!s.url };
}
export function mockAddServer({ name, url, type, environment = 'prod', tags = [] }) {
  const id = `SRV-${Math.random().toString(16).slice(2, 8).toUpperCase()}`;
  const full = url && !/^https?:\/\//.test(url) ? `http://${url}` : url || null;
  servers.push({ id, name, ip: full ? new URL(full).hostname : null, url: full, type, status: 'up', uptime: 100, latency: 0, err4xx: 0, err5xx: 0, cpu: 0, ram: 0, environment, tags, agentStatus: 'none' });
  return mockConnection(id);
}
export function mockDeleteServer(id) {
  const i = servers.findIndex((s) => s.id === id);
  if (i >= 0) servers.splice(i, 1);
  return null;
}

const PATHS = ['/', '/index.html', '/api/users', '/api/orders', '/login', '/static/app.js', '/api/products?page=2', '/favicon.ico', '/admin'];
const IPS = ['185.12.40.7', '91.204.16.33', '46.211.5.120', '10.0.0.5', '176.36.102.9'];
const UAS = ['Mozilla/5.0 (Windows NT 10.0) Chrome/131.0', 'curl/8.9.1', 'Googlebot/2.1', 'Mozilla/5.0 (iPhone) Safari/604.1'];
const logStore = {};
function demoLogs(id) {
  if (logStore[id]) return logStore[id];
  const s = servers.find((x) => x.id === id) ?? servers[0];
  const rnd = seeded(id.charCodeAt(id.length - 1) * 31 + 7);
  const now = Date.now();
  logStore[id] = Array.from({ length: 120 }, (_, i) => {
    const ts = new Date(now - (120 - i) * 12 * 60000);
    const x = rnd() * 100;
    const status = s.status === 'down' && i > 105 ? 503 : x < s.err5xx * 2 ? 500 : x < (s.err5xx + s.err4xx) * 2 ? 404 : x > 92 ? 304 : 200;
    const path = PATHS[Math.floor(rnd() * PATHS.length)];
    const ip = IPS[Math.floor(rnd() * IPS.length)];
    const ua = UAS[Math.floor(rnd() * UAS.length)];
    const ms = Math.round((s.latency || 220) * (0.5 + rnd()));
    return { id: i + 1, ts: ts.toISOString(), ip, method: 'GET', path, status, bytes: status === 304 ? 0 : Math.round(200 + rnd() * 9000), responseTimeMs: ms, userAgent: ua, raw: `${ip} - - "GET ${path} HTTP/1.1" ${status}` };
  }).reverse();
  return logStore[id];
}
export function mockLogs(id, { from, to, status, q, page = 1, page_size = 50 } = {}) {
  let rows = demoLogs(id);
  if (from) rows = rows.filter((r) => new Date(r.ts) >= new Date(from));
  if (to) rows = rows.filter((r) => new Date(r.ts) <= new Date(to));
  if (status) rows = rows.filter((r) => String(r.status)[0] === status[0]);
  if (q) rows = rows.filter((r) => `${r.ip} ${r.path} ${r.userAgent} ${r.raw}`.toLowerCase().includes(q.toLowerCase()));
  const pages = Math.max(Math.ceil(rows.length / page_size), 1);
  return { items: rows.slice((page - 1) * page_size, page * page_size), total: rows.length, page: Number(page), pages, pageSize: page_size };
}
export function mockUpload(id, text) {
  const lines = text.split('\n').filter((l) => l.trim() && !l.startsWith('#'));
  const rows = demoLogs(id);
  lines.forEach((raw, i) => {
    const m = raw.match(/^(\S+) .*?"(\S+) (\S+)[^"]*" (\d{3}) (\S+)/);
    if (m) rows.unshift({ id: Date.now() + i, ts: new Date().toISOString(), ip: m[1], method: m[2], path: m[3], status: Number(m[4]), bytes: Number(m[5]) || null, responseTimeMs: null, userAgent: null, raw });
  });
  return { parsedLines: lines.length, skippedLines: 0, alertsCreated: 0 };
}

export function mockTest({ url }) {
  const full = /^https?:\/\//.test(url) ? url : `https://${url}`;
  let host = full;
  try { host = new URL(full).hostname; } catch {  }
  const ok = !host.endsWith('.invalid');
  return { ok, url: full, statusCode: ok ? 200 : null, latencyMs: ok ? 120 : null, serverHeader: ok ? 'nginx/1.24.0' : null,
    detectedType: ok ? 'Nginx' : 'Other', suggestedName: host.replace(/^www\./, ''), sslExpiresAt: null,
    sslDaysLeft: ok && full.startsWith('https') ? 85 : null, error: ok ? null : 'Домен не знайдено (перевірте адресу)' };
}
export function mockPatch(id, data) {
  const s = servers.find((x) => x.id === id);
  if (s) Object.assign(s, Object.fromEntries(Object.entries(data).filter(([, v]) => v != null)));
  return s;
}
