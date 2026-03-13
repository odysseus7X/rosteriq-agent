import chromadb
from datetime import datetime,timezone
import uuid
from utils.embeddings import EmbeddingService


class EpisodicMemory:

    def __init__(self):
        self.client = chromadb.Client()
        self.collection = self.client.get_or_create_collection("episodic_memory")
        self.embedder = EmbeddingService()

    def store(self, query: str, response: str):
        
        text = f"Query: {query}\nResponse: {response}"
        embedding = self.embedder.embed(text)
        self.collection.add(
            documents=[text],
            embeddings=[embedding],
            ids=[str(uuid.uuid4())],
        )

    def search(self, query: str, k: int = 3):

        embedding = self.embedder.embed(query)

        results = self.collection.query(query_embeddings=[embedding], n_results=k)      #Ensure that empty results not returned,  e.g. when at start of program.

        return results["documents"]
