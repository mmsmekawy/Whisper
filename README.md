# EndoSight — AI-Assisted Endoscopy Report Generator

<p align="center">
  <strong>From endoscopy voice notes to structured medical reports.</strong>
  <br/>
  An AI-powered reporting system designed to help clinicians turn spoken endoscopy findings into clear, structured, editable reports.
  <br/><br/>
  <a href="https://medreport-tawny.vercel.app">Live Demo</a>
  ·
  <a href="https://github.com/mmsmekawy/Whisper">GitHub Repository</a>
</p>

---

## Overview

**EndoSight** is an AI-assisted endoscopy reporting system that converts doctors' spoken findings into structured medical reports.

Instead of manually typing lengthy reports, clinicians can provide voice input, have it transcribed, and use AI to organize the information into a readable report.

The system is designed with a focus on:

- **Clinical usability:** Structured reports that are easy to review and edit.
- **Local-first processing:** Supporting local AI inference to reduce dependence on external cloud services.
- **Privacy:** Minimizing the need to send sensitive clinical information to third-party services.
- **Reliability:** Avoiding unsupported medical claims and keeping the clinician in control of the final report.

> AI-generated reports are drafts. The clinician reviews and approves the final medical documentation.

## Key Features

- **Speech-to-Text:** Transcribes spoken medical findings using Whisper Large-v3.
- **Medical Report Generation:** Converts transcribed findings into structured reports using an LLM.
- **Retrieval-Augmented Generation (RAG):** Retrieves relevant medical reference information to support report generation.
- **Semantic Search:** Uses vector embeddings to retrieve relevant content.
- **Human-in-the-Loop:** Allows the clinician to review and edit generated reports before finalization.
- **Local AI Inference:** Supports running the AI pipeline locally, reducing cloud dependency.
- **Web Interface:** Provides a user-friendly interface for interacting with the reporting workflow.

## How It Works

The system follows a multi-stage AI pipeline:

```text
       Doctor's Voice Input
                |
                v
        Audio Processing
                |
                v
        Whisper Large-v3
          Speech-to-Text
                |
                v
       Transcribed Findings
                |
                v
        Text Processing
                |
                v
       Medical RAG Pipeline
                |
          +-----+------+
          |            |
          v            v
     Embeddings    Vector Search
       bge-m3        Qdrant
          |            |
          +-----+------+
                |
                v
        Retrieved Context
                |
                v
          LLM Processing
           Qwen2.5 7B
                |
                v
       Structured Report
                |
                v
       Doctor Review & Edit
                |
                v
          Final Report
```

## AI & Technical Architecture

### 1. Speech Recognition

The transcription component uses **Whisper Large-v3** to convert spoken medical findings into text.

The local inference configuration uses:

- Whisper Large-v3
- CPU inference with INT8 quantization
- English transcription configuration
- Beam search decoding

The goal is to provide a practical transcription workflow without requiring a dedicated GPU.

### 2. Retrieval-Augmented Generation (RAG)

The reporting pipeline uses RAG to retrieve relevant medical reference information before generating the report.

**Embedding Model:** BGE-M3  
**Vector Database:** Qdrant

The vector database stores embedded medical reference content and retrieves relevant passages based on the transcribed findings.

This helps ground report generation in relevant reference material rather than relying exclusively on the language model's internal knowledge.

### 3. Language Model

The local report-generation workflow uses **Qwen2.5 7B**.

The LLM processes the transcription alongside retrieved context and generates a structured report.

The generation workflow is designed to avoid unsupported clinical details.

In particular, the system should not invent:
- Anatomical findings that were not provided.
- Disease severity or classifications without supporting information.
- Measurements or numerical values absent from the source.
- Clinical conclusions that cannot be justified by the input.

Uncertain or missing information should remain subject to clinician review.

## Technology Stack

| Component | Technology |
|---|---|
| Frontend | Angular |
| Backend | Python, FastAPI |
| ASR | Whisper Large-v3 |
| LLM | Qwen2.5 7B |
| Embeddings | BGE-M3 |
| Vector Database | Qdrant |
| Local Inference | Ollama / LM Studio |
| API Server | Uvicorn |

## Design Principles

### Human-in-the-Loop

The system is designed to assist clinicians, not replace their judgment.

Generated reports remain editable, and the clinician is responsible for reviewing the final content.

### Privacy-Aware Architecture

EndoSight explores local AI inference as an alternative to sending all clinical data to external AI services.

This supports a more privacy-conscious workflow, although actual privacy and regulatory compliance also depend on deployment, access controls, storage, and operational practices.

### Grounded Generation

The RAG pipeline retrieves relevant reference content to provide additional context to the language model.

The system prioritizes faithful representation of the doctor's input over generating missing clinical details.

## Live Demo

Try the online report generator:

**[Open EndoSight — Live Demo](https://medreport-tawny.vercel.app)**

## Repository

Source code:

**[github.com/mmsmekawy/Whisper](https://github.com/mmsmekawy/Whisper)**

## Project Context

EndoSight is a graduation project focused on applying speech recognition, retrieval-augmented generation, and local language models to a real clinical documentation workflow.

The project brings together AI engineering and full-stack software development to address a practical problem: reducing the manual effort involved in preparing endoscopy reports while keeping clinicians responsible for the final output.

---

<p align="center">
  <strong>EndoSight</strong>
  <br/>
  AI-assisted clinical documentation.
</p>
