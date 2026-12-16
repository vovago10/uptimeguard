
export const DEFAULT_ADVANCED = {
  maxLatency: 300, maxErrorRate: 1, slaTarget: 99.9, checkInterval: 60, telegram: true, email: true,
  expectedCodes: '200-399', keyword: '', timeout: 10, retriesBeforeDown: 2, maxCpu: 90, maxRam: 90,
  anomalyDetection: true, anomalySensitivity: 3,
  telegramChat: '', alertEmail: '',
};

const CODES_RE = /^\s*\d{3}(\s*-\s*\d{3})?(\s*,\s*\d{3}(\s*-\s*\d{3})?)*\s*$/;

export function validateAdvanced(f) {
  const e = {};
  if (!(f.maxLatency >= 50 && f.maxLatency <= 5000)) e.maxLatency = 'Від 50 до 5000 мс';
  if (!(f.maxErrorRate > 0 && f.maxErrorRate <= 50)) e.maxErrorRate = 'Від 0,1 до 50 %';
  if (!(f.slaTarget >= 90 && f.slaTarget < 100)) e.slaTarget = 'Від 90 до 99,999 %';
  if (!(f.checkInterval >= 10 && f.checkInterval <= 3600)) e.checkInterval = 'Від 10 до 3600 с';
  if (!CODES_RE.test(f.expectedCodes || '')) e.expectedCodes = 'Формат: 200-299,301';
  if (!(f.timeout >= 1 && f.timeout <= 60)) e.timeout = 'Від 1 до 60 с';
  if (!(f.retriesBeforeDown >= 1 && f.retriesBeforeDown <= 10)) e.retriesBeforeDown = 'Від 1 до 10';
  if (!(f.maxCpu >= 10 && f.maxCpu <= 100)) e.maxCpu = 'Від 10 до 100 %';
  if (!(f.maxRam >= 10 && f.maxRam <= 100)) e.maxRam = 'Від 10 до 100 %';
  if (!(f.anomalySensitivity >= 2 && f.anomalySensitivity <= 6)) e.anomalySensitivity = 'Від 2 до 6';
  if (!f.telegram && !f.email) e.channels = 'Оберіть хоча б один канал';
  if (f.telegramChat?.trim() && !/^(-?\d{3,20}|@[A-Za-z0-9_]{4,60})$/.test(f.telegramChat.trim())) e.telegramChat = 'Число (напр. 123456789) або @канал';
  if (f.alertEmail?.trim() && !/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(f.alertEmail.trim())) e.alertEmail = 'Неправильний email';
  return e;
}

export const toPayload = (f) => ({
  ...f, keyword: f.keyword?.trim() || null, expectedCodes: f.expectedCodes.replace(/\s/g, ''),
  telegramChat: f.telegramChat?.trim() || null, alertEmail: f.alertEmail?.trim() || null,
});

function Num({ label, k, form, set, errors, step, hint }) {
  return (
    <label className="field">
      <span>{label}</span>
      <input type="number" step={step} value={form[k]} onChange={(e) => set(k, Number(e.target.value))} />
      {hint && <small className="muted">{hint}</small>}
      {errors[k] && <em className="field__err">{errors[k]}</em>}
    </label>
  );
}

export default function AdvancedFields({ form, set, errors = {}, sections = ['check', 'thresholds', 'channels'] }) {
  return (
    <>
      {sections.includes('check') && (
        <>
          <h3 className="form__sub">Як перевіряти</h3>
          <div className="form__row">
            <label className="field">
              <span>Очікувані коди відповіді</span>
              <input value={form.expectedCodes} onChange={(e) => set('expectedCodes', e.target.value)} placeholder="200-399" />
              <small className="muted">Напр. 200-299,301. Інший код — перевірка не пройдена.</small>
              {errors.expectedCodes && <em className="field__err">{errors.expectedCodes}</em>}
            </label>
            <label className="field">
              <span>Ключове слово у відповіді</span>
              <input value={form.keyword ?? ''} onChange={(e) => set('keyword', e.target.value)} placeholder="напр. ok або назва сайту" />
              <small className="muted">Необов’язково. Якщо слова немає — сервер вважається недоступним.</small>
            </label>
          </div>
          <div className="form__row form__row--3">
            <Num label="Інтервал, с" k="checkInterval" form={form} set={set} errors={errors} />
            <Num label="Тайм-аут, с" k="timeout" form={form} set={set} errors={errors} />
            <Num label="Невдач поспіль до Down" k="retriesBeforeDown" form={form} set={set} errors={errors}
              hint="Менше хибних тривог" />
          </div>
        </>
      )}
      {sections.includes('thresholds') && (
        <>
          <h3 className="form__sub">Пороги та SLA</h3>
          <div className="form__row form__row--3">
            <Num label="Макс. час відгуку, мс" k="maxLatency" form={form} set={set} errors={errors} />
            <Num label="Макс. частка помилок, %" k="maxErrorRate" form={form} set={set} errors={errors} step="0.1" />
            <Num label="Ціль SLA, %" k="slaTarget" form={form} set={set} errors={errors} step="0.01" />
          </div>
          <div className="form__row form__row--3">
            <Num label="Макс. CPU, %" k="maxCpu" form={form} set={set} errors={errors} hint="Від агента; N вимірів поспіль" />
            <Num label="Макс. RAM, %" k="maxRam" form={form} set={set} errors={errors} hint="Від 95 % — CRITICAL" />
          </div>
          <h3 className="form__sub">Виявлення аномалій</h3>
          <div className="form__row">
            <label className="toggle">
              <input type="checkbox" checked={form.anomalyDetection !== false} onChange={(e) => set('anomalyDetection', e.target.checked)} />
              <span>Сповіщати про незвичні значення</span>
            </label>
            <label className="field">
              <span>Чутливість (z), від 2 до 6</span>
              <input type="number" step="0.5" min="2" max="6" value={form.anomalySensitivity ?? 3}
                disabled={form.anomalyDetection === false} onChange={(e) => set('anomalySensitivity', Number(e.target.value))} />
              <small className="muted">Менше — чутливіше. 3 — значення вище звичного на 3 стандартних відхилення, 2 рази поспіль.</small>
              {errors.anomalySensitivity && <em className="field__err">{errors.anomalySensitivity}</em>}
            </label>
          </div>
          <p className="muted small">Latency, частка помилок, CPU і RAM порівнюються з останніми 30 вимірами цього сервера.
            Аномалію видно навіть нижче порогу — наприклад, latency зросла з 40 до 200 мс при порозі 300 мс.</p>
        </>
      )}
      {sections.includes('channels') && (
        <>
          <h3 className="form__sub">Канали сповіщень</h3>
          <div className="toggles">
            <label className="toggle"><input type="checkbox" checked={form.telegram} onChange={(e) => set('telegram', e.target.checked)} /><span>Telegram Bot</span></label>
            <label className="toggle"><input type="checkbox" checked={form.email} onChange={(e) => set('email', e.target.checked)} /><span>Email</span></label>
          </div>
          {errors.channels && <em className="field__err">{errors.channels}</em>}
        </>
      )}
    </>
  );
}
