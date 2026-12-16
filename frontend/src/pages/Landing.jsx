import { Link } from 'react-router-dom';

const features = [
  { icon: '⏱', title: 'Uptime і SLA', text: 'Розрахунок коефіцієнта готовності сервера та перевірка відповідності угоді SLA за будь-який період.' },
  { icon: '📈', title: 'Latency та помилки', text: 'Графіки часу відгуку та частки помилок HTTP 4xx/5xx для Nginx, Apache та IIS.' },
  { icon: '🛠', title: 'MTBF і MTTR', text: 'Середній час між відмовами та час відновлення — ключові драйвери надійності.' },
  { icon: '🔔', title: 'Сповіщення', text: 'Критичні сповіщення в Telegram та Email, коли перевищено пороги затримки чи помилок.' },
  { icon: '📄', title: 'Звіт надійності', text: 'Зведений звіт по серверу: інциденти, метрики, відповідність SLA — в один клік.' },
  { icon: '≈', title: 'Виявлення аномалій', text: 'Статистичний детектор (z-score) помічає незвичні стрибки latency, помилок, CPU і RAM ще до перевищення порогів.' },
];

const steps = [
  ['01', 'Агент збирає логи', 'Веб-сервер передає access-логи, HTTP-коди та метрики CPU/RAM.'],
  ['02', 'Аналіз і метрики', 'Система парсить логи й рахує Uptime, latency, error rate, MTBF, MTTR.'],
  ['03', 'Перевірка порогів', 'Значення порівнюються з порогами DevOps і ціллю SLA.'],
  ['04', 'Звіт і сповіщення', 'Адміністратор бачить звіт, а за збою отримує сповіщення.'],
];

export default function Landing() {
  return (
    <>
      <section className="hero">
        <div className="container hero__inner">
          <div className="hero__text">
            <span className="badge badge--blue">Моніторинг веб-серверів</span>
            <h1>Знайте про збій раніше, ніж <span className="accent">користувачі</span></h1>
            <p>UptimeGuard — інформаційна система аналізу надійності роботи веб-сервера: збирає логи та метрики, рахує Uptime, MTBF і MTTR, формує звіти надійності та надсилає сповіщення про аварії.</p>
            <div className="hero__actions">
              <Link to="/dashboard" className="btn btn--primary">Відкрити дашборд</Link>
              <Link to="/login" className="btn btn--ghost">Увійти</Link>
            </div>
            <div className="trust" aria-label="Переваги">
              <span>Nginx, Apache, IIS</span><span>Telegram та Email</span><span>Розгортання в Docker</span><span>Відкритий код</span>
            </div>
          </div>
          <div className="hero__panel">
            <div className="hero__stat"><span>Uptime за 30 днів</span><b>99,95%</b></div>
            <div className="hero__stat"><span>Середній час відгуку</span><b>182 мс</b></div>
            <div className="hero__stat"><span>MTTR</span><b>6 хв</b></div>
            <div className="hero__stat hero__stat--alert"><span>Активних інцидентів</span><b>1</b></div>
          </div>
        </div>
      </section>

      <section className="section">
        <div className="container">
          <h2 className="section__title">Можливості системи</h2>
          <div className="grid grid--3">
            {features.map((f) => (
              <article key={f.title} className="card feature">
                <div className="feature__icon">{f.icon}</div>
                <h3>{f.title}</h3>
                <p>{f.text}</p>
              </article>
            ))}
          </div>
        </div>
      </section>

      <section className="section section--dark">
        <div className="container">
          <h2 className="section__title">Як це працює</h2>
          <div className="grid grid--4">
            {steps.map(([n, t, d]) => (
              <div key={n} className="step">
                <span className="step__num">{n}</span>
                <h3>{t}</h3>
                <p>{d}</p>
              </div>
            ))}
          </div>
        </div>
      </section>

      <section className="section">
        <div className="container roles">
          <div className="card role">
            <h3>Щоденний моніторинг</h3>
            <p>Стан серверів, графіки latency і помилок, ML-прогноз збою та звіти надійності — у PDF і прямо в Telegram (/report).</p>
            <Link to="/dashboard" className="link">До дашборду →</Link>
          </div>
          <div className="card role">
            <h3>Пороги, SLA і сповіщення</h3>
            <p>Кожен DevOps-інженер сам налаштовує пороги, ціль SLA і канали сповіщень для своїх серверів.</p>
            <Link to="/devops" className="link">До налаштувань →</Link>
          </div>
        </div>
      </section>

      <section className="container">
        <div className="cta">
          <div>
            <h2>Підключіть перший сервер за 2 хвилини</h2>
            <p>Вкажіть URL — UptimeGuard одразу почне перевіряти доступність і рахувати Uptime.</p>
          </div>
          <Link to="/dashboard" className="btn">Почати моніторинг →</Link>
        </div>
      </section>
    </>
  );
}
