# EndoSight — AI-Powered Endoscopy Analysis & Report Generation

<p align="center">
  <strong>Computer Vision · Speech Recognition · Retrieval-Augmented Generation</strong>
  <br/>
  An AI-assisted endoscopy system combining polyp analysis with automated medical report generation.
  <br/><br/>
  <a href="https://medreport-tawny.vercel.app">Live Report Generator</a>
  &nbsp;·&nbsp;
  <a href="https://github.com/mmsmekawy/Whisper">GitHub Repository</a>
</p>

---

## Overview

**EndoSight** is an AI-powered endoscopy assistance system designed to support clinicians through two integrated capabilities:

- **Computer Vision:** Analyzes endoscopic images, segments polyp regions, generates visual masks, and extracts bounding boxes.
- **AI Report Generation:** Converts doctors' spoken findings into structured medical reports using speech recognition, retrieval-augmented generation, and large language models.

The system combines deep learning and full-stack development to reduce manual documentation effort and provide visual assistance during endoscopy analysis.

## System Architecture

EndoSight consists of two main AI pipelines connected through a web application.

```text
                  ENDOSIGHT
                      |
          +-----------+-----------+
          |                       |
          v                       v
   COMPUTER VISION          REPORT GENERATION
          |                       |
    Endoscopy Image           Doctor's Voice
          |                       |
          v                       v
   ResNet Encoder             Speech-to-Text
          |                    Whisper / Deepgram
          v                       |
     U-Net Decoder                v
          |                  Transcript
          v                       |
   Polyp Segmentation             v
          |                  RAG Pipeline
          v                       |
   Masks + Bounding Boxes         v
                          LLM Report Generation
                                  |
                                  v
                          Structured Report
```

### Application Architecture

| Layer | Technology | Responsibility |
|---|---|---|
| Frontend | Angular | User interface and application workflow |
| Backend | Python, FastAPI | API endpoints and AI pipeline integration |
| ASGI Server | Uvicorn | Serving the FastAPI application |
| Computer Vision | PyTorch | Polyp segmentation and classification |
| Speech Recognition | Whisper / Deepgram | Voice transcription |
| LLM | Qwen2.5 7B | Medical report generation |
| Embeddings | BGE-M3 | Semantic text embeddings |
| Vector Database | Qdrant | Medical knowledge retrieval |
| Local Inference | Ollama / LM Studio | Running local language models |

---

# 1. Computer Vision — Polyp Detection & Segmentation

EndoSight includes a deep-learning pipeline for analyzing endoscopic images and identifying polyp regions.

## Model Architecture

The segmentation model uses a multi-task architecture:

**ResNet-30 Encoder + U-Net Decoder + Image-Level Classification Head**

- **ResNet-30 Encoder:** Extracts hierarchical visual features from endoscopic images.
- **U-Net Decoder:** Reconstructs spatial information and generates pixel-level polyp segmentation masks.
- **Classification Head:** Predicts whether an image contains a polyp.

The model combines image-level classification with pixel-level segmentation.

### Dataset

The Computer Vision pipeline uses the **Xavier dataset** for polyp analysis.

### Inference Workflow

1. An endoscopic image is provided as input.
2. Image preprocessing and normalization are applied.
3. The ResNet encoder extracts visual features.
4. The U-Net decoder predicts a segmentation mask.
5. The classification head provides an image-level prediction.
6. Post-processing applies segmentation thresholds and removes small regions.
7. Polyp contours are extracted and used to derive bounding boxes.
8. The resulting masks and boxes are overlaid on the original image.

### Visual Output

The model provides:
- Pixel-level segmentation masks outlining polyp boundaries.
- Bounding boxes around segmented polyp regions.
- Image-level polyp classification.

### Model Configuration

| Component | Configuration |
|---|---|
| Encoder | ResNet-30 |
| Encoder Blocks | [2, 3, 6, 3] |
| Block Type | BasicBlock |
| Decoder | U-Net |
| Additional Head | Image-level classification |
| Input Resolution | 352 × 352 |
| Test-Time Augmentation | Enabled |

### Validation Metrics

| Metric | Result |
|---|---:|
| Dice Score | 91.50% |
| IoU | 85.76% |
| Detection Recall | 99.32% |
| Sensitivity | 91.46% |
| Precision | 93.61% |
| Specificity | 99.73% |

*These are reported validation results for the trained model, not a claim of clinical validation.*

---

# 2. Speech Recognition Pipeline

EndoSight converts doctors' spoken endoscopy findings into text that can be used for report generation.

## Whisper Large-v3

The local speech-recognition implementation uses:

- Whisper Large-v3
- CPU inference
- INT8 quantization
- Beam search with beam size 5
- English transcription
- Endoscopy-focused transcription context

The local inference approach allows transcription without relying on an external cloud transcription service.

## Live Transcription

A separate live transcription workflow uses:

- Deepgram Nova-3
- WebSocket audio streaming
- Interim and finalized transcription results
- FastAPI backend integration

The frontend receives transcript updates while the doctor speaks.

---

# 3. Retrieval-Augmented Generation (RAG)

The RAG pipeline provides medical context to the language model during report generation.

## Knowledge Base

EndoSight uses a collection of historical medical and endoscopy reports as domain-specific reference material.

The retrieval pipeline consists of:

- **BGE-M3:** Generates semantic embeddings.
- **Qdrant:** Stores and retrieves vector representations.
- **Semantic Retrieval:** Finds relevant medical reference content based on the supplied findings.

## RAG Workflow

```text
       Medical Knowledge Base
                 |
                 v
            BGE-M3
          Embeddings
                 |
                 v
              Qdrant
           Vector Store
                 |
                 v
       Semantic Retrieval
                 |
                 v
        Relevant Context
                 |
                 +----------+
                            |
Doctor's Transcript --------+
                            |
                            v
                     LLM Processing
                            |
                            v
                    Structured Report
```

The retrieval stage provides relevant context to support consistent medical terminology and report generation.

---

# 4. Language Model & Report Generation

The local report-generation workflow uses **Qwen2.5 7B** through Ollama or LM Studio.

The language model receives the transcribed findings and relevant retrieved context to produce a structured medical report.

### Generation Principles

- Preserve the information provided by the doctor.
- Follow a consistent report structure.
- Avoid inventing anatomical findings or clinical details.
- Avoid generating unsupported measurements or severity classifications.
- Flag uncertain information for review.

The generated report is an editable draft, not a replacement for clinical judgment.

---

# 5. Human-in-the-Loop Workflow

EndoSight is designed to assist clinicians rather than replace them.

The doctor can review and edit the generated report before finalizing it.

This keeps the clinician responsible for the final medical documentation and helps prevent unsupported AI-generated content from being treated as confirmed clinical information.

---

# 6. Technology Stack

| Category | Technologies |
|---|---|
| Programming Languages | Python, TypeScript |
| Frontend | Angular |
| Backend | FastAPI |
| ASGI Server | Uvicorn |
| Deep Learning | PyTorch |
| Computer Vision | ResNet, U-Net |
| Speech Recognition | Whisper Large-v3, Deepgram |
| Language Models | Qwen2.5 7B |
| RAG Framework | Retrieval-Augmented Generation |
| Embedding Model | BGE-M3 |
| Vector Database | Qdrant |
| Local Model Runtime | Ollama, LM Studio |
| API Communication | REST APIs, WebSockets |

---

# 7. Live Demo

Try the online report generator:

**[Open EndoSight — Live Report Generator](https://medreport-tawny.vercel.app)**

# 8. Project Repository

**[GitHub — EndoSight / Whisper](https://github.com/mmsmekawy/Whisper)**

---

## Project Goal

EndoSight brings together Computer Vision, Speech Recognition, and Retrieval-Augmented Generation in one endoscopy-focused application.

By combining polyp segmentation with voice-driven medical documentation, the project explores how AI can support clinicians across image analysis and reporting workflows.

<p align="center">
  <strong>EndoSight</strong>
  <br/>
  AI-assisted endoscopy analysis and reporting.
</p>
