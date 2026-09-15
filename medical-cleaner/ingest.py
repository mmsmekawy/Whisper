import json
import uuid
from pathlib import Path

from sentence_transformers import SentenceTransformer
from qdrant_client import QdrantClient
from qdrant_client.models import Distance, VectorParams, PointStruct


# ============================================================
# CONFIG
# ============================================================

JSON_DIR = Path("./output")

QDRANT_URL = "http://localhost:6333"

COLLECTION_NAME = "medical_report_phrases"

EMBEDDING_MODEL = "BAAI/bge-m3"

VECTOR_SIZE = 1024

BATCH_SIZE = 32


# ============================================================
# LOAD EMBEDDING MODEL
# ============================================================

print("=" * 60)
print("Loading embedding model...")
print("=" * 60)

model = SentenceTransformer(EMBEDDING_MODEL)

print("Embedding model loaded.")
print()


# ============================================================
# CONNECT TO QDRANT
# ============================================================

print("=" * 60)
print("Connecting to Qdrant...")
print("=" * 60)

client = QdrantClient(url=QDRANT_URL)

# Test connection
try:
    client.get_collections()
    print("Connected to Qdrant.")
except Exception as e:
    print("Could not connect to Qdrant.")
    print(f"Error: {e}")
    raise

print()


# ============================================================
# CREATE / RECREATE COLLECTION
# ============================================================

print("=" * 60)
print("Setting up collection...")
print("=" * 60)

collections = client.get_collections()

collection_exists = any(
    collection.name == COLLECTION_NAME
    for collection in collections.collections
)

if collection_exists:

    print(f"Collection already exists: {COLLECTION_NAME}")

    answer = input(
        "Delete existing collection and rebuild it? [y/N]: "
    ).strip().lower()

    if answer == "y":

        print("Deleting existing collection...")

        client.delete_collection(
            collection_name=COLLECTION_NAME
        )

        collection_exists = False

        print("Old collection deleted.")

if not collection_exists:

    print(f"Creating collection: {COLLECTION_NAME}")

    client.create_collection(
        collection_name=COLLECTION_NAME,
        vectors_config=VectorParams(
            size=VECTOR_SIZE,
            distance=Distance.COSINE,
        ),
    )

    print("Collection created.")

print()


# ============================================================
# FIND JSON FILES
# ============================================================

print("=" * 60)
print("Finding JSON files...")
print("=" * 60)

json_files = list(JSON_DIR.glob("*.json"))

print(f"Found {len(json_files)} JSON files.")
print()


# ============================================================
# EXTRACT TEXT
# ============================================================

documents = []

failed_files = []

print("=" * 60)
print("Extracting medical text...")
print("=" * 60)


for index, file in enumerate(json_files, start=1):

    try:

        with open(file, "r", encoding="utf-8") as f:
            report = json.load(f)

        # Make sure root is a dictionary
        if not isinstance(report, dict):

            print(
                f"[SKIP] {file.name} "
                f"-> JSON root is not an object"
            )

            continue

        report_id = file.stem

        # ====================================================
        # FINDINGS
        # ====================================================

        findings = report.get("findings")

        if isinstance(findings, list):

            for finding_index, finding in enumerate(findings):

                # Finding must be an object
                if not isinstance(finding, dict):
                    continue

                # --------------------------------------------
                # Text
                # --------------------------------------------

                text = finding.get("text")

                # Ignore null / numbers / lists / etc.
                if not isinstance(text, str):
                    continue

                text = text.strip()

                if not text:
                    continue

                # --------------------------------------------
                # Section
                # --------------------------------------------

                section = finding.get("section")

                if section is not None:
                    section = str(section).strip()

                # --------------------------------------------
                # Store document
                # --------------------------------------------

                documents.append(
                    {
                        "report_id": report_id,
                        "type": "finding",
                        "section": section,
                        "text": text,
                    }
                )

        # ====================================================
        # CONCLUSION
        # ====================================================

        conclusion = report.get("conclusion")

        if isinstance(conclusion, str):

            conclusion = conclusion.strip()

            if conclusion:

                documents.append(
                    {
                        "report_id": report_id,
                        "type": "conclusion",
                        "section": "conclusion",
                        "text": conclusion,
                    }
                )

        # Progress
        if index % 50 == 0:
            print(
                f"Processed {index}/{len(json_files)} files..."
            )

    except json.JSONDecodeError as e:

        print(
            f"[JSON ERROR] {file.name}: {e}"
        )

        failed_files.append(
            {
                "file": file.name,
                "error": str(e),
            }
        )

    except Exception as e:

        print(
            f"[ERROR] {file.name}: {e}"
        )

        failed_files.append(
            {
                "file": file.name,
                "error": str(e),
            }
        )


print()
print("=" * 60)
print("EXTRACTION COMPLETE")
print("=" * 60)

print(f"JSON files      : {len(json_files)}")
print(f"Documents       : {len(documents)}")
print(f"Failed files    : {len(failed_files)}")

print()


# ============================================================
# SHOW SOME EXAMPLES
# ============================================================

print("=" * 60)
print("Example documents")
print("=" * 60)

for document in documents[:5]:

    print()
    print("Report :", document["report_id"])
    print("Type   :", document["type"])
    print("Section:", document["section"])
    print("Text   :", document["text"][:300])

print()


# ============================================================
# CREATE EMBEDDINGS
# ============================================================

print("=" * 60)
print("Creating embeddings...")
print("=" * 60)

texts = [
    document["text"]
    for document in documents
]

embeddings = model.encode(
    texts,
    normalize_embeddings=True,
    show_progress_bar=True,
    batch_size=BATCH_SIZE,
)

print()
print("Embeddings created.")
print(f"Embedding count: {len(embeddings)}")
print(f"Vector size    : {len(embeddings[0])}")
print()


# ============================================================
# INSERT INTO QDRANT
# ============================================================

print("=" * 60)
print("Inserting vectors into Qdrant...")
print("=" * 60)


points = []

for document, embedding in zip(
    documents,
    embeddings
):

    point = PointStruct(
        id=str(uuid.uuid4()),

        vector=embedding.tolist(),

        payload={
            "report_id": document["report_id"],
            "type": document["type"],
            "section": document["section"],
            "text": document["text"],
        },
    )

    points.append(point)


# ============================================================
# BATCH INSERT
# ============================================================

total_points = len(points)

for start in range(
    0,
    total_points,
    BATCH_SIZE
):

    end = min(
        start + BATCH_SIZE,
        total_points
    )

    batch = points[start:end]

    client.upsert(
        collection_name=COLLECTION_NAME,
        points=batch,
    )

    print(
        f"Inserted {end}/{total_points}"
    )


# ============================================================
# VERIFY
# ============================================================

print()
print("=" * 60)
print("VERIFYING QDRANT")
print("=" * 60)

collection_info = client.get_collection(
    collection_name=COLLECTION_NAME
)

print(
    f"Vectors in Qdrant: "
    f"{collection_info.points_count}"
)

print()


# ============================================================
# FINAL RESULT
# ============================================================

print("=" * 60)
print("VECTOR DATABASE READY")
print("=" * 60)

print(f"Collection : {COLLECTION_NAME}")
print(f"JSON files : {len(json_files)}")
print(f"Documents  : {len(documents)}")
print(f"Vectors    : {collection_info.points_count}")
print(f"Dimension  : {VECTOR_SIZE}")

print()

if failed_files:

    print("=" * 60)
    print("FAILED FILES")
    print("=" * 60)

    for failed in failed_files:

        print(
            f"- {failed['file']}: "
            f"{failed['error']}"
        )

else:

    print("No files failed.")

print()
print("Done.")