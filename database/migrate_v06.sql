ALTER TABLE server_configs      ADD COLUMN IF NOT EXISTS telegram_chat VARCHAR(64);
ALTER TABLE server_configs      ADD COLUMN IF NOT EXISTS alert_email   VARCHAR(120);
ALTER TABLE alert_notifications ADD COLUMN IF NOT EXISTS status  VARCHAR(16) NOT NULL DEFAULT 'queued';
ALTER TABLE alert_notifications ADD COLUMN IF NOT EXISTS error   VARCHAR(255);
ALTER TABLE alert_notifications ADD COLUMN IF NOT EXISTS sent_at TIMESTAMPTZ;

UPDATE alert_notifications SET status = CASE WHEN is_sent THEN 'sent' ELSE 'not_configured' END WHERE status = 'queued';

DO $$ BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'alert_notifications_status_check') THEN
    ALTER TABLE alert_notifications ADD CONSTRAINT alert_notifications_status_check
      CHECK (status IN ('queued', 'sent', 'failed', 'not_configured'));
  END IF;
END $$;
