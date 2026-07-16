from faster_whisper import WhisperModel
from ollama import chat
from jinja2 import Environment, FileSystemLoader
import webbrowser
import os

# ---------------------------------
# Whisper
# ---------------------------------

model = WhisperModel(
    "large-v3",
    device="cpu",
    compute_type="int8"
)

segments, info = model.transcribe(
    "audio3.mpeg",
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
"""
)

text = ""

for segment in segments:
    text += segment.text + " "

print("=" * 60)
print("TRANSCRIPT")
print("=" * 60)
print(text)

# ---------------------------------
# Prompt
# ---------------------------------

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

Transcript:

{text}
"""
# ---------------------------------
# Local LLM
# ---------------------------------

response = chat(
    model="qwen2.5:3b",
    messages=[
        {
            "role": "user",
            "content": prompt
        }
    ]
)

formatted_report = response.message.content.strip()

# Remove markdown if present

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
# ---------------------------------
# Save report
# ---------------------------------

os.makedirs("output", exist_ok=True)

with open(
    "output/formatted_report.txt",
    "w",
    encoding="utf-8"
) as f:
    f.write(formatted_report)

print()
print("Formatted report saved.")

# ---------------------------------
# HTML
# ---------------------------------

env = Environment(
    loader=FileSystemLoader("templates")
)

template = env.get_template("report_template.html")

html = template.render(
    formatted_report=formatted_report
)

with open(
    "output/report.html",
    "w",
    encoding="utf-8"
) as f:
    f.write(html)

print("HTML report generated.")

# ---------------------------------
# Open report
# ---------------------------------

html_path = os.path.abspath("output/report.html")

webbrowser.open(
    f"file://{html_path}"
)

print()
print("=" * 60)
print("DONE")
print("=" * 60)