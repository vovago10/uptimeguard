
INSERT INTO metric_points (server_id, ts, kind, cpu_percent, ram_percent, requests_total, error_4xx, error_5xx, is_available)
SELECT 'SRV-WEB-03', TIMESTAMPTZ '2026-12-11 14:00:00+02' + (h || ' hours')::interval, 'system',
       CASE WHEN h = 23 THEN 91 ELSE 32 + (h * 7) % 9 END,
       54 + (h * 5) % 6, 0, 0, 0, TRUE
FROM generate_series(0, 23) AS h;

UPDATE metric_points SET response_time_ms = 940 WHERE server_id = 'SRV-WEB-03' AND kind = 'check' AND ts = '2026-12-12 12:00:00+02';
UPDATE metric_points SET response_time_ms = 1015 WHERE server_id = 'SRV-WEB-03' AND kind = 'check' AND ts = '2026-12-12 13:00:00+02';

INSERT INTO alert_notifications (server_id, severity, trigger_value, threshold_value, message, channel, is_sent, status, created_at)
VALUES ('SRV-WEB-03', 'WARNING', 1015, 239,
        'Аномалія: SRV-WEB-03: latency 1015 мс — незвично для сервера (зазвичай ≈ 239 мс, z = 23,0)',
        'Telegram', FALSE, 'not_configured', '2026-12-12 13:00:00+02'),
       ('SRV-WEB-03', 'WARNING', 91, 36,
        'Аномалія: SRV-WEB-03: CPU 91 % — незвично для сервера (зазвичай ≈ 36 %, z = 21,2)',
        'Telegram', FALSE, 'not_configured', '2026-12-12 13:00:00+02');
