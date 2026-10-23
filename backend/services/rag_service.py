import logging
import os
from typing import Any

from qdrant_client import QdrantClient
from sentence_transformers import SentenceTransformer

logger = logging.getLogger(__name__)

QDRANT_URL = os.getenv("QDRANT_URL", "http://localhost:6333")
COLLECTION_NAME = os.getenv("QDRANT_COLLECTION", "medical_report_phrases")
EMBEDDING_MODEL_NAME = os.getenv("EMBEDDING_MODEL", "BAAI/bge-m3")
DEFAULT_TOP_K = int(os.getenv("RAG_TOP_K", "3"))
DEFAULT_MIN_SCORE = float(os.getenv("RAG_MIN_SCORE", "0.50"))


class RagService:
    """Embedding + Qdrant search, loaded once at server startup."""

    def __init__(self) -> None:
        self._model: SentenceTransformer | None = None
        self._client: QdrantClient | None = None

    def load(self) -> None:
        if self.is_loaded():
            return
        logger.info("Loading embedding model %s...", EMBEDDING_MODEL_NAME)
        self._model = SentenceTransformer(EMBEDDING_MODEL_NAME)
        self._client = QdrantClient(QDRANT_URL)
        logger.info("Embedding model loaded, Qdrant client ready (%s).", QDRANT_URL)

    def is_loaded(self) -> bool:
        return self._model is not None and self._client is not None

    def search(
        self,
        query: str,
        limit: int = DEFAULT_TOP_K,
        min_score: float = DEFAULT_MIN_SCORE,
    ) -> list[dict[str, Any]]:
        if not self.is_loaded():
            raise RuntimeError("RagService is not loaded. Call rag_service.load() first.")

        query_vector = self._model.encode(query, normalize_embeddings=True).tolist()

        response = self._client.query_points(
            collection_name=COLLECTION_NAME,
            query=query_vector,
            limit=limit,
            with_payload=True,
        )

        results: list[dict[str, Any]] = []
        for point in response.points:
            if point.score < min_score:
                continue
            payload = point.payload or {}
            if not payload.get("text"):
                continue
            results.append({
                "score": point.score,
                "report_id": payload.get("report_id"),
                "type": payload.get("type"),
                "section": payload.get("section"),
                "text": payload.get("text"),
            })
        return results


rag_service = RagService()