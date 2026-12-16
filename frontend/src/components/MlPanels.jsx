import { useState } from 'react';

const num = (v, d = 1) => Number(v).toLocaleString('uk-UA', { maximumFractionDigits: d });
const METRIC = {
  latency: { title: 'Latency', unit: ' мс', d: 0 },
  error_rate: { title: 'Error rate', unit: ' %', d: 1 },
  cpu: { title: 'CPU', unit: ' %', d: 0 },
  ram: { title: 'RAM', unit: ' %', d: 0 },
};
const FEATURE = { latency: 'latency', rps: 'запити/с', error_rate: 'error rate', share_4xx: 'частка 4xx', cpu: 'CPU', ram: 'RAM' };

export function MlScoreCard({ data }) {
  if (!data) return null;
  const { model, latest, history } = data;
  if (model.state !== 'ready' || !latest) {
    const pct = Math.min(Math.round((model.rows / model.need) * 100), 100);
    return (
      <div className="ml-card" data-testid="ml-score">
        <h3 className="ml-card__title">ML-оцінка аномальності <span className="badge">Isolation Forest</span></h3>
        <p className="muted small">{model.state === 'ready' ? 'Модель готова, чекаю першої оцінки (раз на хвилину)…'
          : `Навчання: зібрано ${model.rows} з ${model.need} хвилин історії (${pct} %). Модель запрацює автоматично.`}</p>
        <div className="ml-scale"><div className="ml-scale__fill ml-scale__fill--learn" style={{ width: `${pct}%` }} /></div>
      </div>
    );
  }
  const anomalies = history.filter((h) => h.isAnomaly).length;
  return (
    <div className={`ml-card ${latest.isAnomaly ? 'ml-card--alert' : ''}`} data-testid="ml-score">
      <h3 className="ml-card__title">ML-оцінка аномальності <span className="badge">Isolation Forest</span></h3>
      <div className="ml-card__value">
        <b>{num(latest.score, 2)}</b><span className="muted"> / 1</span>
        <span className={`badge ${latest.isAnomaly ? 'badge--amber' : 'badge--ok'}`}>{latest.isAnomaly ? 'незвично' : 'норма'}</span>
      </div>
      <div className="ml-scale" role="meter" aria-valuemin={0} aria-valuemax={1} aria-valuenow={latest.score} aria-label="ML-оцінка аномальності">
        <div className={`ml-scale__fill ${latest.isAnomaly ? 'ml-scale__fill--alert' : ''}`} style={{ width: `${latest.score * 100}%` }} />
        <i className="ml-scale__mark" style={{ left: `${latest.threshold * 100}%` }} title={`поріг ${num(latest.threshold, 2)}`} />
      </div>
      <p className="small">{latest.isAnomaly ? latest.details : 'Поєднання метрик звичне для цього сервера.'}</p>
      <p className="muted small">
        {latest.ts.slice(11)} · поріг {num(latest.threshold, 2)} · ознаки: {model.features.map((f) => FEATURE[f] ?? f).join(', ')} ·
        {' '}навчено на {model.rows} хв · незвичних хвилин за 6 год: {anomalies}
      </p>
    </div>
  );
}

function ForecastChart({ item, minR2 = 0.6 }) {
  const stable = item.r2 >= minR2;
  const m = METRIC[item.metric];
  const w = 640, h = 200, pad = { l: 44, r: 12, t: 14, b: 26 };
  const hist = item.history, line = item.line;
  const off = Math.max(hist.length - 1, 0);
  const n = off + 60;
  const all = [...hist.map((p) => p.value), ...line.map((p) => p.value), item.threshold];
  const max = Math.max(...all) * 1.12 || 1;
  const x = (i) => pad.l + (i * (w - pad.l - pad.r)) / Math.max(n, 1);
  const y = (v) => h - pad.b - (Math.min(v, max) / max) * (h - pad.t - pad.b);
  const histPath = hist.map((p, i) => `${i ? 'L' : 'M'}${x(i).toFixed(1)},${y(p.value).toFixed(1)}`).join(' ');
  const fcPath = line.map((p, i) => `${i ? 'L' : 'M'}${x(off + i * 15).toFixed(1)},${y(p.value).toFixed(1)}`).join(' ');
  const labels = [...hist.map((p, i) => [i, p.label]).filter(([i]) => i % 15 === 0 && off - i >= 8),
    ...line.slice(1).map((p, i) => [off + (i + 1) * 15, `+${(i + 1) * 15} хв`])];
  return (
    <figure className="chart" data-testid={`forecast-${item.metric}`}>
      <figcaption>
        {m.title}: прогноз на 60 хв
        {item.etaMin
          ? <span className="badge badge--amber">поріг через ~{item.etaMin} хв</span>
          : stable ? <span className="badge badge--ok">поріг не загрожує</span>
            : <span className="badge">тренд нестійкий — прогноз не будується</span>}
      </figcaption>
      <svg viewBox={`0 0 ${w} ${h}`} role="img" aria-label={`Прогноз ${m.title}`}>
        <rect x={pad.l} y={pad.t} width={w - pad.l - pad.r} height={Math.max(y(item.threshold) - pad.t, 0)} className="forecast__zone" />
        <line x1={pad.l} x2={w - pad.r} y1={y(item.threshold)} y2={y(item.threshold)} className="chart__threshold" />
        <text x={w - pad.r} y={y(item.threshold) - 5} textAnchor="end" className="chart__threshold-label">поріг {num(item.threshold, m.d)}{m.unit}</text>
        <line x1={x(off)} x2={x(off)} y1={pad.t} y2={h - pad.b} className="chart__cursor" />
        <text x={x(off) + 4} y={pad.t + 10} className="chart__tick">зараз</text>
        {hist.length > 1 && <path d={histPath} className="chart__line" />}
        {stable && <path d={fcPath} className="forecast__line" />}
        {labels.map(([i, t]) => <text key={`${i}-${t}`} x={x(i)} y={h - 8} textAnchor="middle" className="chart__tick">{t}</text>)}
      </svg>
      <p className="muted small">
        Зараз {num(item.current, m.d)}{m.unit}{!stable && ` · R² = ${num(item.r2, 2)} < ${num(minR2, 1)}: значення коливаються без чіткого тренду`}
        {stable && <> · через 15 хв ≈ {num(item.p15, m.d)} · 30 хв ≈ {num(item.p30, m.d)} · 60 хв ≈ {num(item.p60, m.d)}{m.unit}
        {' '}· тренд {item.slopePerMin >= 0 ? '+' : ''}{num(item.slopePerMin, 2)}{m.unit}/хв, R² = {num(item.r2, 2)}</>}
      </p>
    </figure>
  );
}

export function ForecastPanel({ data }) {
  const items = data?.items ?? [];
  const [pick, setPick] = useState(null);
  if (!data) return null;
  if (!items.length) return <p className="muted small">Прогноз з'явиться, коли буде щонайменше 12 хвилин даних.</p>;
  const warn = items.filter((i) => i.etaMin);
  const cur = items.find((i) => i.metric === pick) ?? warn[0] ?? items[0];
  return (
    <div>
      <div className="tabs" role="tablist">
        {items.map((i) => (
          <button key={i.metric} role="tab" aria-selected={cur.metric === i.metric}
            className={`tab ${cur.metric === i.metric ? 'tab--active' : ''}`} onClick={() => setPick(i.metric)}>
            {METRIC[i.metric].title}{i.etaMin ? ' ⚠' : ''}
          </button>
        ))}
      </div>
      <ForecastChart item={cur} minR2={data.minR2} />
      <p className="muted small">Лінійний тренд за останні {data.windowMin} хв; попередження — якщо R² ≥ {num(data.minR2, 1)} і поріг буде перевищено протягом години.</p>
    </div>
  );
}

export function ErrorTypes({ data }) {
  const [open, setOpen] = useState(null);
  if (!data) return null;
  if (!data.clusters.length) return <p className="chart__empty chart__empty--ok">✓ Помилок 4xx/5xx за {data.hours} год немає</p>;
  return (
    <div className="errtypes" data-testid="error-types">
      <p className="muted small">Помилкових запитів: {data.total} за {data.hours} год · згруповано в {data.clusters.length} тип(и)</p>
      <ul>
        {data.clusters.map((c) => {
          const codes = Object.keys(c.statuses);
          const server = codes.some((k) => k.startsWith('5'));
          return (
            <li key={c.signature}>
              <button className="errtypes__row" onClick={() => setOpen(open === c.signature ? null : c.signature)} aria-expanded={open === c.signature}>
                <span className="errtypes__label">
                  <code>{c.label}</code>
                  {c.isNew && <span className="badge badge--amber">новий тип</span>}
                </span>
                <span className="errtypes__bar"><i className={server ? 'errtypes__fill--5xx' : 'errtypes__fill--4xx'} style={{ width: `${c.share}%` }} /></span>
                <span className="errtypes__num">{c.count} · {num(c.share)} %</span>
              </button>
              {open === c.signature && (
                <div className="errtypes__more small">
                  <p>Коди: {codes.map((k) => `${k} × ${c.statuses[k]}`).join(', ')} · клієнти: {Object.entries(c.clients).map(([k, v]) => `${k} × ${v}`).join(', ')}</p>
                  {c.examples.map((e, i) => <pre key={i}>{e}</pre>)}
                </div>
              )}
            </li>
          );
        })}
      </ul>
    </div>
  );
}
