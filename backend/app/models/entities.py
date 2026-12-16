from datetime import datetime

from sqlalchemy import BigInteger, Boolean, ForeignKey, Integer, LargeBinary, Numeric, String
from sqlalchemy import DateTime as _DateTime
from sqlalchemy.types import TypeDecorator
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


class DateTime(TypeDecorator):
    impl = _DateTime(timezone=True)
    cache_ok = True

    def process_result_value(self, value, dialect):
        if value is not None and value.tzinfo is not None:
            return value.astimezone().replace(tzinfo=None)
        return value


class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    email: Mapped[str] = mapped_column(String(120), unique=True)
    full_name: Mapped[str] = mapped_column(String(120))
    password_hash: Mapped[str] = mapped_column(String(255))
    role: Mapped[str] = mapped_column(String(20), default="admin")
    telegram_chat: Mapped[str | None] = mapped_column(String(64))
    avatar: Mapped[bytes | None] = mapped_column(LargeBinary, deferred=True)
    avatar_at: Mapped[datetime | None] = mapped_column(DateTime)
    token_version: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now)


class TelegramLinkCode(Base):
    __tablename__ = "telegram_link_codes"
    code: Mapped[str] = mapped_column(String(32), primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    expires_at: Mapped[datetime] = mapped_column(DateTime)


class Server(Base):
    __tablename__ = "servers"
    id: Mapped[str] = mapped_column(String(20), primary_key=True)
    name: Mapped[str] = mapped_column(String(100))
    ip: Mapped[str | None] = mapped_column(String(255))
    url: Mapped[str | None] = mapped_column(String(255))
    api_key: Mapped[str | None] = mapped_column(String(64), unique=True)
    server_type: Mapped[str] = mapped_column(String(10))
    status: Mapped[str] = mapped_column(String(10), default="up")
    owner_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    environment: Mapped[str] = mapped_column(String(10), default="prod")
    tags: Mapped[str | None] = mapped_column(String(255))
    agent_last_seen: Mapped[datetime | None] = mapped_column(DateTime)
    ssl_expires_at: Mapped[datetime | None] = mapped_column(DateTime)
    failed_checks: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now)

    config: Mapped["ServerConfig"] = relationship(back_populates="server", uselist=False)


class ServerConfig(Base):
    __tablename__ = "server_configs"
    server_id: Mapped[str] = mapped_column(ForeignKey("servers.id", ondelete="CASCADE"), primary_key=True)
    max_latency_ms: Mapped[int] = mapped_column(Integer, default=300)
    max_error_rate: Mapped[float] = mapped_column(Numeric(5, 2, asdecimal=False), default=1.0)
    sla_target: Mapped[float] = mapped_column(Numeric(6, 3, asdecimal=False), default=99.9)
    check_interval_s: Mapped[int] = mapped_column(Integer, default=60)
    expected_codes: Mapped[str] = mapped_column(String(50), default="200-399")
    keyword: Mapped[str | None] = mapped_column(String(100))
    timeout_s: Mapped[int] = mapped_column(Integer, default=10)
    retries_before_down: Mapped[int] = mapped_column(Integer, default=2)
    max_cpu_percent: Mapped[int] = mapped_column(Integer, default=90)
    max_ram_percent: Mapped[int] = mapped_column(Integer, default=90)
    anomaly_enabled: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true")
    anomaly_sensitivity: Mapped[float] = mapped_column(Numeric(3, 1, asdecimal=False), default=3.0, server_default="3.0")
    telegram_chat: Mapped[str | None] = mapped_column(String(64))
    alert_email: Mapped[str | None] = mapped_column(String(120))
    notify_telegram: Mapped[bool] = mapped_column(Boolean, default=True)
    notify_email: Mapped[bool] = mapped_column(Boolean, default=True)
    updated_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now, onupdate=datetime.now)

    server: Mapped[Server] = relationship(back_populates="config")


class ReliabilityReport(Base):
    __tablename__ = "reliability_reports"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    server_id: Mapped[str] = mapped_column(ForeignKey("servers.id", ondelete="CASCADE"))
    period_hours: Mapped[int] = mapped_column(Integer)
    overall_uptime: Mapped[float] = mapped_column(Numeric(6, 3, asdecimal=False))
    mtbf_hours: Mapped[float | None] = mapped_column(Numeric(8, 2, asdecimal=False))
    mttr_minutes: Mapped[float | None] = mapped_column(Numeric(8, 2, asdecimal=False))
    error_rate: Mapped[float | None] = mapped_column(Numeric(5, 2, asdecimal=False))
    sla_compliant: Mapped[bool] = mapped_column(Boolean)
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now)


class MetricPoint(Base):
    __tablename__ = "metric_points"
    id: Mapped[int] = mapped_column(BigInteger().with_variant(Integer, "sqlite"), primary_key=True)
    server_id: Mapped[str] = mapped_column(ForeignKey("servers.id", ondelete="CASCADE"), index=True)
    report_id: Mapped[int | None] = mapped_column(ForeignKey("reliability_reports.id", ondelete="CASCADE"))
    ts: Mapped[datetime] = mapped_column(DateTime, index=True)
    response_time_ms: Mapped[float | None] = mapped_column(Numeric(8, 2, asdecimal=False))
    requests_total: Mapped[int] = mapped_column(Integer, default=0)
    error_4xx: Mapped[int] = mapped_column(Integer, default=0)
    error_5xx: Mapped[int] = mapped_column(Integer, default=0)
    active_connections: Mapped[int | None] = mapped_column(Integer)
    cpu_percent: Mapped[float | None] = mapped_column(Numeric(5, 2, asdecimal=False))
    ram_percent: Mapped[float | None] = mapped_column(Numeric(5, 2, asdecimal=False))
    is_available: Mapped[bool] = mapped_column(Boolean, default=True)
    kind: Mapped[str] = mapped_column(String(10), default="check", server_default="check")


class Incident(Base):
    __tablename__ = "incidents"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    server_id: Mapped[str] = mapped_column(ForeignKey("servers.id", ondelete="CASCADE"), index=True)
    started_at: Mapped[datetime] = mapped_column(DateTime)
    ended_at: Mapped[datetime | None] = mapped_column(DateTime)
    cause: Mapped[str | None] = mapped_column(String(255))
    severity: Mapped[str] = mapped_column(String(10))


class AlertNotification(Base):
    __tablename__ = "alert_notifications"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    server_id: Mapped[str] = mapped_column(ForeignKey("servers.id", ondelete="CASCADE"), index=True)
    report_id: Mapped[int | None] = mapped_column(ForeignKey("reliability_reports.id", ondelete="SET NULL"))
    severity: Mapped[str] = mapped_column(String(10))
    trigger_value: Mapped[float | None] = mapped_column(Numeric(10, 2, asdecimal=False))
    threshold_value: Mapped[float | None] = mapped_column(Numeric(10, 2, asdecimal=False))
    message: Mapped[str] = mapped_column(String(500))
    channel: Mapped[str] = mapped_column(String(10))
    is_sent: Mapped[bool] = mapped_column(Boolean, default=False)
    status: Mapped[str] = mapped_column(String(16), default="queued", server_default="queued")
    error: Mapped[str | None] = mapped_column(String(255))
    sent_at: Mapped[datetime | None] = mapped_column(DateTime)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now)


class LogEntry(Base):
    __tablename__ = "log_entries"
    id: Mapped[int] = mapped_column(BigInteger().with_variant(Integer, "sqlite"), primary_key=True)
    server_id: Mapped[str] = mapped_column(ForeignKey("servers.id", ondelete="CASCADE"), index=True)
    ts: Mapped[datetime] = mapped_column(DateTime, index=True)
    client_ip: Mapped[str | None] = mapped_column(String(45))
    method: Mapped[str | None] = mapped_column(String(10))
    path: Mapped[str | None] = mapped_column(String(500))
    status: Mapped[int] = mapped_column(Integer)
    bytes_sent: Mapped[int | None] = mapped_column(Integer)
    response_time_ms: Mapped[float | None] = mapped_column(Numeric(10, 2, asdecimal=False))
    user_agent: Mapped[str | None] = mapped_column(String(300))
    raw: Mapped[str] = mapped_column(String(1000))


class MlScore(Base):
    __tablename__ = "ml_scores"
    id: Mapped[int] = mapped_column(BigInteger().with_variant(Integer, "sqlite"), primary_key=True)
    server_id: Mapped[str] = mapped_column(ForeignKey("servers.id", ondelete="CASCADE"), index=True)
    ts: Mapped[datetime] = mapped_column(DateTime, index=True)
    score: Mapped[float] = mapped_column(Numeric(5, 3, asdecimal=False))
    threshold: Mapped[float] = mapped_column(Numeric(5, 3, asdecimal=False))
    is_anomaly: Mapped[bool] = mapped_column(Boolean, default=False)
    details: Mapped[str | None] = mapped_column(String(255))


class MlForecast(Base):
    __tablename__ = "ml_forecasts"
    id: Mapped[int] = mapped_column(BigInteger().with_variant(Integer, "sqlite"), primary_key=True)
    server_id: Mapped[str] = mapped_column(ForeignKey("servers.id", ondelete="CASCADE"), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, index=True)
    metric: Mapped[str] = mapped_column(String(20))
    current: Mapped[float] = mapped_column(Numeric(10, 2, asdecimal=False))
    p15: Mapped[float] = mapped_column(Numeric(10, 2, asdecimal=False))
    p30: Mapped[float] = mapped_column(Numeric(10, 2, asdecimal=False))
    p60: Mapped[float] = mapped_column(Numeric(10, 2, asdecimal=False))
    slope_per_min: Mapped[float] = mapped_column(Numeric(10, 3, asdecimal=False))
    r2: Mapped[float] = mapped_column(Numeric(4, 3, asdecimal=False))
    threshold: Mapped[float] = mapped_column(Numeric(10, 2, asdecimal=False))
    eta_min: Mapped[int | None] = mapped_column(Integer)


class ErrorType(Base):
    __tablename__ = "error_types"
    server_id: Mapped[str] = mapped_column(ForeignKey("servers.id", ondelete="CASCADE"), primary_key=True)
    signature: Mapped[str] = mapped_column(String(255), primary_key=True)
    first_seen: Mapped[datetime] = mapped_column(DateTime)
    last_seen: Mapped[datetime] = mapped_column(DateTime)
