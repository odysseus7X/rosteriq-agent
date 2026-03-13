import duckdb


class QueryTool:

    def __init__(self):

        self.con = duckdb.connect()

        self.con.execute("""
            CREATE VIEW pipeline AS
            SELECT *
            FROM read_csv_auto('data/roster_processing_details.csv')
        """)

        self.con.execute("""
            CREATE VIEW market AS
            SELECT *
            FROM read_csv_auto('data/aggregated_operational_metrics.csv')
        """)

    def get_pipeline_data(self):

        query = """
        SELECT *
        FROM pipeline
        """

        return self.con.execute(query).df()

    def get_market_data(self):

        query = """
        SELECT *
        FROM market
        WHERE IS_ACTIVE = 1
        """

        return self.con.execute(query).df()

    def join_pipeline_market(self):

        query = """
        SELECT
            p.RO_ID,
            p.ORG_NM,
            p.CNT_STATE,
            p.LATEST_STAGE_NM,
            p.IS_STUCK,
            p.SPS_LOAD_DURATION,
            m.SCS_PERCENT,
            m.MONTH
        FROM pipeline p
        JOIN market m
        ON p.CNT_STATE = m.MARKET
        """

        return self.con.execute(query).df()