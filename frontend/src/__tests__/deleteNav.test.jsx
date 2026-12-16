import { describe, expect, it } from 'vitest';
import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { renderApp } from '../test/render.jsx';
import { installFakeApi } from '../test/fakeApi.js';

describe('видалення сервера кнопкою-кошиком', () => {
  it('потрібно ввести ID; після видалення — toast і оновлений список', async () => {
    let deleted = false;
    const calls = installFakeApi({ role: 'devops', routes: { 'DELETE /servers/SRV-WEB-01': () => { deleted = true; return [204, null]; } } });
    const user = userEvent.setup();
    renderApp('/dashboard');
    await user.click(await screen.findByRole('button', { name: 'Видалити SRV-WEB-01' }));
    const dialog = await screen.findByRole('dialog', { name: 'Видалити сервер' });
    const go = within(dialog).getByRole('button', { name: 'Видалити назавжди' });
    expect(go).toBeDisabled();
    await user.type(within(dialog).getByLabelText('ID сервера для підтвердження'), 'SRV-WEB-02');
    expect(go).toBeDisabled();
    await user.clear(within(dialog).getByLabelText('ID сервера для підтвердження'));
    await user.type(within(dialog).getByLabelText('ID сервера для підтвердження'), 'srv-web-01');
    expect(calls.some((c) => c.method === 'DELETE')).toBe(false);
    await user.click(go);
    await waitFor(() => expect(deleted).toBe(true));
    expect(await screen.findByText('Сервер SRV-WEB-01 видалено')).toBeInTheDocument();
    await waitFor(() => expect(calls.filter((c) => c.method === 'GET' && c.path === '/servers').length).toBeGreaterThan(1));
  });
});

describe('навігація', () => {
  it('після входу немає «Головна», логотип веде на дашборд', async () => {
    installFakeApi({ role: 'admin' });
    renderApp('/dashboard');
    const nav = await screen.findByRole('navigation', { name: 'Головне меню' });
    await within(nav).findByRole('link', { name: 'Дашборд' });
    expect(within(nav).queryByRole('link', { name: 'Головна' })).toBeNull();
    expect(document.querySelector('header a.logo')).toHaveAttribute('href', '/dashboard');
  });

  it('гість бачить «Головна» і логотип веде на лендінг', async () => {
    installFakeApi({ role: null });
    renderApp('/');
    const nav = await screen.findByRole('navigation', { name: 'Головне меню' });
    expect(within(nav).getByRole('link', { name: 'Головна' })).toBeInTheDocument();
    expect(document.querySelector('header a.logo')).toHaveAttribute('href', '/');
  });
});
