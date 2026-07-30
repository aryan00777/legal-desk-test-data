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
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer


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


def build_pdf_report(report_markdown: str) -> bytes:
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
