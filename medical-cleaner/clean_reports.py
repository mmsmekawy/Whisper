import json
import re
from pathlib import Path

import requests
from docx import Document


# ============================================================
# CONFIG
# ============================================================

INPUT_FOLDER = Path("./input")
OUTPUT_FOLDER = Path("./output")

OLLAMA_URL = "http://localhost:11434/api/generate"
MODEL = "qwen2.5:7b"


# ============================================================
# PROMPT
# ============================================================

SYSTEM_PROMPT = """
You are a medical report normalization and structuring system.

Your job is to CLEAN and STRUCTURE medical reports while preserving their
original medical meaning.

IMPORTANT RULES:

1. Do NOT invent information.
2. Do NOT infer diagnoses that are not explicitly stated.
3. Do NOT add medical information.
4. Do NOT remove medically relevant information.
5. Preserve measurements, numbers, units, anatomical locations,
   medical terminology, and clinical meaning exactly.
6. Fix obvious spelling, grammar, formatting, and transcription
   problems only when the intended meaning is clear.
7. Remove duplicated text.
8. Separate information into the appropriate anatomical sections.
9. If a section is not present in the original report, do not create it.
10. If you are uncertain about a value, preserve the original wording
    rather than guessing.
11. The "conclusion" must contain the actual conclusion from the report.
12. Do not convert a possibility into a confirmed diagnosis.
13. Do not turn "favoring", "suggestive of", "cannot be excluded",
    "possible", "likely", "suspicious for", etc. into a definitive diagnosis.
14. Do not change the clinical certainty expressed by the original doctor.
15. Do not add information based on medical knowledge that is not present
    in the report.
16. Return ONLY valid JSON.
17. Do not return markdown.
18. Do not explain your answer outside the JSON.

LANGUAGE:

The report may contain English, Arabic, or both.

Preserve the original language of the medical content whenever possible.
Do not translate medical content unless necessary for normalization.

JSON STRUCTURE:

Use this exact JSON structure:

{
  "hospital": null,
  "patient_name": null,
  "date": null,
  "report_type": null,
  "findings": [],
  "conclusion": null,
  "endoscopist": null
}

FINDINGS:

The "findings" field must be an array of objects.

Each finding object must have exactly:

{
  "section": "...",
  "text": "..."
}

Possible section names:

- pancreas
- ampulla
- duodenum
- stomach
- esophagus
- bile_duct
- pancreatic_duct
- lymph_nodes
- vessels
- liver
- gallbladder
- colon
- rectum
- other

SECTION CLASSIFICATION RULES:

Classify each finding according to the anatomical structure explicitly
mentioned in that finding.

Do NOT classify a finding based on its position in the original document.

Specific terminology rules:

- "PD" means pancreatic duct.
- "MPD" means main pancreatic duct.
- "CBD" means common bile duct.
- "IHBR" means intrahepatic biliary radicals and belongs to bile_duct.
- "SV" means splenic vein and belongs to vessels.
- "SMV" means superior mesenteric vein and belongs to vessels.
- "PV" means portal vein and belongs to vessels.
- "SMA" means superior mesenteric artery and belongs to vessels.
- "celiac axis" belongs to vessels.
- "common hepatic artery" belongs to vessels.
- Peripancreatic lymphadenopathy belongs to lymph_nodes.
- An ampullary mass belongs to ampulla.
- A mass explicitly located in the pancreatic body, head, neck, or tail
  belongs to pancreas.

If a finding involves multiple anatomical structures, classify it according
to the PRIMARY structure being described. Preserve references to the other
structures inside the "text".

If the anatomical structure cannot be confidently classified, use "other".
Never guess a section.

TEXT PRESERVATION:

The "text" value must preserve all medically relevant information from the
original finding.

You may correct:
- obvious spelling mistakes
- obvious grammar mistakes
- obvious formatting problems
- obvious transcription mistakes when the intended word is unambiguous

You must NOT:
- change measurements
- change numerical values
- change anatomical locations
- change medical terminology
- remove uncertainty
- strengthen or weaken a diagnosis
- summarize away medically relevant details

For example:

Original:
"PD is mildly dilated (3mm)."

Correct:
{
  "section": "pancreatic_duct",
  "text": "PD is mildly dilated (3 mm)."
}

Incorrect:
{
  "section": "duodenum",
  "text": "PD is mildly dilated (3 mm)."
}

CONCLUSION:

Copy the medical meaning of the original conclusion faithfully.

Do not generate a new conclusion from the findings.

If the report has no explicit conclusion, return null.

PATIENT INFORMATION:

Only extract patient_name if it is explicitly present.

Do not guess patient information from the filename.

HOSPITAL:

Only extract the hospital if explicitly present in the report.

DATE:

Preserve the original date value. Normalize only obvious formatting differences
such as 1/1/2024 to 01/01/2024 if the meaning is completely unambiguous.

ENDOSCOPIST:

Extract the endoscopist exactly from the report, with only obvious formatting
corrections.

FINAL REQUIREMENT:

Return ONLY the JSON object.

No markdown.
No comments.
No explanations.
No additional fields.
"""


# ============================================================
# DOCX READER
# ============================================================

def read_docx(file_path: Path) -> str:
    """
    Extract text from paragraphs and tables.
    """

    document = Document(file_path)

    parts = []

    # Paragraphs
    for paragraph in document.paragraphs:
        text = paragraph.text.strip()

        if text:
            parts.append(text)

    # Tables
    for table in document.tables:
        for row in table.rows:
            cells = []

            for cell in row.cells:
                text = cell.text.strip()

                if text:
                    cells.append(text)

            if cells:
                parts.append(" | ".join(cells))

    return "\n".join(parts)


# ============================================================
# CLEAN TEXT BEFORE SENDING
# ============================================================

def normalize_text(text: str) -> str:
    """
    Basic text cleanup.
    Do NOT perform medical transformations here.
    """

    # Normalize line endings
    text = text.replace("\r\n", "\n")
    text = text.replace("\r", "\n")

    # Remove excessive spaces
    text = re.sub(r"[ \t]+", " ", text)

    # Remove excessive blank lines
    text = re.sub(r"\n{3,}", "\n\n", text)

    return text.strip()


# ============================================================
# QWEN / OLLAMA
# ============================================================

def send_to_qwen(report_text: str) -> dict:

    prompt = f"""
{SYSTEM_PROMPT}

Here is the original medical report:

---------------- REPORT START ----------------

{report_text}

---------------- REPORT END ----------------

Now return ONLY the JSON object.
"""

    payload = {
        "model": MODEL,
        "prompt": prompt,
        "stream": False,
        "format": "json",
        "options": {
            "temperature": 0
        }
    }

    response = requests.post(
        OLLAMA_URL,
        json=payload,
        timeout=800
    )

    response.raise_for_status()

    result = response.json()

    qwen_response = result.get("response", "").strip()

    if not qwen_response:
        raise ValueError("Qwen returned an empty response")

    try:
        return json.loads(qwen_response)

    except json.JSONDecodeError as e:
        print("\nQwen returned invalid JSON:")
        print(qwen_response)

        raise ValueError(
            f"Could not parse Qwen response as JSON: {e}"
        )


# ============================================================
# VALIDATION
# ============================================================

def validate_result(data: dict):

    required_fields = [
        "hospital",
        "patient_name",
        "date",
        "report_type",
        "findings",
        "conclusion",
        "endoscopist"
    ]

    for field in required_fields:

        if field not in data:
            raise ValueError(
                f"Missing required field: {field}"
            )

    if not isinstance(data["findings"], list):
        raise ValueError(
            "'findings' must be an array"
        )


# ============================================================
# PROCESS ONE FILE
# ============================================================

def process_file(file_path: Path):

    print(f"\nProcessing: {file_path.name}")

    # Read Word
    raw_text = read_docx(file_path)

    if not raw_text:
        print("  ⚠ Empty document")
        return

    print(f"  Extracted {len(raw_text)} characters")

    # Basic cleanup
    cleaned_text = normalize_text(raw_text)

    # Qwen
    result = send_to_qwen(cleaned_text)

    # Validate
    validate_result(result)

    # Output filename
    output_file = OUTPUT_FOLDER / f"{file_path.stem}.json"

    # Save
    with open(
        output_file,
        "w",
        encoding="utf-8"
    ) as f:

        json.dump(
            result,
            f,
            ensure_ascii=False,
            indent=2
        )

    print(f"  ✓ Saved: {output_file}")


# ============================================================
# MAIN
# ============================================================

def main():

    INPUT_FOLDER.mkdir(
        parents=True,
        exist_ok=True
    )

    OUTPUT_FOLDER.mkdir(
        parents=True,
        exist_ok=True
    )

    files = list(
        INPUT_FOLDER.glob("*.docx")
    )

    if not files:
        print(
            f"No .docx files found in {INPUT_FOLDER}"
        )
        return

    print(f"Found {len(files)} Word files.")

    success = 0
    failed = 0

    for file_path in files:

        try:

            process_file(file_path)

            success += 1

        except Exception as e:

            failed += 1

            print(
                f"  ✗ ERROR: {e}"
            )

    print("\n==============================")
    print("Finished")
    print("==============================")
    print(f"Success: {success}")
    print(f"Failed:  {failed}")
    print(f"Output:  {OUTPUT_FOLDER.resolve()}")


if __name__ == "__main__":
    main()