from fastapi import FastAPI
from pydantic import BaseModel
from sentence_transformers import SentenceTransformer
from qdrant_client import QdrantClient

# ============================================================
# CONFIG
# ============================================================

QDRANT_URL = "http://localhost:6333"
COLLECTION_NAME = "medical_report_phrases"

MODEL_NAME = "BAAI/bge-m3"

TOP_K = 5


# ============================================================
# APP
# ============================================================

app = FastAPI(
    title="Medical Report RAG API"
)


# ============================================================
# LOAD MODEL
# ============================================================

print("Loading embedding model...")

model = SentenceTransformer(MODEL_NAME)

print("Model loaded.")


# ============================================================
# CONNECT TO QDRANT
# ============================================================

client = QdrantClient(QDRANT_URL)

print("Connected to Qdrant.")


# ============================================================
# REQUEST MODEL
# ============================================================

class SearchRequest(BaseModel):
    query: str
    limit: int = TOP_K


# ============================================================
# SEARCH
# ============================================================
@app.post("/search")
def search(request: SearchRequest):

    query_vector = model.encode(
        request.query,
        normalize_embeddings=True
    ).tolist()

    results = client.query_points(
        collection_name=COLLECTION_NAME,
        query=query_vector,
        limit=request.limit,
        with_payload=True,
    )

    retrieved = []

    for result in results.points:

        # Ignore weak semantic matches
        if result.score < 0.70:
            continue

        payload = result.payload or {}

        retrieved.append({
            "score": result.score,
            "report_id": payload.get("report_id"),
            "type": payload.get("type"),
            "section": payload.get("section"),
            "text": payload.get("text")
        })

    return {
        "query": request.query,
        "results": retrieved
    }