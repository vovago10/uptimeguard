import { useEffect, useState } from 'react';
import { getServers, getConfig, saveConfig, allowedDowntimeMin } from '../api/client.js';
import useApi from '../api/useApi.js';
import AdvancedFields, { DEFAULT_ADVANCED, toPayload, validateAdvanced } from '../components/AdvancedFields.jsx';
import { PageSkeleton } from '../components/Skeleton.jsx';
import { useToast } from '../components/Toast.jsx';
import ChannelRecipients from '../components/ChannelRecipients.jsx';

export default function DevOpsSettings() {
  const toast = useToast();
  const { data: servers } = useApi(getServers, []);
  const [picked, setPicked] = useState(null);
  const serverId = picked ?? servers?.[0]?.id;
  const setServerId = setPicked;
  const [form, setForm] = useState(null);
  const [saved, setSaved] = useState(false);
  const [errors, setErrors] = useState({});
  const [saveError, setSaveError] = useState('');

  useEffect(() => {
    if (!serverId) return;
    getConfig(serverId).then((c) => setForm({ ...DEFAULT_ADVANCED, ...c, keyword: c.keyword ?? '', telegramChat: c.telegramChat ?? '', alertEmail: c.alertEmail ?? '' }));
    setSaveError('');
    setSaved(false);
    setErrors({});
  }, [serverId]);

  const set = (key, value) => {
    setForm((f) => ({ ...f, [key]: value }));
    setSaved(false);
  };

  const validate = () => {
    const e = validateAdvanced(form);
    setErrors(e);
    return Object.keys(e).length === 0;
  };

  const onSubmit = async (ev) => {
    ev.preventDefault();
    if (!validate()) return;
    try {
      const c = await saveConfig(serverId, toPayload(form));
      setForm({ ...DEFAULT_ADVANCED, ...c, keyword: c.keyword ?? '', telegramChat: c.telegramChat ?? '', alertEmail: c.alertEmail ?? '' });
      setSaved(true);
      toast.show(`Налаштування ${serverId} збережено`);
    } catch (err) {
      setSaveError(err.message);
      toast.show(err.message, 'error');
    }
  };

  if (servers && servers.length === 0) return <div className="container page"><h1>Налаштування DevOps</h1><p className="muted">Спочатку підключіть сервер на дашборді.</p></div>;
  if (!servers || !form) return <PageSkeleton kpis={2} />;

  const downtime = allowedDowntimeMin(Number(form.slaTarget));

  return (
    <div className="container page">
      <div className="page__head">
        <div>
          <h1>Налаштування DevOps</h1>
          <p className="muted">Граничні параметри сповіщень, SLA та канали доставки</p>
        </div>
      </div>

      <div className="grid grid--2-1">
        <form className="card form" onSubmit={onSubmit} noValidate>
          <fieldset className="fieldset">
          <label className="field">
            <span>Веб-сервер</span>
            <select value={serverId} onChange={(e) => setServerId(e.target.value)}>
              {servers.map((s) => <option key={s.id} value={s.id}>{s.id} — {s.name} ({s.type})</option>)}
            </select>
          </label>

          <AdvancedFields form={form} set={set} errors={errors} sections={['thresholds', 'check', 'channels']} />
          <ChannelRecipients serverId={serverId} form={form} set={set} errors={errors} dirty={saved} />

          <div className="form__actions">
            <button type="submit" className="btn btn--primary">Зберегти налаштування</button>
            {saved && <span className="saved">✓ Пороги для {serverId} збережено</span>}
            {saveError && <span className="field__err">{saveError}</span>}
          </div>
          </fieldset>
        </form>

        <aside className="card card--dark">
          <h2 className="card__title">Підказка SLA</h2>
          <p>За цілі <b>{form.slaTarget}%</b> допустимий простій за 30 днів:</p>
          <p className="big">{downtime.toFixed(1)} хв</p>
          <p className="muted-light small">Формула: (100 − SLA) / 100 × 30 × 24 × 60</p>
          <hr />
          <h3>Як спрацьовує сповіщення</h3>
          <ol className="small">
            <li>Система рахує latency і частку 5xx з логів.</li>
            <li>Якщо значення &gt; порогу — створюється AlertNotification.</li>
            <li>Health-check: код не з очікуваних, немає ключового слова або тайм-аут — невдача; після N невдач поспіль сервер стає Down (CRITICAL).</li>
            <li>SSL: менше 14 днів до кінця сертифіката — WARNING, прострочено — CRITICAL.</li>
            <li>CPU / RAM від агента: N вимірів поспіль вище порогу — WARNING, від 95 % — CRITICAL.</li>
            <li>Сповіщення йде в обрані канали.</li>
          </ol>
        </aside>
      </div>
    </div>
  );
}
