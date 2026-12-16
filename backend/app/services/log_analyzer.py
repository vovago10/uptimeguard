import re
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime, timezone


@dataclass
class ParsedLine:
    ts: datetime | None
    client_ip: str | None
    method: str | None
    path: str | None
    status: int
    bytes_sent: int | None
    response_time_ms: float | None
    user_agent: str | None
    raw: str


@dataclass
class LogStats:
    lines: list[ParsedLine] = field(default_factory=list)
    skipped: int = 0

    @property
    def requests(self) -> int:
        return len(self.lines)

    @property
    def error_4xx(self) -> int:
        return sum(1 for p in self.lines if 400 <= p.status < 500)

    @property
    def error_5xx(self) -> int:
        return sum(1 for p in self.lines if p.status >= 500)

    @property
    def avg_latency_ms(self) -> float | None:
        vals = [p.response_time_ms for p in self.lines if p.response_time_ms is not None]
        return round(sum(vals) / len(vals), 2) if vals else None


def _local(dt: datetime) -> datetime:
    return dt.astimezone().replace(tzinfo=None) if dt.tzinfo else dt


class LogAnalyzer(ABC):
    @abstractmethod
    def parse_line(self, line: str) -> ParsedLine | None:
        pass

    def analyze(self, text: str) -> LogStats:
        stats = LogStats()
        for line in text.splitlines():
            if not line.strip():
                continue
            parsed = self.parse_line(line.rstrip("\r\n"))
            if parsed is None:
                if not line.startswith("#"):
                    stats.skipped += 1
                continue
            stats.lines.append(parsed)
        return stats


class AccessLogAnalyzer(LogAnalyzer):
    PATTERN = re.compile(
        r'^(?P<ip>\S+) \S+ \S+ \[(?P<ts>[^\]]+)\] "(?P<req>[^"]*)" (?P<code>\d{3}) (?P<bytes>\S+)'
        r'(?: "(?P<ref>[^"]*)" "(?P<ua>[^"]*)")?(?: (?P<rt>\d+(?:\.\d+)?))?'
    )

    def parse_line(self, line: str) -> ParsedLine | None:
        m = self.PATTERN.match(line.strip())
        if not m:
            return None
        req = m.group("req").split()
        try:
            ts = _local(datetime.strptime(m.group("ts"), "%d/%b/%Y:%H:%M:%S %z"))
        except ValueError:
            ts = None
        rt = m.group("rt")
        rt_ms = None if rt is None else (float(rt) * 1000 if "." in rt else float(rt))
        b = m.group("bytes")
        return ParsedLine(ts=ts, client_ip=m.group("ip"), method=req[0] if req else None,
                          path=req[1] if len(req) > 1 else None, status=int(m.group("code")),
                          bytes_sent=int(b) if b.isdigit() else None, response_time_ms=rt_ms,
                          user_agent=m.group("ua"), raw=line[:1000])


class IISLogAnalyzer(LogAnalyzer):
    DEFAULT_FIELDS = ("date time s-ip cs-method cs-uri-stem cs-uri-query s-port cs-username c-ip "
                      "cs(User-Agent) cs(Referer) sc-status sc-substatus sc-win32-status time-taken").split()

    def __init__(self):
        self.fields = list(self.DEFAULT_FIELDS)

    def parse_line(self, line: str) -> ParsedLine | None:
        if line.startswith("#Fields:"):
            self.fields = line[len("#Fields:"):].split()
            return None
        if line.startswith("#"):
            return None
        parts = line.split()
        if len(parts) != len(self.fields):
            return None
        f = dict(zip(self.fields, parts))
        try:
            status = int(f["sc-status"])
            ts = _local(datetime.strptime(f"{f['date']} {f['time']}", "%Y-%m-%d %H:%M:%S").replace(tzinfo=timezone.utc))
        except (KeyError, ValueError):
            return None
        val = lambda k: None if f.get(k) in (None, "-") else f[k]  # noqa: E731
        taken, sent = val("time-taken"), val("sc-bytes")
        ua = val("cs(User-Agent)")
        return ParsedLine(ts=ts, client_ip=val("c-ip"), method=val("cs-method"), path=val("cs-uri-stem"),
                          status=status, bytes_sent=int(sent) if sent and sent.isdigit() else None,
                          response_time_ms=float(taken) if taken else None,
                          user_agent=ua.replace("+", " ") if ua else None, raw=line[:1000])


def analyze_any(text: str) -> LogStats:
    first = next((ln for ln in text.splitlines() if ln.strip() and not ln.startswith("#Software")), "")
    if "#Fields:" in text or re.match(r"^\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2} ", first):
        return IISLogAnalyzer().analyze(text)
    return AccessLogAnalyzer().analyze(text)
