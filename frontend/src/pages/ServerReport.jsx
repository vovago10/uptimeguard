import { useNavigate, useParams } from 'react-router-dom';
import { getServers, getServer, getReport, getIncidents, getConfig, getMetrics, getMlAnomaly, getMlForecast, getLogClusters, isSLACompliant } from '../api/client.js';
import useApi from '../api/useApi.js';
import { Gauge, LineChart } from '../components/Charts.jsx';
import { ErrorTypes, ForecastPanel, MlScoreCard } from '../components/MlPanels.jsx';

const fmt = (n, d = 2) => n.toLocaleString('uk-UA', { minimumFractionDigits: d, maximumFractionDigits: d });

export default function ServerReport() {
  const { serverId: param } = useParams();
  const navigate = useNavigate();
  const { data: servers } = useApi(getServers, []);
  const serverId = param ?? servers?.[0]?.id;
  const { data, error } = useApi(
    () => (serverId ? Promise.all([getServer(serverId), getReport(serverId), getIncidents(serverId), getConfig(serverId), getMetrics(serverId, 24)]) : Promise.resolve(null)),
    [serverId]
  );
  const { data: ml } = useApi(() => (serverId ? Promise.all([getMlAnomaly(serverId), getMlForecast(serverId), getLogClusters(serverId, 24)]) : Promise.resolve(null)), [serverId]);

  if (servers && servers.length === 0) return <div className="container page"><h1>Звіт надійності</h1><p className="muted">Спочатку підключіть сервер на дашборді.</p></div>;
  if (error) return <div className="container page"><p className="field__err">{error.message}</p></div>;
  if (!servers || !data) return <div className="container page"><p>Формування звіту…</p></div>;
  const [server, report, incidents, config, metrics] = data;
  const ok = isSLACompliant(report.uptime, config.slaTarget);
  const downMin = ((100 - report.uptime) / 100) * report.periodHours * 60;

  return (
    <div className="container page">
      <div className="page__head">
        <div>
          <h1>Звіт надійності веб-сервера</h1>
          <p className="muted">{server.id} · {server.name} · {server.type} · період: останні 30 днів ({report.periodHours} год)</p>
        </div>
        <div className="page__tools">
          <select value={serverId} onChange={(e) => navigate(`/report/${e.target.value}`)}>
            {servers.map((s) => <option key={s.id} value={s.id}>{s.id}</option>)}
          </select>
          <button className="btn btn--ghost" onClick={() => window.print()}>Друк / PDF</button>
        </div>
      </div>

      <div className={`sla-banner ${ok ? 'sla-banner--ok' : 'sla-banner--bad'}`}>
        {ok ? `✓ SLA дотримано: Uptime ${fmt(report.uptime)}% ≥ цілі ${config.slaTarget}%`
            : `✕ SLA порушено: Uptime ${fmt(report.uptime)}% < цілі ${config.slaTarget}%`}
      </div>

      <div className="grid grid--report">
        <div className="card center"><Gauge value={report.uptime} target={config.slaTarget} /><p className="muted small">Коефіцієнт доступності</p></div>
        <div className="kpi kpi--big"><span>MTBF</span><b>{report.mtbf ?? '—'} год</b><small>середній час між відмовами</small></div>
        <div className="kpi kpi--big"><span>MTTR</span><b>{report.mttr ?? '—'} хв</b><small>середній час відновлення</small></div>
        <div className="kpi kpi--big"><span>Простій</span><b>{Math.round(downMin)} хв</b><small>сумарно за період</small></div>
        <div className="kpi kpi--big"><span>Інцидентів</span><b>{report.incidents}</b><small>за 30 днів</small></div>
        <div className="kpi kpi--big"><span>Error rate</span><b>{fmt(report.errorRate ?? 0)}%</b><small>частка 4xx/5xx</small></div>
      </div>

      <div className="grid grid--2-1">
        <div className="card">
          <LineChart data={metrics} valueKey="responseTimeMs" label="Час відгуку за останні 24 год, мс" unit=" мс" threshold={config.maxLatency} />
          <p className="muted small">Середня latency: {report.avgLatency} мс · p95: {report.p95Latency} мс · поріг: {config.maxLatency} мс</p>
        </div>
        <div className="card card--dark">
          <h2 className="card__title">Формули</h2>
          <p className="small">Uptime = (T − T<sub>простою</sub>) / T × 100%</p>
          <p className="small">MTBF = час роботи / кількість відмов</p>
          <p className="small">MTTR = сумарний час відновлення / кількість відмов</p>
          <p className="small">Готовність ≈ MTBF / (MTBF + MTTR)</p>
        </div>
      </div>

      <div className="card">
        <h2 className="card__title">ML-аналіз</h2>
        {!ml ? <p className="muted">Завантаження…</p> : (
          <div className="ml-grid">
            <MlScoreCard data={ml[0]} />
            <div><h3 className="ml-card__title">Прогноз збою</h3><ForecastPanel data={ml[1]} /></div>
          </div>
        )}
      </div>

      <div className="card">
        <h2 className="card__title">Типи помилок за 24 год <span className="badge">кластеризація логів</span></h2>
        {ml ? <ErrorTypes data={ml[2]} /> : <p className="muted">Завантаження…</p>}
      </div>

      <div className="card">
        <h2 className="card__title">Останні зафіксовані інциденти</h2>
        {incidents.length === 0 ? <p className="muted">Інцидентів не зафіксовано.</p> : (
          <div className="table-wrap">
            <table className="table">
              <thead><tr><th>#</th><th>Початок</th><th>Кінець</th><th>Тривалість</th><th>Причина</th><th>Рівень</th></tr></thead>
              <tbody>
                {incidents.map((i) => (
                  <tr key={i.id}>
                    <td>{i.id}</td><td>{i.start}</td><td>{i.end ?? '—'}</td><td>{i.duration}</td><td>{i.cause}</td>
                    <td><span className={`status ${i.severity === 'CRITICAL' ? 'status--down' : 'status--warning'}`}>{i.severity}</span></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
}
