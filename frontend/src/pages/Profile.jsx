import { useRef, useState } from 'react';
import { useAuth, Avatar } from '../auth/AuthContext.jsx';
import { useToast } from '../components/Toast.jsx';
import { changePassword, deleteAvatar, updateProfile, uploadAvatar } from '../api/client.js';
import TelegramCard from '../components/TelegramCard.jsx';

const MAX_PHOTO = 2 * 1024 * 1024;
const PHOTO_TYPES = ['image/jpeg', 'image/png', 'image/webp'];
const bytes = (s) => new TextEncoder().encode(s).length;

export default function Profile() {
  const { user, updateUser } = useAuth();
  const { show: toast } = useToast();
  const file = useRef(null);
  const [name, setName] = useState(user.fullName);
  const [nameErr, setNameErr] = useState('');
  const [pw, setPw] = useState({ current: '', next: '', repeat: '' });
  const [pwErr, setPwErr] = useState('');
  const [busy, setBusy] = useState('');
  const [photoErr, setPhotoErr] = useState('');

  const run = async (what, fn) => {
    setBusy(what);
    try { return await fn(); } finally { setBusy(''); }
  };

  const saveName = async (e) => {
    e.preventDefault();
    const v = name.trim().replace(/\s+/g, ' ');
    if (v.length < 2) return setNameErr('Ім’я має містити щонайменше 2 символи');
    setNameErr('');
    await run('name', async () => {
      try {
        updateUser(await updateProfile(v));
        toast('Ім’я збережено');
      } catch (err) { setNameErr(err.message); }
    });
  };

  const pickPhoto = async (e) => {
    const f = e.target.files?.[0];
    e.target.value = '';
    if (!f) return;
    if (!PHOTO_TYPES.includes(f.type)) return setPhotoErr('Підтримуються лише JPG, PNG або WebP');
    if (f.size > MAX_PHOTO) return setPhotoErr('Файл завеликий (максимум 2 МБ)');
    setPhotoErr('');
    await run('photo', async () => {
      try {
        updateUser(await uploadAvatar(f));
        toast('Фото профілю оновлено');
      } catch (err) { setPhotoErr(err.message); }
    });
  };

  const removePhoto = () => run('photo', async () => {
    try {
      updateUser(await deleteAvatar());
      toast('Фото видалено');
    } catch (err) { setPhotoErr(err.message); }
  });

  const savePassword = async (e) => {
    e.preventDefault();
    if (!pw.current) return setPwErr('Введіть поточний пароль');
    if (pw.next.length < 6) return setPwErr('Новий пароль — щонайменше 6 символів');
    if (bytes(pw.next) > 72) return setPwErr('Пароль задовгий (максимум 72 байти — приблизно 36 літер кирилицею)');
    if (pw.next !== pw.repeat) return setPwErr('Паролі не збігаються');
    if (pw.next === pw.current) return setPwErr('Новий пароль має відрізнятися від поточного');
    setPwErr('');
    await run('password', async () => {
      try {
        const { token, user: u } = await changePassword(pw.current, pw.next);
        updateUser(u, token);
        setPw({ current: '', next: '', repeat: '' });
        toast('Пароль змінено. Інші сесії цього акаунта завершено');
      } catch (err) { setPwErr(err.message); }
    });
  };

  const setP = (k) => (e) => setPw((p) => ({ ...p, [k]: e.target.value }));

  return (
    <div className="container page">
      <div className="page__head">
        <div>
          <h1>Налаштування профілю</h1>
          <p className="muted">{user.email} · DevOps-інженер</p>
        </div>
      </div>
      <div className="settings">
        <section className="card">
          <h2>Фото профілю</h2>
          <div className="settings__photo">
            <Avatar user={user} size={96} />
            <div>
              <input ref={file} type="file" accept="image/jpeg,image/png,image/webp" hidden onChange={pickPhoto} data-testid="photo-input" />
              <button type="button" className="btn btn--primary" disabled={busy === 'photo'} onClick={() => file.current.click()}>
                {busy === 'photo' ? 'Завантаження…' : user.avatar ? 'Змінити фото' : 'Завантажити фото'}
              </button>
              {user.avatar && <button type="button" className="btn btn--ghost" disabled={busy === 'photo'} onClick={removePhoto} style={{ marginLeft: 8 }}>Видалити</button>}
              <p className="settings__hint">JPG, PNG або WebP до 2 МБ. Фото буде обрізано до квадрата 256×256. Без фото показуються ініціали.</p>
              {photoErr && <em className="field__err">{photoErr}</em>}
            </div>
          </div>
        </section>

        <form className="card form" onSubmit={saveName} noValidate>
          <h2>Ім’я</h2>
          <label className="field"><span>Ім’я та прізвище</span>
            <input value={name} onChange={(e) => setName(e.target.value)} autoComplete="name" maxLength={120} />
          </label>
          {nameErr && <em className="field__err">{nameErr}</em>}
          <div><button className="btn btn--primary" disabled={busy === 'name' || name.trim() === user.fullName}>Зберегти ім’я</button></div>
        </form>

        <form className="card form" onSubmit={savePassword} noValidate>
          <h2>Зміна пароля</h2>
          <input type="text" autoComplete="username" value={user.email} readOnly hidden />
          <label className="field"><span>Поточний пароль</span>
            <input type="password" value={pw.current} onChange={setP('current')} autoComplete="current-password" />
          </label>
          <div className="form__row">
            <label className="field"><span>Новий пароль</span>
              <input type="password" value={pw.next} onChange={setP('next')} autoComplete="new-password" />
            </label>
            <label className="field"><span>Повторіть новий пароль</span>
              <input type="password" value={pw.repeat} onChange={setP('repeat')} autoComplete="new-password" />
            </label>
          </div>
          <p className="settings__hint">Щонайменше 6 символів. Після зміни на інших пристроях доведеться увійти знову.</p>
          {pwErr && <em className="field__err">{pwErr}</em>}
          <div><button className="btn btn--primary" disabled={busy === 'password'}>{busy === 'password' ? 'Зберігаю…' : 'Змінити пароль'}</button></div>
        </form>

        <TelegramCard />
      </div>
    </div>
  );
}
