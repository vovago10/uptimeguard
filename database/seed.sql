
INSERT INTO users (email, full_name, password_hash, role) VALUES
 ('admin@uptimeguard.local',  'Інженер з моніторингу', '$2b$12$jgovqLW9/3iJIj6KVpR3gOyVT4WiEa7qSECXQvlq6IwVz4tqI0GOG', 'devops'),
 ('devops@uptimeguard.local', 'DevOps-інженер',          '$2b$12$CFHjyXDbaA4G78PTvzstgO7FBM8iv8LT0.8KGivN1hiGxpzbPRwTK', 'devops');

INSERT INTO servers (id, name, ip, url, api_key, server_type, status, owner_id, environment, tags) VALUES
 ('SRV-WEB-01', 'Основний сайт',              '10.0.0.15', NULL, 'demo-key-srv-web-01', 'Nginx',  'up',      1, 'prod',  'сайт,frontend'),
 ('SRV-WEB-02', 'API-шлюз',                   '10.0.0.16', NULL, 'demo-key-srv-web-02', 'Nginx',  'warning', 1, 'prod',  'api,gateway'),
 ('SRV-WEB-03', 'Особистий кабінет',          '10.0.0.21', NULL, 'demo-key-srv-web-03', 'Apache', 'up',      2, 'stage', 'кабінет'),
 ('SRV-WEB-04', 'Корпоративний портал',       '10.0.0.30', NULL, 'demo-key-srv-web-04', 'IIS',    'down',    2, 'prod',  'портал,windows'),
 ('SRV-LOCAL',  'UptimeGuard API (локально)', 'localhost', 'http://localhost:8000/api/health', 'demo-key-srv-local', 'Other', 'up', 1, 'dev', 'api,local');

INSERT INTO server_configs (server_id, max_latency_ms, max_error_rate, sla_target, check_interval_s, notify_telegram, notify_email, updated_by) VALUES
 ('SRV-WEB-01', 300, 1.0, 99.9,  60, TRUE,  TRUE,  2),
 ('SRV-WEB-02', 400, 1.0, 99.5,  30, TRUE,  FALSE, 2),
 ('SRV-WEB-03', 350, 1.5, 99.5,  60, FALSE, TRUE,  2),
 ('SRV-WEB-04', 500, 2.0, 99.0, 120, TRUE,  TRUE,  2),
 ('SRV-LOCAL',  300, 1.0, 99.9,  60, FALSE, TRUE,  1);

UPDATE server_configs SET expected_codes = '200', keyword = 'ok', timeout_s = 5 WHERE server_id = 'SRV-LOCAL';

INSERT INTO reliability_reports (server_id, period_hours, overall_uptime, mtbf_hours, mttr_minutes, error_rate, sla_compliant, created_by) VALUES
 ('SRV-WEB-01', 720, 99.95, 240,  6, 0.31, TRUE,  1),
 ('SRV-WEB-02', 720, 99.41, 144, 21, 1.12, FALSE, 1),
 ('SRV-WEB-03', 720, 99.87, 360, 18, 0.42, TRUE,  1),
 ('SRV-WEB-04', 720, 97.12,  96, 74, 3.80, FALSE, 1);

INSERT INTO metric_points (server_id, ts, response_time_ms, requests_total, error_4xx, error_5xx, active_connections, cpu_percent, ram_percent, is_available)
SELECT b.id,
       date_trunc('hour', now()) - (23 - h) * interval '1 hour',
       CASE WHEN b.down AND h >= 21 THEN NULL
            ELSE round((b.lat * (1 + 0.16 * sin(h * 1.7 + b.k) + 0.09 * cos(h * 3.3 + 2 * b.k) + 0.05 * sin(h * 5.9)) * CASE WHEN b.spike AND h IN (15, 16) THEN 2.1 ELSE 1 END)::numeric, 0) END,
       CASE WHEN b.down AND h >= 21 THEN 0 ELSE 18000 + round(3000 * (1 + cos(h * 0.9 + b.k)))::int END,
       CASE WHEN b.down AND h >= 21 THEN 0 ELSE round(20000 * b.e4 / 100 * (1 + 0.2 * sin(h + b.k)))::int END,
       CASE WHEN b.down AND h >= 21 THEN 120
            ELSE round(20000 * b.e5 / 100 * (1 + 0.2 * cos(h + b.k)) * CASE WHEN b.spike AND h IN (15, 16) THEN 3 ELSE 1 END)::int END,
       CASE WHEN b.down AND h >= 21 THEN 0 ELSE 150 + round(150 * (1 + sin(h * 0.6 + b.k)))::int END,
       CASE WHEN b.down AND h >= 21 THEN NULL ELSE round((b.cpu + 5 * sin(h * 0.8 + b.k))::numeric, 1) END,
       CASE WHEN b.down AND h >= 21 THEN NULL ELSE round((b.ram + 3 * cos(h * 0.5 + b.k))::numeric, 1) END,
       NOT (b.down AND h >= 21)
FROM (VALUES
        ('SRV-WEB-01', 182, 1.2, 0.08, 41, 63, FALSE, FALSE, 1),
        ('SRV-WEB-02', 486, 2.7, 0.90, 78, 81, TRUE,  FALSE, 2),
        ('SRV-WEB-03', 240, 0.9, 0.12, 35, 52, FALSE, FALSE, 3),
        ('SRV-WEB-04', 220, 0.4, 12.4, 55, 70, FALSE, TRUE,  4)
     ) AS b(id, lat, e4, e5, cpu, ram, spike, down, k)
CROSS JOIN generate_series(0, 23) AS h;

INSERT INTO incidents (server_id, started_at, ended_at, cause, severity) VALUES
 ('SRV-WEB-04', '2026-12-12 03:12', NULL,               'Сервер не відповідає (timeout), 503', 'CRITICAL'),
 ('SRV-WEB-02', '2026-12-11 15:40', '2026-12-11 16:05', 'Latency 1020 мс > порогу 400 мс',     'WARNING'),
 ('SRV-WEB-01', '2026-12-08 22:10', '2026-12-08 22:16', 'Перезапуск Nginx після оновлення',    'WARNING'),
 ('SRV-WEB-03', '2026-12-05 09:31', '2026-12-05 09:49', 'HTTP 5xx 4,1 % > порогу 1,5 %',       'CRITICAL'),
 ('SRV-WEB-02', '2026-12-02 11:02', '2026-12-02 11:14', 'CPU 98 %, черга запитів',             'WARNING');

INSERT INTO alert_notifications (server_id, report_id, severity, trigger_value, threshold_value, message, channel, is_sent, status, created_at) VALUES
 ('SRV-WEB-04', 4, 'CRITICAL', 12.4, 2.0, 'SRV-WEB-04 недоступний (Down/Unreachable) понад 3 год', 'Telegram', TRUE,  'sent', current_date + time '03:15'),
 ('SRV-WEB-02', 2, 'WARNING',  486,  400, 'Latency 486 мс перевищує поріг 400 мс', 'Telegram', TRUE,  'sent', current_date + time '06:40'),
 ('SRV-WEB-02', 2, 'WARNING',  0.9,  1.0, 'HTTP 5xx 0,9 % — наближення до порогу 1 %', 'Email',    FALSE, 'not_configured', current_date + time '06:42');

INSERT INTO log_entries (server_id, ts, client_ip, method, path, status, bytes_sent, response_time_ms, user_agent, raw)
SELECT x.id, x.ts, x.ip, x.method, x.path, x.code, x.size, x.rt, x.ua,
       x.ip || ' - - [' || to_char(x.ts, 'DD/Mon/YYYY:HH24:MI:SS') || ' +0200] "' || x.method || ' ' || x.path || ' HTTP/1.1" '
         || x.code || ' ' || x.size || ' "-" "' || x.ua || '" ' || round(x.rt / 1000, 3)
FROM (
  SELECT b.id,
         now() - (120 - i) * interval '12 minutes' AS ts,
         (ARRAY['185.12.40.7','91.204.16.33','46.211.5.120','10.0.0.5','176.36.102.9','93.170.44.18'])[1 + (i * 7 + b.k) % 6] AS ip,
         CASE WHEN (i + b.k) % 9 = 3 THEN 'POST' ELSE 'GET' END AS method,
         (ARRAY['/','/index.html','/api/users','/api/orders','/login','/static/app.js','/static/style.css',
                '/api/products?page=2','/favicon.ico','/admin','/api/health','/robots.txt'])[1 + (i * 5 + b.k * 3) % 12] AS path,
         CASE WHEN b.down AND i > 105 THEN 503
              WHEN ((i * 37 + b.k * 11) % 100) < b.e5 * 2 THEN 500
              WHEN ((i * 37 + b.k * 11) % 100) < (b.e5 + b.e4) * 2 THEN 404
              WHEN ((i * 37 + b.k * 11) % 100) > 92 THEN 304
              ELSE 200 END AS code,
         CASE WHEN b.down AND i > 105 THEN 0 ELSE 200 + (i * 913 + b.k * 37) % 9000 END AS size,
         CASE WHEN b.down AND i > 105 THEN 30000 ELSE round((b.lat * (0.5 + ((i * 13 + b.k) % 100) / 100.0))::numeric, 2) END AS rt,
         (ARRAY['Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/131.0','Mozilla/5.0 (iPhone; CPU iPhone OS 18_1) Safari/604.1',
                'curl/8.9.1','Googlebot/2.1 (+http://www.google.com/bot.html)','python-requests/2.32'])[1 + (i * 3 + b.k) % 5] AS ua
  FROM (VALUES ('SRV-WEB-01', 182, 1.2, 0.08, FALSE, 1), ('SRV-WEB-02', 486, 2.7, 0.90, FALSE, 2),
               ('SRV-WEB-03', 240, 0.9, 0.12, FALSE, 3), ('SRV-WEB-04', 220, 0.4, 12.4, TRUE, 4),
               ('SRV-LOCAL',   15, 0.5, 0.00, FALSE, 5)) AS b(id, lat, e4, e5, down, k)
  CROSS JOIN generate_series(1, 120) AS i
) AS x;


