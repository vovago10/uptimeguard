import { describe, expect, it } from 'vitest';
import { screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { renderApp } from '../test/render.jsx';
import { installFakeApi } from '../test/fakeApi.js';

const where = () => screen.getByTestId('location').textContent;

describe('Вхід, вихід і захист маршрутів', () => {
  it('без входу закриті сторінки перенаправляють на /login', async () => {
    installFakeApi();
    for (const path of ['/dashboard', '/devops', '/logs', '/report']) {
      const { unmount } = renderApp(path);
      await waitFor(() => expect(where()).toBe('/login'));
      unmount();
    }
  });

  it('вхід зберігає токен і відкриває дашборд, вихід — очищує', async () => {
    const calls = installFakeApi();
    const user = userEvent.setup();
    renderApp('/login');
    await user.type(screen.getByLabelText('Email'), 'admin@uptimeguard.local');
    await user.type(screen.getByLabelText('Пароль'), 'admin123');
    await user.click(screen.getByRole('button', { name: 'Увійти' }));
    await waitFor(() => expect(where()).toBe('/dashboard'));
    expect(localStorage.getItem('ug_token')).toBe('token-admin');
    expect(calls.find((c) => c.path === '/auth/login').body).toEqual({ email: 'admin@uptimeguard.local', password: 'admin123' });
    expect(await screen.findByRole('heading', { name: 'Дашборд моніторингу' })).toBeInTheDocument();

    await user.click(screen.getByRole('button', { name: /^Профіль:/ }));
    await user.click(screen.getByRole('menuitem', { name: /Вийти/ }));
    expect(localStorage.getItem('ug_token')).toBeNull();
    await waitFor(() => expect(screen.queryByRole('button', { name: /^Профіль:/ })).not.toBeInTheDocument());
    expect(JSON.parse(localStorage.getItem('ug_accounts'))).toEqual([]);
  });

  it('неправильний пароль показує помилку і не пускає далі', async () => {
    installFakeApi();
    const user = userEvent.setup();
    renderApp('/login');
    await user.type(screen.getByLabelText('Email'), 'admin@uptimeguard.local');
    await user.type(screen.getByLabelText('Пароль'), 'short');
    await user.click(screen.getByRole('button', { name: 'Увійти' }));
    expect(await screen.findByText('Пароль — щонайменше 6 символів')).toBeInTheDocument();
    await user.type(screen.getByLabelText('Пароль'), '-wrong');
    await user.click(screen.getByRole('button', { name: 'Увійти' }));
    expect(await screen.findByText(/Неправильний email або пароль/)).toBeInTheDocument();
    expect(where()).toBe('/login');
    expect(localStorage.getItem('ug_token')).toBeNull();
  });

  it('після входу повертає на сторінку, з якої перенаправило', async () => {
    installFakeApi();
    const user = userEvent.setup();
    renderApp('/logs');
    await waitFor(() => expect(where()).toBe('/login'));
    await user.type(screen.getByLabelText('Email'), 'admin@uptimeguard.local');
    await user.type(screen.getByLabelText('Пароль'), 'admin123');
    await user.click(screen.getByRole('button', { name: 'Увійти' }));
    await waitFor(() => expect(where()).toMatch(/^\/logs/));
  });

  it('прострочений токен (401) — вихід і повернення на вхід', async () => {
    installFakeApi({ routes: { 'GET /auth/me': () => [401, { detail: 'Токен прострочено' }] } });
    localStorage.setItem('ug_token', 'token-admin');
    renderApp('/dashboard');
    await waitFor(() => expect(where()).toBe('/login'));
    expect(localStorage.getItem('ug_token')).toBeNull();
  });
});

describe('Ролі', () => {
  it('роль одна: будь-який користувач бачить і відкриває сторінку DevOps, вибору ролі при реєстрації немає', async () => {
    installFakeApi({ role: 'admin' });
    const { unmount } = renderApp('/devops');
    expect(await screen.findByRole('heading', { name: 'Налаштування DevOps' })).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'DevOps' })).toBeInTheDocument();
    expect(screen.queryByText('Адміністратор')).not.toBeInTheDocument();
    unmount();
    localStorage.clear();
    installFakeApi();
    const user = userEvent.setup();
    renderApp('/login');
    await user.click(await screen.findByRole('button', { name: 'Реєстрація' }));
    expect(screen.queryByLabelText('Роль')).not.toBeInTheDocument();
  });

  it('DevOps бачить свою сторінку з налаштуваннями аномалій', async () => {
    installFakeApi({ role: 'devops' });
    renderApp('/devops');
    expect(await screen.findByRole('heading', { name: 'Налаштування DevOps' })).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'DevOps' })).toBeInTheDocument();
    expect(await screen.findByLabelText(/Сповіщати про незвичні значення/)).toBeChecked();
    expect(screen.getByLabelText(/^Чутливість \(z\)/)).toHaveValue(3);
  });
});
