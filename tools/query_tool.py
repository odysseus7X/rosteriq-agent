import duckdb


class QueryTool:

    def __init__(self):

        self.con = duckdb.connect()

        # pipeline dataset
        self.con.execute("""
            CREATE VIEW pipeline AS
            SELECT *
            FROM read_csv_auto('data/roster_processing_details.csv')
        """)

        # market dataset
        self.con.execute("""
            CREATE VIEW market AS
            SELECT *
            FROM read_csv_auto('data/aggregated_operational_metrics.csv')
        """)

    def get_stuck_ros(self):
    
        query = """
        SELECT
            RO_ID,
            ORG_NM,
            CNT_STATE,
            LATEST_STAGE_NM,
            IS_STUCK,
            SPS_LOAD_DURATION,
            DART_GEN_DURATION
        FROM pipeline
        WHERE IS_STUCK = 1
        ORDER BY SPS_LOAD_DURATION DESC
        """
    
        return self.con.execute(query).df()

    def get_market_success(self, market):

        query = """
        SELECT *
        FROM market
        WHERE MARKET = ?
        """

        return self.con.execute(query, [market]).df()

    def join_pipeline_market(self):
    
        query = """
        SELECT
            p.CNT_STATE,
            p.ORG_NM,
            p.RUN_NO,
            m.SCS_PERCENT,
            m.MONTH
        FROM pipeline p
        JOIN market m
        ON p.CNT_STATE = m.MARKET
        """
    
        return self.con.execute(query).df()
    
    def get_pipeline_data(self):
    
        query = """
        SELECT *
        FROM pipeline
        """
    
        return self.con.execute(query).df()