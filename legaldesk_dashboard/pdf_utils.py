"""Create the downloadable one-page PDF report in memory."""

from __future__ import annotations

import html
import re
from io import BytesIO

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.platypus import (
    Flowable,
    KeepTogether,
    PageBreak,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
)


class HorizontalBarChart(Flowable):
    """Small vector bar chart that remains sharp in the downloaded PDF."""

    def __init__(
        self,
        labels: list[str],
        values: list[float],
        value_format: str = "number",
        width: float = 470,
    ) -> None:
        super().__init__()
        self.labels = [str(label) for label in labels]
        self.values = [float(value) for value in values]
        self.value_format = value_format
        self.width = width
        self.height = max(92, 24 + 20 * len(self.labels))

    def _formatted_value(self, value: float) -> str:
        if self.value_format == "percent":
            return f"{value:.1%}"
        if self.value_format == "amount":
            return f"{value:,.2f}"
        return f"{value:,.0f}"

    def draw(self) -> None:
        canvas = self.canv
        label_width = 175
        bar_start = 184
        value_width = 58
        bar_width = max(100, self.width - bar_start - value_width)
        maximum = max(self.values, default=0) or 1
        canvas.setStrokeColor(colors.HexColor("#DCE3EA"))
        canvas.setFillColor(colors.HexColor("#EFF4F7"))
        canvas.roundRect(bar_start, 7, bar_width, self.height - 13, 3, fill=1, stroke=0)

        for index, (label, value) in enumerate(zip(self.labels, self.values)):
            y = self.height - 23 - index * 20
            font_size = 7.6
            while font_size > 5.8 and stringWidth(label, "Helvetica", font_size) > label_width - 7:
                font_size -= 0.2
            canvas.setFont("Helvetica", font_size)
            canvas.setFillColor(colors.HexColor("#26374A"))
            canvas.drawRightString(label_width, y, label)

            actual_width = max(1.5, bar_width * max(value, 0) / maximum)
            canvas.setFillColor(colors.HexColor("#0F8B8D"))
            canvas.roundRect(bar_start, y - 3, actual_width, 10, 2, fill=1, stroke=0)
            canvas.setFont("Helvetica-Bold", 7.2)
            canvas.setFillColor(colors.HexColor("#26374A"))
            canvas.drawString(
                bar_start + bar_width + 6,
                y,
                self._formatted_value(value),
            )


def _safe_pdf_text(text: str) -> str:
    """Convert the small Markdown subset used by the report to ReportLab markup."""
    clean = (
        text.replace("×", "x")
        .replace("–", "-")
        .replace("—", "-")
        .replace("’", "'")
    )
    escaped = html.escape(clean)
    escaped = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", escaped)
    escaped = re.sub(r"`(.+?)`", r"<font name='Courier'>\1</font>", escaped)
    return escaped


def build_pdf_report(
    report_markdown: str,
    charts: list[dict[str, object]] | None = None,
) -> bytes:
    """Return a polished PDF containing the generated one-page summary."""
    output = BytesIO()
    document = SimpleDocTemplate(
        output,
        pagesize=A4,
        rightMargin=18 * mm,
        leftMargin=18 * mm,
        topMargin=16 * mm,
        bottomMargin=16 * mm,
        title="Legal Desk Customer Insights",
        author="Legal Desk Customer Insights Dashboard",
    )
    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        "ReportTitle",
        parent=styles["Title"],
        fontName="Helvetica-Bold",
        fontSize=19,
        leading=23,
        textColor=colors.HexColor("#132238"),
        alignment=TA_CENTER,
        spaceAfter=9,
    )
    heading_style = ParagraphStyle(
        "ReportHeading",
        parent=styles["Heading2"],
        fontName="Helvetica-Bold",
        fontSize=11.5,
        leading=14,
        textColor=colors.HexColor("#0F6F71"),
        spaceBefore=6,
        spaceAfter=3,
    )
    body_style = ParagraphStyle(
        "ReportBody",
        parent=styles["BodyText"],
        fontName="Helvetica",
        fontSize=8.7,
        leading=11.2,
        textColor=colors.HexColor("#26374A"),
        spaceAfter=3,
    )
    bullet_style = ParagraphStyle(
        "ReportBullet",
        parent=body_style,
        leftIndent=12,
        firstLineIndent=-8,
        bulletIndent=0,
        spaceAfter=2,
    )

    story = []
    for raw_line in report_markdown.splitlines():
        line = raw_line.strip()
        if not line:
            story.append(Spacer(1, 2))
        elif line.startswith("# "):
            story.append(Paragraph(_safe_pdf_text(line[2:]), title_style))
        elif line.startswith("## "):
            story.append(Paragraph(_safe_pdf_text(line[3:]), heading_style))
        elif re.match(r"^\d+\.\s", line):
            story.append(
                Paragraph(
                    _safe_pdf_text(re.sub(r"^\d+\.\s*", "", line)),
                    bullet_style,
                    bulletText=re.match(r"^(\d+)\.", line).group(1) + ".",
                )
            )
        elif line.startswith("- "):
            story.append(
                Paragraph(_safe_pdf_text(line[2:]), bullet_style, bulletText="-")
            )
        else:
            story.append(Paragraph(_safe_pdf_text(line.rstrip("  ")), body_style))

    if charts:
        story.append(PageBreak())
        story.append(Paragraph("Selected charts", title_style))
        for chart in charts:
            labels = list(chart.get("labels", []))
            values = list(chart.get("values", []))
            if not labels or not values:
                continue
            chart_elements = [
                Paragraph(_safe_pdf_text(str(chart["title"])), heading_style),
            ]
            subtitle = str(chart.get("subtitle", "")).strip()
            if subtitle:
                chart_elements.append(Paragraph(_safe_pdf_text(subtitle), body_style))
            chart_elements.extend(
                [
                    Spacer(1, 3),
                    HorizontalBarChart(
                        labels,
                        values,
                        value_format=str(chart.get("format", "number")),
                    ),
                    Spacer(1, 8),
                ]
            )
            story.append(KeepTogether(chart_elements))

    def add_footer(canvas, doc):
        canvas.saveState()
        canvas.setStrokeColor(colors.HexColor("#DCE3EA"))
        canvas.line(18 * mm, 12 * mm, A4[0] - 18 * mm, 12 * mm)
        canvas.setFont("Helvetica", 7)
        canvas.setFillColor(colors.HexColor("#68788A"))
        canvas.drawString(18 * mm, 8 * mm, "Generated from the Legal Desk test-data dashboard")
        canvas.drawRightString(A4[0] - 18 * mm, 8 * mm, f"Page {doc.page}")
        canvas.restoreState()

    document.build(story, onFirstPage=add_footer, onLaterPages=add_footer)
    return output.getvalue()
