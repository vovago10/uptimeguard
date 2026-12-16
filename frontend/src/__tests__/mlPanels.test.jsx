import { describe, expect, it } from 'vitest';
import { screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { renderApp } from '../test/render.jsx';
import { installFakeApi } from '../test/fakeApi.js';

const READY = {
  model: { state: 'ready', rows: 1440, need: 120, features: ['latency', 'rps', 'cpu', 'ram'], threshold: 0.62, trainedAt: '2026-12-14T15:00:00' },
  latest: { ts: '2026-12-14T15:20', score: 0.91, threshold: 0.62, isAnomaly: true, details: 'незвичне співвідношення: запитів/с 15,0 і CPU 50,0 %' },
  history: [{ ts: '2026-12-14T15:19', label: '15:19', score: 0.5, isAnomaly: false }, { ts: '2026-12-14T15:20', label: '15:20', score: 0.91, isAnomaly: true }],
};
const hist = Array.from({ length: 30 }, (_, i) => ({ label: `14:${String(30 + i).padStart(2, '0')}`, value: 200 + i * 8 }));
const FORECAST = {
  windowMin: 30, minR2: 0.6,
  items: [
    { metric: 'latency', current: 432, p15: 552, p30: 672, p60: 912, slopePerMin: 8, r2: 0.97, threshold: 500, etaMin: 9, createdAt: '2026-12-14T15:00:00',
      history: hist, line: [0, 15, 30, 45, 60].map((m) => ({ label: `+${m}`, value: 432 + 8 * m })) },
    { metric: 'cpu', current: 30, p15: 30, p30: 30, p60: 30, slopePerMin: 0, r2: 1, threshold: 90, etaMin: null, createdAt: '2026-12-14T15:00:00',
      history: hist.map((p) => ({ ...p, value: 30 })), line: [0, 15, 30, 45, 60].map((m) => ({ label: `+${m}`, value: 30 })) },
  ],
};
const CLUSTERS = {
  total: 112, hours: 24,
  clusters: [
    { signature: '5xx GET /api/report/{id}', label: 'GET /api/report/{id} → 500', count: 60, share: 53.6, statuses: { 500: 60 }, methods: { GET: 60 }, clients: { browser: 60 }, examples: ['ex-500'], isNew: false },
    { signature: '4xx GET /.env', label: 'GET /.env → 404 (+3 схож.)', count: 32, share: 28.6, statuses: { 404: 32 }, methods: { GET: 32 }, clients: { bot: 32 }, examples: ['scan /.env'], isNew: true },
  ],
};
const routes = {
  'GET /servers/[^/]+/ml/anomaly': () => [200, READY],
  'GET /servers/[^/]+/ml/forecast': () => [200, FORECAST],
  'GET /servers/[^/]+/ml/log-clusters': () => [200, CLUSTERS],
};

describe('ML-аналіз', () => {
  it('дашборд: стан «навчання», поки модель не готова', async () => {
    installFakeApi({ role: 'admin' });
    renderApp('/dashboard');
    const card = await screen.findByTestId('ml-score');
    expect(within(card).getByText(/Навчання: зібрано 30 з 120 хвилин/)).toBeInTheDocument();
    expect(screen.getByText(/Прогноз з'явиться/)).toBeInTheDocument();
  });

  it('дашборд: оцінка, пояснення, прогноз із попередженням і перемикання метрик', async () => {
    installFakeApi({ role: 'devops', routes });
    renderApp('/dashboard');
    const card = await screen.findByTestId('ml-score');
    expect(within(card).getByText('0,91')).toBeInTheDocument();
    expect(within(card).getByText('незвично')).toBeInTheDocument();
    expect(within(card).getByText(/запитів\/с 15,0 і CPU 50,0 %/)).toBeInTheDocument();
    expect(within(card).getByRole('meter')).toHaveAttribute('aria-valuenow', '0.91');
    const lat = screen.getByTestId('forecast-latency');
    expect(within(lat).getByText('поріг через ~9 хв')).toBeInTheDocument();
    await userEvent.click(screen.getByRole('tab', { name: 'CPU' }));
    expect(within(screen.getByTestId('forecast-cpu')).getByText('поріг не загрожує')).toBeInTheDocument();
  });

  it('логи: типи помилок із часткою, позначкою «новий тип» і прикладами', async () => {
    installFakeApi({ role: 'admin', routes });
    renderApp('/logs/SRV-WEB-01');
    const box = await screen.findByTestId('error-types');
    expect(within(box).getByText(/Помилкових запитів: 112/)).toBeInTheDocument();
    expect(within(box).getByText('GET /api/report/{id} → 500')).toBeInTheDocument();
    expect(within(box).getAllByText('новий тип')).toHaveLength(1);
    await userEvent.click(within(box).getByText('GET /.env → 404 (+3 схож.)'));
    expect(within(box).getByText('scan /.env')).toBeInTheDocument();
    expect(within(box).getByText(/bot × 32/)).toBeInTheDocument();
  });
});
