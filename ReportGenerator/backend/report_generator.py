from sentence_transformers import SentenceTransformer
from qdrant_client import QdrantClient
from faster_whisper import WhisperModel
from ollama import chat

from docx import Document
from docx.shared import Pt
from docx.enum.text import WD_ALIGN_PARAGRAPH

import os
import re

print("Loading Whisper model...")

model = WhisperModel(
    "large-v3",
    device="cpu",
    compute_type="int8"
)

print("Whisper model loaded.")

print("Loading BGE-M3...")

embedding_model = SentenceTransformer("BAAI/bge-m3")

print("BGE-M3 loaded.")

print("Connecting to Qdrant...")

qdrant_client = QdrantClient("http://localhost:6333")

COLLECTION_NAME = "medical_report_phrases"

print("Qdrant connected.")


def search_medical_phrases(text, top_k=5):

    query_vector = embedding_model.encode(
        text,
        normalize_embeddings=True
    ).tolist()

    results = qdrant_client.query_points(
        collection_name=COLLECTION_NAME,
        query=query_vector,
        limit=top_k,
        with_payload=True
    )

    return results.points


def generate_report(audio_path):

    segments, info = model.transcribe(
        audio_path,
        language="en",
        beam_size=5,
        vad_filter=True,
        initial_prompt="""
This is a physician dictating an endoscopy report.

Medical terms may include:

Esophagus
Stomach
Fundus
Antrum
Duodenum
Pylorus
Terminal ileum
Colon
Rectum
Internal hemorrhoids
Internal piles
Polyps
Biopsy
Ulcer
Gastritis
Crohn disease
Ulcerative colitis
Diverticulosis
Incompetent cardia
GERD
Pyloric ring
"""
    )

    text = ""

    for segment in segments:
        text += segment.text + " "

    print("=" * 60)
    print("TRANSCRIPT")
    print("=" * 60)
    print(text)

    # ============================================================
    # SPLIT TRANSCRIPT INTO SENTENCES / MEDICAL FINDINGS
    # ============================================================

    text = re.sub(r"\s+", " ", text).strip()

    text = re.sub(
        r"\s+(?=number\s+(?:one|two|three|four|five|six|seven|eight|nine|ten)\b)",
        "\n",
        text,
        flags=re.IGNORECASE
    )

    parts = re.split(
        r"(?<=[.!?])\s+",
        text
    )

    sentences = []

    for part in parts:

        part = part.strip()

        if part:
            sentences.append(part)

    print()
    print("=" * 60)
    print("SPLIT SENTENCES / MEDICAL FINDINGS")
    print("=" * 60)

    for i, sentence in enumerate(sentences, start=1):
        print(f"\n{i}. {sentence}")

    # ============================================================
    # RAG + QWEN FOR EACH SENTENCE / MEDICAL FINDING
    # ============================================================

    corrected_sentences = []

    for sentence in sentences:

        results = search_medical_phrases(
            sentence,
            top_k=5
        )

        rag_context = "\n".join(
            result.payload.get("text", "")
            for result in results
            if result.payload
        )

        print()
        print("=" * 60)
        print("CURRENT SENTENCE")
        print("=" * 60)
        print(sentence)

        print()
        print("=" * 60)
        print("RAG RESULTS")
        print("=" * 60)

        for i, result in enumerate(results, start=1):
            print(f"\n#{i}  Score: {result.score:.4f}")
            print(result.payload.get("text", ""))

        prompt = f"""
You are a medical transcription editor.

Your ONLY task is to correct obvious speech recognition mistakes in the transcript
using the retrieved medical phrases as reference.

The retrieved phrases come from previous medical reports.
They are examples for correcting terminology, NOT additional findings.

Rules:

1. Do NOT summarize.
2. Do NOT rewrite.
3. Do NOT paraphrase.
4. Do NOT improve the wording.
5. Do NOT infer or guess missing information.
6. Do NOT add medical findings.
7. Do NOT add information just because it appears in the retrieved phrases.
8. Do NOT replace terms with synonyms unless the transcript clearly contains an
   obvious speech recognition error.
9. Preserve every medical statement from the transcript.
10. The retrieved phrases may only help identify obvious medical terminology errors.
11. The ONLY allowed changes are:
   - Correct capitalization.
   - Correct punctuation.
   - Correct obvious speech recognition mistakes.
   - Split the text into logical sections.
12. NEVER add words that are not supported by the transcript.
13. NEVER explain anything.
14. Return plain text only.
15. No markdown.
16. No **.
17. No #.
18. If the physician dictates numbered findings such as "number one", "number two",
    "first", "second", etc., convert them into:
    1)
    2)

Retrieved medical phrases:

{rag_context}

Transcript:

{sentence}
"""

        response = chat(
            model="qwen2.5:7b",
            messages=[
                {
                    "role": "user",
                    "content": prompt
                }
            ]
        )

        formatted_sentence = response.message.content.strip()

        if formatted_sentence.startswith("```"):
            formatted_sentence = formatted_sentence.split("\n", 1)[1]

        if formatted_sentence.endswith("```"):
            formatted_sentence = formatted_sentence[:-3]

        formatted_sentence = formatted_sentence.strip()

        print()
        print("=" * 60)
        print("FORMATTED SENTENCE")
        print("=" * 60)
        print(formatted_sentence)

        corrected_sentences.append(formatted_sentence)

    # ============================================================
    # COMBINE CORRECTED SENTENCES
    # ============================================================

    formatted_report = "\n\n".join(
        corrected_sentences
    )

    print()
    print("=" * 60)
    print("FORMATTED REPORT")
    print("=" * 60)
    print(formatted_report)

    os.makedirs("output", exist_ok=True)

    with open(
        "output/formatted_report.txt",
        "w",
        encoding="utf-8"
    ) as f:
        f.write(formatted_report)

    print("Formatted report saved.")

    # ---------------------------------
    # Create DOCX
    # ---------------------------------

    document = Document()

    style = document.styles["Normal"]
    style.font.name = "Times New Roman"
    style.font.size = Pt(12)

    # Hospital Header
    p = document.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER

    run = p.add_run("____________________________________________")
    run.bold = True
    run.font.size = Pt(14)

    document.add_paragraph()

    # Name & Date
    table = document.add_table(rows=1, cols=2)
    table.autofit = True

    table.cell(0, 0).text = "Name: _______________________"
    table.cell(0, 1).text = "Date: _______________________"

    document.add_paragraph()

    # Report
    for line in formatted_report.splitlines():
        document.add_paragraph(line)

    # Blank lines
    for _ in range(4):
        document.add_paragraph()

    # Signature
    p = document.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.RIGHT

    run = p.add_run("Endoscopist")
    run.bold = True
    run.font.size = Pt(12)

    document.add_paragraph()

    p = document.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    p.add_run("___________________")

    os.makedirs("output", exist_ok=True)

    output_file = "output/report.docx"

    document.save(output_file)

    print()
    print("=" * 60)
    print("REPORT GENERATED")
    print("=" * 60)
    print(output_file)

    return output_file