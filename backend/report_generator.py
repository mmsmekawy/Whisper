from faster_whisper import WhisperModel
# from ollama import chat
from openai import OpenAI
from docx import Document
from docx.shared import Pt
from docx.enum.text import WD_ALIGN_PARAGRAPH

import os
client = OpenAI(
    base_url="http://127.0.0.1:1234/v1",
    api_key="lm-studio"
)
print("Loading Whisper model...")

model = WhisperModel(
    "large-v3",
    device="cpu",
    compute_type="int8"
)

print("Whisper model loaded.")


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

    prompt = f"""
You are a medical transcription editor.

Your ONLY task is to format the transcript.

Rules:

1. Do NOT summarize.
2. Do NOT rewrite.
3. Do NOT paraphrase.
4. Do NOT improve the wording.
5. Do NOT infer or guess missing information.
6. Do NOT add any medical knowledge.
7. Do NOT replace terms with synonyms.
8. Preserve every medical statement exactly as dictated.
9. The ONLY allowed changes are:
   - Correct capitalization.
   - Correct punctuation.
   - Correct obvious speech recognition mistakes (for example "colonscopy" → "colonoscopy").
   - Split the text into logical sections.
10. NEVER add words that are not present in the transcript.
11. NEVER explain anything.
12. Return plain text only.
13. No markdown.
14. No **.
15. No #.
16. If the physician dictates numbered findings such as "number one", "number two", "first", "second", etc., convert them into:
    1)
    2)
    while preserving the original wording after the number.

Transcript:

{text}
"""

    # response = chat(
    #     model="qwen2.5:7b",
    #     messages=[
    #         {
    #             "role": "user",
    #             "content": prompt
    #         }
    #     ]
    # )

    # formatted_report = response.message.content.strip()
    response = client.chat.completions.create(
    model="qwen2-7b-instruct",
    messages=[
        {
            "role": "user",
            "content": prompt
        }
    ],
    temperature=0
    )

    formatted_report = response.choices[0].message.content.strip()

    if formatted_report.startswith("```"):
        formatted_report = formatted_report.split("\n", 1)[1]

    if formatted_report.endswith("```"):
        formatted_report = formatted_report[:-3]

    formatted_report = formatted_report.strip()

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