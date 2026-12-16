import { useEffect, useRef, useState } from 'react';
import { telegramLink, telegramStatus, telegramUnlink } from '../api/client.js';
import { useToast } from './Toast.jsx';

export default function TelegramCard() {
  const [st, setSt] = useState(null);
  const [link, setLink] = useState(null);
  const [busy, setBusy] = useState(false);
  const { show } = useToast();
  const timer = useRef(null);

  useEffect(() => {
    telegramStatus().then(setSt).catch(() => setSt({ configured: false, linked: false, bot: null }));
    return () => clearInterval(timer.current);
  }, []);

  const waitForLink = (expiresAt) => {
    clearInterval(timer.current);
    timer.current = setInterval(async () => {
      if (Date.now() > new Date(expiresAt).getTime()) { clearInterval(timer.current); setLink(null); return; }
      try {
        const s = await telegramStatus();
        if (s.linked) { clearInterval(timer.current); setLink(null); setSt(s); show('Telegram підключено — сповіщення надходитимуть у бот'); }
      } catch {  }
    }, 3000);
  };

  const connect = async () => {
    setBusy(true);
    try {
      const l = await telegramLink();
      setLink(l);
      window.open(l.url, '_blank', 'noopener');
      waitForLink(l.expiresAt);
    } catch (e) {
      show(e.message, 'error');
    } finally {
      setBusy(false);
    }
  };

  const disconnect = async () => {
    setBusy(true);
    try {
      await telegramUnlink();
      setSt((s) => ({ ...s, linked: false }));
      show('Telegram відключено');
    } catch (e) {
      show(e.message, 'error');
    } finally {
      setBusy(false);
    }
  };

  if (!st) return null;
  return (
    <div className="card tg-card" aria-label="Сповіщення в Telegram">
      <h2 className="card__title">Сповіщення в Telegram</h2>
      {!st.configured && <p className="muted small">Бот не налаштовано на сервері (TELEGRAM_BOT_TOKEN).</p>}
      {st.configured && st.linked && (
        <>
          <p className="small">✓ Підключено{st.bot ? <> до <b>@{st.bot}</b></> : null}. Усі сповіщення про ваші сервери надходять у Telegram.</p>
          <button className="btn btn--ghost" onClick={disconnect} disabled={busy}>Відключити</button>
        </>
      )}
      {st.configured && !st.linked && (
        <>
          <p className="small muted">Отримуйте Down/Up, WARNING/CRITICAL, CPU/RAM, SSL і аномалії у Telegram-бот{st.bot ? <> <b>@{st.bot}</b></> : null}.</p>
          <button className="btn btn--primary" onClick={connect} disabled={busy}>Підключити Telegram</button>
          <p className="small muted tg-card__alt">
            Або просто напишіть боту{st.bot ? <> <a href={`https://t.me/${st.bot}`} target="_blank" rel="noreferrer">@{st.bot}</a></> : null} команду <b>/start</b> і увійдіть тим самим email і паролем.
          </p>
          {link && (
            <p className="small tg-card__wait">
              Відкрийте <a href={link.url} target="_blank" rel="noreferrer">посилання на бота</a> і натисніть <b>Start</b>.
              Посилання діє 10 хвилин; цей блок оновиться сам.
            </p>
          )}
        </>
      )}
    </div>
  );
}
