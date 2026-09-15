from faster_whisper import WhisperModel
from ollama import Client
import requests
import os

from docx import Document
from docx.shared import Pt
from docx.enum.text import WD_ALIGN_PARAGRAPH


# ============================================================
# CONFIG
# ============================================================

AUDIO_FILE = "audio5.mpeg"

RAG_API_URL = "http://localhost:8000/search"

OLLAMA_MODEL = "qwen2.5:7b"

TOP_K = 5

# Maximum approximate duration of one processing chunk
CHUNK_DURATION_SECONDS = 25

# Maximum number of Whisper segments inside one chunk
MAX_SEGMENTS_PER_CHUNK = 8


# ============================================================
# OLLAMA
# ============================================================

ollama_client = Client(
    host=os.getenv(
        "OLLAMA_URL",
        "http://localhost:11434"
    )
)


# ============================================================
# RAG API
# ============================================================

def search_rag(transcript: str):

    response = requests.post(
        RAG_API_URL,
        json={
            "query": transcript,
            "limit": TOP_K
        },
        timeout=60
    )

    response.raise_for_status()

    return response.json()["results"]


# ============================================================
# BUILD REFERENCES
# ============================================================

def build_references(results):

    if not results:
        return "No relevant medical references were retrieved."

    references = ""

    for i, result in enumerate(results, start=1):

        references += f"""
REFERENCE {i}
Similarity: {result.get("score", 0):.4f}
Section: {result.get("section")}
Text:
{result.get("text")}

"""

    return references


# ============================================================
# CREATE CHUNKS FROM WHISPER SEGMENTS
# ============================================================

def create_chunks(segments):

    chunks = []

    current_segments = []

    current_start = None
    current_end = None

    for segment in segments:

        segment_start = segment.start
        segment_end = segment.end

        if current_start is None:
            current_start = segment_start

        # Duration if this segment is added
        proposed_end = segment_end
        proposed_duration = proposed_end - current_start

        # ----------------------------------------------------
        # If chunk is too large, save current chunk first
        # ----------------------------------------------------

        if (
            current_segments
            and (
                proposed_duration > CHUNK_DURATION_SECONDS
                or len(current_segments) >= MAX_SEGMENTS_PER_CHUNK
            )
        ):

            chunks.append({
                "start": current_start,
                "end": current_end,
                "segments": current_segments
            })

            current_segments = []
            current_start = segment_start

        # ----------------------------------------------------
        # Add segment
        # ----------------------------------------------------

        current_segments.append(segment)

        current_end = segment_end

    # --------------------------------------------------------
    # Last chunk
    # --------------------------------------------------------

    if current_segments:

        chunks.append({
            "start": current_start,
            "end": current_end,
            "segments": current_segments
        })

    return chunks


# ============================================================
# GET CHUNK TEXT
# ============================================================

def get_chunk_text(chunk):

    text = ""

    for segment in chunk["segments"]:

        text += segment.text.strip() + " "

    return text.strip()


# ============================================================
# QWEN PROMPT
# ============================================================

def build_qwen_prompt(
    chunk_text,
    references,
    previous_context=""
):

    prompt = f"""
    You are a MEDICAL TRANSCRIPTION EDITOR.

    You are NOT a medical report writer.

    You are processing one part of a physician's dictated endoscopy report.

    There are TWO sources of text:

    SOURCE A = CURRENT PHYSICIAN TRANSCRIPT
    SOURCE B = RETRIEVED REFERENCE PHRASES

    SOURCE A IS THE ONLY SOURCE OF TRUTH.

    SOURCE B IS NOT SOURCE TEXT.
    SOURCE B IS NOT ADDITIONAL PATIENT INFORMATION.
    SOURCE B MUST NEVER OVERRIDE SOURCE A.

    ============================================================
    ABSOLUTE PRIORITY RULE
    ============================================================

    SOURCE A > EVERYTHING ELSE.

    You MUST preserve the content of SOURCE A.

    The retrieved references may ONLY help you recognize:
    - medical terminology
    - obvious Whisper transcription errors
    - spelling of medical terms
    - capitalization
    - punctuation

    The retrieved references MUST NOT be used to:
    - add words
    - remove words
    - replace complete phrases
    - replace findings
    - change findings
    - add diagnoses
    - remove diagnoses
    - infer missing information
    - complete incomplete sentences
    - make the report sound more medically correct
    - make the report sound more professional

    If SOURCE A and SOURCE B disagree:

    IGNORE SOURCE B.

    If SOURCE A contains a statement that is absent from SOURCE B:

    KEEP THE STATEMENT.

    If SOURCE B contains a statement that is absent from SOURCE A:

    DO NOT ADD IT.

    ============================================================
    PRESERVATION RULE
    ============================================================

    Every medical fact, finding, observation, measurement, location,
    condition, adjective, negation, and qualifier present in SOURCE A
    MUST remain in the output.

    DO NOT DELETE CONTENT FROM SOURCE A.

    DO NOT SHORTEN SOURCE A.

    DO NOT SUMMARIZE SOURCE A.

    DO NOT paraphrase SOURCE A.

    DO NOT rewrite SOURCE A into a more natural medical sentence.

    The output must contain the same medical content as SOURCE A,
    with only the explicitly allowed corrections described below.

    ============================================================
    ALLOWED CORRECTIONS
    ============================================================

    You may ONLY:

    1. Correct capitalization.

    2. Correct punctuation.

    3. Correct obvious Whisper transcription errors when the intended
    word is highly clear.

    Example:

    "colonscopy"
    →
    "colonoscopy"

    4. Correct an obvious medical terminology recognition error when
    the intended term is strongly supported by the transcript itself
    or by a retrieved reference.

    Example:

    "incompetent cardia"
    may remain:
    "incompetent cardia"

    5. Convert dictated numbering:

    "number one"
    "number two"
    "first"
    "second"

    into:

    1)
    2)

    while preserving the actual wording of the finding.

    ============================================================
    DO NOT CHANGE MEANING
    ============================================================

    You MUST NOT change:

    - positive → negative
    - negative → positive
    - normal → abnormal
    - abnormal → normal
    - present → absent
    - absent → present
    - mild → severe
    - severe → mild
    - proximal → distal
    - left → right
    - right → left
    - first → second
    - second → first
    - any anatomical location
    - any measurement
    - any number
    - any grade
    - any classification
    - any diagnosis
    - any condition
    - any qualifier

    Never infer a missing word.

    Never complete a medical finding using the references.

    ============================================================
    RETRIEVAL IS REFERENCE ONLY
    ============================================================

    The retrieved references are examples from OTHER reports.

    They may describe OTHER PATIENTS.

    Therefore:

    NEVER copy a finding from a reference into the current report
    unless that finding is explicitly present in SOURCE A.

    NEVER assume that because a retrieved phrase is similar,
    the physician dictated the same phrase.

    NEVER prefer the retrieved phrase because it sounds more
    professional, complete, grammatical, or medically likely.

    ============================================================
    VERY IMPORTANT EXAMPLE
    ============================================================

    SOURCE A:

    "The stomach showed mild gastritis"

    REFERENCE:

    "The stomach showed severe erosive gastritis with multiple ulcers"

    CORRECT OUTPUT:

    "The stomach showed mild gastritis"

    WRONG OUTPUT:

    "The stomach showed severe erosive gastritis with multiple ulcers"

    ============================================================
    ANOTHER EXAMPLE
    ============================================================

    SOURCE A:

    "Duodenum showed normal bulb"

    REFERENCE:

    "Duodenum showed normal bulb, second part is free"

    CORRECT OUTPUT:

    "Duodenum showed normal bulb"

    WRONG OUTPUT:

    "Duodenum showed normal bulb, second part is free"

    The reference MUST NOT complete the physician's statement.

    ============================================================
    ANOTHER EXAMPLE
    ============================================================

    SOURCE A:

    "Incompetent cardia gastritis"

    REFERENCE:

    "Incompetent cardia with gastritis"

    You may correct obvious wording/capitalization if appropriate,
    but you MUST NOT add words merely because they appear in the reference.

    ============================================================
    NO HALLUCINATION
    ============================================================

    If you are uncertain whether a correction is valid:

    DO NOT CORRECT IT.

    Keep the original transcript wording.

    It is better to preserve a possibly incorrect Whisper word
    than to invent a medical finding.

    ============================================================
    OUTPUT REQUIREMENTS
    ============================================================

    Return ONLY the corrected transcript for this chunk.

    Do NOT provide:
    - explanations
    - reasoning
    - comments
    - summaries
    - conclusions
    - diagnoses
    - recommendations
    - markdown
    - bullet points unless they correspond to dictated numbering
    - information from the references

    Do NOT mention SOURCE A.
    Do NOT mention SOURCE B.
    Do NOT mention RAG.
    Do NOT mention the retrieved references.

    ============================================================
    PREVIOUS CHUNK
    ============================================================

    {previous_context}

    The previous chunk is provided ONLY to understand continuity.

    It is NOT permission to copy information into the current chunk.

    Do not copy findings from the previous chunk into the current chunk.

    ============================================================
    SOURCE A — CURRENT PHYSICIAN TRANSCRIPT
    ============================================================

    {chunk_text}

    ============================================================
    SOURCE B — RETRIEVED REFERENCE PHRASES
    ============================================================

    {references}

    ============================================================
    FINAL OUTPUT
    ============================================================
    """
    return prompt


# ============================================================
# PROCESS ONE CHUNK
# ============================================================

def process_chunk(
    chunk,
    chunk_number,
    total_chunks,
    previous_context=""
):

    chunk_text = get_chunk_text(chunk)

    print()
    print("=" * 70)
    print(
        f"PROCESSING CHUNK {chunk_number}/{total_chunks}"
    )
    print("=" * 70)

    print(
        f"Time: "
        f"{chunk['start']:.2f}s → "
        f"{chunk['end']:.2f}s"
    )

    print()
    print("TRANSCRIPT:")
    print(chunk_text)

    # --------------------------------------------------------
    # RAG
    # --------------------------------------------------------

    print()
    print("Searching RAG...")

    retrieved_results = search_rag(chunk_text)

    print(
        f"Retrieved {len(retrieved_results)} references."
    )

    for i, result in enumerate(
        retrieved_results,
        start=1
    ):

        print(
            f"{i}. "
            f"{result.get('score', 0):.4f} - "
            f"{result.get('text')}"
        )

    # --------------------------------------------------------
    # References
    # --------------------------------------------------------

    references = build_references(
        retrieved_results
    )

    # --------------------------------------------------------
    # Qwen
    # --------------------------------------------------------

    prompt = build_qwen_prompt(
        chunk_text=chunk_text,
        references=references,
        previous_context=previous_context
    )

    print()
    print("Sending chunk to Qwen...")

    response = ollama_client.chat(
        model=OLLAMA_MODEL,
        messages=[
            {
                "role": "user",
                "content": prompt
            }
        ]
    )

    result = response.message.content.strip()

    # --------------------------------------------------------
    # Remove accidental markdown fences
    # --------------------------------------------------------

    if result.startswith("```"):

        lines = result.splitlines()

        if len(lines) >= 2:
            lines = lines[1:]

        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]

        result = "\n".join(lines).strip()

    print()
    print("QWEN RESULT:")
    print(result)

    return result


# ============================================================
# WHISPER
# ============================================================

print("=" * 70)
print("LOADING WHISPER")
print("=" * 70)

whisper_model = WhisperModel(
    "large-v3",
    device="cpu",
    compute_type="int8"
)

print("Whisper loaded.")


# ============================================================
# TRANSCRIBE
# ============================================================

print()
print("=" * 70)
print("TRANSCRIBING AUDIO")
print("=" * 70)

segments_generator, info = whisper_model.transcribe(
    AUDIO_FILE,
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
Cardia
Gastric mucosa
Duodenal bulb
Second part of duodenum
"""

)

# Convert generator to list
segments = list(segments_generator)


# ============================================================
# RAW TRANSCRIPT
# ============================================================

full_text = ""

for segment in segments:

    full_text += segment.text.strip() + " "

full_text = full_text.strip()


print()
print("=" * 70)
print("RAW TRANSCRIPT")
print("=" * 70)

print(full_text)


# ============================================================
# CREATE PROCESSING CHUNKS
# ============================================================

chunks = create_chunks(
    segments
)

print()
print("=" * 70)
print("CHUNKS")
print("=" * 70)

print(
    f"Created {len(chunks)} processing chunks."
)

for i, chunk in enumerate(
    chunks,
    start=1
):

    print(
        f"Chunk {i}: "
        f"{chunk['start']:.2f}s → "
        f"{chunk['end']:.2f}s"
    )

    print(
        get_chunk_text(chunk)
    )

    print("-" * 70)


# ============================================================
# QUEUE PROCESSING
# ============================================================

print()
print("=" * 70)
print("STARTING QUEUE")
print("=" * 70)


processed_parts = []

previous_context = ""


for index, chunk in enumerate(
    chunks,
    start=1
):

    result = process_chunk(
        chunk=chunk,
        chunk_number=index,
        total_chunks=len(chunks),
        previous_context=previous_context
    )

    processed_parts.append(result)

    # --------------------------------------------------------
    # Give Qwen a SMALL amount of previous context.
    #
    # This helps maintain continuity between chunks without
    # sending the entire report every time.
    # --------------------------------------------------------

    previous_context = result


# ============================================================
# COMBINE RESULTS
# ============================================================

formatted_report = "\n\n".join(
    processed_parts
).strip()


# ============================================================
# FINAL REPORT
# ============================================================

print()
print("=" * 70)
print("FINAL FORMATTED REPORT")
print("=" * 70)

print(formatted_report)


# ============================================================
# SAVE TEXT
# ============================================================

os.makedirs(
    "output",
    exist_ok=True
)

text_output_file = (
    "output/formatted_report.txt"
)

with open(
    text_output_file,
    "w",
    encoding="utf-8"
) as f:

    f.write(formatted_report)


print()
print(
    f"Formatted report saved: "
    f"{text_output_file}"
)


# ============================================================
# CREATE DOCX
# ============================================================

document = Document()


# ------------------------------------------------------------
# Normal style
# ------------------------------------------------------------

style = document.styles["Normal"]

style.font.name = "Times New Roman"
style.font.size = Pt(12)


# ------------------------------------------------------------
# Hospital Header
# ------------------------------------------------------------

p = document.add_paragraph()

p.alignment = WD_ALIGN_PARAGRAPH.CENTER

run = p.add_run(
    "____________________________________________"
)

run.bold = True
run.font.size = Pt(14)


document.add_paragraph()


# ------------------------------------------------------------
# Name & Date
# ------------------------------------------------------------

table = document.add_table(
    rows=1,
    cols=2
)

table.autofit = True


table.cell(
    0,
    0
).text = (
    "Name: _______________________"
)


table.cell(
    0,
    1
).text = (
    "Date: _______________________"
)


document.add_paragraph()


# ------------------------------------------------------------
# Report
# ------------------------------------------------------------

for line in formatted_report.splitlines():

    document.add_paragraph(
        line
    )


# ------------------------------------------------------------
# Space before signature
# ------------------------------------------------------------

for _ in range(4):

    document.add_paragraph()


# ------------------------------------------------------------
# Endoscopist
# ------------------------------------------------------------

p = document.add_paragraph()

p.alignment = WD_ALIGN_PARAGRAPH.RIGHT


run = p.add_run(
    "Endoscopist"
)

run.bold = True
run.font.size = Pt(12)


document.add_paragraph()


p = document.add_paragraph()

p.alignment = WD_ALIGN_PARAGRAPH.RIGHT

p.add_run(
    "___________________"
)


# ============================================================
# SAVE DOCX
# ============================================================

output_file = (
    "output/report.docx"
)

document.save(
    output_file
)


print()
print("=" * 70)
print("DONE")
print("=" * 70)

print(
    f"Report: {output_file}"
)