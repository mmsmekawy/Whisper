from fastapi import FastAPI, UploadFile, File
from fastapi.responses import Response
from fastapi.middleware.cors import CORSMiddleware

import shutil
import os

from report_generator import generate_report

app = FastAPI(title="Medical Report Generator API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:4200"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.post("/generate-report")
async def generate(audio: UploadFile = File(...)):

    # Create temp folder
    os.makedirs("temp", exist_ok=True)

    # Save uploaded audio
    audio_path = os.path.join("temp", audio.filename)

    with open(audio_path, "wb") as buffer:
        shutil.copyfileobj(audio.file, buffer)

    # Generate the report
    report_path = generate_report(audio_path)

    # Read the generated file
    with open(report_path, "rb") as f:
        file_bytes = f.read()

    # Return it to Angular
    return Response(
        content=file_bytes,
        media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        headers={
            "Content-Disposition": 'attachment; filename="report.docx"'
        }
    )