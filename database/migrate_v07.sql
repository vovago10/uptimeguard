BEGIN;
ALTER TABLE server_configs ADD COLUMN IF NOT EXISTS anomaly_enabled BOOLEAN NOT NULL DEFAULT TRUE;
ALTER TABLE server_configs ADD COLUMN IF NOT EXISTS anomaly_sensitivity NUMERIC(3,1) NOT NULL DEFAULT 3.0;
ALTER TABLE server_configs DROP CONSTRAINT IF EXISTS server_configs_anomaly_sensitivity_check;
ALTER TABLE server_configs ADD CONSTRAINT server_configs_anomaly_sensitivity_check CHECK (anomaly_sensitivity BETWEEN 2 AND 6);
COMMIT;
