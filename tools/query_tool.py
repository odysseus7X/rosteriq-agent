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

    def get_stuck_ros(self):
        query = """
        SELECT
            RO_ID,
            ORG_NM,
            CNT_STATE,
            LATEST_STAGE_NM,
            IS_STUCK,
            SPS_LOAD_DURATION
        FROM pipeline
        WHERE IS_STUCK = 1
        """
        return self.con.execute(query).df()

    def get_market_retry_stats(self):
        query = """
        SELECT
            MARKET,
            FIRST_ITER_SCS_CNT,
            NEXT_ITER_SCS_CNT,
            FIRST_ITER_FAIL_CNT,
            NEXT_ITER_FAIL_CNT
        FROM market
        WHERE IS_ACTIVE = 1
        """
        return self.con.execute(query).df()

    def get_record_quality(self):
        query = """
        SELECT
            RO_ID,
            FILE_NM,
            TOT_REC_CNT,
            SCS_REC_CNT,
            FAIL_REC_CNT,
            SKIP_REC_CNT,
            REJ_REC_CNT
        FROM pipeline
        """
        return self.con.execute(query).df()

    def get_market_trend(self):
        query = """
        SELECT
            MARKET,
            MONTH,
            SCS_PERCENT
        FROM market
        WHERE IS_ACTIVE = 1
        ORDER BY MONTH
        """
        return self.con.execute(query).df()

    def get_stage_durations(self):
        query = """
        SELECT
            RO_ID,
            ORG_NM,
            LATEST_STAGE_NM AS STAGE,
            SPS_LOAD_DURATION
        FROM pipeline
        """
        return self.con.execute(query).df()

    def get_org_pipeline_health(self):
        query = """
        SELECT
            ORG_NM,
            PRE_PROCESS_HEALTH,
            ISF_GENERATION_HEALTH,
            DART_GENERATION_HEALTH,
            SPS_LOAD_HEALTH
        FROM pipeline
        """
        return self.con.execute(query).df()