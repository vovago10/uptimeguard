ALTER TABLE server_configs ADD COLUMN IF NOT EXISTS max_cpu_percent INTEGER NOT NULL DEFAULT 90;
ALTER TABLE server_configs ADD COLUMN IF NOT EXISTS max_ram_percent INTEGER NOT NULL DEFAULT 90;
ALTER TABLE metric_points  ADD COLUMN IF NOT EXISTS kind VARCHAR(10) NOT NULL DEFAULT 'check';

DO $$ BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'server_configs_max_cpu_check') THEN
    ALTER TABLE server_configs ADD CONSTRAINT server_configs_max_cpu_check CHECK (max_cpu_percent BETWEEN 10 AND 100);
  END IF;
  IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'server_configs_max_ram_check') THEN
    ALTER TABLE server_configs ADD CONSTRAINT server_configs_max_ram_check CHECK (max_ram_percent BETWEEN 10 AND 100);
  END IF;
  IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'metric_points_kind_check') THEN
    ALTER TABLE metric_points ADD CONSTRAINT metric_points_kind_check CHECK (kind IN ('check', 'system'));
  END IF;
END $$;
