
ALTER TABLE servers ADD COLUMN IF NOT EXISTS environment     VARCHAR(10)  NOT NULL DEFAULT 'prod';
ALTER TABLE servers ADD COLUMN IF NOT EXISTS tags            VARCHAR(255);
ALTER TABLE servers ADD COLUMN IF NOT EXISTS agent_last_seen TIMESTAMPTZ;
ALTER TABLE servers ADD COLUMN IF NOT EXISTS ssl_expires_at  TIMESTAMPTZ;
ALTER TABLE servers ADD COLUMN IF NOT EXISTS failed_checks   INTEGER      NOT NULL DEFAULT 0;
DO $$ BEGIN
  ALTER TABLE servers ADD CONSTRAINT servers_environment_check CHECK (environment IN ('prod', 'stage', 'dev'));
EXCEPTION WHEN duplicate_object THEN NULL; END $$;

ALTER TABLE server_configs ADD COLUMN IF NOT EXISTS expected_codes      VARCHAR(50)  NOT NULL DEFAULT '200-399';
ALTER TABLE server_configs ADD COLUMN IF NOT EXISTS keyword             VARCHAR(100);
ALTER TABLE server_configs ADD COLUMN IF NOT EXISTS timeout_s           INTEGER      NOT NULL DEFAULT 10;
ALTER TABLE server_configs ADD COLUMN IF NOT EXISTS retries_before_down INTEGER      NOT NULL DEFAULT 2;
DO $$ BEGIN
  ALTER TABLE server_configs ADD CONSTRAINT server_configs_timeout_check CHECK (timeout_s BETWEEN 1 AND 60);
  ALTER TABLE server_configs ADD CONSTRAINT server_configs_retries_check CHECK (retries_before_down BETWEEN 1 AND 10);
EXCEPTION WHEN duplicate_object THEN NULL; END $$;

UPDATE servers SET environment = 'prod',  tags = 'сайт,frontend'  WHERE id = 'SRV-WEB-01' AND tags IS NULL;
UPDATE servers SET environment = 'prod',  tags = 'api,gateway'    WHERE id = 'SRV-WEB-02' AND tags IS NULL;
UPDATE servers SET environment = 'stage', tags = 'кабінет'        WHERE id = 'SRV-WEB-03' AND tags IS NULL;
UPDATE servers SET environment = 'prod',  tags = 'портал,windows' WHERE id = 'SRV-WEB-04' AND tags IS NULL;
UPDATE servers SET environment = 'dev',   tags = 'api,local'      WHERE id = 'SRV-LOCAL'  AND tags IS NULL;
UPDATE server_configs SET expected_codes = '200', keyword = 'ok', timeout_s = 5 WHERE server_id = 'SRV-LOCAL' AND keyword IS NULL;
