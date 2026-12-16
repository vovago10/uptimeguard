import { useEffect, useState } from 'react';
import Modal from './Modal.jsx';
import ConnectionInfo from './ConnectionInfo.jsx';
import AdvancedFields, { DEFAULT_ADVANCED, toPayload, validateAdvanced } from './AdvancedFields.jsx';
import { AgentStatus, ENVIRONMENTS, EnvBadge, SslBadge, Tags, parseTags } from './ServerBadges.jsx';
import { addServer, deleteServer, getConnection, rotateKey, testConnection, updateServer } from '../api/client.js';
import Confirm from './Confirm.jsx';
import { Skeleton } from './Skeleton.jsx';
import { useToast } from './Toast.jsx';

const TYPES = [['Nginx', 'Nginx'], ['Apache', 'Apache'], ['IIS', 'IIS'], ['Other', 'Інший']];
const STEPS = ['Адреса', 'Перевірка', 'Логи'];

function Steps({ step }) {
  return (
    <ol className="wizard__steps">
      {STEPS.map((s, i) => (
        <li key={s} className={i === step ? 'is-active' : i < step ? 'is-done' : ''}><b>{i < step ? '✓' : i + 1}</b>{s}</li>
      ))}
    </ol>
  );
}

function TestResult({ r }) {
  return (
    <div className={`probe ${r.ok ? 'probe--ok' : 'probe--bad'}`}>
      <div className="probe__head">{r.ok ? '✓ Сервер відповідає' : '✕ Перевірка не пройдена'}</div>
      {r.error && <p className="probe__error">{r.error}</p>}
      <dl className="probe__grid">
        <div><dt>Адреса</dt><dd className="mono">{r.url}</dd></div>
        <div><dt>Код відповіді</dt><dd>{r.statusCode ?? '—'}</dd></div>
        <div><dt>Час відгуку</dt><dd>{r.latencyMs != null ? `${Math.round(r.latencyMs)} мс` : '—'}</dd></div>
        <div><dt>Заголовок Server</dt><dd>{r.serverHeader ?? '—'}</dd></div>
        <div><dt>SSL-сертифікат</dt><dd>{r.sslDaysLeft == null ? (r.url.startsWith('https') ? 'не вдалося перевірити' : 'немає (http)') : <SslBadge days={r.sslDaysLeft} />}</dd></div>
      </dl>
    </div>
  );
}

export function AddServerModal({ onClose, onCreated }) {
  const toast = useToast();
  const [step, setStep] = useState(0);
  const [url, setUrl] = useState('');
  const [showAdv, setShowAdv] = useState(false);
  const [adv, setAdv] = useState(DEFAULT_ADVANCED);
  const [advErrors, setAdvErrors] = useState({});
  const [test, setTest] = useState(null);
  const [meta, setMeta] = useState({ name: '', type: 'Other', environment: 'prod', tags: '' });
  const [nameEdited, setNameEdited] = useState(false);
  const [created, setCreated] = useState(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const setA = (k, v) => setAdv((f) => ({ ...f, [k]: v }));
  const setM = (k, v) => setMeta((m) => ({ ...m, [k]: v }));

  const runTest = async (e) => {
    e?.preventDefault();
    setError('');
    if (!/^(https?:\/\/)?[\w.-]+(:\d+)?(\/\S*)?$/.test(url.trim())) return setError('Введіть адресу, напр. example.com або http://192.168.1.20:8080');
    if (showAdv) {
      const errs = validateAdvanced(adv);
      setAdvErrors(errs);
      if (Object.keys(errs).length) return;
    }
    setBusy(true);
    try {
      const body = { url: url.trim() };
      if (showAdv) Object.assign(body, { expectedCodes: adv.expectedCodes.replace(/\s/g, ''), keyword: adv.keyword?.trim() || null, timeout: adv.timeout });
      const r = await testConnection(body);
      setTest(r);
      setMeta((m) => ({ ...m, name: nameEdited ? m.name : r.suggestedName, type: r.detectedType }));
      setStep(1);
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  };

  const save = async () => {
    if (meta.name.trim().length < 2) return setError('Назва — щонайменше 2 символи');
    setBusy(true);
    setError('');
    try {
      const body = { name: meta.name.trim(), url: test.url, type: meta.type, environment: meta.environment,
        tags: parseTags(meta.tags), checkInterval: showAdv ? adv.checkInterval : 60 };
      if (showAdv) body.advanced = toPayload(adv);
      const c = await addServer(body);
      setCreated(c);
      onCreated?.(c);
      toast.show(`Сервер ${c.serverId} додано`);
      setStep(2);
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  };

  useEffect(() => {
    if (step !== 2 || !created || created.agentStatus === 'online') return undefined;
    const t = setInterval(() => getConnection(created.serverId).then(setCreated).catch(() => {}), 5000);
    return () => clearInterval(t);
  }, [step, created]);

  return (
    <Modal title="Додати сервер" onClose={onClose} wide={step === 2 || showAdv}>
      <Steps step={step} />

      {step === 0 && (
        <form className="form" onSubmit={runTest} noValidate>
          <label className="field">
            <span>Адреса сайту або сервера</span>
            <input value={url} onChange={(e) => setUrl(e.target.value)} placeholder="example.com" autoFocus />
            <small className="muted">Достатньо домену — https:// додамо самі. Для локальної мережі: http://192.168.1.20:8080</small>
          </label>
          <details className="advanced" open={showAdv} onToggle={(e) => setShowAdv(e.currentTarget.open)}>
            <summary>Розширені налаштування</summary>
            <AdvancedFields form={adv} set={setA} errors={advErrors} />
          </details>
          {error && <em className="field__err">{error}</em>}
          <div className="form__actions">
            <button className="btn btn--primary" disabled={busy || !url.trim()}>{busy ? 'Перевіряю…' : 'Перевірити підключення'}</button>
          </div>
        </form>
      )}

      {step === 1 && test && (
        <div className="form">
          <TestResult r={test} />
          <div className="form__row">
            <label className="field"><span>Назва</span>
              <input value={meta.name} onChange={(e) => { setNameEdited(true); setM('name', e.target.value); }} />
            </label>
            <label className="field"><span>Тип веб-сервера {test.serverHeader && <small className="muted">(визначено автоматично)</small>}</span>
              <select value={meta.type} onChange={(e) => setM('type', e.target.value)}>
                {TYPES.map(([v, l]) => <option key={v} value={v}>{l}</option>)}
              </select>
            </label>
          </div>
          <div className="form__row">
            <label className="field"><span>Середовище</span>
              <select value={meta.environment} onChange={(e) => setM('environment', e.target.value)}>
                {ENVIRONMENTS.map((e) => <option key={e.id} value={e.id}>{e.label}</option>)}
              </select>
            </label>
            <label className="field"><span>Теги (через кому)</span>
              <input value={meta.tags} onChange={(e) => setM('tags', e.target.value)} placeholder="напр. магазин, api" />
            </label>
          </div>
          {error && <em className="field__err">{error}</em>}
          <div className="form__actions">
            <button type="button" className="btn btn--ghost" onClick={() => setStep(0)}>← Змінити адресу</button>
            {test.ok
              ? <button type="button" className="btn btn--primary" disabled={busy} onClick={save}>{busy ? 'Зберігаю…' : 'Зберегти й продовжити'}</button>
              : <>
                  <button type="button" className="btn btn--primary" disabled={busy} onClick={runTest}>Перевірити ще раз</button>
                  <button type="button" className="btn btn--ghost" disabled={busy} onClick={save} title="Наприклад, якщо сервер зараз вимкнений">Зберегти все одно</button>
                </>}
          </div>
        </div>
      )}

      {step === 2 && created && (
        <>
          <p className="saved">✓ Сервер «{created.name}» ({created.serverId}) додано — перевірка доступності вже працює.</p>
          <div className={`waiting ${created.agentStatus === 'online' ? 'waiting--ok' : ''}`}>
            {created.agentStatus === 'online'
              ? <>✓ Агент логів підключився — дані надходять.</>
              : <><span className="spinner" aria-hidden="true" /> Необов’язково: встановіть агент, щоб бачити помилки 4xx/5xx і логи. Очікуємо дані…</>}
          </div>
          <ConnectionInfo connection={created} />
          <div className="form__actions">
            <button className="btn btn--primary" onClick={onClose}>{created.agentStatus === 'online' ? 'Готово' : 'Пропустити — лише перевірка доступності'}</button>
          </div>
        </>
      )}
    </Modal>
  );
}

export function ServerInfoModal({ serverId, server, onClose, onDeleted }) {
  const [conn, setConn] = useState(null);
  const [error, setError] = useState('');
  const [meta, setMeta] = useState({ environment: server?.environment ?? 'prod', tags: (server?.tags ?? []).join(', ') });
  const [saved, setSaved] = useState('');
  const [ask, setAsk] = useState(null);
  const [busy, setBusy] = useState(false);
  const toast = useToast();
  useEffect(() => {
    getConnection(serverId).then(setConn).catch((e) => setError(e.message));
  }, [serverId]);

  const rotate = async () => {
    setBusy(true);
    try {
      setConn(await rotateKey(serverId));
      toast.show('Новий API-ключ згенеровано — оновіть його в агенті');
    } catch (e) {
      toast.show(e.message, 'error');
    } finally {
      setBusy(false);
      setAsk(null);
    }
  };
  const remove = async () => {
    setBusy(true);
    try {
      await deleteServer(serverId);
      toast.show(`Сервер ${serverId} видалено`);
      onDeleted?.(serverId);
      onClose();
    } catch (e) {
      toast.show(e.message, 'error');
      setBusy(false);
      setAsk(null);
    }
  };
  const saveMeta = async () => {
    setSaved('');
    try {
      await updateServer(serverId, { environment: meta.environment, tags: parseTags(meta.tags) });
      setSaved('✓ Збережено');
      toast.show('Середовище й теги збережено');
    } catch (e) {
      setSaved(`✕ ${e.message}`);
    }
  };

  return (
    <Modal title={`Підключення сервера ${serverId}`} onClose={onClose} wide>
      {error && <p className="field__err">{error}</p>}
      {!conn && !error && <div aria-busy="true"><Skeleton h={22} w="50%" /><div style={{ height: 12 }} /><Skeleton h={120} /></div>}
      {conn && (
        <>
          <div className="info-status">
            <AgentStatus status={conn.agentStatus} lastSeen={conn.agentLastSeen} />
            {server && <EnvBadge env={server.environment} />}
            {server && <Tags tags={server.tags} />}
            {server && <SslBadge days={server.sslDaysLeft} />}
          </div>
          <div className="form__row info-meta">
            <label className="field"><span>Середовище</span>
              <select value={meta.environment} onChange={(e) => setMeta((m) => ({ ...m, environment: e.target.value }))}>
                {ENVIRONMENTS.map((e) => <option key={e.id} value={e.id}>{e.label}</option>)}
              </select>
            </label>
            <label className="field"><span>Теги (через кому)</span>
              <input value={meta.tags} onChange={(e) => setMeta((m) => ({ ...m, tags: e.target.value }))} />
            </label>
            <div className="info-meta__save">
              <button type="button" className="btn btn--ghost" onClick={saveMeta}>Зберегти</button>
              {saved && <span className={saved.startsWith('✓') ? 'saved' : 'field__err'}>{saved}</span>}
            </div>
          </div>
          <ConnectionInfo connection={conn} />
          {ask === 'rotate' && <Confirm text="Згенерувати новий API-ключ? Агент зі старим ключем перестане надсилати логи." confirmLabel="Згенерувати" danger={false} busy={busy} onConfirm={rotate} onCancel={() => setAsk(null)} />}
          {ask === 'delete' && <Confirm text={`Видалити сервер ${serverId} разом з його метриками, логами та звітами? Цю дію не можна скасувати.`} confirmLabel="Видалити назавжди" busy={busy} onConfirm={remove} onCancel={() => setAsk(null)} />}
          {!ask && (
            <div className="form__actions">
              <button type="button" className="btn btn--ghost" onClick={() => setAsk('rotate')}>Згенерувати новий ключ</button>
              <button type="button" className="btn btn--danger" onClick={() => setAsk('delete')}>Видалити сервер</button>
            </div>
          )}
        </>
      )}
    </Modal>
  );
}

export function DeleteServerModal({ server, onClose, onDeleted }) {
  const [typed, setTyped] = useState('');
  const [busy, setBusy] = useState(false);
  const toast = useToast();
  const ok = typed.trim().toUpperCase() === server.id.toUpperCase();
  const remove = async (e) => {
    e.preventDefault();
    if (!ok) return;
    setBusy(true);
    try {
      await deleteServer(server.id);
      toast.show(`Сервер ${server.id} видалено`);
      onDeleted?.(server.id);
      onClose();
    } catch (err) {
      toast.show(err.message, 'error');
      setBusy(false);
    }
  };
  return (
    <Modal title="Видалити сервер" onClose={onClose}>
      <form className="form" onSubmit={remove}>
        <div className="confirm confirm--danger">
          <p>Сервер <b>{server.id}</b>{server.name ? ` «${server.name}»` : ''} буде видалено разом з метриками, логами, інцидентами, звітами і сповіщеннями. API-ключ агента перестане діяти. Цю дію не можна скасувати.</p>
        </div>
        <label className="field">
          <span>Щоб підтвердити, введіть ID сервера <code>{server.id}</code></span>
          <input value={typed} onChange={(e) => setTyped(e.target.value)} autoFocus placeholder={server.id} aria-label="ID сервера для підтвердження" />
        </label>
        <div className="form__actions">
          <button type="button" className="btn btn--ghost" onClick={onClose} disabled={busy}>Скасувати</button>
          <button type="submit" className="btn btn--solid-danger" disabled={!ok || busy}>{busy ? 'Видаляю…' : 'Видалити назавжди'}</button>
        </div>
      </form>
    </Modal>
  );
}
