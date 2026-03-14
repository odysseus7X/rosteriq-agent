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
        return self.con.execute("SELECT * FROM pipeline").df()

    def get_market_data(self):
        return self.con.execute("""
            SELECT *
            FROM market
            WHERE IS_ACTIVE = 1
        """).df()

    def get_stuck_ros(self):
        return self.con.execute("""
            SELECT *
            FROM pipeline
            WHERE IS_STUCK = TRUE
        """).df()

    def get_failed_ros(self):
        return self.con.execute("""
            SELECT *
            FROM pipeline
            WHERE IS_FAILED = TRUE
        """).df()

    def get_ros_by_state(self, state: str):
        return self.con.execute("""
            SELECT *
            FROM pipeline
            WHERE CNT_STATE = ?
        """, [state]).df()

    def get_market_by_state(self, state: str):
        return self.con.execute("""
            SELECT *
            FROM market
            WHERE MARKET = ?
        """, [state]).df()

    def get_ros_by_org(self, org_name: str):
        return self.con.execute("""
            SELECT *
            FROM pipeline
            WHERE ORG_NM ILIKE ?
        """, [f"%{org_name}%"]).df()

    def get_duration_anomalies(self, threshold: float):
        return self.con.execute("""
            SELECT *
            FROM pipeline
            WHERE
                PRE_PROCESSING_DURATION > AVG_PRE_PROCESSING_DURATION * ?
                OR ISF_GEN_DURATION > AVG_ISF_GENERATION_DURATION * ?
                OR DART_GEN_DURATION > AVG_DART_GENERATION_DURATION * ?
                OR SPS_LOAD_DURATION > AVG_SPS_LOAD_DURATION * ?
        """, [threshold, threshold, threshold, threshold]).df()

    def cross_join_state_health(self):
        return self.con.execute("""
            SELECT
                p.RO_ID,
                p.ORG_NM,
                p.CNT_STATE,
                p.LATEST_STAGE_NM,
                p.IS_STUCK,
                p.IS_FAILED,
                m.MONTH,
                m.SCS_PERCENT,
                m.OVERALL_SCS_CNT,
                m.OVERALL_FAIL_CNT
            FROM pipeline p
            JOIN market m
            ON p.CNT_STATE = m.MARKET
        """).df()
