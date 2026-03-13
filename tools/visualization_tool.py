import plotly.express as px


class VisualizationTool:

    def show_table(self, df):
        print(df)
        return df

    def bar_chart(self, df, x, y):
        fig = px.bar(df, x=x, y=y)
        fig.show()
        return fig

    def retry_lift_chart(self, df):
        fig = px.bar(
            df,
            x="MARKET",
            y=["FIRST_ITER_SCS_CNT", "NEXT_ITER_SCS_CNT"],
            barmode="group",
            title="Retry Effectiveness",
        )
        fig.show()
        return fig

    def pipeline_health_heatmap(self, df):
        stage_cols = [
            "PRE_PROCESS_HEALTH",
            "ISF_GENERATION_HEALTH",
            "DART_GENERATION_HEALTH",
            "SPS_LOAD_HEALTH",
        ]
        heatmap_df = df.set_index("ORG_NM")[stage_cols]
        fig = px.imshow(
            heatmap_df,
            title="Pipeline Stage Health Heatmap (Org × Stage)",
            color_continuous_scale="RdYlGn",
        )
        fig.show()
        return fig

    def duration_anomaly_chart(self, df):
        fig = px.bar(
            df,
            x="STAGE",
            y=["ACTUAL_DURATION", "AVG_DURATION"],
            barmode="group",
            title="Stage Duration vs Historical Average",
        )
        fig.show()
        return fig

    def duration_anomaly_chart(self, df):
        fig = px.bar(
            df,
            x="STAGE",
            y=["ACTUAL_DURATION", "AVG_DURATION"],
            barmode="group",
            title="Stage Duration vs Historical Average",
        )
        fig.show()
        return fig

    def market_success_trend(self, df):
        fig = px.line(
            df,
            x="MONTH",
            y="SCS_PERCENT",
            color="MARKET",
            title="Market Success Rate Trend",
        )
        fig.add_hline(
            y=95, line_dash="dash", line_color="red", annotation_text="95% Target"
        )
        fig.show()
        return fig

    def stuck_ro_tracker(self, df):
        fig = px.bar(
            df,
            x="RO_ID",
            y="TIME_IN_STAGE",
            color="STAGE_HEALTH",
            title="Stuck ROs Ranked by Time in Stage",
        )
        fig.show()
        return fig

    def record_quality_breakdown(self, df):
        fig = px.bar(
            df,
            x="FILE_NM",
            y=["SCS_REC_CNT", "FAIL_REC_CNT", "SKIP_REC_CNT", "REJ_REC_CNT"],
            barmode="stack",
            title="Record Quality Breakdown per File",
        )
        fig.show()
        return fig
