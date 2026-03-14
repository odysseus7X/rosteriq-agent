"""
ReportPDFExporter — converts a Pipeline Health Report into a styled PDF.

Uses reportlab Platypus (flowable layout engine) so content reflows across
pages automatically.  Charts are embedded as PNG images exported from Plotly.

Usage (called from ReportTool.generate_pdf):
    from tools.report_pdf_exporter import ReportPDFExporter
    path = ReportPDFExporter().export(sections_dict, output_path)
"""

import os
import io
import re
import tempfile
from datetime import datetime
from typing import Optional

from reportlab.lib.pagesizes import letter
from reportlab.lib.units import inch
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.enums import TA_LEFT, TA_CENTER
from reportlab.lib import colors
from reportlab.platypus import (
    SimpleDocTemplate,
    Paragraph,
    Spacer,
    Table,
    TableStyle,
    HRFlowable,
    PageBreak,
    Image as RLImage,
    KeepTogether,
)
from reportlab.platypus.flowables import Flowable

from utils.logging import setup_logging

logger = setup_logging("report_pdf_exporter")

# Brand colors
COLOR_PRIMARY   = colors.HexColor("#1A3C5E")   # deep navy
COLOR_ACCENT    = colors.HexColor("#E8572A")   # warning orange
COLOR_GREEN     = colors.HexColor("#2E7D32")
COLOR_YELLOW    = colors.HexColor("#F9A825")
COLOR_RED       = colors.HexColor("#C62828")
COLOR_LIGHT_BG  = colors.HexColor("#F5F7FA")
COLOR_BORDER    = colors.HexColor("#D0D7DE")
COLOR_TEXT      = colors.HexColor("#1A1A2E")


class ReportPDFExporter:

    def __init__(self):
        self.styles = self._build_styles()

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def export(
        self,
        report_data: dict,
        output_path: Optional[str] = None,
    ) -> str:
        """
        Build a PDF from a report_data dict produced by ReportTool.

        report_data keys expected:
            scope_label     str
            summary         dict   (metric → value pairs)
            flagged_ros     list   (list of dicts — one per flagged RO)
            bottlenecks     list   (list of dicts — one per stage)
            market_rows     list   (list of dicts — monthly market SCS data)
            recommendations list   (list of str)
            charts          list   (optional — list of plotly Figure objects)
            generated_at    str    (ISO timestamp)

        Returns the absolute path to the written PDF.
        """
        if output_path is None:
            ts = datetime.now().strftime("%Y%m%d_%H%M%S")
            output_path = os.path.join(
                tempfile.gettempdir(), f"rosteriq_report_{ts}.pdf"
            )

        logger.info(f"Building PDF report → {output_path}")

        doc = SimpleDocTemplate(
            output_path,
            pagesize=letter,
            leftMargin=0.75 * inch,
            rightMargin=0.75 * inch,
            topMargin=0.75 * inch,
            bottomMargin=0.75 * inch,
            title="RosterIQ Pipeline Health Report",
            author="RosterIQ Agent",
        )

        story = []
        story += self._build_cover(report_data)
        story += self._build_summary(report_data.get("summary", {}))
        story += self._build_flagged_ros(report_data.get("flagged_ros", []))
        story += self._build_bottlenecks(report_data.get("bottlenecks", []))
        story += self._build_market_context(report_data.get("market_rows", []))
        story += self._build_recommendations(report_data.get("recommendations", []))
        story += self._build_charts(report_data.get("charts", []))
        story += self._build_footer()

        doc.build(
            story,
            onFirstPage=self._header_footer,
            onLaterPages=self._header_footer,
        )

        logger.info(f"PDF written successfully: {output_path}")
        return output_path

    # ------------------------------------------------------------------
    # Cover / title block
    # ------------------------------------------------------------------

    def _build_cover(self, report_data: dict) -> list:
        scope   = report_data.get("scope_label", "Global")
        gen_at  = report_data.get("generated_at", datetime.now().strftime("%Y-%m-%d %H:%M"))
        story   = []

        story.append(Spacer(1, 0.3 * inch))
        story.append(Paragraph("🏥 RosterIQ", self.styles["BrandTag"]))
        story.append(Spacer(1, 0.1 * inch))
        story.append(Paragraph("Pipeline Health Report", self.styles["ReportTitle"]))
        story.append(Spacer(1, 0.15 * inch))
        story.append(Paragraph(f"Scope: {scope}", self.styles["Subtitle"]))
        story.append(Paragraph(f"Generated: {gen_at}", self.styles["Subtitle"]))
        story.append(Spacer(1, 0.2 * inch))
        story.append(HRFlowable(width="100%", thickness=2, color=COLOR_PRIMARY))
        story.append(Spacer(1, 0.3 * inch))
        return story

    # ------------------------------------------------------------------
    # Section 1 — Summary Statistics
    # ------------------------------------------------------------------

    def _build_summary(self, summary: dict) -> list:
        if not summary:
            return []

        story = [
            Paragraph("1. Summary Statistics", self.styles["SectionHeader"]),
            Spacer(1, 0.1 * inch),
        ]

        # Build a 2-column key-value table
        rows = [["Metric", "Value"]]
        for metric, value in summary.items():
            rows.append([
                Paragraph(str(metric), self.styles["TableCell"]),
                Paragraph(str(value),  self.styles["TableCellBold"]),
            ])

        t = Table(rows, colWidths=[3.5 * inch, 3.5 * inch])
        t.setStyle(self._kv_table_style())
        story.append(t)
        story.append(Spacer(1, 0.3 * inch))
        return story

    # ------------------------------------------------------------------
    # Section 2 — Flagged ROs
    # ------------------------------------------------------------------

    def _build_flagged_ros(self, flagged_ros: list) -> list:
        if not flagged_ros:
            story = [
                Paragraph("2. Flagged ROs (Stuck + Failed)", self.styles["SectionHeader"]),
                Spacer(1, 0.05 * inch),
                Paragraph("✅ No stuck or failed ROs in this scope.", self.styles["BodyText"]),
                Spacer(1, 0.3 * inch),
            ]
            return story

        story = [
            Paragraph("2. Flagged ROs (Stuck + Failed)", self.styles["SectionHeader"]),
            Spacer(1, 0.1 * inch),
        ]

        # Build header from first row keys
        headers = list(flagged_ros[0].keys())
        col_w   = 7.0 / len(headers) * inch

        rows = [[Paragraph(h, self.styles["TableHeader"]) for h in headers]]
        for ro in flagged_ros[:25]:          # cap at 25 rows in PDF
            row = []
            for h in headers:
                val = str(ro.get(h, ""))
                # Color-code IS_STUCK / IS_FAILED cells
                if h in ("IS_STUCK", "IS_FAILED") and val in ("True", "1", "true"):
                    row.append(Paragraph(val, self.styles["CellRed"]))
                else:
                    row.append(Paragraph(val, self.styles["TableCell"]))
            rows.append(row)

        t = Table(rows, colWidths=[col_w] * len(headers), repeatRows=1)
        t.setStyle(self._data_table_style())
        story.append(t)

        if len(flagged_ros) > 25:
            story.append(Paragraph(
                f"* Showing 25 of {len(flagged_ros)} flagged ROs.",
                self.styles["Caption"],
            ))

        story.append(Spacer(1, 0.3 * inch))
        return story

    # ------------------------------------------------------------------
    # Section 3 — Stage Bottlenecks
    # ------------------------------------------------------------------

    def _build_bottlenecks(self, bottlenecks: list) -> list:
        if not bottlenecks:
            return []

        story = [
            Paragraph("3. Stage Bottleneck Analysis", self.styles["SectionHeader"]),
            Spacer(1, 0.1 * inch),
        ]

        headers = ["Stage", "Actual (avg)", "Historical Avg", "Deviation x", "Status"]
        col_ws  = [2.0*inch, 1.3*inch, 1.3*inch, 1.1*inch, 1.3*inch]

        rows = [[Paragraph(h, self.styles["TableHeader"]) for h in headers]]
        for b in bottlenecks:
            status = b.get("Status", "")
            status_style = self.styles["CellRed"] if "BOTTLENECK" in status else self.styles["CellGreen"]
            rows.append([
                Paragraph(str(b.get("Stage", "")),          self.styles["TableCell"]),
                Paragraph(str(b.get("Actual (avg)", "")),   self.styles["TableCell"]),
                Paragraph(str(b.get("Historical avg", "")), self.styles["TableCell"]),
                Paragraph(str(b.get("Deviation x", "")),    self.styles["TableCellBold"]),
                Paragraph(status,                            status_style),
            ])

        t = Table(rows, colWidths=col_ws, repeatRows=1)
        t.setStyle(self._data_table_style())
        story.append(t)
        story.append(Spacer(1, 0.3 * inch))
        return story

    # ------------------------------------------------------------------
    # Section 4 — Market SCS% Context
    # ------------------------------------------------------------------

    def _build_market_context(self, market_rows: list) -> list:
        if not market_rows:
            return [
                Paragraph("4. Market SCS% Context", self.styles["SectionHeader"]),
                Spacer(1, 0.05 * inch),
                Paragraph("No market data available for this scope.", self.styles["BodyText"]),
                Spacer(1, 0.3 * inch),
            ]

        story = [
            Paragraph("4. Market SCS% Context", self.styles["SectionHeader"]),
            Spacer(1, 0.1 * inch),
        ]

        headers = list(market_rows[0].keys())
        col_w   = 7.0 / len(headers) * inch

        rows = [[Paragraph(h, self.styles["TableHeader"]) for h in headers]]
        for mr in market_rows:
            row = []
            for h in headers:
                val = mr.get(h, "")
                # Highlight SCS_PERCENT below target in red
                if h == "SCS_PERCENT":
                    try:
                        cell_style = self.styles["CellRed"] if float(val) < 95.0 else self.styles["TableCell"]
                    except (ValueError, TypeError):
                        cell_style = self.styles["TableCell"]
                    row.append(Paragraph(str(val), cell_style))
                else:
                    row.append(Paragraph(str(val), self.styles["TableCell"]))
            rows.append(row)

        t = Table(rows, colWidths=[col_w] * len(headers), repeatRows=1)
        t.setStyle(self._data_table_style())
        story.append(t)
        story.append(Paragraph(
            "Red SCS% values are below the 95% operational target.",
            self.styles["Caption"],
        ))
        story.append(Spacer(1, 0.3 * inch))
        return story

    # ------------------------------------------------------------------
    # Section 5 — Recommended Actions
    # ------------------------------------------------------------------

    def _build_recommendations(self, recommendations: list) -> list:
        if not recommendations:
            return []

        story = [
            Paragraph("5. Recommended Actions", self.styles["SectionHeader"]),
            Spacer(1, 0.1 * inch),
        ]

        for rec in recommendations:
            # Strip leading number + emoji prefix for clean PDF rendering
            clean = re.sub(r"^\d+\.\s*", "", rec).strip()
            # Pick bullet color based on severity emoji
            if "🔴" in clean or "RED" in clean.upper():
                style = self.styles["RecRed"]
            elif "🟡" in clean or "YELLOW" in clean.upper():
                style = self.styles["RecYellow"]
            else:
                style = self.styles["RecGreen"]

            # Remove emoji characters that reportlab can't render
            clean_no_emoji = re.sub(r"[^\x00-\x7F]+", "", clean).strip()
            story.append(KeepTogether([
                Paragraph(f"• {clean_no_emoji}", style),
                Spacer(1, 0.05 * inch),
            ]))

        story.append(Spacer(1, 0.3 * inch))
        return story

    # ------------------------------------------------------------------
    # Charts (embedded as PNG images)
    # ------------------------------------------------------------------

    def _build_charts(self, charts: list) -> list:
        if not charts:
            return []

        story = [
            Paragraph("Appendix: Pipeline Visualizations", self.styles["SectionHeader"]),
            Spacer(1, 0.1 * inch),
        ]

        for fig in charts:
            try:
                img_bytes = fig.to_image(format="png", width=900, height=450, scale=1.5)
                img_buf   = io.BytesIO(img_bytes)
                rl_img    = RLImage(img_buf, width=7.0 * inch, height=3.5 * inch)
                story.append(KeepTogether([rl_img, Spacer(1, 0.2 * inch)]))
            except Exception as e:
                logger.warning(f"Could not embed chart: {e}")
                story.append(Paragraph(
                    f"[Chart could not be embedded: {e}]",
                    self.styles["Caption"],
                ))

        return story

    # ------------------------------------------------------------------
    # Footer flowable
    # ------------------------------------------------------------------

    def _build_footer(self) -> list:
        return [
            HRFlowable(width="100%", thickness=1, color=COLOR_BORDER),
            Spacer(1, 0.1 * inch),
            Paragraph(
                "Generated by RosterIQ — Provider Roster Intelligence Agent. "
                "Cross-reference flagged markets with web search for regulatory context. "
                "Run triage_stuck_ros or market_health_report procedures for deeper drill-down.",
                self.styles["FooterText"],
            ),
        ]

    # ------------------------------------------------------------------
    # Page header / footer callback (called by reportlab per page)
    # ------------------------------------------------------------------

    def _header_footer(self, canvas, doc):
        canvas.saveState()

        # Top-right: report title
        canvas.setFont("Helvetica-Bold", 8)
        canvas.setFillColor(COLOR_PRIMARY)
        canvas.drawRightString(
            doc.pagesize[0] - 0.75 * inch,
            doc.pagesize[1] - 0.5 * inch,
            "RosterIQ Pipeline Health Report",
        )

        # Bottom-center: page number
        canvas.setFont("Helvetica", 8)
        canvas.setFillColor(colors.grey)
        canvas.drawCentredString(
            doc.pagesize[0] / 2,
            0.4 * inch,
            f"Page {doc.page}",
        )

        canvas.restoreState()

    # ------------------------------------------------------------------
    # Style definitions
    # ------------------------------------------------------------------

    def _build_styles(self) -> dict:
        base = getSampleStyleSheet()

        styles = {}

        styles["BrandTag"] = ParagraphStyle(
            "BrandTag",
            fontName="Helvetica-Bold",
            fontSize=10,
            textColor=COLOR_ACCENT,
            spaceAfter=2,
        )
        styles["ReportTitle"] = ParagraphStyle(
            "ReportTitle",
            fontName="Helvetica-Bold",
            fontSize=22,
            textColor=COLOR_PRIMARY,
            spaceAfter=6,
        )
        styles["Subtitle"] = ParagraphStyle(
            "Subtitle",
            fontName="Helvetica",
            fontSize=10,
            textColor=colors.HexColor("#555555"),
            spaceAfter=3,
        )
        styles["SectionHeader"] = ParagraphStyle(
            "SectionHeader",
            fontName="Helvetica-Bold",
            fontSize=13,
            textColor=COLOR_PRIMARY,
            spaceBefore=12,
            spaceAfter=6,
            borderPad=4,
        )
        styles["BodyText"] = ParagraphStyle(
            "BodyText",
            fontName="Helvetica",
            fontSize=9,
            textColor=COLOR_TEXT,
            spaceAfter=4,
            leading=13,
        )
        styles["TableHeader"] = ParagraphStyle(
            "TableHeader",
            fontName="Helvetica-Bold",
            fontSize=8,
            textColor=colors.white,
            alignment=TA_CENTER,
        )
        styles["TableCell"] = ParagraphStyle(
            "TableCell",
            fontName="Helvetica",
            fontSize=8,
            textColor=COLOR_TEXT,
            alignment=TA_LEFT,
        )
        styles["TableCellBold"] = ParagraphStyle(
            "TableCellBold",
            fontName="Helvetica-Bold",
            fontSize=8,
            textColor=COLOR_TEXT,
            alignment=TA_LEFT,
        )
        styles["CellRed"] = ParagraphStyle(
            "CellRed",
            fontName="Helvetica-Bold",
            fontSize=8,
            textColor=COLOR_RED,
            alignment=TA_LEFT,
        )
        styles["CellGreen"] = ParagraphStyle(
            "CellGreen",
            fontName="Helvetica-Bold",
            fontSize=8,
            textColor=COLOR_GREEN,
            alignment=TA_LEFT,
        )
        styles["RecRed"] = ParagraphStyle(
            "RecRed",
            fontName="Helvetica",
            fontSize=9,
            textColor=COLOR_RED,
            leftIndent=12,
            spaceAfter=3,
            leading=13,
        )
        styles["RecYellow"] = ParagraphStyle(
            "RecYellow",
            fontName="Helvetica",
            fontSize=9,
            textColor=COLOR_ACCENT,
            leftIndent=12,
            spaceAfter=3,
            leading=13,
        )
        styles["RecGreen"] = ParagraphStyle(
            "RecGreen",
            fontName="Helvetica",
            fontSize=9,
            textColor=COLOR_GREEN,
            leftIndent=12,
            spaceAfter=3,
            leading=13,
        )
        styles["Caption"] = ParagraphStyle(
            "Caption",
            fontName="Helvetica-Oblique",
            fontSize=7,
            textColor=colors.grey,
            spaceAfter=4,
        )
        styles["FooterText"] = ParagraphStyle(
            "FooterText",
            fontName="Helvetica-Oblique",
            fontSize=7,
            textColor=colors.grey,
            alignment=TA_CENTER,
        )

        return styles

    # ------------------------------------------------------------------
    # Table styles
    # ------------------------------------------------------------------

    def _kv_table_style(self):
        return TableStyle([
            ("BACKGROUND",    (0, 0), (-1, 0),  COLOR_PRIMARY),
            ("TEXTCOLOR",     (0, 0), (-1, 0),  colors.white),
            ("FONTNAME",      (0, 0), (-1, 0),  "Helvetica-Bold"),
            ("FONTSIZE",      (0, 0), (-1, -1), 8),
            ("BACKGROUND",    (0, 1), (-1, -1), COLOR_LIGHT_BG),
            ("ROWBACKGROUNDS",(0, 1), (-1, -1), [colors.white, COLOR_LIGHT_BG]),
            ("GRID",          (0, 0), (-1, -1), 0.4, COLOR_BORDER),
            ("VALIGN",        (0, 0), (-1, -1), "MIDDLE"),
            ("LEFTPADDING",   (0, 0), (-1, -1), 8),
            ("RIGHTPADDING",  (0, 0), (-1, -1), 8),
            ("TOPPADDING",    (0, 0), (-1, -1), 5),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
        ])

    def _data_table_style(self):
        return TableStyle([
            ("BACKGROUND",    (0, 0), (-1, 0),  COLOR_PRIMARY),
            ("TEXTCOLOR",     (0, 0), (-1, 0),  colors.white),
            ("FONTNAME",      (0, 0), (-1, 0),  "Helvetica-Bold"),
            ("FONTSIZE",      (0, 0), (-1, -1), 7),
            ("ROWBACKGROUNDS",(0, 1), (-1, -1), [colors.white, COLOR_LIGHT_BG]),
            ("GRID",          (0, 0), (-1, -1), 0.3, COLOR_BORDER),
            ("VALIGN",        (0, 0), (-1, -1), "MIDDLE"),
            ("LEFTPADDING",   (0, 0), (-1, -1), 5),
            ("RIGHTPADDING",  (0, 0), (-1, -1), 5),
            ("TOPPADDING",    (0, 0), (-1, -1), 4),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
            ("WORDWRAP",      (0, 0), (-1, -1), True),
        ])