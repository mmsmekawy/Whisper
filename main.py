from faster_whisper import WhisperModel
from openai import OpenAI
import json
from jinja2 import Environment, FileSystemLoader
import webbrowser
import os

USE_AUDIO = True
# Groq client
client = OpenAI(
    api_key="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",
    base_url="https://api.groq.com/openai/v1"
)

if USE_AUDIO:

    # Load Whisper
    model = WhisperModel(
        "large-v3",
        device="cpu",
        compute_type="int8"
    )

    # Transcribe audio
    segments, info = model.transcribe(
    "audio1.mpeg",
    language="en",
    beam_size=5,
    vad_filter=True,
    initial_prompt="""
    This is a physician dictating an upper gastrointestinal endoscopy report.

    Common medical terms include:
    esophagus
    stomach
    fundus
    proximal lesser curve
    antrum
    gastric mucosa
    pylorus
    duodenum
    gastritis
    erosive gastritis
    gastric ulcer
    biopsy
    varices
    dyspepsia
    reflux
    Barrett's esophagus
    proton pump inhibitor
    Midazolam
    Fentanyl
    """
)
    # segments, info = model.transcribe("audio1.mpeg")

    text = ""

    for segment in segments:
        text += segment.text + " "

else:

    text = """
Indication for examination: Persistent upper abdominal pain and chronic acid reflux.

Procedure performed: Upper gastrointestinal endoscopy.

Procedure details: After obtaining informed consent, the patient was placed in the left lateral position. Conscious sedation was administered using intravenous Midazolam 5 milligrams and Fentanyl 100 micrograms. The endoscope was introduced through the mouth and advanced under direct visualization into the esophagus, stomach and duodenum. The patient tolerated the procedure well without complications.

Medications:
Midazolam 5 mg IV
Fentanyl 100 mcg IV

Findings:

Esophagus:
Normal. No evidence of esophagitis, ulceration or varices.

Fundus and proximal lesser curve:
Normal.

Antrum:
Mild erythema consistent with mild gastritis.

Whole gastric mucosa:
Otherwise normal.

Pylorus:
Patent and normal.

Conclusions:
Mild antral gastritis.
Otherwise normal upper gastrointestinal endoscopy.

Recommendations:
Begin proton pump inhibitor therapy once daily for eight weeks.
Avoid NSAIDs.
Follow up in four weeks.
"""

print("Transcript:")
print(text)

# Send to Groq
# Read the JSON schema
with open("schemas/endoscopy_schema.json", "r", encoding="utf-8") as f:
    schema = json.load(f)

prompt = f"""
You are an expert gastroenterologist and medical documentation assistant.

You will receive a transcript of a physician dictating an upper gastrointestinal endoscopy report.

Your task is to extract the information from the transcript and return ONLY a valid JSON object.

Rules:
1. Return ONLY valid JSON.
2. Do NOT wrap the JSON in markdown.
3. Do NOT include explanations.
4. Do NOT add fields that are not in the schema.
5. Keep exactly the same JSON structure.
6. If a value is not mentioned, leave it as:
   - "" for strings
   - [] for arrays
7. Do not guess or invent information.
8. Preserve the medical terminology from the transcript whenever possible.

JSON Schema:

{json.dumps(schema, indent=2)}

Transcript:

{text}
"""

response = client.chat.completions.create(
    model="llama-3.3-70b-versatile",
    messages=[
        {
            "role": "user",
            "content": prompt
        }
    ]
)

# Get the JSON returned by the model
json_text = response.choices[0].message.content

# Convert it to a Python dictionary
report = json.loads(json_text)

# Save the JSON
with open("output/report.json", "w", encoding="utf-8") as f:
    json.dump(report, f, indent=4, ensure_ascii=False)

print("\nGenerated JSON:\n")
print(json.dumps(report, indent=4, ensure_ascii=False))

#for html
env = Environment(loader=FileSystemLoader("templates"))

template = env.get_template("report_template.html")

html = template.render(**report)

with open("output/report.html", "w", encoding="utf-8") as f:
    f.write(html)

print("\nHTML report saved to output/report.html")

html_path = os.path.abspath("output/report.html")
webbrowser.open(f"file://{html_path}")