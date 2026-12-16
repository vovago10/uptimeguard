from datetime import datetime

from typing import Literal

from pydantic import BaseModel, Field, field_validator


class ServerOut(BaseModel):
    id: str
    name: str
    ip: str | None
    url: str | None = None
    type: str
    status: str
    uptime: float
    latency: int
    err4xx: float
    err5xx: float
    cpu: int
    ram: int
    lastSeen: datetime | None = None
    environment: str = "prod"
    tags: list[str] = []
    agentStatus: str = "none"
    agentLastSeen: datetime | None = None
    sslExpiresAt: datetime | None = None
    sslDaysLeft: int | None = None


CODES_RE = r"^\s*\d{3}(\s*-\s*\d{3})?(\s*,\s*\d{3}(\s*-\s*\d{3})?)*\s*$"


class ConfigIn(BaseModel):
    maxLatency: int = Field(ge=50, le=5000)
    maxErrorRate: float = Field(gt=0, le=50)
    slaTarget: float = Field(ge=90, lt=100)
    checkInterval: int = Field(ge=10, le=3600)
    telegram: bool
    email: bool
    expectedCodes: str = Field("200-399", pattern=CODES_RE, max_length=50)
    keyword: str | None = Field(None, max_length=100)
    timeout: int = Field(10, ge=1, le=60)
    retriesBeforeDown: int = Field(2, ge=1, le=10)
    maxCpu: int = Field(90, ge=10, le=100)
    maxRam: int = Field(90, ge=10, le=100)
    anomalyDetection: bool = True
    anomalySensitivity: float = Field(3.0, ge=2, le=6)
    telegramChat: str | None = Field(None, max_length=64, pattern=r"^(-?\d{3,20}|@[A-Za-z0-9_]{4,60})$")
    alertEmail: str | None = Field(None, max_length=120, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


class ConfigOut(ConfigIn):
    pass


class MetricOut(BaseModel):
    timestamp: datetime
    label: str
    responseTimeMs: int
    errorCount: int
    activeConnections: int
    available: bool
    anomaly: bool = False
    errorAnomaly: bool = False


class AuthOptions(BaseModel):
    registration: bool
    demoLogins: bool


class ChannelStatus(BaseModel):
    telegram: bool
    email: bool
    telegramChat: str | None = None
    alertEmail: str | None = None


class NotifyResult(BaseModel):
    channel: str
    status: str
    error: str | None = None
    recipient: str | None = None


class SystemIn(BaseModel):
    cpuPercent: float | None = Field(None, ge=0, le=100)
    ramPercent: float | None = Field(None, ge=0, le=100)


class SystemOut(BaseModel):
    timestamp: datetime
    label: str
    cpu: float
    ram: float
    cpuAnomaly: bool = False
    ramAnomaly: bool = False


class MetricIn(BaseModel):
    ts: datetime | None = None
    responseTimeMs: float | None = None
    requestsTotal: int = 0
    error4xx: int = 0
    error5xx: int = 0
    activeConnections: int | None = None
    cpuPercent: float | None = None
    ramPercent: float | None = None
    available: bool = True


class ReportOut(BaseModel):
    id: int
    serverId: str
    createdAt: datetime
    periodHours: int
    uptime: float
    mtbf: float | None
    mttr: float | None
    incidents: int
    errorRate: float | None
    avgLatency: int
    p95Latency: int
    slaCompliant: bool


class IncidentOut(BaseModel):
    id: int
    serverId: str
    start: str
    end: str | None
    duration: str
    cause: str | None
    severity: str


class AlertOut(BaseModel):
    id: int
    serverId: str
    severity: str
    message: str
    channel: str
    time: str
    sent: bool
    status: str = "queued"
    error: str | None = None


class LogIngestOut(BaseModel):
    parsedLines: int
    skippedLines: int
    metric: MetricOut
    alertsCreated: int


class RegisterIn(BaseModel):
    email: str = Field(min_length=5, max_length=120, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
    fullName: str = Field(min_length=2, max_length=120)
    password: str = Field(min_length=6, max_length=72)

    @field_validator("password")
    @classmethod
    def password_fits_bcrypt(cls, v: str) -> str:
        if len(v.encode()) > 72:
            raise ValueError("Пароль задовгий (максимум 72 байти — приблизно 36 літер кирилицею)")
        return v


class LoginIn(BaseModel):
    email: str
    password: str


class UserOut(BaseModel):
    id: int
    email: str
    fullName: str
    role: str
    avatar: str | None = None


def _bcrypt_limit(v: str) -> str:
    if len(v.encode()) > 72:
        raise ValueError("Пароль задовгий (максимум 72 байти — приблизно 36 літер кирилицею)")
    return v


class ProfileIn(BaseModel):
    fullName: str = Field(min_length=2, max_length=120)

    @field_validator("fullName")
    @classmethod
    def not_blank(cls, v: str) -> str:
        v = " ".join(v.split())
        if len(v) < 2:
            raise ValueError("Ім'я має містити щонайменше 2 символи")
        return v


class PasswordIn(BaseModel):
    current: str = Field(min_length=1, max_length=200)
    new: str = Field(min_length=6, max_length=200)

    @field_validator("new")
    @classmethod
    def fits_bcrypt(cls, v: str) -> str:
        return _bcrypt_limit(v)


class TelegramStatus(BaseModel):
    configured: bool
    linked: bool
    bot: str | None = None


class TelegramLink(BaseModel):
    bot: str
    url: str
    expiresAt: datetime


class TokenOut(BaseModel):
    token: str
    user: UserOut


Environment = Literal["prod", "stage", "dev"]


class ServerCreate(BaseModel):
    name: str = Field(min_length=2, max_length=100)
    url: str | None = Field(None, max_length=255, description="http(s)://адреса для health-check")
    type: Literal["Nginx", "Apache", "IIS", "Other"] = "Nginx"
    checkInterval: int = Field(60, ge=10, le=3600)
    environment: Environment = "prod"
    tags: list[str] = Field(default_factory=list, max_length=10)
    advanced: ConfigIn | None = None


class ServerPatch(BaseModel):
    name: str | None = Field(None, min_length=2, max_length=100)
    environment: Environment | None = None
    tags: list[str] | None = Field(None, max_length=10)


class TestIn(BaseModel):
    url: str = Field(min_length=3, max_length=255)
    expectedCodes: str = Field("200-399", pattern=CODES_RE, max_length=50)
    keyword: str | None = Field(None, max_length=100)
    timeout: int = Field(10, ge=1, le=60)


class TestOut(BaseModel):
    ok: bool
    url: str
    statusCode: int | None = None
    latencyMs: float | None = None
    serverHeader: str | None = None
    detectedType: str = "Other"
    suggestedName: str
    sslExpiresAt: datetime | None = None
    sslDaysLeft: int | None = None
    error: str | None = None


class ConnectionOut(BaseModel):
    serverId: str
    name: str
    type: str
    url: str | None
    apiKey: str
    logsEndpoint: str
    healthCheck: bool
    agentStatus: str = "none"
    agentLastSeen: datetime | None = None


class LogEntryOut(BaseModel):
    id: int
    ts: datetime
    ip: str | None
    method: str | None
    path: str | None
    status: int
    bytes: int | None
    responseTimeMs: float | None
    userAgent: str | None
    raw: str


class LogPage(BaseModel):
    items: list[LogEntryOut]
    total: int
    page: int
    pages: int
    pageSize: int
