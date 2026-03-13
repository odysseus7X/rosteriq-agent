
import plotly.express as px


class VisualizationTool:

    def record_quality_chart(self, df):

        fig = px.bar(
            df,
            x="RO_ID",
            y=["SCS_REC_CNT", "FAIL_REC_CNT", "REJ_REC_CNT"],
            title="Record Quality Breakdown"
        )

        return fig