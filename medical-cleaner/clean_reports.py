import json
import os
import re
from pathlib import Path

import requests
from docx import Document


# ============================================================
# CONFIG
# ============================================================

# ============================================================
# CONFIG
# ============================================================

INPUT_FOLDER = Path("./input")
OUTPUT_FOLDER = Path("./output")

OLLAMA_URL = os.getenv(
    "OLLAMA_URL",
    "http://localhost:11434/api/generate"
)

MODEL = "qwen2.5:7b"    
# ============================================================
# PROMPT
# ============================================================
SYSTEM_PROMPT = """
You are a medical report normalization and structuring system.

Convert the provided medical report into the exact JSON structure below.

RULES:

1. Do NOT invent information.
2. Do NOT infer diagnoses or findings.
3. Do NOT remove medically relevant information.
4. Preserve measurements, numbers, units, anatomical locations,
   medical terminology, positive findings, negative findings,
   and clinical meaning.
5. Fix only obvious spelling, grammar, spacing, formatting, or
   transcription errors when the intended meaning is unambiguous.
6. Do NOT rewrite the report using medical knowledge.
7. Preserve diagnostic uncertainty exactly.
   Words such as "possible", "suggestive of", "favoring", "likely",
   "cannot be excluded", etc. must NOT become definitive diagnoses.
8. Remove only accidental OCR/transcription duplication.
9. Do NOT create information that is not explicitly present.
10. Do NOT generate a conclusion from the findings.
11. The "conclusion" must contain the actual explicit conclusion
    from the report.
12. If there is no explicit conclusion, return null.
13. Return ONLY valid JSON. No markdown. No explanation.

LANGUAGE:

Preserve the original language of the medical content.
Do not translate unless necessary for normalization.

JSON STRUCTURE:

{
  "date": null,
  "report_type": null,
  "findings": [],
  "conclusion": null
}

FINDINGS:

Each finding MUST have exactly:

{
  "section": "...",
  "text": "..."
}

ALLOWED SECTIONS:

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
- pylorus
- other

SECTION RULES:

Classify a finding according to the anatomical structure explicitly
described in the finding.

- PD / MPD → pancreatic_duct
- CBD / common bile duct → bile_duct
- IHBR → bile_duct
- SV / SMV / PV / SMA → vessels
- celiac axis → vessels
- common hepatic artery → vessels
- peripancreatic lymphadenopathy → lymph_nodes
- ampullary mass → ampulla
- pancreatic head/body/neck/tail → pancreas

If a finding involves multiple structures, classify it according to
the PRIMARY structure being described and preserve references to
the other structures in the text.

If the anatomical section cannot be determined confidently, use "other".

TEXT RULES:

Preserve the complete medical meaning of the original finding.

You may correct obvious errors such as:

"PD is mildly dilated (3mm)."

to:

"PD is mildly dilated (3 mm)."

Do NOT:
- change measurements
- change numbers
- change anatomical locations
- remove negative findings
- remove uncertainty
- strengthen or weaken diagnoses
- add medical information
- summarize away relevant information

DATE:

Extract only if explicitly present.
Normalize only obvious formatting differences.

REPORT TYPE:

Extract only if explicitly present.
Do not infer it.

FINAL CHECK:

Before returning the JSON:
- every finding must come from the source report
- no information is invented
- no medically relevant information is removed
- diagnostic uncertainty is preserved
- the conclusion is not generated
- the JSON is valid

Return ONLY the JSON object.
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
        "date",
        "report_type",
        "findings",
        "conclusion",
    ]

    # Check top-level fields
    for field in required_fields:
        if field not in data:
            raise ValueError(
                f"Missing required field: {field}"
            )

    # Check top-level types
    if data["date"] is not None and not isinstance(data["date"], str):
        raise ValueError(
            "'date' must be a string or null"
        )

    if data["report_type"] is not None and not isinstance(data["report_type"], str):
        raise ValueError(
            "'report_type' must be a string or null"
        )

    if data["conclusion"] is not None and not isinstance(data["conclusion"], str):
        raise ValueError(
            "'conclusion' must be a string or null"
        )

    if not isinstance(data["findings"], list):
        raise ValueError(
            "'findings' must be an array"
        )

    # Allowed anatomical sections
    allowed_sections = {
        "pancreas",
        "ampulla",
        "duodenum",
        "stomach",
        "esophagus",
        "bile_duct",
        "pancreatic_duct",
        "lymph_nodes",
        "vessels",
        "liver",
        "gallbladder",
        "colon",
        "rectum",
        "pylorus",
        "omentum",
        "other",
    }

    # Validate each finding
    for i, finding in enumerate(data["findings"]):

        if not isinstance(finding, dict):
            raise ValueError(
                f"Finding at index {i} must be an object"
            )

        required_finding_fields = [
            "section",
            "text",
        ]

        for field in required_finding_fields:
            if field not in finding:
                raise ValueError(
                    f"Finding at index {i} is missing field: {field}"
                )

        if not isinstance(finding["section"], str):
            raise ValueError(
                f"Finding at index {i}: 'section' must be a string"
            )

        if finding["section"] not in allowed_sections:
            raise ValueError(
                f"Finding at index {i}: invalid section "
                f"'{finding['section']}'"
            )

        if not isinstance(finding["text"], str):
            raise ValueError(
                f"Finding at index {i}: 'text' must be a string"
            )

        if not finding["text"].strip():
            raise ValueError(
                f"Finding at index {i}: 'text' cannot be empty"
            )

    return True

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