import { useEffect, useState } from 'react';
import { getChannels, notifyTest } from '../api/client.js';

const STATUS = {
  sent: ['✓ надіслано', 'probe--ok'],
  failed: ['✕ помилка', 'probe--bad'],
  not_configured: ['не налаштовано', ''],
};

export default function ChannelRecipients({ serverId, form, set, errors = {}, dirty }) {
  const [status, setStatus] = useState(null);
  const [results, setResults] = useState(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    setResults(null);
    getChannels(serverId).then(setStatus).catch(() => setStatus(null));
  }, [serverId, dirty]);

  const test = async () => {
    setBusy(true);
    setResults(null);
    try {
      setResults(await notifyTest(serverId));
    } catch (e) {
      setResults([{ channel: '—', status: 'failed', error: e.message }]);
    } finally {
      setBusy(false);
    }
  };

  const chip = (ok) => <span className={`chip ${ok ? 'chip--ssl-ok' : 'chip--dev'}`}>{ok ? 'налаштовано на сервері' : 'не налаштовано'}</span>;

  return (
    <>
      <h3 className="form__sub">Отримувачі</h3>
      <div className="form__row">
        <label className="field">
          <span>Telegram chat_id {status && chip(status.telegram)}</span>
          <input value={form.telegramChat ?? ''} placeholder={status?.telegramChat ? `зараз: ${status.telegramChat}` : 'напр. 123456789'}
            onChange={(e) => set('telegramChat', e.target.value)} />
          <small className="muted">Порожньо — chat_id власника або TELEGRAM_CHAT_ID з .env</small>
          {errors.telegramChat && <em className="field__err">{errors.telegramChat}</em>}
        </label>
        <label className="field">
          <span>Email {status && chip(status.email)}</span>
          <input type="email" value={form.alertEmail ?? ''} placeholder={status?.alertEmail ? `зараз: ${status.alertEmail}` : 'admin@example.com'}
            onChange={(e) => set('alertEmail', e.target.value)} />
          <small className="muted">Порожньо — email власника сервера</small>
          {errors.alertEmail && <em className="field__err">{errors.alertEmail}</em>}
        </label>
      </div>
      {status && (!status.telegram || !status.email) && (
        <p className="muted small">
          Канал «не налаштовано» означає, що на бекенді немає {!status.telegram && 'токена бота'}{!status.telegram && !status.email && ' і '}
          {!status.email && 'SMTP'}: сповіщення зберігаються в історії, але не надсилаються. Як налаштувати — backend/README.md.
        </p>
      )}
      <div className="form__actions">
        <button type="button" className="btn" onClick={test} disabled={busy}>{busy ? 'Надсилаю…' : 'Надіслати тестове сповіщення'}</button>
        <small className="muted">Спершу збережіть налаштування — тест іде на збережених отримувачів.</small>
      </div>
      {results && (
        <ul className="test-results">
          {results.length === 0 && <li className="muted">Жоден канал не ввімкнено.</li>}
          {results.map((r) => (
            <li key={r.channel} className={`probe ${STATUS[r.status]?.[1] ?? ''}`}>
              <b>{r.channel}:</b> {STATUS[r.status]?.[0] ?? r.status}{r.recipient ? ` → ${r.recipient}` : ''}
              {r.error && <div className="small">{r.error}</div>}
            </li>
          ))}
        </ul>
      )}
    </>
  );
}
