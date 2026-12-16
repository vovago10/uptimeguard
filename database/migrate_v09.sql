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
