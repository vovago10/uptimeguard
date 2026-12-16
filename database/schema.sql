
DROP TABLE IF EXISTS error_types, ml_forecasts, ml_scores, telegram_link_codes, log_entries, alert_notifications, incidents, metric_points, reliability_reports, server_configs, servers, users CASCADE;

CREATE TABLE users (
    id            INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    email         VARCHAR(120) NOT NULL UNIQUE,
    full_name     VARCHAR(120) NOT NULL,
    password_hash VARCHAR(255) NOT NULL,
    role          VARCHAR(20)  NOT NULL DEFAULT 'devops' CHECK (role IN ('devops')),
    telegram_chat VARCHAR(64),
    avatar        BYTEA,
    avatar_at     TIMESTAMPTZ,
    token_version INTEGER      NOT NULL DEFAULT 0,
    created_at    TIMESTAMPTZ  NOT NULL DEFAULT now()
);

CREATE TABLE telegram_link_codes (
    code        VARCHAR(32) PRIMARY KEY,
    user_id     INTEGER     NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    expires_at  TIMESTAMP   NOT NULL
);

CREATE TABLE servers (
    id          VARCHAR(20)  PRIMARY KEY,
    name        VARCHAR(100) NOT NULL,
    ip          VARCHAR(255),
    url         VARCHAR(255),
    api_key     VARCHAR(64)  UNIQUE,
    server_type VARCHAR(10)  NOT NULL CHECK (server_type IN ('Nginx', 'Apache', 'IIS', 'Other')),
    status      VARCHAR(10)  NOT NULL DEFAULT 'up' CHECK (status IN ('up', 'warning', 'down')),
    owner_id    INTEGER REFERENCES users(id) ON DELETE SET NULL,
    environment VARCHAR(10)  NOT NULL DEFAULT 'prod' CHECK (environment IN ('prod', 'stage', 'dev')),
    tags        VARCHAR(255),
    agent_last_seen TIMESTAMPTZ,
    ssl_expires_at  TIMESTAMPTZ,
    failed_checks   INTEGER  NOT NULL DEFAULT 0,
    created_at  TIMESTAMPTZ  NOT NULL DEFAULT now()
);

CREATE TABLE server_configs (
    server_id        VARCHAR(20)  PRIMARY KEY REFERENCES servers(id) ON DELETE CASCADE,
    max_latency_ms   INTEGER      NOT NULL DEFAULT 300  CHECK (max_latency_ms > 0),
    max_error_rate   NUMERIC(5,2) NOT NULL DEFAULT 1.00 CHECK (max_error_rate > 0),
    sla_target       NUMERIC(6,3) NOT NULL DEFAULT 99.900 CHECK (sla_target BETWEEN 90 AND 100),
    check_interval_s INTEGER      NOT NULL DEFAULT 60,
    expected_codes   VARCHAR(50)  NOT NULL DEFAULT '200-399',
    keyword          VARCHAR(100),
    timeout_s        INTEGER      NOT NULL DEFAULT 10 CHECK (timeout_s BETWEEN 1 AND 60),
    retries_before_down INTEGER   NOT NULL DEFAULT 2 CHECK (retries_before_down BETWEEN 1 AND 10),
    max_cpu_percent    INTEGER    NOT NULL DEFAULT 90 CHECK (max_cpu_percent BETWEEN 10 AND 100),
    max_ram_percent    INTEGER    NOT NULL DEFAULT 90 CHECK (max_ram_percent BETWEEN 10 AND 100),
    anomaly_enabled     BOOLEAN      NOT NULL DEFAULT TRUE,
    anomaly_sensitivity NUMERIC(3,1) NOT NULL DEFAULT 3.0 CHECK (anomaly_sensitivity BETWEEN 2 AND 6),
    telegram_chat      VARCHAR(64),
    alert_email        VARCHAR(120),
    notify_telegram  BOOLEAN      NOT NULL DEFAULT TRUE,
    notify_email     BOOLEAN      NOT NULL DEFAULT TRUE,
    updated_by       INTEGER REFERENCES users(id) ON DELETE SET NULL,
    updated_at       TIMESTAMPTZ  NOT NULL DEFAULT now()
);

CREATE TABLE reliability_reports (
    id             INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    server_id      VARCHAR(20)  NOT NULL REFERENCES servers(id) ON DELETE CASCADE,
    period_hours   INTEGER      NOT NULL,
    overall_uptime NUMERIC(6,3) NOT NULL,
    mtbf_hours     NUMERIC(8,2),
    mttr_minutes   NUMERIC(8,2),
    error_rate     NUMERIC(5,2),
    sla_compliant  BOOLEAN      NOT NULL,
    created_by     INTEGER REFERENCES users(id) ON DELETE SET NULL,
    created_at     TIMESTAMPTZ  NOT NULL DEFAULT now()
);

CREATE TABLE metric_points (
    id                 BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    server_id          VARCHAR(20) NOT NULL REFERENCES servers(id) ON DELETE CASCADE,
    report_id          INTEGER REFERENCES reliability_reports(id) ON DELETE CASCADE,
    ts                 TIMESTAMPTZ NOT NULL,
    response_time_ms   NUMERIC(8,2),
    requests_total     INTEGER NOT NULL DEFAULT 0,
    error_4xx          INTEGER NOT NULL DEFAULT 0,
    error_5xx          INTEGER NOT NULL DEFAULT 0,
    active_connections INTEGER,
    cpu_percent        NUMERIC(5,2),
    ram_percent        NUMERIC(5,2),
    is_available       BOOLEAN NOT NULL DEFAULT TRUE,
    kind               VARCHAR(10) NOT NULL DEFAULT 'check' CHECK (kind IN ('check', 'system'))
);
CREATE INDEX idx_metric_points_server_ts ON metric_points (server_id, ts);

CREATE TABLE incidents (
    id         INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    server_id  VARCHAR(20) NOT NULL REFERENCES servers(id) ON DELETE CASCADE,
    started_at TIMESTAMPTZ NOT NULL,
    ended_at   TIMESTAMPTZ,
    cause      VARCHAR(255),
    severity   VARCHAR(10) NOT NULL CHECK (severity IN ('WARNING', 'CRITICAL'))
);

CREATE TABLE alert_notifications (
    id              INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    server_id       VARCHAR(20)  NOT NULL REFERENCES servers(id) ON DELETE CASCADE,
    report_id       INTEGER REFERENCES reliability_reports(id) ON DELETE SET NULL,
    severity        VARCHAR(10)  NOT NULL CHECK (severity IN ('WARNING', 'CRITICAL')),
    trigger_value   NUMERIC(10,2),
    threshold_value NUMERIC(10,2),
    message         VARCHAR(500) NOT NULL,
    channel         VARCHAR(10)  NOT NULL CHECK (channel IN ('Telegram', 'Email')),
    is_sent         BOOLEAN      NOT NULL DEFAULT FALSE,
    status          VARCHAR(16)  NOT NULL DEFAULT 'queued' CHECK (status IN ('queued', 'sent', 'failed', 'not_configured')),
    error           VARCHAR(255),
    sent_at         TIMESTAMPTZ,
    created_at      TIMESTAMPTZ  NOT NULL DEFAULT now()
);

CREATE TABLE log_entries (
    id               BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    server_id        VARCHAR(20)   NOT NULL REFERENCES servers(id) ON DELETE CASCADE,
    ts               TIMESTAMPTZ   NOT NULL,
    client_ip        VARCHAR(45),
    method           VARCHAR(10),
    path             VARCHAR(500),
    status           INTEGER       NOT NULL CHECK (status BETWEEN 100 AND 599),
    bytes_sent       INTEGER,
    response_time_ms NUMERIC(10,2),
    user_agent       VARCHAR(300),
    raw              VARCHAR(1000) NOT NULL
);
CREATE INDEX idx_log_entries_server_ts ON log_entries (server_id, ts);

CREATE INDEX ix_incidents_server_id ON incidents (server_id);
CREATE INDEX ix_alert_notifications_server_id ON alert_notifications (server_id);

CREATE TABLE IF NOT EXISTS ml_scores (
    id          BIGSERIAL PRIMARY KEY,
    server_id   VARCHAR(20)  NOT NULL REFERENCES servers(id) ON DELETE CASCADE,
    ts          TIMESTAMPTZ  NOT NULL,
    score       NUMERIC(5,3) NOT NULL,
    threshold   NUMERIC(5,3) NOT NULL,
    is_anomaly  BOOLEAN      NOT NULL DEFAULT FALSE,
    details     VARCHAR(255)
);
CREATE INDEX IF NOT EXISTS ix_ml_scores_server_id ON ml_scores(server_id);
CREATE INDEX IF NOT EXISTS ix_ml_scores_ts ON ml_scores(ts);

CREATE TABLE IF NOT EXISTS ml_forecasts (
    id             BIGSERIAL PRIMARY KEY,
    server_id      VARCHAR(20)   NOT NULL REFERENCES servers(id) ON DELETE CASCADE,
    created_at     TIMESTAMPTZ   NOT NULL,
    metric         VARCHAR(20)   NOT NULL,
    current        NUMERIC(10,2) NOT NULL,
    p15            NUMERIC(10,2) NOT NULL,
    p30            NUMERIC(10,2) NOT NULL,
    p60            NUMERIC(10,2) NOT NULL,
    slope_per_min  NUMERIC(10,3) NOT NULL,
    r2             NUMERIC(4,3)  NOT NULL,
    threshold      NUMERIC(10,2) NOT NULL,
    eta_min        INTEGER
);
CREATE INDEX IF NOT EXISTS ix_ml_forecasts_server_id ON ml_forecasts(server_id);
CREATE INDEX IF NOT EXISTS ix_ml_forecasts_created_at ON ml_forecasts(created_at);

CREATE TABLE IF NOT EXISTS error_types (
    server_id   VARCHAR(20)  NOT NULL REFERENCES servers(id) ON DELETE CASCADE,
    signature   VARCHAR(255) NOT NULL,
    first_seen  TIMESTAMPTZ  NOT NULL,
    last_seen   TIMESTAMPTZ  NOT NULL,
    PRIMARY KEY (server_id, signature)
);
