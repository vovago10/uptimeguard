export function Skeleton({ h = 16, w = '100%', r = 8 }) {
  return <span className="skeleton" style={{ height: h, width: w, borderRadius: r }} aria-hidden="true" />;
}

export function PageSkeleton({ kpis = 4 }) {
  return (
    <div className="container page" aria-busy="true" aria-label="Завантаження">
      <span className="sr-only">Завантаження…</span>
      <Skeleton h={34} w="40%" />
      <div style={{ height: 8 }} />
      <Skeleton h={14} w="25%" />
      <div className={`grid grid--${kpis} kpis`} style={{ marginTop: 24 }}>
        {Array.from({ length: kpis }, (_, i) => <div key={i} className="kpi"><Skeleton h={12} w="60%" /><Skeleton h={26} w="45%" /></div>)}
      </div>
      <div className="card">
        {Array.from({ length: 5 }, (_, i) => <div key={i} style={{ padding: '10px 0' }}><Skeleton h={18} /></div>)}
      </div>
    </div>
  );
}
