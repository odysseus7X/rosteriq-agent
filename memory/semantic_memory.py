import chromadb
import os
from utils.embeddings import EmbeddingService


class SemanticMemory:

    def __init__(self, knowledge_path="knowledge"):

        project_root = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
        self.knowledge_path = os.path.join(project_root, knowledge_path)

        self.client = chromadb.Client()
        self.collection = self.client.get_or_create_collection("semantic_memory")
        self.embedder = EmbeddingService()

        self.load_knowledge()

    def load_knowledge(self):

        for file in os.listdir(self.knowledge_path):
            if file.endswith(".md"):
                with open(os.path.join(self.knowledge_path, file)) as f:
                    text = f.read()

                embedding = self.embedder.embed(text)
                self.collection.add(
                    documents=[text], embeddings=[embedding], ids=[file]
                )

    def retrieve(self, query, k=2):
        embedding = self.embedder.embed(query)
        results = self.collection.query(query_embeddings=[embedding], n_results=k)

        return results["documents"]
