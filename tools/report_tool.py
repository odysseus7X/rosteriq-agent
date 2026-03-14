"""
ReportTool — On-demand Pipeline Health Report generator.

Two output modes:
  generate()      → structured markdown string (for agent text response)
  generate_pdf()  → writes a styled PDF and returns the file path

Both modes share the same _build_report_data() extraction logic so the
content is always identical — only the rendering differs.
"""

import os
import pandas as pd
from datetime import datetime
from typing import Optional

from tools.query_tool import QueryTool
from tools.transforms import apply_transform
from utils.logging import setup_logging

logger = setup_logging("report_tool")

BOTTLENECK_THRESHOLD = 1.5
SCS_TARGET           = 95.0

# Default output directory for PDF reports
PDF_OUTPUT_DIR = os.path.join(os.getcwd(), "reports")


class ReportTool:

    def __init__(self, query_tool: QueryTool):
        self.query_tool = query_tool

    # ==================================================================
    # Public API
    # ==================================================================

    def generate(
        self,
        state: str       = None,
        org_name: str    = None,
        time_window: dict = None,
    ) -> str:
        """Return the report as a markdown-formatted string."""
        logger.info(f"Generating text report | state={state} | org={org_name} | window={time_window}")

        scope_label  = self._build_scope_label(state, org_name, time_window)
        pipeline_df  = self._load_pipeline(state, org_name, time_window)
        market_df    = self._load_market(state, time_window)

        if pipeline_df.empty:
            return (
                f"## Pipeline Health Report — {scope_label}\n\n"
                "No pipeline records found for the specified scope."
            )

        rd = self._build_report_data(scope_label, pipeline_df, market_df, state)
        return self._render_markdown(rd)

    def generate_pdf(
        self,
        state: str        = None,
        org_name: str     = None,
        time_window: dict = None,
        charts: list      = None,
        output_path: str  = None,
    ) -> str:
        """
        Build the report data, render it as a styled PDF, and return the
        absolute path to the written file.

        Args:
            state, org_name, time_window — same scoping as generate()
            charts      — optional list of plotly Figure objects to embed
            output_path — override the default output location
        """
        logger.info(f"Generating PDF report | state={state} | org={org_name} | window={time_window}")

        scope_label = self._build_scope_label(state, org_name, time_window)
        pipeline_df = self._load_pipeline(state, org_name, time_window)
        market_df   = self._load_market(state, time_window)

        if pipeline_df.empty:
            raise ValueError(
                f"No pipeline records found for scope: {scope_label}. "
                "Cannot generate PDF report."
            )

        rd = self._build_report_data(scope_label, pipeline_df, market_df, state)
        rd["charts"] = charts or []

        # Resolve output path
        if output_path is None:
            os.makedirs(PDF_OUTPUT_DIR, exist_ok=True)
            ts          = datetime.now().strftime("%Y%m%d_%H%M%S")
            safe_scope  = scope_label.replace(" ", "_").replace(",", "").replace("=", "-")[:40]
            output_path = os.path.join(PDF_OUTPUT_DIR, f"rosteriq_{safe_scope}_{ts}.pdf")

        # Late import so reportlab is only required when PDF is actually requested
        from tools.report_pdf_exporter import ReportPDFExporter
        path = ReportPDFExporter().export(rd, output_path)
        logger.info(f"PDF report saved: {path}")
        return path

    # ==================================================================
    # Shared data extraction
    # ==================================================================

    def _build_report_data(
        self,
        scope_label: str,
        pipeline_df: pd.DataFrame,
        market_df: pd.DataFrame,
        state: Optional[str],
    ) -> dict:
        """
        Extract all report sections into a plain-Python dict.
        Both the markdown renderer and the PDF exporter consume this.
        """
        return {
            "scope_label":      scope_label,
            "generated_at":     datetime.now().strftime("%Y-%m-%d %H:%M"),
            "summary":          self._extract_summary(pipeline_df, market_df),
            "flagged_ros":      self._extract_flagged_ros(pipeline_df),
            "bottlenecks":      self._extract_bottlenecks(pipeline_df),
            "market_rows":      self._extract_market_rows(market_df),
            "recommendations":  self._extract_recommendations(pipeline_df, market_df, state),
        }

    # ------------------------------------------------------------------
    # Data loaders
    # ------------------------------------------------------------------

    def _load_pipeline(self, state, org_name, time_window) -> pd.DataFrame:
        df = self.query_tool.get_pipeline_data()
        if state:
            df = df[df["CNT_STATE"].str.upper() == state.upper()]
        if org_name:
            df = df[df["ORG_NM"].str.contains(org_name, case=False, na=False)]
        if time_window:
            df = self._apply_time_filter(df, "FILE_RECEIVED_DT", time_window)
        return df.reset_index(drop=True)

    def _load_market(self, state, time_window) -> pd.DataFrame:
        df = self.query_tool.get_market_data()
        if state:
            df = df[df["MARKET"].str.upper() == state.upper()]
        if time_window:
            df = self._apply_time_filter(df, "MONTH", time_window)
        return df.reset_index(drop=True)

    def _apply_time_filter(self, df, date_col, time_window) -> pd.DataFrame:
        if date_col not in df.columns:
            return df
        df = df.copy()
        df[date_col] = pd.to_datetime(df[date_col], errors="coerce")
        if time_window.get("start"):
            df = df[df[date_col] >= pd.to_datetime(time_window["start"])]
        if time_window.get("end"):
            df = df[df[date_col] <= pd.to_datetime(time_window["end"])]
        return df

    # ------------------------------------------------------------------
    # Section extractors — return plain Python structures
    # ------------------------------------------------------------------

    def _extract_summary(self, pipeline_df, market_df) -> dict:
        total      = len(pipeline_df)
        stuck      = int(pipeline_df["IS_STUCK"].sum())  if "IS_STUCK"  in pipeline_df.columns else 0
        failed     = int(pipeline_df["IS_FAILED"].sum()) if "IS_FAILED" in pipeline_df.columns else 0
        healthy    = total - stuck - failed
        retry_ros  = int((pipeline_df["RUN_NO"] > 1).sum()) if "RUN_NO" in pipeline_df.columns else 0

        summary = {
            "Total ROs in scope":       total,
            "Healthy ROs":              healthy,
            "Stuck ROs (IS_STUCK=1)":   f"{stuck} ({round(stuck/total*100,1)}%)" if total else stuck,
            "Failed ROs (IS_FAILED=1)": f"{failed} ({round(failed/total*100,1)}%)" if total else failed,
            "Retried ROs (RUN_NO>1)":   f"{retry_ros} ({round(retry_ros/total*100,1)}%)" if total else retry_ros,
            "Unique Orgs":              pipeline_df["ORG_NM"].nunique()   if "ORG_NM"    in pipeline_df.columns else "N/A",
            "Unique States":            pipeline_df["CNT_STATE"].nunique() if "CNT_STATE" in pipeline_df.columns else "N/A",
        }

        if not market_df.empty and "SCS_PERCENT" in market_df.columns:
            summary["Avg Market SCS%"] = f"{round(market_df['SCS_PERCENT'].mean(), 2)}%"
            summary["Min Market SCS%"] = f"{round(market_df['SCS_PERCENT'].min(),  2)}%"

        return summary

    def _extract_flagged_ros(self, pipeline_df) -> list:
        mask = pd.Series([False] * len(pipeline_df), index=pipeline_df.index)
        if "IS_STUCK"  in pipeline_df.columns:
            mask = mask | (pipeline_df["IS_STUCK"]  == True)
        if "IS_FAILED" in pipeline_df.columns:
            mask = mask | (pipeline_df["IS_FAILED"] == True)

        flagged = pipeline_df[mask].copy()
        if flagged.empty:
            return []

        display_cols = [c for c in [
            "RO_ID", "ORG_NM", "CNT_STATE", "LOB",
            "LATEST_STAGE_NM", "FILE_STATUS_CD",
            "IS_STUCK", "IS_FAILED", "RUN_NO",
        ] if c in flagged.columns]

        health_cols = [c for c in flagged.columns if c.endswith("_HEALTH")]
        if health_cols:
            flagged["RED_FLAGS"] = flagged[health_cols].apply(
                lambda row: sum(1 for v in row if str(v).strip().lower() == "red"), axis=1
            )
            display_cols.append("RED_FLAGS")

        sort_col = "RED_FLAGS" if "RED_FLAGS" in display_cols else display_cols[0]
        flagged  = flagged[display_cols].sort_values(sort_col, ascending=False).head(25)

        return flagged.to_dict(orient="records")

    def _extract_bottlenecks(self, pipeline_df) -> list:
        stage_pairs = [
            ("PRE_PROCESSING_DURATION",     "AVG_PRE_PROCESSING_DURATION",     "Pre-Processing"),
            ("MAPPING_APROVAL_DURATION",    "AVG_MAPPING_APROVAL_DURATION",    "Mapping Approval"),
            ("ISF_GEN_DURATION",            "AVG_ISF_GEN_DURATION",            "ISF Generation"),
            ("DART_GEN_DURATION",           "AVG_DART_GEN_DURATION",           "DART Generation"),
            ("DART_REVIEW_DURATION",        "AVG_DART_REVIEW_DURATION",        "DART Review"),
            ("DART_UI_VALIDATION_DURATION", "AVG_DART_UI_VLDTN_DURATION",      "DART UI Validation"),
            ("SPS_LOAD_DURATION",           "AVG_SPS_LOAD_DURATION",           "SPS Load"),
        ]
        results = []
        for actual_col, avg_col, label in stage_pairs:
            if actual_col not in pipeline_df.columns or avg_col not in pipeline_df.columns:
                continue
            actual_mean = pipeline_df[actual_col].mean()
            avg_mean    = pipeline_df[avg_col].mean()
            if avg_mean and avg_mean > 0:
                deviation = round(actual_mean / avg_mean, 2)
                results.append({
                    "Stage":           label,
                    "Actual (avg)":    round(actual_mean, 1),
                    "Historical avg":  round(avg_mean, 1),
                    "Deviation x":     deviation,
                    "Status":          "BOTTLENECK" if deviation >= BOTTLENECK_THRESHOLD else "Normal",
                })
        return results

    def _extract_market_rows(self, market_df) -> list:
        if market_df.empty:
            return []
        cols = [c for c in ["MONTH", "MARKET", "SCS_PERCENT", "OVERALL_SCS_CNT", "OVERALL_FAIL_CNT"]
                if c in market_df.columns]
        return market_df[cols].sort_values(cols[:2] if len(cols) >= 2 else cols[:1]).to_dict(orient="records")

    def _extract_recommendations(self, pipeline_df, market_df, state) -> list:
        recs  = []
        total = len(pipeline_df)
        stuck  = int(pipeline_df["IS_STUCK"].sum())  if "IS_STUCK"  in pipeline_df.columns else 0
        failed = int(pipeline_df["IS_FAILED"].sum()) if "IS_FAILED" in pipeline_df.columns else 0

        if stuck > 0:
            if "LATEST_STAGE_NM" in pipeline_df.columns:
                stuck_df  = pipeline_df[pipeline_df["IS_STUCK"] == True]
                top_stage = stuck_df["LATEST_STAGE_NM"].value_counts().idxmax()
                top_cnt   = stuck_df["LATEST_STAGE_NM"].value_counts().max()
                recs.append(
                    f"🔴 Escalate {stuck} stuck RO(s) — {top_cnt} stuck at {top_stage}. "
                    "Investigate upstream data feed or validation rule causing the blockage."
                )
            else:
                recs.append(
                    f"🔴 Escalate {stuck} stuck RO(s). Run triage_stuck_ros procedure."
                )

        if failed > 0:
            fail_pct = round(failed / total * 100, 1) if total else 0
            recs.append(
                f"🔴 Investigate {failed} failed RO(s) ({fail_pct}% of scope). "
                "Review FILE_STATUS_CD values and validation error definitions."
            )

        if "RUN_NO" in pipeline_df.columns:
            retry_pct = round((pipeline_df["RUN_NO"] > 1).sum() / total * 100, 1) if total else 0
            if retry_pct > 20:
                recs.append(
                    f"🟡 High retry rate ({retry_pct}%) — run retry_effectiveness_analysis "
                    "to determine if retries are recovering transactions or adding latency."
                )

        stage_pairs = [
            ("DART_GEN_DURATION",       "AVG_DART_GEN_DURATION",       "DART Generation"),
            ("ISF_GEN_DURATION",        "AVG_ISF_GEN_DURATION",        "ISF Generation"),
            ("SPS_LOAD_DURATION",       "AVG_SPS_LOAD_DURATION",       "SPS Load"),
            ("PRE_PROCESSING_DURATION", "AVG_PRE_PROCESSING_DURATION", "Pre-Processing"),
        ]
        for actual_col, avg_col, label in stage_pairs:
            if actual_col in pipeline_df.columns and avg_col in pipeline_df.columns:
                avg_v    = pipeline_df[avg_col].mean()
                actual_v = pipeline_df[actual_col].mean()
                if avg_v and actual_v / avg_v >= BOTTLENECK_THRESHOLD:
                    recs.append(
                        f"🟡 {label} bottleneck — {round(actual_v/avg_v,1)}x historical average. "
                        "Check for data volume spikes or downstream validation delays."
                    )

        if not market_df.empty and "SCS_PERCENT" in market_df.columns:
            below = market_df[market_df["SCS_PERCENT"] < SCS_TARGET]
            if not below.empty:
                recs.append(
                    f"🟡 {len(below)} month(s) below {SCS_TARGET}% SCS target "
                    f"(avg {round(below['SCS_PERCENT'].mean(),1)}%). "
                    f"Search for CMS/Medicaid regulatory changes "
                    f"{'in ' + state if state else ''} that may explain rejections."
                )

        health_cols = [c for c in pipeline_df.columns if c.endswith("_HEALTH")]
        if health_cols:
            red_counts = {
                col.replace("_HEALTH", ""): int((pipeline_df[col].str.lower() == "red").sum())
                for col in health_cols if pipeline_df[col].dtype == object
            }
            top_red = sorted(red_counts.items(), key=lambda x: x[1], reverse=True)
            top_red = [(s, c) for s, c in top_red if c > 0][:3]
            if top_red:
                red_summary = ", ".join(f"{s} ({c} ROs)" for s, c in top_red)
                recs.append(
                    f"🔴 Red health flags: {red_summary}. "
                    "Review pipeline_health_heatmap for org-level breakdown."
                )

        if not recs:
            recs.append("✅ No critical issues detected. Pipeline appears healthy within this scope.")

        return recs

    # ==================================================================
    # Markdown renderer
    # ==================================================================

    def _render_markdown(self, rd: dict) -> str:
        sections = [
            self._md_header(rd),
            self._md_summary(rd["summary"]),
            self._md_flagged_ros(rd["flagged_ros"]),
            self._md_bottlenecks(rd["bottlenecks"]),
            self._md_market_context(rd["market_rows"]),
            self._md_recommendations(rd["recommendations"]),
            self._md_footer(),
        ]
        return "\n\n".join(s for s in sections if s)

    def _md_header(self, rd):
        return (
            f"# Pipeline Health Report\n"
            f"**Scope:** {rd['scope_label']}  \n"
            f"**Generated:** {rd['generated_at']}"
        )

    def _md_summary(self, summary):
        rows = "\n".join(f"| {k} | **{v}** |" for k, v in summary.items())
        return f"## 1. Summary Statistics\n\n| Metric | Value |\n|--------|-------|\n{rows}"

    def _md_flagged_ros(self, flagged_ros):
        if not flagged_ros:
            return "## 2. Flagged ROs\n\n✅ No stuck or failed ROs found in this scope."
        df = pd.DataFrame(flagged_ros)
        table = df.to_markdown(index=False) if hasattr(df, "to_markdown") else df.to_string(index=False)
        note  = f"\n> Showing top {len(flagged_ros)} flagged ROs." if len(flagged_ros) == 25 else ""
        return f"## 2. Flagged ROs (Stuck + Failed)\n\n{table}{note}"

    def _md_bottlenecks(self, bottlenecks):
        if not bottlenecks:
            return "## 3. Stage Bottlenecks\n\n⚠️ Duration columns not available."
        df = pd.DataFrame(bottlenecks)
        table = df.to_markdown(index=False) if hasattr(df, "to_markdown") else df.to_string(index=False)
        names = ", ".join(b["Stage"] for b in bottlenecks if b["Status"] == "BOTTLENECK") or "None"
        return f"## 3. Stage Bottlenecks\n\n**Bottleneck stages (>{BOTTLENECK_THRESHOLD}x avg):** {names}\n\n{table}"

    def _md_market_context(self, market_rows):
        if not market_rows:
            return "## 4. Market SCS% Context\n\n⚠️ No market data found for this scope."
        df    = pd.DataFrame(market_rows)
        table = df.to_markdown(index=False) if hasattr(df, "to_markdown") else df.to_string(index=False)
        below = [r for r in market_rows if float(r.get("SCS_PERCENT", 100)) < SCS_TARGET]
        warn  = f"\n\n⚠️ **{len(below)} month(s) below {SCS_TARGET}% target.**" if below else ""
        return f"## 4. Market SCS% Context\n\n{table}{warn}"

    def _md_recommendations(self, recs):
        numbered = "\n\n".join(f"{i+1}. {r}" for i, r in enumerate(recs))
        return f"## 5. Recommended Actions\n\n{numbered}"

    def _md_footer(self):
        return (
            "---\n"
            "*Report by RosterIQ. Run `triage_stuck_ros` or `market_health_report` "
            "for deeper drill-down. Use web search for regulatory context on flagged markets.*"
        )

    # ==================================================================
    # Helpers
    # ==================================================================

    def _build_scope_label(self, state, org_name, time_window) -> str:
        parts = []
        if state:       parts.append(f"State={state}")
        if org_name:    parts.append(f"Org='{org_name}'")
        if time_window:
            parts.append(f"Period={time_window.get('start','?')} to {time_window.get('end','?')}")
        return ", ".join(parts) if parts else "Global (all states, all orgs)"