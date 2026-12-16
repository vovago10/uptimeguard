
const ENV_LABEL = { prod: 'prod', stage: 'stage', dev: 'dev' };
export const ENVIRONMENTS = [
  { id: 'prod', label: 'prod — робочий' },
  { id: 'stage', label: 'stage — тестовий' },
  { id: 'dev', label: 'dev — розробка' },
];

export function EnvBadge({ env }) {
  return <span className={`chip chip--env chip--${env || 'prod'}`}>{ENV_LABEL[env] ?? env ?? 'prod'}</span>;
}

export function Tags({ tags = [] }) {
  return tags.map((t) => <span key={t} className="chip chip--tag">#{t}</span>);
}

const AGENT = {
  online: { text: 'Агент онлайн', cls: 'agent--online' },
  offline: { text: 'Агент офлайн', cls: 'agent--offline' },
  none: { text: 'Агент не підключено', cls: 'agent--none' },
};
export function AgentStatus({ status = 'none', lastSeen, short = false }) {
  const a = AGENT[status] ?? AGENT.none;
  const when = lastSeen ? new Date(lastSeen).toLocaleString('uk-UA', { day: '2-digit', month: '2-digit', hour: '2-digit', minute: '2-digit' }) : null;
  return (
    <span className={`agent ${a.cls}`} title={when ? `Останній зв'язок: ${when}` : 'Агент ще не надсилав даних'}>
      <i />{short ? a.text.replace('Агент ', '') : a.text}{!short && when && status !== 'none' ? ` · ${when}` : ''}
    </span>
  );
}

export function SslBadge({ days }) {
  if (days === null || days === undefined) return null;
  if (days < 0) return <span className="chip chip--ssl-bad" title="SSL-сертифікат прострочено">SSL прострочено</span>;
  if (days < 14) return <span className="chip chip--ssl-warn" title="Скоро закінчиться SSL-сертифікат">SSL: {days} дн.</span>;
  return <span className="chip chip--ssl-ok" title="Термін дії SSL-сертифіката">SSL: {days} дн.</span>;
}

export const parseTags = (text) => [...new Set(text.split(',').map((t) => t.trim().toLowerCase()).filter(Boolean))].slice(0, 10);
