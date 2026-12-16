import { describe, expect, it } from 'vitest';
import { fireEvent, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { renderApp } from '../test/render.jsx';
import { installFakeApi } from '../test/fakeApi.js';

const CONN = { serverId: 'SRV-WEB-01', name: 'Основний сайт', type: 'Nginx', url: 'https://example.com', apiKey: 'k',
  logsEndpoint: '/api/servers/SRV-WEB-01/logs', healthCheck: true, agentStatus: 'online', agentLastSeen: null };

describe('Поліпшений інтерфейс', () => {
  it('KPI-картки: онлайн, аномалії, критичні сповіщення', async () => {
    installFakeApi({ role: 'admin' });
    renderApp('/dashboard');
    const anomalies = (await screen.findByText('Аномалії')).closest('.kpi');
    expect(within(anomalies).getByText('1')).toBeInTheDocument();
    expect(anomalies).toHaveClass('kpi--amber');
    const active = screen.getByText('Активні сповіщення').closest('.kpi');
    expect(within(active).getByText('критичних: 1')).toBeInTheDocument();
    expect(screen.getByText('усі працюють')).toBeInTheDocument();
  });

  it('видалення сервера — лише після підтвердження у вікні, потім toast', async () => {
    const calls = installFakeApi({
      role: 'admin',
      routes: {
        'GET /servers/SRV-WEB-01/connection': () => [200, CONN],
        'DELETE /servers/SRV-WEB-01': () => [204, null],
      },
    });
    const user = userEvent.setup();
    renderApp('/dashboard');
    await user.click(await screen.findByRole('button', { name: 'Інфо SRV-WEB-01' }));
    const dialog = await screen.findByRole('dialog');
    await user.click(await within(dialog).findByRole('button', { name: 'Видалити сервер' }));
    expect(within(dialog).getByRole('alertdialog')).toHaveTextContent(/не можна скасувати/);
    expect(calls.some((c) => c.method === 'DELETE')).toBe(false);

    await user.click(within(dialog).getByRole('button', { name: 'Скасувати' }));
    expect(within(dialog).queryByRole('alertdialog')).toBeNull();

    await user.click(within(dialog).getByRole('button', { name: 'Видалити сервер' }));
    await user.click(within(dialog).getByRole('button', { name: 'Видалити назавжди' }));
    await waitFor(() => expect(calls.some((c) => c.method === 'DELETE' && c.path === '/servers/SRV-WEB-01')).toBe(true));
    expect(await screen.findByText('Сервер SRV-WEB-01 видалено')).toBeInTheDocument();
  });

  it('графік показує підказку зі значенням при наведенні', async () => {
    installFakeApi({ role: 'admin' });
    renderApp('/dashboard');
    const svg = await screen.findByRole('img', { name: 'Час відгуку за 24 год, мс' });
    svg.getBoundingClientRect = () => ({ left: 0, top: 0, width: 640, height: 220, right: 640, bottom: 220 });
    fireEvent.mouseMove(svg, { clientX: 639, clientY: 50 });
    const fig = svg.closest('figure');
    expect(within(fig).getByText('600 мс')).toBeInTheDocument();
    expect(within(fig).getByText(/19:00 · аномалія/)).toBeInTheDocument();
    fireEvent.mouseLeave(svg);
    expect(within(fig).queryByText('600 мс')).toBeNull();
  });
});
