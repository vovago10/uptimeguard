
import * as mockData from '../mock/data.js';

export const USE_MOCK = import.meta.env.VITE_USE_MOCK !== 'false';
const API = import.meta.env.VITE_API_URL ?? '/api';
const TOKEN_KEY = 'ug_token';

export const getToken = () => localStorage.getItem(TOKEN_KEY);
export const setToken = (t) => (t ? localStorage.setItem(TOKEN_KEY, t) : localStorage.removeItem(TOKEN_KEY));

async function request(path, { body, method = 'GET', text = false, type } = {}) {
  const headers = {};
  const token = getToken();
  if (token) headers.Authorization = `Bearer ${token}`;
  if (body !== undefined) headers['Content-Type'] = type ?? (text ? 'text/plain; charset=utf-8' : 'application/json');
  const res = await fetch(`${API}${path}`, {
    method,
    headers,
    body: body === undefined ? undefined : text || type ? body : JSON.stringify(body),
  });
  if (res.status === 401 && token) {
    setToken(null);
    window.dispatchEvent(new Event('ug:logout'));
  }
  if (!res.ok) {
    let msg = `Помилка ${res.status}`;
    try {
      const err = await res.json();
      msg = typeof err.detail === 'string' ? err.detail : err.detail?.map((d) => String(d.msg).replace(/^Value error, /, '')).join('; ') || msg;
    } catch {  }
    throw new Error(msg);
  }
  return res.status === 204 ? null : res.json();
}

const mock = (value) => new Promise((r) => setTimeout(() => r(structuredClone(value)), 120));
const qs = (params) => {
  const p = Object.entries(params).filter(([, v]) => v !== undefined && v !== null && v !== '');
  return p.length ? `?${new URLSearchParams(p)}` : '';
};

export const login = (email, password) =>
  USE_MOCK ? mockData.mockLogin(email, password) : request('/auth/login', { method: 'POST', body: { email, password } });
export const register = (data) => (USE_MOCK ? mockData.mockRegister(data) : request('/auth/register', { method: 'POST', body: data }));
export const authOptions = () => (USE_MOCK ? mock({ registration: true, demoLogins: true }) : request('/auth/options'));
export const me = () => (USE_MOCK ? mockData.mockMe() : request('/auth/me'));
export const updateProfile = (fullName) =>
  USE_MOCK ? mockData.mockProfile({ fullName }) : request('/auth/me', { method: 'PATCH', body: { fullName } });
export const changePassword = (current, next) =>
  USE_MOCK ? mockData.mockPassword(current, next) : request('/auth/password', { method: 'POST', body: { current, new: next } });
export const uploadAvatar = (file) =>
  USE_MOCK ? mockData.mockAvatar(file) : request('/auth/avatar', { method: 'PUT', body: file, type: file.type });
export const deleteAvatar = () => (USE_MOCK ? mockData.mockProfile({ avatar: null }) : request('/auth/avatar', { method: 'DELETE' }));
export const telegramStatus = () => (USE_MOCK ? mock({ configured: false, linked: false, bot: null }) : request('/auth/telegram'));
export const telegramLink = () => (USE_MOCK ? Promise.reject(new Error('У демо-режимі Telegram недоступний')) : request('/auth/telegram/link', { method: 'POST' }));
export const telegramUnlink = () => (USE_MOCK ? mock(null) : request('/auth/telegram', { method: 'DELETE' }));

export const getServers = () => (USE_MOCK ? mock(mockData.servers) : request('/servers'));
export const getServer = (id) =>
  USE_MOCK ? mock(mockData.servers.find((s) => s.id === id) ?? mockData.servers[0]) : request(`/servers/${id}`);
export const addServer = (data) => (USE_MOCK ? mock(mockData.mockAddServer(data)) : request('/servers', { method: 'POST', body: data }));
export const testConnection = (data) =>
  USE_MOCK ? mock(mockData.mockTest(data)) : request('/servers/test', { method: 'POST', body: data });
export const updateServer = (id, data) =>
  USE_MOCK ? mock(mockData.mockPatch(id, data)) : request(`/servers/${id}`, { method: 'PATCH', body: data });
export const deleteServer = (id) => (USE_MOCK ? mock(mockData.mockDeleteServer(id)) : request(`/servers/${id}`, { method: 'DELETE' }));
export const getConnection = (id) => (USE_MOCK ? mock(mockData.mockConnection(id)) : request(`/servers/${id}/connection`));
export const rotateKey = (id) => (USE_MOCK ? mock(mockData.mockConnection(id, true)) : request(`/servers/${id}/rotate-key`, { method: 'POST' }));

export const getMetrics = (id, hours = 24) =>
  USE_MOCK ? mock(mockData.metricPoints(id, hours)) : request(`/servers/${id}/metrics?hours=${hours}`);

export const getChannels = (id) =>
  USE_MOCK ? mock({ telegram: false, email: false, telegramChat: null, alertEmail: null }) : request(`/servers/${id}/channels`);
export const notifyTest = (id) =>
  USE_MOCK
    ? mock([{ channel: 'Telegram', status: 'not_configured', error: 'Демо-режим: відправка вимкнена' }])
    : request(`/servers/${id}/notify-test`, { method: 'POST' });

export const getSystem = (id, hours = 24) => (USE_MOCK ? mock([]) : request(`/servers/${id}/system?hours=${hours}`));

export const getConfig = (id) => (USE_MOCK ? mock(mockData.serverConfigs[id] ?? mockData.defaultConfig) : request(`/servers/${id}/config`));

export function saveConfig(id, config) {
  if (USE_MOCK) {
    mockData.serverConfigs[id] = { ...config };
    return mock(config);
  }
  return request(`/servers/${id}/config`, { method: 'PUT', body: config });
}

export const getLogs = (id, params = {}) =>
  USE_MOCK ? mock(mockData.mockLogs(id, params)) : request(`/servers/${id}/logs${qs(params)}`);
export const uploadLogs = (id, text) =>
  USE_MOCK ? mock(mockData.mockUpload(id, text)) : request(`/servers/${id}/logs`, { method: 'POST', body: text, text: true });

export const getReport = (id) => (USE_MOCK ? mock(mockData.reports[id] ?? mockData.emptyReport) : request(`/reports/${id}`));

export const getIncidents = (id) =>
  USE_MOCK
    ? mock(id ? mockData.incidents.filter((i) => i.serverId === id) : mockData.incidents)
    : request(`/incidents${id ? `?server_id=${id}` : ''}`);

const ML_DEMO = { model: { state: 'learning', rows: 0, need: 120, features: [] }, latest: null, history: [] };
export const getMlAnomaly = (id, hours = 6) => (USE_MOCK ? mock(ML_DEMO) : request(`/servers/${id}/ml/anomaly?hours=${hours}`));
export const getMlForecast = (id) => (USE_MOCK ? mock({ items: [], windowMin: 30, minR2: 0.6 }) : request(`/servers/${id}/ml/forecast`));
export const getLogClusters = (id, hours = 24) =>
  (USE_MOCK ? mock({ total: 0, hours, clusters: [] }) : request(`/servers/${id}/ml/log-clusters?hours=${hours}`));

export const getAlerts = () => (USE_MOCK ? mock(mockData.alerts) : request('/alerts'));

export const isSLACompliant = (uptime, slaTarget) => uptime >= slaTarget;
export const allowedDowntimeMin = (slaTarget, days = 30) => ((100 - slaTarget) / 100) * days * 24 * 60;
