import io
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path

from reportlab.graphics.charts.lineplots import LinePlot
from reportlab.graphics.shapes import Drawing, Line, String
from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import MetricPoint, MlForecast, MlScore, Server, ServerConfig
from app.services import mappers
from app.services.reliability_controller import ReliabilityController

PERIODS = {1: "1 година", 24: "24 години", 168: "7 днів", 720: "30 днів"}
BLUE, INK, GREY, RED, AMBER = (colors.HexColor(c) for c in ("#1E88E5", "#111111", "#6B7280", "#D50032", "#B7791F"))
FONT_DIRS = [Path("/usr/share/fonts/truetype/dejavu"), Path("C:/Windows/Fonts")]
FONT_FILES = [("DejaVuSans.ttf", "DejaVuSans-Bold.ttf"), ("arial.ttf", "arialbd.ttf")]
_font: tuple[str, str] | None = None


def fonts() -> tuple[str, str]:
    global _font
    if _font:
        return _font
    for d in FONT_DIRS:
        for regular, bold in FONT_FILES:
            if (d / regular).exists() and (d / bold).exists():
                pdfmetrics.registerFont(TTFont("UG", str(d / regular)))
                pdfmetrics.registerFont(TTFont("UG-Bold", str(d / bold)))
                _font = ("UG", "UG-Bold")
                return _font
    raise RuntimeError("Не знайдено шрифт з кирилицею (DejaVu Sans або Arial) — встановіть fonts-dejavu-core")


@dataclass
class PdfReport:
    data: bytes
    filename: str
    caption: str


def num(v: float | None, d: int = 1) -> str:
    if v is None:
        return "—"
    return f"{v:,.{d}f}".replace(",", " ").replace(".", ",")


def period_name(hours: int) -> str:
    return PERIODS.get(hours, f"{hours} год")


def _latency_chart(points: list[MetricPoint], start: datetime, end: datetime, threshold: float | None,
                   font: str) -> Drawing | None:
    pts = [(p.ts, p.response_time_ms) for p in points if p.is_available and p.response_time_ms is not None]
    if len(pts) < 2:
        return None
    span = (end - start).total_seconds()
    buckets: dict[int, list[float]] = {}
    for ts, v in pts:
        buckets.setdefault(int((ts - start).total_seconds() / span * 120), []).append(v)
    series = [(k / 120 * span / 60, sum(v) / len(v)) for k, v in sorted(buckets.items())]
    w, h = 170 * mm, 52 * mm
    d = Drawing(w, h)
    lp = LinePlot()
    lp.x, lp.y, lp.width, lp.height = 14 * mm, 9 * mm, w - 18 * mm, h - 15 * mm
    lp.data = [series]
    lp.lines[0].strokeColor = BLUE
    lp.lines[0].strokeWidth = 1.4
    ymax = max(v for _, v in series)
    if threshold:
        ymax = max(ymax, threshold)
    lp.yValueAxis.valueMin, lp.yValueAxis.valueMax = 0, ymax * 1.15 or 1
    lp.xValueAxis.valueMin, lp.xValueAxis.valueMax = 0, span / 60
    for ax in (lp.xValueAxis, lp.yValueAxis):
        ax.labels.fontName, ax.labels.fontSize, ax.strokeColor = font, 7, GREY
    lp.yValueAxis.labelTextFormat = lambda v: f"{v:.0f}"
    step = span / 60 / 4
    lp.xValueAxis.valueSteps = [step * i for i in range(5)]
    fmt = "%H:%M" if span <= 86400 else "%d.%m"
    lp.xValueAxis.labelTextFormat = lambda m: (start + timedelta(minutes=m)).strftime(fmt)
    d.add(lp)
    if threshold:
        y = lp.y + threshold / lp.yValueAxis.valueMax * lp.height
        d.add(Line(lp.x, y, lp.x + lp.width, y, strokeColor=AMBER, strokeDashArray=[3, 2], strokeWidth=0.8))
        d.add(String(lp.x + lp.width - 2, y + 2, f"поріг {threshold:.0f} мс", fontName=font, fontSize=7,
                     fillColor=AMBER, textAnchor="end"))
    d.add(String(lp.x, h - 4, "мс", fontName=font, fontSize=7, fillColor=GREY))
    return d


def build(db: Session, server: Server, hours: int, user_id: int | None = None, now: datetime | None = None) -> PdfReport:
    regular, bold = fonts()
    now = now or datetime.now()
    start = now - timedelta(hours=hours)
    ctl = ReliabilityController(db)
    report = ctl.generate_report(server.id, hours, user_id)
    out = mappers.report_out(db, report)
    cfg = db.get(ServerConfig, server.id)
    sla = cfg.sla_target if cfg else 99.9
    incidents = ctl.incidents_in_period(server.id, start, now)
    points = db.scalars(select(MetricPoint).where(MetricPoint.server_id == server.id, MetricPoint.ts >= start,
                                                  MetricPoint.kind != "system").order_by(MetricPoint.ts)).all()
    ml = db.scalars(select(MlScore).where(MlScore.server_id == server.id).order_by(MlScore.ts.desc()).limit(1)).first()
    fc = db.scalars(select(MlForecast).where(MlForecast.server_id == server.id, MlForecast.metric == "latency")
                    .order_by(MlForecast.created_at.desc()).limit(1)).first()

    st = {n: ParagraphStyle(n, fontName=f, fontSize=s, leading=s * 1.35, textColor=c, alignment=TA_LEFT, spaceAfter=a)
          for n, f, s, c, a in [("h1", bold, 17, INK, 2), ("h2", bold, 11.5, INK, 4), ("p", regular, 9.5, INK, 3),
                                ("muted", regular, 8.5, GREY, 2), ("cell", regular, 8.5, INK, 0),
                                ("cellb", bold, 8.5, INK, 0)]}
    flow = [
        Paragraph("Uptime<font color='#1E88E5'>Guard</font> · звіт надійності", st["h1"]),
        Paragraph(f"Сервер <b>{server.id}</b> — {server.name} ({server.server_type}, {server.environment})", st["p"]),
        Paragraph(f"Період: {period_name(hours)} ({start:%d.%m.%Y %H:%M} — {now:%d.%m.%Y %H:%M}) · "
                  f"сформовано {now:%d.%m.%Y о %H:%M} · звіт № {report.id}", st["muted"]),
        Spacer(1, 4 * mm),
    ]
    ok = out.slaCompliant
    kpi = [["Uptime", "MTBF", "MTTR", "Інцидентів", "Error rate", "Latency сер. / p95"],
           [f"{num(out.uptime, 3)} %", f"{num(out.mtbf)} год", f"{num(out.mttr)} хв" if out.mttr is not None else "—",
            str(len(incidents)), f"{num(out.errorRate, 2)} %", f"{out.avgLatency} / {out.p95Latency} мс"]]
    t = Table(kpi, colWidths=[28.3 * mm] * 6)
    t.setStyle(TableStyle([
        ("FONT", (0, 0), (-1, 0), regular, 7.5), ("TEXTCOLOR", (0, 0), (-1, 0), GREY),
        ("FONT", (0, 1), (-1, 1), bold, 11), ("TEXTCOLOR", (0, 1), (-1, 1), INK),
        ("BOX", (0, 0), (-1, -1), 0.6, colors.HexColor("#D9DEE5")), ("LINEAFTER", (0, 0), (-2, -1), 0.4, colors.HexColor("#E5E9EF")),
        ("TOPPADDING", (0, 0), (-1, -1), 4), ("BOTTOMPADDING", (0, 1), (-1, 1), 6),
    ]))
    flow += [t, Spacer(1, 3 * mm)]
    color = "#1E88E5" if ok else "#D50032"
    flow.append(Paragraph(f"Відповідність SLA {num(sla, 2)} %: <font color='{color}'><b>"
                          f"{'виконано' if ok else 'НЕ виконано'}</b></font>", st["p"]))

    threshold = cfg.max_latency_ms if cfg and cfg.max_latency_ms else None
    chart = _latency_chart(points, start, now, threshold, regular)
    flow += [Spacer(1, 3 * mm), Paragraph("Час відгуку (latency)", st["h2"])]
    flow.append(chart if chart else Paragraph("За цей період метрик немає.", st["muted"]))

    flow += [Spacer(1, 3 * mm), Paragraph("Інциденти", st["h2"])]
    if incidents:
        rows = [[Paragraph(x, st["cellb"]) for x in ("Початок", "Кінець", "Тривалість", "Рівень", "Причина")]]
        for i in sorted(incidents, key=lambda i: i.started_at, reverse=True)[:25]:
            io_ = mappers.incident_out(i)
            sev = f"<font color='{'#D50032' if i.severity == 'CRITICAL' else '#B7791F'}'>{i.severity}</font>"
            end = f"{i.ended_at:%d.%m %H:%M}" if i.ended_at else "триває"
            rows.append([Paragraph(f"{i.started_at:%d.%m %H:%M}", st["cell"]), Paragraph(end, st["cell"]),
                         Paragraph(io_.duration, st["cell"]), Paragraph(sev, st["cell"]),
                         Paragraph(i.cause or "—", st["cell"])])
        it = Table(rows, colWidths=[24 * mm, 24 * mm, 26 * mm, 21 * mm, 79 * mm], repeatRows=1)
        it.setStyle(TableStyle([("LINEBELOW", (0, 0), (-1, -1), 0.3, colors.HexColor("#E5E9EF")),
                                ("VALIGN", (0, 0), (-1, -1), "TOP")]))
        flow.append(it)
        if len(incidents) > 25:
            flow.append(Paragraph(f"…і ще {len(incidents) - 25} (повний список — на сайті)", st["muted"]))
    else:
        flow.append(Paragraph("Інцидентів за період не було.", st["p"]))

    flow += [Spacer(1, 3 * mm), Paragraph("ML-аналіз", st["h2"])]
    if ml:
        state = "<font color='#B7791F'><b>незвично</b></font>" if ml.is_anomaly else "<b>норма</b>"
        flow.append(Paragraph(f"Isolation Forest ({ml.ts:%H:%M}): оцінка {num(ml.score, 2)} з 1 при порозі "
                              f"{num(ml.threshold, 2)} — {state}" + (f". {ml.details}" if ml.is_anomaly and ml.details else ""), st["p"]))
    else:
        flow.append(Paragraph("Модель Isolation Forest ще навчається (потрібно щонайменше 2 години метрик).", st["muted"]))
    if fc and fc.r2 < 0.6:
        flow.append(Paragraph(f"Прогноз latency ({fc.created_at:%H:%M}): зараз {num(fc.current, 0)} мс; стійкого тренду немає "
                              f"(R² = {num(fc.r2, 2)} &lt; 0,6), тож загрози перевищення порогу не виявлено.", st["p"]))
    elif fc:
        tail = (f"поріг {num(fc.threshold, 0)} мс буде перевищено приблизно через {fc.eta_min} хв" if fc.eta_min
                else "перевищення порогу протягом години не очікується")
        flow.append(Paragraph(f"Прогноз latency ({fc.created_at:%H:%M}): зараз {num(fc.current, 0)} мс, через 60 хв ≈ "
                              f"{num(fc.p60, 0)} мс (R² = {num(fc.r2, 2)}) — {tail}.", st["p"]))

    flow += [Spacer(1, 6 * mm), Paragraph("Звіт сформовано автоматично системою UptimeGuard за командою /report у Telegram. "
                                          "Uptime = (період − час простою) / період; MTBF — середній час між збоями; "
                                          "MTTR — середній час відновлення.", st["muted"])]

    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm, topMargin=16 * mm,
                            bottomMargin=16 * mm, title=f"Звіт надійності {server.id}", author="UptimeGuard")
    doc.build(flow)
    name = f"UptimeGuard_{server.id}_{now:%Y-%m-%d_%H-%M}.pdf"
    caption = (f"Звіт надійності {server.id} ({server.name}) за {period_name(hours)}, {now:%d.%m.%Y %H:%M}\n"
               f"Uptime {num(out.uptime, 3)} % · MTTR {num(out.mttr)} хв · інцидентів {len(incidents)} · "
               f"SLA {'виконано' if ok else 'НЕ виконано'}")
    return PdfReport(buf.getvalue(), name, caption)
