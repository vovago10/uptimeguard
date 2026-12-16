import { useState } from 'react';


function Code({ children, wrap = false }) {
  const [copied, setCopied] = useState(false);
  const copy = () => {
    navigator.clipboard?.writeText(children).then(() => {
      setCopied(true);
      setTimeout(() => setCopied(false), 1500);
    });
  };
  return (
    <div className={`code ${wrap ? 'code--wrap' : ''}`}>
      <pre>{children}</pre>
      <button type="button" className="code__copy" onClick={copy}>{copied ? '✓ скопійовано' : 'Копіювати'}</button>
    </div>
  );
}

const TABS = [
  { id: 'nginx', label: 'Linux · Nginx' },
  { id: 'apache', label: 'Linux · Apache' },
  { id: 'iis', label: 'Windows · IIS' },
];

export const defaultApiBase = () => (window.location.port === '5173'
  ? `${window.location.protocol}//${window.location.hostname}:8000`
  : window.location.origin);

const QUICK = [
  { id: 'linux', label: 'Linux (nginx / Apache)' },
  { id: 'windows', label: 'Windows (IIS)' },
];

export default function ConnectionInfo({ connection, initialTab }) {
  const guessed = connection?.type === 'IIS' ? 'iis' : connection?.type === 'Apache' ? 'apache' : 'nginx';
  const [tab, setTab] = useState(initialTab ?? guessed);
  const [api, setApi] = useState(defaultApiBase());
  const id = connection?.serverId ?? '<ID_СЕРВЕРА>';
  const key = connection?.apiKey ?? '<API_КЛЮЧ>';
  const linuxLog = tab === 'apache' ? '/var/log/apache2/access.log' : '/var/log/nginx/access.log';
  const linuxCmd = `sudo python3 /opt/uptimeguard/uptimeguard_agent.py --api ${api} --server-id ${id} --key ${key} --log ${linuxLog}`;
  const [quick, setQuick] = useState(connection?.type === 'IIS' ? 'windows' : 'linux');
  const quickCmd = quick === 'linux'
    ? `curl -fsSL ${api}/api/agent/install.sh | sudo bash -s -- --server ${id} --key ${key} --url ${api}`
    : `& ([scriptblock]::Create((iwr -UseBasicParsing ${api}/api/agent/install.ps1).Content)) -Server ${id} -Key ${key} -Url ${api}`;

  return (
    <div className="howto">
      <p>
        Підключити можна <b>будь-який</b> веб-сервер. UptimeGuard отримує дані двома способами:
      </p>
      <ul className="howto__ways">
        <li><b>Health-check за URL</b> — бекенд сам щохвилини надсилає запит на адресу сервера, вимірює час відгуку й фіксує недоступність. Нічого встановлювати не треба.</li>
        <li><b>Агент логів</b> — невеликий скрипт на сервері читає access-лог і надсилає нові рядки з API-ключем. Дає помилки 4xx/5xx, latency і сторінку «Логи», а раз на хвилину надсилає завантаження <b>CPU і RAM</b> сервера (графік на дашборді, сповіщення при перевищенні порогу).</li>
      </ul>

      {connection && (
        <div className="howto__keys">
          <div><span>ID сервера</span><code>{connection.serverId}</code></div>
          <div><span>API-ключ</span><code>{connection.apiKey}</code></div>
          <div><span>Health-check</span><code>{connection.url ?? 'не задано (лише агент)'}</code></div>
        </div>
      )}

      <label className="field howto__api">
        <span>Адреса бекенду UptimeGuard (для агента)</span>
        <input value={api} onChange={(e) => setApi(e.target.value.trim())} />
        <small className="muted">Адреса, за якою веб-сервер бачить UptimeGuard (API — за шляхом <code>/api</code>). Якщо тут localhost, а агент працює на іншому комп’ютері, — вкажіть IP або домен машини з UptimeGuard.</small>
      </label>

      <h3>Швидке встановлення — одна команда</h3>
      <div className="tabs" role="tablist" aria-label="Швидке встановлення">
        {QUICK.map((t) => (
          <button key={t.id} type="button" role="tab" aria-selected={quick === t.id}
            className={`tabs__btn ${quick === t.id ? 'tabs__btn--active' : ''}`} onClick={() => setQuick(t.id)}>{t.label}</button>
        ))}
      </div>
      <p className="small">
        {quick === 'linux'
          ? <>Виконайте на веб-сервері. Скрипт сам визначить nginx чи Apache, додасть формат логу з часом обробки запиту (з резервною копією і перевіркою конфігурації), встановить Python 3 за потреби і запустить службу <code>uptimeguard-agent</code>. Повторний запуск безпечний; видалення — той самий рядок з <code>--uninstall</code>.</>
          : <>Виконайте в PowerShell <b>від імені адміністратора</b>. Скрипт увімкне поле time-taken у логах IIS, скопіює агент у <code>C:\ProgramData\UptimeGuard</code> і створить завдання Планувальника, що стартує разом з Windows. Видалення — <code>-Uninstall</code>.</>}
      </p>
      <Code wrap>{quickCmd}</Code>

      <details className="howto__manual">
        <summary>Ручне встановлення (покроково)</summary>

      <div className="tabs" role="tablist">
        {TABS.map((t) => (
          <button key={t.id} type="button" role="tab" aria-selected={tab === t.id}
            className={`tabs__btn ${tab === t.id ? 'tabs__btn--active' : ''}`} onClick={() => setTab(t.id)}>{t.label}</button>
        ))}
      </div>

      {tab !== 'iis' ? (
        <ol className="steps-list">
          <li>
            <b>Додайте час обробки запиту у формат логу</b> (потрібно для latency).
            {tab === 'nginx' ? (
              <>
                <span> У <code>/etc/nginx/nginx.conf</code>, секція <code>http</code>:</span>
                <Code>{`log_format uptimeguard '$remote_addr - $remote_user [$time_local] "$request" '
                       '$status $body_bytes_sent "$http_referer" "$http_user_agent" $request_time';
access_log /var/log/nginx/access.log uptimeguard;`}</Code>
                <Code>sudo nginx -t && sudo systemctl reload nginx</Code>
              </>
            ) : (
              <>
                <span> У <code>/etc/apache2/apache2.conf</code> (або <code>httpd.conf</code>):</span>
                <Code>{`LogFormat "%h %l %u %t \\"%r\\" %>s %b \\"%{Referer}i\\" \\"%{User-Agent}i\\" %{ms}T" uptimeguard
CustomLog \${APACHE_LOG_DIR}/access.log uptimeguard`}</Code>
                <Code>sudo apachectl configtest && sudo systemctl reload apache2</Code>
              </>
            )}
          </li>
          <li>
            <b>Скопіюйте агент на сервер</b> (файл <code>D:\webserver\agent\uptimeguard_agent.py</code>, потрібен лише Python 3.8+):
            <Code>{`ssh user@server "sudo mkdir -p /opt/uptimeguard"
scp D:\\webserver\\agent\\uptimeguard_agent.py user@server:/tmp/
ssh user@server "sudo mv /tmp/uptimeguard_agent.py /opt/uptimeguard/"`}</Code>
          </li>
          <li>
            <b>Запустіть агент</b> (перевірка — у консолі з’являться рядки «надіслано N рядків»):
            <Code>{linuxCmd}</Code>
          </li>
          <li>
            <b>Автозапуск через systemd</b> — створіть <code>/etc/systemd/system/uptimeguard-agent.service</code>:
            <Code>{`[Unit]
Description=UptimeGuard log agent
After=network-online.target

[Service]
ExecStart=/usr/bin/python3 /opt/uptimeguard/uptimeguard_agent.py --api ${api} --server-id ${id} --key ${key} --log ${linuxLog}
Restart=always

[Install]
WantedBy=multi-user.target`}</Code>
            <Code>sudo systemctl daemon-reload && sudo systemctl enable --now uptimeguard-agent</Code>
          </li>
        </ol>
      ) : (
        <ol className="steps-list">
          <li>
            <b>Перевірте поля логу IIS</b>: IIS Manager → сайт → <i>Logging</i> → формат <b>W3C</b> → <i>Select Fields</i>. Увімкніть
            {' '}<code>date</code>, <code>time</code>, <code>c-ip</code>, <code>cs-method</code>, <code>cs-uri-stem</code>, <code>sc-status</code>,
            {' '}<code>sc-bytes</code>, <code>time-taken</code>, <code>cs(User-Agent)</code>.
          </li>
          <li>
            <b>Скопіюйте агент</b> <code>D:\webserver\agent\uptimeguard_agent.ps1</code> на сервер, наприклад у <code>C:\uptimeguard\</code> (Python не потрібен).
          </li>
          <li>
            <b>Запустіть агент</b> у PowerShell від імені адміністратора:
            <Code>{`powershell -ExecutionPolicy Bypass -File C:\\uptimeguard\\uptimeguard_agent.ps1 -Api ${api} -ServerId ${id} -Key ${key} -LogDir C:\\inetpub\\logs\\LogFiles\\W3SVC1`}</Code>
          </li>
          <li>
            <b>Автозапуск</b> через Планувальник завдань:
            <Code>{`schtasks /Create /TN UptimeGuardAgent /SC ONSTART /RU SYSTEM /TR "powershell -ExecutionPolicy Bypass -File C:\\uptimeguard\\uptimeguard_agent.ps1 -Api ${api} -ServerId ${id} -Key ${key}"`}</Code>
          </li>
        </ol>
      )}

      </details>

      <h3>Перевірка підключення</h3>
      <p className="small">Надішліть тестовий рядок — він з’явиться на сторінці «Логи» цього сервера:</p>
      <Code>{`curl -X POST ${api}/api/servers/${id}/logs -H "X-API-Key: ${key}" -H "Content-Type: text/plain" --data-binary "127.0.0.1 - - [12/Dec/2026:10:00:00 +0200] \\"GET /test HTTP/1.1\\" 200 512 \\"-\\" \\"curl\\" 0.120"`}</Code>
      <p className="muted small">API-ключ — як пароль: не публікуйте його. Якщо ключ потрапив до сторонніх — згенеруйте новий.</p>
    </div>
  );
}
