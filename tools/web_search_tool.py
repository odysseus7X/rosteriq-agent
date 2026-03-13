from tavily import TavilyClient
import os


class WebSearchTool:

    def __init__(self):
        self.client = TavilyClient(api_key=os.getenv("TAVILY_API_KEY"))

    def search(self, query):
        results = self.client.search(query)
        return results["results"]
