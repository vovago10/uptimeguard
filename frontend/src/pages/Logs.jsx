import { Fragment, useEffect, useState } from 'react';
import { useNavigate, useParams } from 'react-router-dom';
import { getLogClusters, getLogs, getServers, uploadLogs } from '../api/client.js';
import { ErrorTypes } from '../components/MlPanels.jsx';
import { PageSkeleton, Skeleton } from '../components/Skeleton.jsx';
import { useToast } from '../components/Toast.jsx';
import useApi from '../api/useApi.js';

const PERIODS = [
  { id: '1h', label: 'Остання година', hours: 1 },
  { id: '24h', label: 'Останні 24 год', hours: 24 },
  { id: '7d', label: '7 днів', hours: 168 },
  { id: 'all', label: 'Увесь час', hours: null },
  { id: 'custom', label: 'Свій період…', hours: null },
];
const statusClass = (s) => (s >= 500 ? 'httpcode httpcode--5xx' : s >= 400 ? 'httpcode httpcode--4xx' : s >= 300 ? 'httpcode httpcode--3xx' : 'httpcode httpcode--2xx');
const fmtTime = (iso) => new Date(iso).toLocaleString('uk-UA', { day: '2-digit', month: '2-digit', hour: '2-digit', minute: '2-digit', second: '2-digit' });
const isoLocal = (d) => new Date(d.getTime() - d.getTimezoneOffset() * 60000).toISOString().slice(0, 16);

export default function Logs() {
  const toast = useToast();
  const { serverId: param } = useParams();
  const navigate = useNavigate();
  const { data: servers } = useApi(getServers, []);
  const serverId = param ?? servers?.[0]?.id;

  const [period, setPeriod] = useState('all');
  const [custom, setCustom] = useState({ from: isoLocal(new Date(Date.now() - 86400000)), to: isoLocal(new Date()) });
  const [status, setStatus] = useState('');
  const [query, setQuery] = useState('');
  const [q, setQ] = useState('');
  const [page, setPage] = useState(1);
  const [result, setResult] = useState(null);
  const [error, setError] = useState('');
  const [reload, setReload] = useState(0);
  const [expanded, setExpanded] = useState(null);
  const [showUpload, setShowUpload] = useState(false);
  const [paste, setPaste] = useState('');
  const [uploadMsg, setUploadMsg] = useState('');
  const { data: clusters } = useApi(() => (serverId ? getLogClusters(serverId, 24) : Promise.resolve(null)), [serverId, reload]);

  useEffect(() => {
    const t = setTimeout(() => setQ(query), 350);
    return () => clearTimeout(t);
  }, [query]);
  useEffect(() => setPage(1), [serverId, period, status, q, custom]);

  useEffect(() => {
    if (!serverId) return;
    const p = PERIODS.find((x) => x.id === period);
    const params = { status, q, page, page_size: 50 };
    if (p.hours) params.from = isoLocal(new Date(Date.now() - p.hours * 3600000));
    if (period === 'custom') Object.assign(params, { from: custom.from, to: custom.to });
    setError('');
    getLogs(serverId, params).then(setResult).catch((e) => setError(e.message));
  }, [serverId, period, status, q, page, custom, reload]);

  const upload = async () => {
    setUploadMsg('');
    try {
      const r = await uploadLogs(serverId, paste);
      setUploadMsg(`✓ Додано ${r.parsedLines} рядків${r.skippedLines ? `, пропущено ${r.skippedLines}` : ''}`);
      toast.show(`Логи завантажено: ${r.parsedLines} рядків`);
      setPaste('');
      setReload((n) => n + 1);
    } catch (e) {
      setUploadMsg(`✕ ${e.message}`);
      toast.show(e.message, 'error');
    }
  };

  if (!servers) return <PageSkeleton kpis={3} />;
  if (servers.length === 0) return <div className="container page"><h1>Логи</h1><p className="muted">Спочатку підключіть сервер на дашборді.</p></div>;

  return (
    <div className="container page">
      <div className="page__head">
        <div>
          <h1>Логи сервера</h1>
          <p className="muted">Рядки access-логу, надіслані агентом або завантажені вручну</p>
        </div>
        <div className="page__tools">
          <select value={serverId} onChange={(e) => navigate(`/logs/${e.target.value}`)}>
            {servers.map((s) => <option key={s.id} value={s.id}>{s.id} — {s.name}</option>)}
          </select>
          <button className="btn btn--ghost" onClick={() => setShowUpload(!showUpload)}>Вставити лог</button>
        </div>
      </div>

      {showUpload && (
        <div className="card">
          <h2 className="card__title">Завантажити рядки логу вручну</h2>
          <p className="muted small">Формати: Nginx / Apache combined або IIS W3C (разом із рядком #Fields). До 5000 рядків за раз.</p>
          <textarea className="textarea" rows={6} value={paste} onChange={(e) => setPaste(e.target.value)}
            placeholder={'10.0.0.5 - - [12/Dec/2026:10:15:32 +0200] "GET / HTTP/1.1" 200 512 "-" "curl/8.0" 0.182'} />
          <div className="form__actions">
            <button className="btn btn--primary" disabled={!paste.trim()} onClick={upload}>Завантажити</button>
            {uploadMsg && <span className={uploadMsg.startsWith('✓') ? 'saved' : 'field__err'}>{uploadMsg}</span>}
          </div>
        </div>
      )}

      <div className="card">
        <h2 className="card__title">Типи помилок за 24 год <span className="badge">ML-кластеризація</span></h2>
        {clusters ? <ErrorTypes data={clusters} /> : <Skeleton h={60} />}
      </div>

      <div className="card filters">
        <label className="field"><span>Період</span>
          <select value={period} onChange={(e) => setPeriod(e.target.value)}>
            {PERIODS.map((p) => <option key={p.id} value={p.id}>{p.label}</option>)}
          </select>
        </label>
        {period === 'custom' && (
          <>
            <label className="field"><span>З</span><input type="datetime-local" value={custom.from} onChange={(e) => setCustom((c) => ({ ...c, from: e.target.value }))} /></label>
            <label className="field"><span>По</span><input type="datetime-local" value={custom.to} onChange={(e) => setCustom((c) => ({ ...c, to: e.target.value }))} /></label>
          </>
        )}
        <label className="field"><span>HTTP-код</span>
          <select value={status} onChange={(e) => setStatus(e.target.value)}>
            <option value="">Усі</option>
            <option value="2xx">2xx — успішні</option>
            <option value="3xx">3xx — перенаправлення</option>
            <option value="4xx">4xx — помилки клієнта</option>
            <option value="5xx">5xx — помилки сервера</option>
          </select>
        </label>
        <label className="field filters__search"><span>Пошук</span>
          <input type="search" value={query} onChange={(e) => setQuery(e.target.value)} placeholder="IP, URL, User-Agent…" />
        </label>
      </div>

      <div className="card">
        {error && <p className="field__err">{error}</p>}
        {!result && !error && <div aria-busy="true">{[0, 1, 2, 3, 4].map((i) => <div key={i} style={{ padding: '8px 0' }}><Skeleton h={18} /></div>)}</div>}
        {result && (
          <>
            <p className="muted small">Знайдено записів: <b>{result.total}</b>. Натисніть на рядок, щоб побачити сирий запис логу.</p>
            {result.items.length === 0 ? (
              <div className="chart__empty">
                <p><b>За вибраними фільтрами записів немає.</b></p>
                <p className="small" style={{ margin: 0 }}>Змініть період чи код відповіді, натисніть «Вставити лог» або підключіть агент (ⓘ на дашборді).</p>
              </div>
            ) : (
              <div className="table-wrap table-wrap--sticky">
                <table className="table table--logs">
                  <thead><tr><th>Час</th><th>IP</th><th>Метод</th><th>URL</th><th>Код</th><th>Розмір</th><th>Час, мс</th><th>User-Agent</th></tr></thead>
                  <tbody>
                    {result.items.map((r) => (
                      <Fragment key={r.id}>
                        <tr className={r.status >= 500 ? 'row--error' : ''} onClick={() => setExpanded(expanded === r.id ? null : r.id)}>
                          <td className="nowrap">{fmtTime(r.ts)}</td>
                          <td className="mono">{r.ip ?? '—'}</td>
                          <td>{r.method ?? '—'}</td>
                          <td className="mono cell-url" title={r.path}>{r.path ?? '—'}</td>
                          <td><span className={statusClass(r.status)}>{r.status}</span></td>
                          <td>{r.bytes ?? '—'}</td>
                          <td>{r.responseTimeMs != null ? Math.round(r.responseTimeMs) : '—'}</td>
                          <td className="cell-ua" title={r.userAgent ?? ''}>{r.userAgent ?? '—'}</td>
                        </tr>
                        {expanded === r.id && (
                          <tr className="row--raw"><td colSpan={8}><code>{r.raw}</code></td></tr>
                        )}
                      </Fragment>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
            {result.pages > 1 && <div className="pager">
              <button className="btn btn--ghost" disabled={page <= 1} onClick={() => setPage(page - 1)}>← Назад</button>
              <span>Сторінка {result.page} з {result.pages}</span>
              <button className="btn btn--ghost" disabled={page >= result.pages} onClick={() => setPage(page + 1)}>Далі →</button>
            </div>}
          </>
        )}
      </div>
    </div>
  );
}
