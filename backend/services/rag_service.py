
import logging
import os
from typing import Any

from qdrant_client import QdrantClient
from sentence_transformers import SentenceTransformer

logger = logging.getLogger(__name__)

QDRANT_URL = os.getenv("QDRANT_URL", "http://localhost:6333")
COLLECTION_NAME = os.getenv("QDRANT_COLLECTION", "medical_report_phrases")
DEFAULT_TOP_K = int(os.getenv("RAG_TOP_K", "3"))
DEFAULT_MIN_SCORE = float(os.getenv("RAG_MIN_SCORE", "0.50"))

MODEL_PATH = (
    r"C:\Users\LEGION\.cache\huggingface\hub\models--BAAI--bge-m3"
    r"\snapshots\5617a9f61b028005a4858fdac845db406aefb181"
)


class RagService:
    """Embedding and Qdrant search using a locally cached model."""

    def __init__(self) -> None:
        self._model: SentenceTransformer | None = None
        self._client: QdrantClient | None = None

    def load(self) -> None:
        if self.is_loaded():
            return

        if not os.path.isdir(MODEL_PATH):
            raise FileNotFoundError(
                f"Offline embedding model not found: {MODEL_PATH}"
            )

        logger.info("Loading local embedding model from %s...", MODEL_PATH)

        model = SentenceTransformer(
            MODEL_PATH,
            local_files_only=True,
        )

        client = QdrantClient(url=QDRANT_URL)

        self._model = model
        self._client = client

        logger.info(
            "Embedding model loaded and Qdrant client ready at %s.",
            QDRANT_URL,
        )

    def is_loaded(self) -> bool:
        return self._model is not None and self._client is not None

    def search(
        self,
        query: str,
        limit: int = DEFAULT_TOP_K,
        min_score: float = DEFAULT_MIN_SCORE,
    ) -> list[dict[str, Any]]:
        if not self.is_loaded():
            raise RuntimeError(
                "RagService is not loaded. Call rag_service.load() first."
            )

        query_vector = self._model.encode(
            query,
            normalize_embeddings=True,
        ).tolist()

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

            results.append(
                {
                    "score": point.score,
                    "report_id": payload.get("report_id"),
                    "type": payload.get("type"),
                    "section": payload.get("section"),
                    "text": payload.get("text"),
                }
            )

        return results


rag_service = RagService()
