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
# SEARCH FUNCTION
# ============================================================

def search(query: str, limit: int = TOP_K):

    print()
    print("=" * 70)
    print("QUERY")
    print("=" * 70)

    print(query)

    # Convert query to vector
    query_vector = model.encode(
        query,
        normalize_embeddings=True
    ).tolist()

    # Search Qdrant
    results = client.query_points(
        collection_name=COLLECTION_NAME,
        query=query_vector,
        limit=limit,
        with_payload=True,
    )

    print()
    print("=" * 70)
    print("RESULTS")
    print("=" * 70)

    for i, result in enumerate(results.points, start=1):

        payload = result.payload

        print()
        print(f"#{i}")
        print("-" * 70)

        print(f"Score   : {result.score:.4f}")
        print(f"Report  : {payload.get('report_id')}")
        print(f"Type    : {payload.get('type')}")
        print(f"Section : {payload.get('section')}")
        print(f"Text    : {payload.get('text')}")


# ============================================================
# TEST
# ============================================================


if __name__ == "__main__":
    query = " Incompetent cardia gastritis"
    search(query)




    """
 Duodenum showed normal bulb, second bulb is free.  
4) Incompetent cardia gastritis

       """
