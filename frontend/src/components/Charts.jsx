import { useId, useState } from 'react';

function useHover(n, w, padL, padR) {
  const [i, setI] = useState(null);
  const onMove = (e) => {
    const box = e.currentTarget.getBoundingClientRect();
    const vx = ((e.clientX - box.left) / box.width) * w;
    const k = Math.round(((vx - padL) / (w - padL - padR)) * Math.max(n - 1, 1));
    setI(Math.min(Math.max(k, 0), n - 1));
  };
  return [i, { onMouseMove: onMove, onMouseLeave: () => setI(null) }];
}

function useSvgId() {
  return `c${useId().replace(/[^a-zA-Z0-9]/g, '')}`;
}

function smoothPath(pts) {
  const n = pts.length;
  const f = (v) => v.toFixed(1);
  if (n < 3) return pts.map(([px, py], i) => `${i ? 'L' : 'M'}${f(px)},${f(py)}`).join(' ');
  const m = [];
  for (let i = 0; i < n - 1; i += 1) m.push((pts[i + 1][1] - pts[i][1]) / (pts[i + 1][0] - pts[i][0] || 1));
  const t = pts.map((_, i) => {
    if (i === 0) return m[0];
    if (i === n - 1) return m[n - 2];
    return m[i - 1] * m[i] <= 0 ? 0 : (m[i - 1] + m[i]) / 2;
  });
  for (let i = 0; i < n - 1; i += 1) {
    if (m[i] === 0) { t[i] = 0; t[i + 1] = 0; continue; }
    const a = t[i] / m[i];
    const b = t[i + 1] / m[i];
    const s = a * a + b * b;
    if (s > 9) { const k = 3 / Math.sqrt(s); t[i] = k * a * m[i]; t[i + 1] = k * b * m[i]; }
  }
  let d = `M${f(pts[0][0])},${f(pts[0][1])}`;
  for (let i = 0; i < n - 1; i += 1) {
    const [x0, y0] = pts[i];
    const [x1, y1] = pts[i + 1];
    const dx = (x1 - x0) / 3;
    d += ` C${f(x0 + dx)},${f(y0 + t[i] * dx)} ${f(x1 - dx)},${f(y1 - t[i + 1] * dx)} ${f(x1)},${f(y1)}`;
  }
  return d;
}

function Tip({ x, y, w, h, lines, alert }) {
  const tw = Math.max(120, Math.max(...lines.map((s) => String(s).length)) * 7 + 30);
  const th = 48;
  const left = Math.min(Math.max(x - tw / 2, 4), w - tw - 4);
  const top = y - th - 14 < 2 ? Math.min(y + 14, h - th - 2) : y - th - 14;
  return (
    <g className="chart__tip" pointerEvents="none">
      <rect x={left} y={top} width={tw} height={th} rx={10} />
      <circle cx={left + 14} cy={top + 16} r={4} className={alert ? 'chart__tip-dot chart__tip-dot--alert' : 'chart__tip-dot'} />
      <text x={left + 24} y={top + 20} className="chart__tip-label">{lines[0]}</text>
      <text x={left + 12} y={top + 38} className="chart__tip-val">{lines[1]}</text>
    </g>
  );
}

const nf = (v) => (Number.isInteger(v) ? v : Number(v).toFixed(1)).toLocaleString('uk-UA');

export function LineChart({ data, valueKey, label, unit = '', threshold, height = 220, anomalyKey, tone = 'blue' }) {
  const w = 640;
  const h = height;
  const pad = { l: 44, r: 12, t: 16, b: 28 };
  const uid = useSvgId();
  const values = data.map((d) => d[valueKey]);
  const max = Math.max(...values, threshold ?? 0) * 1.15 || 1;
  const x = (i) => pad.l + (i * (w - pad.l - pad.r)) / Math.max(data.length - 1, 1);
  const y = (v) => h - pad.b - (v / max) * (h - pad.t - pad.b);
  const path = smoothPath(values.map((v, i) => [x(i), y(v)]));
  const area = `${path} L${x(values.length - 1).toFixed(1)},${h - pad.b} L${x(0).toFixed(1)},${h - pad.b} Z`;
  const ticks = [0, 0.25, 0.5, 0.75, 1].map((k) => Math.round(max * k));
  const anomalies = anomalyKey ? data.map((d, i) => (d[anomalyKey] ? i : -1)).filter((i) => i >= 0) : [];
  const [hover, hoverProps] = useHover(data.length, w, pad.l, pad.r);
  if (!data.length) return <figure className={`chart chart--${tone}`}><figcaption>{label}</figcaption><p className="chart__empty">Даних за цей період ще немає</p></figure>;
  const last = values[values.length - 1];
  const over = threshold != null && hover != null && values[hover] > threshold;

  return (
    <figure className={`chart chart--${tone}`}>
      <figcaption>
        <span className="chart__title"><i className="chart__swatch" />{label}</span>
        <span className="chart__meta">
          {anomalies.length > 0 && <span className="chart__legend"><i className="chart__legend-dot" /> аномалій: {anomalies.length}</span>}
          <span className="chart__now">зараз {nf(last)}{unit}</span>
        </span>
      </figcaption>
      <svg viewBox={`0 0 ${w} ${h}`} role="img" aria-label={label} {...hoverProps}>
        <defs>
          <linearGradient id={`${uid}-fill`} x1="0" x2="0" y1="0" y2="1">
            <stop offset="0%" className="chart__stop" stopOpacity="0.32" />
            <stop offset="100%" className="chart__stop" stopOpacity="0" />
          </linearGradient>
          <clipPath id={`${uid}-clip`}>
            <rect x={pad.l} y={0} width={w - pad.l - pad.r} height={h - pad.b} />
          </clipPath>
        </defs>
        {ticks.map((t, k) => (
          <g key={k}>
            <line x1={pad.l} x2={w - pad.r} y1={y(t)} y2={y(t)} className={k ? 'chart__grid chart__grid--soft' : 'chart__grid'} />
            <text x={pad.l - 8} y={y(t) + 4} textAnchor="end" className="chart__tick">{t}</text>
          </g>
        ))}
        {data.map((d, i) => (i % 4 === 0 ? (
          <text key={i} x={x(i)} y={h - 8} textAnchor="middle" className="chart__tick">{d.label}</text>
        ) : null))}
        {threshold != null && (
          <g>
            <rect x={pad.l} y={pad.t} width={w - pad.l - pad.r} height={Math.max(y(threshold) - pad.t, 0)} className="chart__danger-zone" />
            <line x1={pad.l} x2={w - pad.r} y1={y(threshold)} y2={y(threshold)} className="chart__threshold" />
            <text x={w - pad.r - 4} y={y(threshold) - 6} textAnchor="end" className="chart__threshold-label">поріг {threshold}{unit}</text>
          </g>
        )}
        <g clipPath={`url(#${uid}-clip)`}>
          <path d={area} className="chart__area" fill={`url(#${uid}-fill)`} />
          <path d={path} className="chart__line" />
        </g>
        {data.length <= 12 && values.map((v, i) => <circle key={i} cx={x(i)} cy={y(v)} r={3.5} className="chart__dot" />)}
        {hover != null && (
          <g pointerEvents="none">
            <line x1={x(hover)} x2={x(hover)} y1={pad.t} y2={h - pad.b} className="chart__cursor" />
            <circle cx={x(hover)} cy={y(values[hover])} r={10} className="chart__halo" />
            <circle cx={x(hover)} cy={y(values[hover])} r={5} className="chart__dot chart__dot--hover" />
          </g>
        )}
        {anomalies.map((i) => (
          <circle key={`a${i}`} cx={x(i)} cy={y(values[i])} r={5.5} className="chart__anomaly" data-testid="anomaly">
            <title>{`Аномалія: ${data[i].label} — ${values[i]}${unit}`}</title>
          </circle>
        ))}
        {hover != null && (
          <Tip x={x(hover)} y={y(values[hover])} w={w} h={h}
            alert={over || Boolean(anomalyKey && data[hover][anomalyKey])}
            lines={[`${data[hover].label}${anomalyKey && data[hover][anomalyKey] ? ' · аномалія' : ''}`, `${nf(values[hover])}${unit}`]} />
        )}
      </svg>
    </figure>
  );
}

function barPath(bx, by, bw, bh, r) {
  const rr = Math.min(r, bw / 2, bh);
  const f = (v) => v.toFixed(1);
  return `M${f(bx)},${f(by + bh)} V${f(by + rr)} Q${f(bx)},${f(by)} ${f(bx + rr)},${f(by)} H${f(bx + bw - rr)} Q${f(bx + bw)},${f(by)} ${f(bx + bw)},${f(by + rr)} V${f(by + bh)} Z`;
}

export function BarChart({ data, valueKey, label }) {
  const w = 640;
  const h = 200;
  const pad = { l: 36, r: 8, t: 12, b: 28 };
  const uid = useSvgId();
  const max = Math.max(...data.map((d) => d[valueKey]), 1) * 1.1;
  const bw = (w - pad.l - pad.r) / data.length;
  const [hover, hoverProps] = useHover(data.length, w, pad.l + bw / 2, pad.r + bw / 2);
  const total = data.reduce((acc, d) => acc + (d[valueKey] || 0), 0);
  if (!data.length || total === 0) {
    return <figure className="chart chart--red"><figcaption>{label}</figcaption><p className="chart__empty chart__empty--ok">✓ Помилок за цей період немає</p></figure>;
  }
  const sorted = data.map((d) => d[valueKey]).sort((a, b) => a - b);
  const median = sorted[Math.floor(sorted.length / 2)] ?? 0;
  const isSpike = (v) => v > Math.max(median * 1.5, 5);
  const gap = Math.min(Math.max(bw * 0.28, 2), 10);
  const ticks = [0.5, 1].map((k) => Math.round((max / 1.1) * k)).filter((t, k, a) => t > 0 && a.indexOf(t) === k);
  const yv = (v) => h - pad.b - (v / max) * (h - pad.t - pad.b);
  return (
    <figure className="chart chart--slate">
      <figcaption>
        <span className="chart__title"><i className="chart__swatch" />{label}</span>
        <span className="chart__meta"><span className="chart__now">всього {nf(total)}</span></span>
      </figcaption>
      <svg viewBox={`0 0 ${w} ${h}`} role="img" aria-label={label} {...hoverProps}>
        <defs>
          <linearGradient id={`${uid}-bar`} x1="0" x2="0" y1="0" y2="1">
            <stop offset="0%" className="chart__stop" stopOpacity="0.95" />
            <stop offset="100%" className="chart__stop" stopOpacity="0.55" />
          </linearGradient>
          <linearGradient id={`${uid}-hot`} x1="0" x2="0" y1="0" y2="1">
            <stop offset="0%" className="chart__stop chart__stop--hot" stopOpacity="1" />
            <stop offset="100%" className="chart__stop chart__stop--hot" stopOpacity="0.6" />
          </linearGradient>
        </defs>
        {ticks.map((t) => (
          <g key={t}>
            <line x1={pad.l} x2={w - pad.r} y1={yv(t)} y2={yv(t)} className="chart__grid chart__grid--soft" />
            <text x={pad.l - 8} y={yv(t) + 4} textAnchor="end" className="chart__tick">{t}</text>
          </g>
        ))}
        {hover != null && <rect x={pad.l + hover * bw} y={pad.t} width={bw} height={h - pad.t - pad.b} rx={6} className="chart__col" />}
        <line x1={pad.l} x2={w - pad.r} y1={h - pad.b} y2={h - pad.b} className="chart__grid" />
        {data.map((d, i) => {
          const bh = (d[valueKey] / max) * (h - pad.t - pad.b);
          const hot = isSpike(d[valueKey]);
          return (
            <g key={i}>
              {bh > 0 && (
                <path d={barPath(pad.l + i * bw + gap / 2, h - pad.b - bh, bw - gap, bh, 5)}
                  fill={`url(#${uid}-${hot ? 'hot' : 'bar'})`}
                  className={`chart__bar ${hot ? 'chart__bar--hot' : ''} ${hover === i ? 'chart__bar--hover' : ''}`} />
              )}
              {i % 4 === 0 && <text x={pad.l + i * bw + bw / 2} y={h - 8} textAnchor="middle" className="chart__tick">{d.label}</text>}
            </g>
          );
        })}
        {hover != null && (
          <Tip x={pad.l + hover * bw + bw / 2} y={yv(data[hover][valueKey])} w={w} h={h}
            alert={isSpike(data[hover][valueKey])}
            lines={[data[hover].label, `${nf(data[hover][valueKey])} помилок`]} />
        )}
      </svg>
    </figure>
  );
}

export function Gauge({ value, target }) {
  const r = 52;
  const c = 2 * Math.PI * r;
  const uid = useSvgId();
  const pct = Math.max(0, Math.min(100, (value - 95) * 20));
  const ok = value >= target;
  return (
    <svg viewBox="0 0 130 130" className={ok ? 'gauge' : 'gauge gauge--bad'} role="img" aria-label={`Uptime ${value}%`}>
      <defs>
        <linearGradient id={`${uid}-g`} x1="0" x2="1" y1="0" y2="1">
          <stop offset="0%" className="gauge__stop-a" />
          <stop offset="100%" className="gauge__stop-b" />
        </linearGradient>
      </defs>
      <circle cx="65" cy="65" r={r} className="gauge__bg" />
      <circle cx="65" cy="65" r={r} className={ok ? 'gauge__fg' : 'gauge__fg gauge__fg--bad'} stroke={`url(#${uid}-g)`}
        strokeDasharray={`${(pct / 100) * c} ${c}`} transform="rotate(-90 65 65)" />
      <text x="65" y="62" textAnchor="middle" className="gauge__value">{value.toFixed(2)}%</text>
      <text x="65" y="82" textAnchor="middle" className="gauge__label">ціль {target}%</text>
    </svg>
  );
}
