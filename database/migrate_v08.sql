CREATE TABLE IF NOT EXISTS telegram_link_codes (
    code        VARCHAR(32) PRIMARY KEY,
    user_id     INTEGER     NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    expires_at  TIMESTAMP   NOT NULL
);
