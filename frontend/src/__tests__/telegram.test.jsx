import { describe, expect, it, vi } from 'vitest';
import { screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { renderApp } from '../test/render.jsx';
import { installFakeApi } from '../test/fakeApi.js';

describe('Блок «Сповіщення в Telegram»', () => {
  it('«Підключити Telegram» відкриває одноразове посилання на бота', async () => {
    const open = vi.spyOn(window, 'open').mockImplementation(() => null);
    const calls = installFakeApi({
      role: 'admin',
      routes: {
        'GET /auth/telegram': () => [200, { configured: true, linked: false, bot: 'reabilityReport_Bot' }],
        'POST /auth/telegram/link': () => [200, { bot: 'reabilityReport_Bot', url: 'https://t.me/reabilityReport_Bot?start=abc123', expiresAt: '2099-01-01T00:00:00' }],
      },
    });
    renderApp('/dashboard');
    await userEvent.click(await screen.findByRole('button', { name: 'Підключити Telegram' }));
    expect(calls.some((c) => c.method === 'POST' && c.path === '/auth/telegram/link' && c.auth)).toBe(true);
    expect(open).toHaveBeenCalledWith('https://t.me/reabilityReport_Bot?start=abc123', '_blank', 'noopener');
    expect(screen.getByRole('link', { name: 'посилання на бота' })).toHaveAttribute('href', 'https://t.me/reabilityReport_Bot?start=abc123');
    open.mockRestore();
  });

  it('прив\'язаний акаунт можна відключити', async () => {
    const calls = installFakeApi({
      role: 'devops',
      routes: {
        'GET /auth/telegram': () => [200, { configured: true, linked: true, bot: 'reabilityReport_Bot' }],
        'DELETE /auth/telegram': () => [204, null],
      },
    });
    renderApp('/dashboard');
    expect(await screen.findByText(/Підключено/)).toBeInTheDocument();
    await userEvent.click(screen.getByRole('button', { name: 'Відключити' }));
    await waitFor(() => expect(screen.getByRole('button', { name: 'Підключити Telegram' })).toBeInTheDocument());
    expect(calls.some((c) => c.method === 'DELETE' && c.path === '/auth/telegram')).toBe(true);
  });
});
