import json
from pathlib import Path

from sentence_transformers import SentenceTransformer


JSON_DIR = Path("./output")

print("Loading embedding model...")

model = SentenceTransformer("BAAI/bge-m3")

print("Model loaded.")


# Get first JSON
json_files = list(JSON_DIR.glob("*.json"))

print(f"Found {len(json_files)} JSON files")


file = json_files[0]

with open(file, "r", encoding="utf-8") as f:
    report = json.load(f)


print(f"\nProcessing: {file.name}")


texts = []

# Findings
for finding in report.get("findings", []):

    text = finding.get("text", "").strip()

    if text:
        texts.append(text)

# Conclusion
conclusion = report.get("conclusion", "").strip()

if conclusion:
    texts.append(conclusion)


print(f"Texts extracted: {len(texts)}")


# Create embeddings
embeddings = model.encode(
    texts,
    normalize_embeddings=True
)


for text, embedding in zip(texts, embeddings):

    print("\n--------------------------------")
    print("TEXT:")
    print(text)

    print("\nVECTOR:")
    print("Dimensions:", len(embedding))

    print("First 10 values:")
    print(embedding[:10])