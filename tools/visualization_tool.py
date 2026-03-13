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
            title="Retry Effectiveness"
        )

        fig.show()
        return fig