import { describe, expect, it } from 'vitest';
import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { renderApp } from '../test/render.jsx';
import { installFakeApi } from '../test/fakeApi.js';

describe('Дашборд', () => {
  it('показує сервер, CPU/RAM і графіки з позначками аномалій', async () => {
    installFakeApi({ role: 'admin' });
    renderApp('/dashboard');
    expect((await screen.findAllByText(/Основний сайт/)).length).toBeGreaterThan(0);
    expect(screen.getByText('42% / 63%', { exact: false })).toBeInTheDocument();
    const latency = await screen.findByRole('img', { name: 'Час відгуку за 24 год, мс' });
    expect(within(latency.closest('figure')).getAllByTestId('anomaly')).toHaveLength(2);
    expect(within(latency.closest('figure')).getByText(/аномалій: 2/)).toBeInTheDocument();
    const cpu = screen.getByRole('img', { name: 'CPU сервера (від агента), %' });
    expect(within(cpu.closest('figure')).getAllByTestId('anomaly')).toHaveLength(1);
    const ram = screen.getByRole('img', { name: 'RAM сервера (від агента), %' });
    expect(within(ram.closest('figure')).queryAllByTestId('anomaly')).toHaveLength(0);
  });

  it('сповіщення-аномалія має позначку і статус доставки', async () => {
    installFakeApi({ role: 'admin' });
    renderApp('/dashboard');
    const msg = await screen.findByText(/^Аномалія: SRV-WEB-01: latency 600 мс/);
    const item = msg.closest('li');
    expect(within(item).getByText('аномалія')).toBeInTheDocument();
    expect(within(item).getByText('канал не налаштовано')).toBeInTheDocument();
    expect(screen.getByText('✓ надіслано')).toBeInTheDocument();
  });
});

describe('Майстер «Додати сервер»', () => {
  it('URL → перевірка підключення → автоназва й тип → збереження', async () => {
    const calls = installFakeApi({
      role: 'admin',
      routes: {
        'POST /servers/test': (b) => [200, { ok: true, url: `https://${b.url}`, statusCode: 200, latencyMs: 85.2, serverHeader: 'nginx/1.24.0',
          detectedType: 'Nginx', suggestedName: 'shop.example.com', sslExpiresAt: null, sslDaysLeft: 40, error: null }],
        'POST /servers': (b) => [201, { serverId: 'SRV-NEW001', name: b.name, type: b.type, url: b.url, apiKey: 'k', logsEndpoint: '/api/servers/SRV-NEW001/logs',
          healthCheck: true, agentStatus: 'none', agentLastSeen: null }],
        'GET /servers/SRV-NEW001/connection': () => [200, { serverId: 'SRV-NEW001', name: 'shop.example.com', type: 'Nginx', url: 'https://shop.example.com',
          apiKey: 'k', logsEndpoint: '/api/servers/SRV-NEW001/logs', healthCheck: true, agentStatus: 'none', agentLastSeen: null }],
      },
    });
    const user = userEvent.setup();
    renderApp('/dashboard');
    await user.click((await screen.findAllByRole('button', { name: '+ Додати сервер' }))[0]);
    const dialog = await screen.findByRole('dialog');
    await user.type(within(dialog).getByLabelText(/^Адреса сайту або сервера/), 'shop.example.com');
    await user.click(within(dialog).getByRole('button', { name: 'Перевірити підключення' }));

    expect(await within(dialog).findByLabelText(/^Назва/)).toHaveValue('shop.example.com');
    expect(calls.find((c) => c.path === '/servers/test').body).toEqual({ url: 'shop.example.com' });
    expect(within(dialog).getByText(/85/)).toBeInTheDocument();

    await user.click(within(dialog).getByRole('button', { name: 'Зберегти й продовжити' }));
    expect(await within(dialog).findByText(/Сервер «shop.example.com» \(SRV-NEW001\) додано/)).toBeInTheDocument();
    const create = calls.find((c) => c.method === 'POST' && c.path === '/servers');
    expect(create.body).toMatchObject({ name: 'shop.example.com', url: 'https://shop.example.com', type: 'Nginx', environment: 'prod' });
  });

  it('неправильна адреса — помилка без запиту до API; помилка підключення — повідомлення', async () => {
    const calls = installFakeApi({ role: 'admin', routes: { 'POST /servers/test': () => [502, { detail: 'Сервер не відповідає: timeout' }] } });
    const user = userEvent.setup();
    renderApp('/dashboard');
    await user.click((await screen.findAllByRole('button', { name: '+ Додати сервер' }))[0]);
    const dialog = await screen.findByRole('dialog');
    const input = within(dialog).getByLabelText(/^Адреса сайту або сервера/);
    await user.type(input, 'не адреса!');
    await user.click(within(dialog).getByRole('button', { name: 'Перевірити підключення' }));
    expect(await within(dialog).findByText(/Введіть адресу/)).toBeInTheDocument();
    expect(calls.some((c) => c.path === '/servers/test')).toBe(false);

    await user.clear(input);
    await user.type(input, 'down.example.com');
    await user.click(within(dialog).getByRole('button', { name: 'Перевірити підключення' }));
    expect(await within(dialog).findByText('Сервер не відповідає: timeout')).toBeInTheDocument();
  });
});

describe('Логи', () => {
  it('фільтр за HTTP-кодом передається в запит і показує лише 5xx', async () => {
    const calls = installFakeApi({ role: 'admin' });
    const user = userEvent.setup();
    renderApp('/logs/SRV-WEB-01');
    expect(await screen.findByText('/api/pay')).toBeInTheDocument();
    expect(screen.getByText('/')).toBeInTheDocument();
    await user.selectOptions(screen.getByLabelText('HTTP-код'), '5xx');
    await waitFor(() => expect(screen.queryByText('/')).not.toBeInTheDocument());
    expect(screen.getByText('/api/pay')).toBeInTheDocument();
    expect(calls.filter((c) => c.path.endsWith('/logs')).at(-1).query.status).toBe('5xx');
  });
});
