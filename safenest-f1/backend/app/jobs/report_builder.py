"""ReportBuilder (Fig. 7): CSV and PDF files of paper 3.8.5.

CSV: one row per alert, columns time, houseId, room, type, severity, status, acknowledgedBy, resolvedAt;
header line, comma separator, quoted text.
PDF: title page with house and period, summary numbers, pie chart by type, bar chart by day, alert table.
Files go to reports/{userId}/{jobId}.{ext}.
"""
import csv
import io
from collections import Counter

from reportlab.graphics.charts.barcharts import VerticalBarChart
from reportlab.graphics.charts.piecharts import Pie
from reportlab.graphics.shapes import Drawing, String
from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from app.infra.storage import storage

CSV_COLUMNS = ["time", "houseId", "room", "type", "severity", "status", "acknowledgedBy", "resolvedAt"]
SEV_COLOR = {"emergency": "#d1242f", "security": "#bf8700", "safety": "#bf8700", "info": "#6e7781"}


class ReportBuilder:
    def csv(self, alerts: list[dict], room_names: dict) -> bytes:
        buf = io.StringIO()
        w = csv.writer(buf, quoting=csv.QUOTE_NONNUMERIC)
        w.writerow(CSV_COLUMNS)
        for a in alerts:
            w.writerow([a["time"], a["houseId"], room_names.get(a["roomId"], a["roomId"]), a["type"], a["severity"],
                        a["status"], a.get("acknowledgedBy") or "", a.get("resolvedAt") or ""])
        return buf.getvalue().encode()

    def pdf(self, alerts: list[dict], room_names: dict, title: str, period: str) -> bytes:
        buf = io.BytesIO()
        doc = SimpleDocTemplate(buf, pagesize=letter, title=title)
        st = getSampleStyleSheet()
        story = [Spacer(1, 120), Paragraph("SafeNest report", st["Title"]), Paragraph(title, st["Heading2"]),
                 Paragraph(period, st["Normal"]), Spacer(1, 24)]
        sev = Counter(a["severity"] for a in alerts)
        status = Counter(a["status"] for a in alerts)
        summary = [["Alerts", str(len(alerts))]] + [[f"  {k}", str(sev.get(k, 0))] for k in ("emergency", "security", "safety", "info")] \
            + [["Resolved", str(status.get("resolved", 0))], ["False alarms", str(status.get("false_alarm", 0))]]
        t = Table(summary, colWidths=[200, 80])
        t.setStyle(TableStyle([("FONT", (0, 0), (-1, -1), "Helvetica", 11), ("LINEBELOW", (0, 0), (-1, -1), 0.25, colors.lightgrey)]))
        story += [t, PageBreak()]
        by_type = Counter(a["type"] for a in alerts).most_common(8)
        d = Drawing(460, 220)
        d.add(String(0, 205, "Alerts by type", fontSize=12))
        if by_type:
            p = Pie()
            p.x, p.y, p.width, p.height = 20, 10, 180, 180
            p.data = [v for _, v in by_type]
            p.labels = [f"{k} ({v})" for k, v in by_type]
            p.sideLabels = True
            story.append(d)
            d.add(p)
        by_day = sorted(Counter(a["time"][:10] for a in alerts).items())
        d2 = Drawing(460, 220)
        d2.add(String(0, 205, "Alerts by day", fontSize=12))
        if by_day:
            b = VerticalBarChart()
            b.x, b.y, b.width, b.height = 30, 30, 400, 160
            b.data = [[v for _, v in by_day]]
            b.categoryAxis.categoryNames = [k[5:] for k, _ in by_day]
            b.categoryAxis.labels.fontSize = 6
            b.bars[0].fillColor = colors.HexColor("#0070f3")
            d2.add(b)
        story += [Spacer(1, 12), d2, PageBreak(), Paragraph("Alerts", st["Heading2"])]
        rows = [["Time (UTC)", "Room", "Type", "Severity", "Status"]] + [
            [a["time"].replace("T", " ")[:16], room_names.get(a["roomId"], a["roomId"]), a["type"], a["severity"], a["status"]]
            for a in alerts[:400]]
        t2 = Table(rows, repeatRows=1)
        t2.setStyle(TableStyle([("FONT", (0, 0), (-1, -1), "Helvetica", 8), ("FONT", (0, 0), (-1, 0), "Helvetica-Bold", 8),
                                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#f2f4f7")),
                                ("LINEBELOW", (0, 0), (-1, -1), 0.25, colors.lightgrey)]))
        story.append(t2)
        doc.build(story)
        return buf.getvalue()

    def upload(self, key: str, data: bytes, fmt: str):
        storage().put(key, data, "text/csv" if fmt == "csv" else "application/pdf")


report_builder = ReportBuilder()
