import { useEffect, useRef, useState } from 'react';
import { Link, useLocation } from 'react-router-dom';
import { getServers, getMetrics, getAlerts, getConfig, getSystem, getMlAnomaly, getMlForecast } from '../api/client.js';
import useApi from '../api/useApi.js';
import { LineChart, BarChart } from '../components/Charts.jsx';
import { AddServerModal, DeleteServerModal, ServerInfoModal } from '../components/ServerModals.jsx';
import { AgentStatus, EnvBadge, SslBadge, Tags } from '../components/ServerBadges.jsx';
import { useAuth, roleName } from '../auth/AuthContext.jsx';
import { PageSkeleton, Skeleton } from '../components/Skeleton.jsx';
import TelegramCard from '../components/TelegramCard.jsx';
import { ForecastPanel, MlScoreCard } from '../components/MlPanels.jsx';

const statusText = { up: 'Працює', warning: 'Попередження', down: 'Недоступний' };
const fmt = (n, d = 2) => n.toLocaleString('uk-UA', { minimumFractionDigits: d, maximumFractionDigits: d });

export default function Dashboard() {
  const { user } = useAuth();
  const [picked, setPicked] = useState(null);
  const [reload, setReload] = useState(0);
  const [modal, setModal] = useState(null);
  const [env, setEnv] = useState('');
  const [tag, setTag] = useState('');
  const { data: servers } = useApi(getServers, [reload]);
  const { data: alerts } = useApi(getAlerts, [reload]);
  const alertsRef = useRef(null);
  const { hash } = useLocation();
  const selected = servers?.some((s) => s.id === picked) ? picked : servers?.[0]?.id;
  const { data: metrics } = useApi(() => (selected ? getMetrics(selected, 24) : Promise.resolve(null)), [selected, reload]);
  const { data: system } = useApi(() => (selected ? getSystem(selected, 24) : Promise.resolve(null)), [selected, reload]);
  const { data: config } = useApi(() => (selected ? getConfig(selected) : Promise.resolve(null)), [selected]);
  const { data: ml } = useApi(() => (selected ? Promise.all([getMlAnomaly(selected), getMlForecast(selected)]) : Promise.resolve(null)), [selected, reload]);
  const refresh = () => setReload((n) => n + 1);

  const modals = (
    <>
      {modal === 'add' && <AddServerModal onClose={() => { setModal(null); refresh(); }} />}
      {modal?.del && <DeleteServerModal server={modal.del} onClose={() => { setModal(null); refresh(); }} onDeleted={() => setPicked(null)} />}
      {modal?.info && <ServerInfoModal serverId={modal.info} server={servers?.find((s) => s.id === modal.info)} onClose={() => { setModal(null); refresh(); }} />}
    </>
  );

  useEffect(() => {
    if (hash === '#alerts' && alerts && servers) alertsRef.current?.scrollIntoView({ behavior: 'smooth', block: 'start' });
  }, [hash, alerts, servers]);

  if (!servers) return <PageSkeleton />;
  if (servers.length === 0) {
    return (
      <div className="container page">
        <h1>Вітаємо, {user?.fullName}!</h1>
        <div className="card empty">
          <div className="empty__icon" aria-hidden="true">＋</div>
          <h2>Ще немає жодного сервера</h2>
          <p className="muted">Підключіть свій веб-сервер (Nginx, Apache, IIS або інший) — і за хвилину тут з'являться Uptime, latency та помилки.</p>
          <ol>
            <li>Натисніть «Додати сервер» і вкажіть URL сайту.</li>
            <li>Перевірте з'єднання — система одразу покаже код відповіді.</li>
            <li>За бажанням встановіть агент логів (інструкція в ⓘ).</li>
          </ol>
          <button className="btn btn--primary" onClick={() => setModal('add')}>+ Додати сервер</button>
        </div>
        {modals}
      </div>
    );
  }

  const allTags = [...new Set(servers.flatMap((s) => s.tags ?? []))].sort();
  const shown = servers.filter((s) => (!env || (s.environment ?? 'prod') === env) && (!tag || (s.tags ?? []).includes(tag)));
  const avgUptime = servers.reduce((a, s) => a + s.uptime, 0) / servers.length;
  const up = servers.filter((s) => s.status !== 'down').length;
  const live = servers.filter((s) => s.status !== 'down');
  const avgLatency = live.reduce((a, s) => a + s.latency, 0) / Math.max(live.length, 1);
  const current = servers.find((s) => s.id === selected);
  const down = servers.length - up;
  const anomalyCount = (alerts ?? []).filter((a) => a.message.startsWith('Аномалія')).length;
  const critical = (alerts ?? []).filter((a) => a.severity === 'CRITICAL').length;
  const toAlerts = () => {
    const el = alertsRef.current;
    if (!el) return;
    el.scrollIntoView({ behavior: 'smooth', block: 'start' });
    el.classList.remove('flash');
    void el.offsetWidth;
    el.classList.add('flash');
    el.focus({ preventScroll: true });
  };

  return (
    <div className="container page">
      <div className="page__head">
        <div>
          <h1>Дашборд моніторингу</h1>
          <p className="muted">{user?.fullName} · {roleName(user?.role)} · стан ваших веб-серверів</p>
        </div>
        <div className="page__tools">
          <button className="btn btn--ghost" onClick={() => setModal('add')}>+ Додати сервер</button>
          <Link to={`/report/${selected}`} className="btn btn--primary">Сформувати звіт надійності</Link>
        </div>
      </div>

      <div className="grid grid--5 kpis">
        <div className={`kpi ${down ? 'kpi--red' : 'kpi--blue'}`}>
          <span className="kpi__icon" aria-hidden="true">⇅</span>
          <span>Серверів онлайн</span><b>{up} / {servers.length}</b>
          <small>{down ? `недоступних: ${down}` : 'усі працюють'}</small>
        </div>
        <div className="kpi kpi--blue"><span className="kpi__icon" aria-hidden="true">↑</span><span>Середній Uptime</span><b>{fmt(avgUptime)}%</b><small>за 30 днів</small></div>
        <div className="kpi kpi--blue"><span className="kpi__icon" aria-hidden="true">⏱</span><span>Середня latency</span><b>{Math.round(avgLatency)} мс</b><small>серверів онлайн</small></div>
        <div className={`kpi ${anomalyCount ? 'kpi--amber' : ''}`}><span className="kpi__icon" aria-hidden="true">≈</span><span>Аномалії</span><b>{anomalyCount}</b><small>ML-детектор (z-score)</small></div>
        <button type="button" className={`kpi kpi--link ${critical ? 'kpi--red' : ''}`} onClick={toAlerts}
          aria-label={`Активні сповіщення: ${alerts?.length ?? 0} — перейти до списку`}>
          <span className="kpi__icon" aria-hidden="true">!</span><span>Активні сповіщення</span><b>{alerts?.length ?? 0}</b>
          <small>{critical ? `критичних: ${critical}` : 'критичних немає'}<span className="kpi__more"> · до списку ↓</span></small>
        </button>
      </div>

      <div className="card">
        <div className="card__head">
          <h2 className="card__title">Веб-сервери</h2>
          <div className="filter-bar">
            <div className="seg" role="group" aria-label="Середовище">
              {[['', 'Усі'], ['prod', 'prod'], ['stage', 'stage'], ['dev', 'dev']].map(([v, l]) => (
                <button key={v || 'all'} type="button" className={`seg__btn ${env === v ? 'seg__btn--active' : ''}`} onClick={() => setEnv(v)}>{l}</button>
              ))}
            </div>
            {allTags.length > 0 && (
              <select value={tag} onChange={(e) => setTag(e.target.value)} aria-label="Тег">
                <option value="">Усі теги</option>
                {allTags.map((t) => <option key={t} value={t}>#{t}</option>)}
              </select>
            )}
          </div>
        </div>
        <div className="table-wrap table-wrap--sticky">
          <table className="table">
            <thead>
              <tr><th>Сервер</th><th>Тип</th><th>Статус</th><th>Uptime</th><th>Latency</th><th>4xx</th><th>5xx</th><th>CPU / RAM</th><th>Агент</th><th></th></tr>
            </thead>
            <tbody>
              {shown.length === 0 && <tr><td colSpan={10} className="muted">Немає серверів з такими фільтрами.</td></tr>}
              {shown.map((s) => (
                <tr key={s.id} className={s.id === selected ? 'row--active' : ''} onClick={() => setPicked(s.id)}
                  tabIndex={0} aria-selected={s.id === selected} onKeyDown={(e) => e.key === 'Enter' && setPicked(s.id)}>
                  <td>
                    <b>{s.id}</b><div className="muted small">{s.name}{s.ip ? ` · ${s.ip}` : ''}</div>
                    <div className="chips"><EnvBadge env={s.environment} /><Tags tags={s.tags} /><SslBadge days={s.sslDaysLeft} /></div>
                  </td>
                  <td>{s.type}</td>
                  <td><span className={`status status--${s.status}`}>{statusText[s.status]}</span></td>
                  <td>{fmt(s.uptime)}%</td>
                  <td>{s.status === 'down' ? '—' : `${s.latency} мс`}</td>
                  <td>{fmt(s.err4xx, 1)}%</td>
                  <td className={s.err5xx > 1 ? 'text-red' : ''}>{fmt(s.err5xx, 2)}%</td>
                  <td>{s.cpu || s.ram ? `${s.cpu}% / ${s.ram}%` : '—'}</td>
                  <td><AgentStatus status={s.agentStatus} lastSeen={s.agentLastSeen} short /></td>
                  <td className="row-actions" onClick={(e) => e.stopPropagation()}>
                    <button className="icon-btn" title="Інфо: як підключити, API-ключ" aria-label={`Інфо ${s.id}`} onClick={() => setModal({ info: s.id })}>ⓘ</button>
                    <Link className="icon-btn" title="Логи сервера" to={`/logs/${s.id}`}>Логи</Link>
                    <button className="icon-btn icon-btn--danger" title="Видалити сервер" aria-label={`Видалити ${s.id}`} onClick={() => setModal({ del: s })}>
                      <svg width="16" height="16" viewBox="0 0 24 24" aria-hidden="true" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"><path d="M3 6h18M8 6V4h8v2M6 6l1 14h10l1-14M10 11v6M14 11v6" /></svg>
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <p className="muted small">Натисніть на рядок, щоб переглянути графіки сервера. ⓘ — інструкція підключення та API-ключ, кошик — видалення сервера.</p>
      </div>

      <div className="grid grid--2-1">
        <div className="card">
          <h2 className="card__title">{current.id} — {current.name}</h2>
          {(!metrics || !config) && <div aria-busy="true"><Skeleton h={180} /><div style={{ height: 16 }} /><Skeleton h={120} /></div>}
          {metrics && metrics.length === 0 && <p className="muted">Даних ще немає: зачекайте першого health-check або підключіть агент логів (ⓘ).</p>}
          {metrics && config && (
            <>
              <LineChart data={metrics} valueKey="responseTimeMs" label="Час відгуку за 24 год, мс" unit=" мс" threshold={config.maxLatency} anomalyKey="anomaly" />
              <BarChart data={metrics} valueKey="errorCount" label="Кількість помилок HTTP 4xx/5xx" />
            </>
          )}
          {system?.length > 0 && config && (
            <>
              <LineChart data={system} valueKey="cpu" label="CPU сервера (від агента), %" unit=" %" threshold={config.maxCpu} anomalyKey="cpuAnomaly" tone="violet" />
              <LineChart data={system} valueKey="ram" label="RAM сервера (від агента), %" unit=" %" threshold={config.maxRam} anomalyKey="ramAnomaly" tone="teal" />
            </>
          )}
          {ml && (
            <div className="ml-grid" style={{ marginTop: 16 }}>
              <MlScoreCard data={ml[0]} />
              <div><h3 className="ml-card__title">Прогноз збою</h3><ForecastPanel data={ml[1]} /></div>
            </div>
          )}
        </div>
        <div className="side-stack">
        <TelegramCard />
        <div className="card" id="alerts" ref={alertsRef} tabIndex={-1}>
          <h2 className="card__title">Останні сповіщення</h2>
          {!alerts && <div aria-busy="true"><Skeleton h={70} /><div style={{ height: 10 }} /><Skeleton h={70} /></div>}
          {alerts?.length === 0 && <p className="chart__empty chart__empty--ok">✓ Сповіщень немає — усе стабільно</p>}
          <ul className="alerts">
            {alerts?.map((a) => (
              <li key={a.id} className={`alert alert--${a.severity.toLowerCase()}`}>
                <div className="alert__top"><span className="alert__sev">{a.severity}</span>{a.message.startsWith('Аномалія') && <span className="badge badge--amber">аномалія</span>}{a.message.startsWith('ML:') && <span className="badge badge--amber">ML</span>}{a.message.startsWith('Прогноз:') && <span className="badge badge--amber">прогноз</span>}<span className="muted small">{a.time} · {a.channel}</span></div>
                <p>{a.message}</p>
                <span className={`small ${a.status === 'failed' ? 'field__err' : 'muted'}`} title={a.error ?? ''}>
                  {{ sent: '✓ надіслано', failed: '✕ не надіслано', not_configured: 'канал не налаштовано', queued: '… надсилається' }[a.status ?? (a.sent ? 'sent' : 'queued')]}
                  {a.status === 'failed' && a.error ? ` — ${a.error}` : ''}
                </span>
              </li>
            ))}
          </ul>
        </div>
        </div>
      </div>
      {modals}
    </div>
  );
}
