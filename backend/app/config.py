from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    database_url: str = "sqlite:///./uptimeguard.db"

    seed_demo_data: bool = True

    allow_registration: bool = True
    show_demo_logins: bool = True

    cors_origins: list[str] = ["http://localhost:5173", "http://localhost:4173"]

    jwt_secret: str = "dev-secret-change-me"
    jwt_expire_minutes: int = 60 * 12

    health_check_enabled: bool = True

    ml_enabled: bool = True
    ml_interval_s: int = 60

    telegram_bot_token: str = ""
    telegram_chat_id: str = ""
    telegram_polling: bool = False
    telegram_bot_username: str = ""

    smtp_host: str = ""
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: str = ""
    smtp_from: str = ""
    smtp_security: str = "starttls"

    notify_async: bool = True


settings = Settings()
