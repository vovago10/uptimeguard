import { describe, expect, it, vi } from 'vitest';
import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { renderApp } from '../test/render.jsx';
import { installFakeApi, USERS } from '../test/fakeApi.js';

const where = () => screen.getByTestId('location').textContent;
const openMenu = async (user) => {
  await user.click(await screen.findByRole('button', { name: /^Профіль:/ }));
  return screen.getByRole('menu', { name: 'Меню профілю' });
};

describe('Меню профілю', () => {
  it('клік на аватар відкриває меню вниз: налаштування, зміна акаунту, вихід; Escape закриває', async () => {
    installFakeApi({ role: 'devops' });
    const user = userEvent.setup();
    renderApp('/dashboard');
    const menu = await openMenu(user);
    expect(within(menu).getByText('devops@uptimeguard.local')).toBeInTheDocument();
    for (const name of [/Налаштування профілю/, /Додати акаунт/, /Вийти/]) {
      expect(within(menu).getByRole('menuitem', { name })).toBeInTheDocument();
    }
    expect(within(menu).getByText('Змінити акаунт')).toBeInTheDocument();
    await user.keyboard('{Escape}');
    expect(screen.queryByRole('menu')).not.toBeInTheDocument();
    await openMenu(user);
    await user.click(screen.getByRole('menuitem', { name: /Налаштування профілю/ }));
    await waitFor(() => expect(where()).toBe('/profile'));
    expect(await screen.findByRole('heading', { name: 'Налаштування профілю' })).toBeInTheDocument();
  });

  it('зміна імені і пароля: перевірка на клієнті, потім новий токен', async () => {
    const calls = installFakeApi({
      role: 'devops',
      routes: {
        'PATCH /auth/me': (b) => [200, { ...USERS.devops, fullName: b.fullName }],
        'POST /auth/password': (b) => (b.current === 'devops123'
          ? [200, { token: 'token-devops', user: USERS.devops }] : [400, { detail: 'Поточний пароль неправильний' }]),
      },
    });
    const user = userEvent.setup();
    renderApp('/profile');
    const name = await screen.findByLabelText('Ім’я та прізвище');
    await user.clear(name);
    await user.type(name, 'Володимир Рожко');
    await user.click(screen.getByRole('button', { name: 'Зберегти ім’я' }));
    expect(await screen.findByText('Ім’я збережено')).toBeInTheDocument();
    expect(calls.find((c) => c.method === 'PATCH').body).toEqual({ fullName: 'Володимир Рожко' });
    expect(screen.getByRole('button', { name: /^Профіль: Володимир Рожко/ })).toBeInTheDocument();

    await user.type(screen.getByLabelText('Поточний пароль'), 'devops123');
    await user.type(screen.getByLabelText('Новий пароль'), 'newpass1');
    await user.type(screen.getByLabelText('Повторіть новий пароль'), 'newpass2');
    await user.click(screen.getByRole('button', { name: 'Змінити пароль' }));
    expect(await screen.findByText('Паролі не збігаються')).toBeInTheDocument();
    expect(calls.some((c) => c.path === '/auth/password')).toBe(false);
    await user.clear(screen.getByLabelText('Повторіть новий пароль'));
    await user.type(screen.getByLabelText('Повторіть новий пароль'), 'newpass1');
    await user.click(screen.getByRole('button', { name: 'Змінити пароль' }));
    expect(await screen.findByText(/Пароль змінено/)).toBeInTheDocument();
    expect(calls.find((c) => c.path === '/auth/password').body).toEqual({ current: 'devops123', new: 'newpass1' });
  });

  it('фото: перевірка типу і розміру, завантаження як файл', async () => {
    const calls = installFakeApi({ role: 'devops', routes: { 'PUT /auth/avatar': () => [200, { ...USERS.devops, avatar: 'data:image/jpeg;base64,AAAA' }] } });
    const user = userEvent.setup({ applyAccept: false });
    renderApp('/profile');
    const input = await screen.findByTestId('photo-input');
    await user.upload(input, new File(['x'], 'a.gif', { type: 'image/gif' }));
    expect(await screen.findByText('Підтримуються лише JPG, PNG або WebP')).toBeInTheDocument();
    await user.upload(input, new File([new Uint8Array(2 * 1024 * 1024 + 1)], 'big.png', { type: 'image/png' }));
    expect(await screen.findByText('Файл завеликий (максимум 2 МБ)')).toBeInTheDocument();
    await user.upload(input, new File(['png'], 'me.png', { type: 'image/png' }));
    expect(await screen.findByText('Фото профілю оновлено')).toBeInTheDocument();
    const put = calls.find((c) => c.method === 'PUT');
    expect(put.path).toBe('/auth/avatar');
    expect(put.body).toBeInstanceOf(File);
    expect(document.querySelector('img.avatar--img')).toHaveAttribute('src', 'data:image/jpeg;base64,AAAA');
  });

  it('«Змінити акаунт»: перемикання на збережений акаунт без пароля; недійсний токен — вхід з email', async () => {
    installFakeApi({ role: 'devops' });
    localStorage.setItem('ug_accounts', JSON.stringify([
      { id: 1, email: 'admin@uptimeguard.local', fullName: 'Інженер з моніторингу', avatar: null, token: 'token-admin' },
      { id: 9, email: 'old@uptimeguard.local', fullName: 'Старий акаунт', avatar: null, token: 'token-expired' },
    ]));
    const user = userEvent.setup();
    renderApp('/dashboard');
    let menu = await openMenu(user);
    await user.click(within(menu).getByRole('menuitem', { name: /Інженер з моніторингу/ }));
    await waitFor(() => expect(localStorage.getItem('ug_token')).toBe('token-admin'));
    expect(await screen.findByRole('button', { name: /^Профіль: Інженер з моніторингу/ })).toBeInTheDocument();
    menu = await openMenu(user);
    expect(within(menu).getByRole('menuitem', { name: /DevOps-інженер/ })).toBeInTheDocument();
    await user.click(within(menu).getByRole('menuitem', { name: /Старий акаунт/ }));
    await waitFor(() => expect(where()).toBe('/login'));
    expect(screen.getByLabelText('Email')).toHaveValue('old@uptimeguard.local');
    const saved = JSON.parse(localStorage.getItem('ug_accounts'));
    expect(saved.find((a) => a.email === 'old@uptimeguard.local').token).toBeNull();
    expect(JSON.stringify(saved)).not.toMatch(/password/i);
  });
});

describe('Дашборд', () => {
  it('клік по «Активні сповіщення» плавно прокручує до списку сповіщень і підсвічує його', async () => {
    installFakeApi({ role: 'devops' });
    const scroll = vi.fn();
    Element.prototype.scrollIntoView = scroll;
    const user = userEvent.setup();
    renderApp('/dashboard');
    await user.click(await screen.findByRole('button', { name: /Активні сповіщення: 2/ }));
    const box = document.getElementById('alerts');
    expect(scroll).toHaveBeenCalledWith({ behavior: 'smooth', block: 'start' });
    expect(scroll.mock.contexts.at(-1)).toBe(box);
    expect(box).toHaveClass('flash');
    expect(within(box).getByText('Останні сповіщення')).toBeInTheDocument();
  });
});
