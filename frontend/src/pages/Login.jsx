import { useEffect, useState } from 'react';
import { Navigate, useLocation, useNavigate } from 'react-router-dom';
import { useAuth } from '../auth/AuthContext.jsx';
import { USE_MOCK, authOptions } from '../api/client.js';

export default function Login() {
  const { user, login, register } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const [mode, setMode] = useState('login');
  const preset = new URLSearchParams(location.search).get('email') ?? '';
  const [form, setForm] = useState({ email: preset, password: '', fullName: '' });
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const set = (k, v) => setForm((f) => ({ ...f, [k]: v }));
  const target = location.state?.from ?? '/dashboard';
  const [options, setOptions] = useState({ registration: true, demoLogins: true });
  useEffect(() => { authOptions().then(setOptions).catch(() => {}); }, []);
  useEffect(() => { if (!options.registration) setMode('login'); }, [options.registration]);

  if (user) return <Navigate to={target} replace />;

  const submit = async (e) => {
    e.preventDefault();
    setError('');
    if (!/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(form.email)) return setError('Вкажіть коректний email');
    if (form.password.length < 6) return setError('Пароль — щонайменше 6 символів');
    if (mode === 'register' && form.fullName.trim().length < 2) return setError('Вкажіть ім’я');
    setBusy(true);
    try {
      if (mode === 'login') await login(form.email, form.password);
      else await register({ email: form.email, password: form.password, fullName: form.fullName.trim() });
      navigate(target, { replace: true });
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="container page auth">
      <form className="card auth__card form" onSubmit={submit} noValidate>
        {options.registration && (
          <div className="tabs">
            <button type="button" className={`tabs__btn ${mode === 'login' ? 'tabs__btn--active' : ''}`} onClick={() => setMode('login')}>Вхід</button>
            <button type="button" className={`tabs__btn ${mode === 'register' ? 'tabs__btn--active' : ''}`} onClick={() => setMode('register')}>Реєстрація</button>
          </div>
        )}
        <h1>{mode === 'login' ? 'Вхід до UptimeGuard' : 'Новий користувач'}</h1>
        {mode === 'register' && (
          <label className="field"><span>Ім’я</span>
            <input value={form.fullName} onChange={(e) => set('fullName', e.target.value)} autoComplete="name" />
          </label>
        )}
        <label className="field"><span>Email</span>
          <input type="email" value={form.email} autoFocus={!preset} onChange={(e) => set('email', e.target.value)} autoComplete="username" />
        </label>
        <label className="field"><span>Пароль</span>
          <input type="password" value={form.password} autoFocus={Boolean(preset)} onChange={(e) => set('password', e.target.value)}
            autoComplete={mode === 'login' ? 'current-password' : 'new-password'} />
        </label>
        {error && <em className="field__err">{error}</em>}
        <button className="btn btn--primary btn--block" disabled={busy}>{busy ? 'Зачекайте…' : mode === 'login' ? 'Увійти' : 'Зареєструватися'}</button>
        {options.demoLogins && (
          <div className="auth__demo small">
            <b>Демо-облікові записи{USE_MOCK ? ' (демо-режим)' : ''}:</b>
            <div><code>admin@uptimeguard.local</code> / <code>admin123</code></div>
            <div><code>devops@uptimeguard.local</code> / <code>devops123</code></div>
          </div>
        )}
      </form>
    </div>
  );
}
