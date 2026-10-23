# from __future__ import annotations

# import json
# import logging
# import os
# import re
# from dataclasses import dataclass
# from typing import Any

# import av
# import numpy as np
# from docx import Document
# from docx.enum.text import WD_ALIGN_PARAGRAPH
# from docx.shared import Pt
# from faster_whisper import WhisperModel
# # --- Ollama (disabled; uncomment to use instead of LM Studio) ---
# # from ollama import Client
# # --- LM Studio (OpenAI-compatible) ---
# from openai import OpenAI

# from services.rag_service import rag_service

# logger = logging.getLogger(__name__)


# # ============================================================
# # CONFIGURATION
# # ============================================================

# @dataclass(frozen=True)
# class Config:
#     whisper_model: str = os.getenv("WHISPER_MODEL", "large-v3")
#     whisper_device: str = os.getenv("WHISPER_DEVICE", "cpu")
#     whisper_compute_type: str = os.getenv("WHISPER_COMPUTE_TYPE", "int8")
#     whisper_language: str = os.getenv("WHISPER_LANGUAGE", "en")
#     whisper_beam_size: int = int(os.getenv("WHISPER_BEAM_SIZE", "5"))

#     # --- Ollama (disabled) ---
#     # ollama_model: str = os.getenv("OLLAMA_MODEL", "qwen2.5:7b")
#     # ollama_host: str = os.getenv("OLLAMA_HOST", "http://localhost:11434")
#     # ollama_temperature: float = float(os.getenv("OLLAMA_TEMPERATURE", "0"))
#     # reviewer_model: str = os.getenv("REVIEWER_MODEL", "qwen2.5:7b")

#     # --- LM Studio (OpenAI-compatible server) ---
#     llm_base_url: str = os.getenv("LLM_BASE_URL", "http://127.0.0.1:1234/v1")
#     llm_api_key: str = os.getenv("LLM_API_KEY", "lm-studio")
#     llm_model: str = os.getenv("LLM_MODEL", "qwen2-7b-instruct")
#     llm_temperature: float = float(os.getenv("LLM_TEMPERATURE", "0"))
#     llm_timeout_seconds: int = int(os.getenv("LLM_TIMEOUT_SECONDS", "300"))
#     reviewer_model: str = os.getenv("REVIEWER_MODEL", "qwen2-7b-instruct")
#     reviewer_temperature: float = float(os.getenv("REVIEWER_TEMPERATURE", "0"))
#     reviewer_retry_limit: int = int(os.getenv("REVIEWER_RETRY_LIMIT", "1"))

#     rag_top_k: int = int(os.getenv("RAG_TOP_K", "3"))
#     rag_min_score: float = float(os.getenv("RAG_MIN_SCORE", "0.50"))

#     cluster_retries: int = int(os.getenv("CLUSTER_RETRIES", "1"))


# CFG = Config()

# CLUSTER_TYPES = (
#     "esophagus", "stomach", "pylorus", "duodenum", "small_bowel",
#     "colon", "rectum", "conclusion", "recommendation", "other", "unknown",
# )

# CLUSTER_SCHEMA_EXAMPLE = {
#     "clusters": [
#         {"type": "esophagus", "text": "Exact words from the transcript."},
#         {"type": "unknown", "text": "Any words that do not fit another type."},
#     ]
# }

# MEDICAL_INITIAL_PROMPT = (
#     "Physician dictating an endoscopy report. Vocabulary may include "
#     "esophagus, oesophagus, stomach, fundus, antrum, duodenum, pylorus, "
#     "terminal ileum, colon, rectum, varices, gastropathy, gastritis, "
#     "ulcer, polyp, biopsy, diverticulosis, incompetent cardia, and GERD."
# )

# def _call_model(
#     self,
#     prompt: str,
#     model: str | None = None,
#     temperature: float | None = None,
# ) -> str:
#     selected_model = model or CFG.llm_model
#     selected_temperature = (
#         CFG.llm_temperature if temperature is None else temperature
#     )

#     messages = [{"role": "user", "content": prompt}]

#     logger.info("LLM MODEL: %s", selected_model)
#     logger.info("LLM TEMPERATURE: %s", selected_temperature)
#     logger.info("LLM MESSAGES: %s", json.dumps(messages, ensure_ascii=False))

#     response = self._llm.chat.completions.create(
#         model=selected_model,
#         messages=messages,
#         temperature=selected_temperature,
#     )

#     result = response.choices[0].message.content or ""

#     logger.info("LLM RESPONSE: %s", result)
#     logger.info("LLM FINISH REASON: %s", response.choices[0].finish_reason)

#     return result.strip()
# # ============================================================
# # PROMPTS
# # ============================================================

# CLUSTER_PROMPT = """
# You are a lossless semantic segmenter for a medical endoscopy transcript.

# Return valid JSON only, using this schema:
# {"clusters":[{"type":"one allowed type","text":"verbatim contiguous text from the transcript"}]}

# Allowed types:
# esophagus, stomach, pylorus, duodenum, small_bowel, colon, rectum,
# conclusion, recommendation, other, unknown.

# PRIMARY OBJECTIVE:
# Segment the transcript into meaningful anatomical or reporting sections
# while preserving its source text exactly.
# Classify each segment independently.
# Text preservation is mandatory; classification should be attempted
# whenever reasonably possible.

# STRICT RULES:

# Treat the original transcript as immutable source text.

# Every cluster's text must be copied verbatim from one contiguous span
# of the source.

# Do not correct spelling, grammar, medical terminology, punctuation,
# capitalization, numbers, names, or apparent transcription errors.

# Do not summarize, paraphrase, normalize, rewrite, or invent anything.

# Do not omit, duplicate, reorder, or move any text.

# Preserve all original punctuation and whitespace.

# Keep clusters in the same order as their corresponding spans in the source.

# Split at meaningful changes in anatomical location, findings,
# or reporting purpose.

# Prefer multiple meaningful clusters when the transcript contains
# distinct findings or anatomical sections.

# Keep each finding with the words describing it.

# Avoid splitting multi-word expressions, names, medical terms, negations,
# measurements, or other connected phrases across clusters.

# Do not split a phrase merely to meet a target length.

# Prefer boundaries between complete findings or sentences.

# If a sentence mentions multiple anatomical locations, split it only
# where the source can be divided into contiguous spans without changing
# the wording or order.

# If a boundary is uncertain, keep the connected phrase together.

# If a span cannot reasonably be classified, assign that span "unknown".

# An ambiguous span must not cause otherwise classifiable spans
# to be assigned "unknown".

# Do not infer missing anatomical sections or clinical findings.

# Use "conclusion" only for an explicitly stated conclusion or summary.

# Use "recommendation" only for explicitly stated advice or instructions.

# Do not create empty clusters.

# Use as few clusters as practical while preserving meaningful
# anatomical and reporting sections.

# Use one full-transcript "unknown" cluster only when the transcript
# genuinely cannot be segmented or classified.

# SOURCE PRESERVATION:
# The concatenation of all cluster text fields, in their original order,
# must reproduce the original transcript exactly, including whitespace
# and punctuation.
# Do not insert separators between clusters.
# Preserve boundary whitespace within the original source spans.
# Never add spaces, punctuation, or other characters to make clusters fit.

# OUTPUT REQUIREMENTS:

# Output valid JSON only.

# Use exactly the "clusters" array with "type" and "text" fields.

# Do not include Markdown fences, explanations, confidence scores,
# or additional fields.

# Example output shape:
# """ + json.dumps(CLUSTER_SCHEMA_EXAMPLE, ensure_ascii=False)


# REPAIR_CLUSTER_PROMPT = """Your previous segmentation failed lossless validation.

# Return corrected valid JSON only using this schema:
# {{"clusters":[{{"type":"one allowed type","text":"verbatim contiguous text from the transcript"}}]}}

# Allowed types: esophagus, stomach, pylorus, duodenum, small_bowel, colon,
# rectum, conclusion, recommendation, other, unknown.

# ORIGINAL TRANSCRIPT:
# {transcript}

# VALIDATION FAILURE:
# {failure}

# STRICT REPAIR RULES:
# - The original transcript is immutable.
# - Fix the segmentation, not the transcript.
# - Do not correct spelling, grammar, terminology, punctuation, capitalization,
#   numbers, names, or apparent transcription errors.
# - Do not add, remove, duplicate, reorder, or paraphrase any source text.
# - Every cluster text must be copied verbatim from one contiguous source span.
# - Keep multi-word phrases, names, medical terms, negations, and measurements together
#   whenever possible.
# - Prefer complete finding/sentence boundaries over arbitrary word-count boundaries.
# - Use "unknown" if classification is uncertain.
# - If you cannot guarantee a lossless segmentation, return the entire original
#   transcript as one "unknown" cluster.
# - The cluster texts joined in order with a single space must reproduce the original
#   transcript after whitespace normalization.
# - Return JSON only. No Markdown fences or explanation.
# """

# CORRECT_CLUSTER_PROMPT = """Correct the SOURCE TRANSCRIPT into clear medical report text.

# Rules:
# - The source transcript is the sole authority for this patient's findings.
# - Use retrieved references only for medical spelling, terminology, and phrasing.
# - Never add, remove, infer, or change clinical information based on references.
# - Preserve all numbers, grades, anatomical locations, findings, negations, and recommendations.
# - Do not add specificity or severity not stated in the source (e.g. "whole", "mild", "severe").
# - Make minimal, high-confidence corrections. If a medical term is ambiguous, do not guess.
# - If no correction is needed, return the source unchanged.
# - Output ONLY the corrected text.

# SOURCE TRANSCRIPT:
# {source}

# RETRIEVED REFERENCES:
# {retrieved}

# CORRECTED TEXT:
# """

# REVIEW_CLUSTER_PROMPT = """You are an independent auditor of a corrected medical endoscopy transcript.
# Compare the SOURCE with the CANDIDATE. The SOURCE is authoritative. Do not use outside
# medical knowledge to invent corrections. Judge whether the candidate preserves the source.

# Flag only meaningful problems: added/removed/inferred findings, changed numbers or grades,
# changed anatomy, changed severity, changed negation, or a guessed medical term.
# Grammar and punctuation changes alone are acceptable.

# Return JSON only in this exact shape:
# {{
#   "verdict": "PASS" or "FLAG",
#   "issues": [
#     {{"category": "UNSUPPORTED_ADDITION|CONTRADICTION|OMISSION|POSSIBLE_TRANSCRIPTION_ERROR", "source_text": "...", "candidate_text": "...", "reason": "brief explanation"}}
#   ]
# }}

# Use PASS with an empty issues list when no meaningful issue is found. Use FLAG when at least
# one issue is found or the source is ambiguous enough that a medical term may have been guessed.
# Do not rewrite the candidate. Do not return Markdown or extra text.

# SOURCE:
# {source}

# CANDIDATE:
# {candidate}
# """

# REVISE_CLUSTER_PROMPT = """Revise the candidate using the review findings below.
# The original source is authoritative. Fix only the reported fidelity problems. Do not add
# clinical information, do not guess ambiguous medical terms, and preserve all supported facts.
# If an issue cannot be resolved confidently from the source alone, return the original source.
# Output only the revised text.

# SOURCE:
# {source}

# CANDIDATE:
# {candidate}

# REVIEW FINDINGS:
# {issues}

# REVISED TEXT:
# """


# # ============================================================
# # HELPERS
# # ============================================================

# def log_section(title: str) -> None:
#     logger.info("=" * 60)
#     logger.info(title)
#     logger.info("=" * 60)


# def normalize_whitespace(text: str) -> str:
#     return re.sub(r"\s+", " ", text).strip()


# def strip_code_fences(text: str) -> str:
#     text = text.strip()
#     if text.startswith("```"):
#         text = re.sub(r"^```(?:json|text)?\s*", "", text, flags=re.IGNORECASE)
#         text = re.sub(r"\s*```$", "", text)
#     return text.strip()


# def parse_json_response(raw: str) -> dict[str, Any]:
#     raw = strip_code_fences(raw)
#     start, end = raw.find("{"), raw.rfind("}")
#     if start < 0 or end <= start:
#         raise ValueError("Model response did not contain a JSON object.")
#     parsed = json.loads(raw[start:end + 1])
#     if not isinstance(parsed, dict) or not isinstance(parsed.get("clusters"), list):
#         raise ValueError("JSON must contain a 'clusters' list.")
#     return parsed


# def validate_clusters(original: str, clusters: list[dict[str, Any]]) -> tuple[bool, str]:
#     if not isinstance(clusters, list) or not clusters:
#         return False, "The clusters list is empty or invalid."

#     cleaned: list[str] = []
#     for i, item in enumerate(clusters, start=1):
#         if not isinstance(item, dict):
#             return False, f"Cluster {i} is not an object."
#         kind = item.get("type")
#         text = item.get("text")
#         if kind not in CLUSTER_TYPES:
#             return False, f"Cluster {i} has invalid type: {kind!r}."
#         if not isinstance(text, str) or not text.strip():
#             return False, f"Cluster {i} has empty or non-string text."
#         cleaned.append(text)

#     expected = normalize_whitespace(original)
#     reconstructed = normalize_whitespace(" ".join(cleaned))

#     if reconstructed != expected:
#         expected_tokens = expected.split()
#         actual_tokens = reconstructed.split()
#         mismatch_at = next(
#             (i for i, (a, b) in enumerate(zip(expected_tokens, actual_tokens)) if a != b),
#             min(len(expected_tokens), len(actual_tokens)),
#         )
#         expected_token = repr(expected_tokens[mismatch_at]) if mismatch_at < len(expected_tokens) else "<END>"
#         actual_token = repr(actual_tokens[mismatch_at]) if mismatch_at < len(actual_tokens) else "<END>"
#         return False, (
#             "Lossless validation failed. "
#             f"First differing whitespace-delimited token index={mismatch_at}; "
#             f"original={expected_token}; reconstructed={actual_token}; "
#             f"original token count={len(expected_tokens)}; "
#             f"reconstructed token count={len(actual_tokens)}. "
#             "Do not edit source text; correct the segmentation only."
#         )
#     return True, "OK"


# def fallback_chunk_transcript(transcript: str, max_words: int = 25) -> list[dict[str, str]]:
#     """Conservative sentence-aware fallback that preserves every original character."""
#     if not transcript or not transcript.strip():
#         return []

#     boundaries = [m.end() for m in re.finditer(r"[.!?]+(?=\s|$)", transcript)]
#     if not boundaries:
#         return [{"type": "unknown", "text": transcript}]

#     chunks: list[str] = []
#     start = 0
#     chunk_start = 0
#     current_words = 0

#     for boundary in boundaries:
#         sentence_end = boundary
#         while sentence_end < len(transcript) and transcript[sentence_end].isspace():
#             sentence_end += 1

#         sentence = transcript[start:sentence_end]
#         sentence_words = len(re.findall(r"\S+", sentence))

#         if start < sentence_end:
#             if chunks and current_words + sentence_words > max_words:
#                 chunks.append(transcript[chunk_start:start])
#                 current_words = 0
#             if not chunks or current_words == 0:
#                 chunk_start = start
#             current_words += sentence_words
#             start = sentence_end

#     if start < len(transcript):
#         trailing = transcript[start:]
#         trailing_words = len(re.findall(r"\S+", trailing))
#         if current_words and current_words + trailing_words > max_words:
#             chunks.append(transcript[chunk_start:start])
#             chunks.append(trailing)
#         elif chunks:
#             chunks.append(transcript[chunk_start:] if current_words else trailing)
#         else:
#             chunks.append(transcript)

#     chunks = [c for c in chunks if c]

#     if "".join(chunks) != transcript:
#         return [{"type": "unknown", "text": transcript}]
#     return [{"type": "unknown", "text": c} for c in chunks]


# def decode_audio_with_av(audio_path: str) -> np.ndarray:
#     chunks = []
#     bad_packets = 0

#     with av.open(audio_path) as container:
#         audio_stream = container.streams.audio[0]
#         resampler = av.AudioResampler(format="fltp", layout="mono", rate=16000)

#         for packet in container.demux(audio_stream):
#             try:
#                 frames = packet.decode()
#             except av.error.FFmpegError:
#                 bad_packets += 1
#                 continue
#             for frame in frames:
#                 for resampled in resampler.resample(frame):
#                     chunks.append(resampled.to_ndarray().reshape(-1))

#         try:
#             for resampled in resampler.resample(None):
#                 chunks.append(resampled.to_ndarray().reshape(-1))
#         except av.error.FFmpegError:
#             pass

#     if not chunks:
#         raise RuntimeError("No audio frames could be decoded.")

#     audio = np.concatenate(chunks).astype(np.float32)
#     logger.info("Decoded duration: %.2f s (bad packets skipped: %d)", len(audio) / 16000, bad_packets)
#     return audio


# def create_docx(report: str, output_path: str) -> None:
#     document = Document()
#     style = document.styles["Normal"]
#     style.font.name = "Times New Roman"
#     style.font.size = Pt(12)

#     header = document.add_paragraph()
#     header.alignment = WD_ALIGN_PARAGRAPH.CENTER
#     run = header.add_run("_" * 46)
#     run.bold = True
#     run.font.size = Pt(14)

#     document.add_paragraph()
#     table = document.add_table(rows=1, cols=2)
#     table.autofit = True
#     table.cell(0, 0).text = "Name: __________________________"
#     table.cell(0, 1).text = "Date: __________________________"
#     document.add_paragraph()

#     for line in report.splitlines():
#         document.add_paragraph(line)

#     for _ in range(4):
#         document.add_paragraph()

#     signature = document.add_paragraph()
#     signature.alignment = WD_ALIGN_PARAGRAPH.RIGHT
#     run = signature.add_run("Endoscopist")
#     run.bold = True
#     run.font.size = Pt(12)

#     signature_line = document.add_paragraph()
#     signature_line.alignment = WD_ALIGN_PARAGRAPH.RIGHT
#     signature_line.add_run("_" * 26)

#     document.save(output_path)


# # ============================================================
# # SERVICE
# # ============================================================

# class ReportService:
#     """Audio -> transcript -> clusters -> RAG-assisted correction -> reviewed .docx."""

#     def __init__(self) -> None:
#         self._whisper: WhisperModel | None = None
#         # self._ollama: Client | None = None   # Ollama (disabled)
#         self._llm: OpenAI | None = None

#     # ---- lifecycle -------------------------------------------------

#     def load(self) -> None:
#         if self.is_loaded():
#             return
#         logger.info("Loading Whisper model %s...", CFG.whisper_model)
#         self._whisper = WhisperModel(
#             CFG.whisper_model,
#             device=CFG.whisper_device,
#             compute_type=CFG.whisper_compute_type,
#         )
#         # self._ollama = Client(host=CFG.ollama_host)   # Ollama (disabled)
#         self._llm = OpenAI(
#             base_url=CFG.llm_base_url,
#             api_key=CFG.llm_api_key,
#             timeout=CFG.llm_timeout_seconds,
#         )
#         logger.info("Whisper model loaded.")

#     def is_loaded(self) -> bool:
#         # return self._whisper is not None and self._ollama is not None   # Ollama (disabled)
#         return self._whisper is not None and self._llm is not None

#     # ---- LLM -------------------------------------------------------

#     # --- Ollama version (disabled) ---
#     # def _call_model(self, prompt: str, model: str | None = None,
#     #                 temperature: float | None = None, json_mode: bool = False) -> str:
#     #     kwargs: dict[str, Any] = {
#     #         "model": model or CFG.ollama_model,
#     #         "messages": [{"role": "user", "content": prompt}],
#     #         "options": {"temperature": CFG.ollama_temperature if temperature is None else temperature},
#     #     }
#     #     if json_mode:
#     #         kwargs["format"] = "json"
#     #     response = self._ollama.chat(**kwargs)
#     #     return response.message.content.strip()

#     # --- LM Studio version ---
#     def _call_model(self, prompt: str, model: str | None = None,
#                     temperature: float | None = None) -> str:
#         response = self._llm.chat.completions.create(
#             model=model or CFG.llm_model,
#             messages=[{"role": "user", "content": prompt}],
#             temperature=CFG.llm_temperature if temperature is None else temperature,
#         )
#         return (response.choices[0].message.content or "").strip()

#     # ---- pipeline stages -------------------------------------------

#     def _transcribe(self, audio_path: str) -> str:
#         audio = decode_audio_with_av(audio_path)
#         segments, _ = self._whisper.transcribe(
#             audio,
#             language=CFG.whisper_language,
#             beam_size=CFG.whisper_beam_size,
#             vad_filter=False,
#             condition_on_previous_text=False,
#             initial_prompt=MEDICAL_INITIAL_PROMPT,
#         )
#         parts = []
#         for segment in segments:
#             logger.info("[%.2f-%.2f] %s", segment.start, segment.end, segment.text)
#             parts.append(segment.text)
#         return normalize_whitespace(" ".join(parts))

#     def _cluster(self, transcript: str) -> list[dict[str, str]]:
#         raw = self._call_model(CLUSTER_PROMPT + "\n\nORIGINAL TRANSCRIPT:\n" + transcript)
#         failure = ""

#         for attempt in range(CFG.cluster_retries + 1):
#             try:
#                 clusters = parse_json_response(raw)["clusters"]
#                 valid, failure = validate_clusters(transcript, clusters)
#                 if valid:
#                     return [{"type": c["type"], "text": c["text"]} for c in clusters]
#             except (ValueError, json.JSONDecodeError, TypeError) as exc:
#                 failure = str(exc)

#             if attempt < CFG.cluster_retries:
#                 log_section(f"CLUSTER VALIDATION FAILED - RETRY {attempt + 1}")
#                 logger.warning(failure)
#                 raw = self._call_model(
#                     REPAIR_CLUSTER_PROMPT.format(transcript=transcript, failure=failure)
#                 )

#         log_section("CLUSTERING FALLBACK")
#         logger.warning("Qwen segmentation failed validation. Using sentence-aware fallback.")
#         return fallback_chunk_transcript(transcript)

#     def _retrieve(self, cluster: dict[str, str]) -> list[dict[str, Any]]:
#         try:
#             return rag_service.search(
#                 cluster["text"], limit=CFG.rag_top_k, min_score=CFG.rag_min_score
#             )
#         except Exception as exc:
#             logger.error("RAG error for [%s]: %s", cluster["type"], exc)
#             return []

#     @staticmethod
#     def _build_retrieved_context(results: list[dict[str, Any]]) -> str:
#         seen: set[str] = set()
#         lines: list[str] = []
#         for result in results:
#             text = normalize_whitespace(str(result.get("text", "")))
#             if not text or text.casefold() in seen:
#                 continue
#             seen.add(text.casefold())
#             score = result.get("score")
#             prefix = f"[score={float(score):.4f}] " if score is not None else ""
#             lines.append(prefix + text)
#         return "\n".join(lines) if lines else "(No retrieved examples.)"

#     def _correct(self, cluster: dict[str, str], results: list[dict[str, Any]]) -> str:
#         prompt = CORRECT_CLUSTER_PROMPT.format(
#             source=cluster["text"],
#             retrieved=self._build_retrieved_context(results),
#         )
#         corrected = strip_code_fences(self._call_model(prompt)).strip()
#         return corrected or cluster["text"]

#     def _review(self, source: str, candidate: str) -> dict[str, Any]:
#         prompt = REVIEW_CLUSTER_PROMPT.format(source=source, candidate=candidate)
#         try:
#             raw = self._call_model(
#                 prompt,
#                 model=CFG.reviewer_model,
#                 temperature=CFG.reviewer_temperature,
#             )
#             # Ollama version (disabled): pass json_mode=True above and parse with:
#             # parsed = json.loads(strip_code_fences(raw))
#             raw = strip_code_fences(raw)
#             start, end = raw.find("{"), raw.rfind("}")
#             if start < 0 or end <= start:
#                 raise ValueError("Reviewer response did not contain a JSON object.")
#             parsed = json.loads(raw[start:end + 1])
#             verdict = str(parsed.get("verdict", "")).upper()
#             issues = parsed.get("issues", [])
#             if verdict not in {"PASS", "FLAG"} or not isinstance(issues, list):
#                 raise ValueError("Reviewer JSON has an invalid verdict or issues list.")
#             if verdict == "PASS" and issues:
#                 verdict = "FLAG"
#             return {"verdict": verdict, "issues": issues}
#         except Exception as exc:
#             logger.error("Reviewer call/parse failed; failing closed: %s", exc)
#             return {
#                 "verdict": "FLAG",
#                 "issues": [{
#                     "category": "POSSIBLE_TRANSCRIPTION_ERROR",
#                     "source_text": source,
#                     "candidate_text": candidate,
#                     "reason": "Independent review failed; human review is required.",
#                 }],
#             }

#     def _correct_and_review(
#         self, cluster: dict[str, str], results: list[dict[str, Any]]
#     ) -> tuple[str, dict[str, Any]]:
#         source = cluster["text"]
#         candidate = self._correct(cluster, results)
#         review = self._review(source, candidate)

#         for attempt in range(CFG.reviewer_retry_limit):
#             if review["verdict"] == "PASS":
#                 break
#             log_section(f"REVIEW FLAG - {cluster['type']} - REVISION {attempt + 1}")
#             logger.info(json.dumps(review["issues"], ensure_ascii=False, indent=2))
#             revise_prompt = REVISE_CLUSTER_PROMPT.format(
#                 source=source,
#                 candidate=candidate,
#                 issues=json.dumps(review["issues"], ensure_ascii=False),
#             )
#             revised = strip_code_fences(self._call_model(revise_prompt)).strip()
#             candidate = revised or source
#             review = self._review(source, candidate)

#         if review["verdict"] == "FLAG":
#             logger.warning("REVIEW STATUS: FLAG - keeping source text; human review required.")
#             candidate = source
#         else:
#             logger.info("REVIEW STATUS: PASS")
#         return candidate, review

#     # ---- public API ------------------------------------------------

#     def generate(self, audio_path: str, output_dir: str) -> str:
#         """Run the full pipeline and return the path to the generated .docx."""
#         if not self.is_loaded():
#             raise RuntimeError("ReportService is not loaded. Call report_service.load() first.")
#         if not os.path.isfile(audio_path):
#             raise FileNotFoundError(f"Audio file not found: {audio_path}")

#         log_section("TRANSCRIBE FULL AUDIO")
#         transcript = self._transcribe(audio_path)
#         logger.info(transcript)
#         if not transcript:
#             raise RuntimeError("Whisper returned an empty transcript.")

#         log_section("CLUSTER TRANSCRIPT")
#         clusters = self._cluster(transcript)
#         for i, cluster in enumerate(clusters, start=1):
#             logger.info("%d. [%s] %s", i, cluster["type"], cluster["text"])

#         corrected_clusters: list[str] = []
#         for i, cluster in enumerate(clusters, start=1):
#             log_section(f"CLUSTER {i}/{len(clusters)} - {cluster['type']}")
#             results = self._retrieve(cluster)
#             corrected, review = self._correct_and_review(cluster, results)
#             logger.info("REVIEW VERDICT: %s", review["verdict"])
#             logger.info("FINAL CLUSTER: %s", corrected)
#             corrected_clusters.append(corrected)

#         report = "\n\n".join(t.strip() for t in corrected_clusters if t.strip())

#         os.makedirs(output_dir, exist_ok=True)
#         txt_path = os.path.join(output_dir, "formatted_report.txt")
#         docx_path = os.path.join(output_dir, "report.docx")

#         with open(txt_path, "w", encoding="utf-8") as f:
#             f.write(report)
#         create_docx(report, docx_path)

#         log_section("REPORT GENERATED")
#         logger.info("TXT:  %s", txt_path)
#         logger.info("DOCX: %s", docx_path)
#         return docx_path


# report_service = ReportService()

from __future__ import annotations

import json
import logging
import os
import re
from dataclasses import dataclass
from typing import Any

import av
import numpy as np
from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Pt
from faster_whisper import WhisperModel
# --- Ollama (disabled; uncomment to use instead of LM Studio) ---
# from ollama import Client
# --- LM Studio (OpenAI-compatible) ---
from openai import OpenAI

from services.rag_service import rag_service

logger = logging.getLogger(__name__)


# ============================================================
# CONFIGURATION
# ============================================================

@dataclass(frozen=True)
class Config:
    whisper_model: str = os.getenv("WHISPER_MODEL", "large-v3")
    whisper_device: str = os.getenv("WHISPER_DEVICE", "cpu")
    whisper_compute_type: str = os.getenv("WHISPER_COMPUTE_TYPE", "int8")
    whisper_language: str = os.getenv("WHISPER_LANGUAGE", "en")
    whisper_beam_size: int = int(os.getenv("WHISPER_BEAM_SIZE", "5"))

    # --- Ollama (disabled) ---
    # ollama_model: str = os.getenv("OLLAMA_MODEL", "qwen2.5:7b")
    # ollama_host: str = os.getenv("OLLAMA_HOST", "http://localhost:11434")
    # ollama_temperature: float = float(os.getenv("OLLAMA_TEMPERATURE", "0"))
    # reviewer_model: str = os.getenv("REVIEWER_MODEL", "qwen2.5:7b")

    # --- LM Studio (OpenAI-compatible server) ---
    llm_base_url: str = os.getenv("LLM_BASE_URL", "http://127.0.0.1:1234/v1")
    llm_api_key: str = os.getenv("LLM_API_KEY", "lm-studio")
    # Must match the identifier shown by: curl http://127.0.0.1:1234/v1/models
    llm_model: str = os.getenv("LLM_MODEL", "qwen2.5-7b-instruct")
    llm_temperature: float = float(os.getenv("LLM_TEMPERATURE", "0"))
    llm_top_p: float = float(os.getenv("LLM_TOP_P", "0.8"))
    llm_top_k: int = int(os.getenv("LLM_TOP_K", "20"))
    llm_repeat_penalty: float = float(os.getenv("LLM_REPEAT_PENALTY", "1.05"))
    llm_timeout_seconds: int = int(os.getenv("LLM_TIMEOUT_SECONDS", "300"))
    reviewer_model: str = os.getenv("REVIEWER_MODEL", "qwen2.5-7b-instruct")
    reviewer_temperature: float = float(os.getenv("REVIEWER_TEMPERATURE", "0"))
    reviewer_retry_limit: int = int(os.getenv("REVIEWER_RETRY_LIMIT", "1"))

    rag_top_k: int = int(os.getenv("RAG_TOP_K", "3"))
    rag_min_score: float = float(os.getenv("RAG_MIN_SCORE", "0.50"))

    cluster_retries: int = int(os.getenv("CLUSTER_RETRIES", "1"))


CFG = Config()

CLUSTER_TYPES = (
    "esophagus", "stomach", "pylorus", "duodenum", "small_bowel",
    "colon", "rectum", "conclusion", "recommendation", "other", "unknown",
)

CLUSTER_SCHEMA_EXAMPLE = {
    "clusters": [
        {"type": "esophagus", "text": "Exact words from the transcript."},
        {"type": "unknown", "text": "Any words that do not fit another type."},
    ]
}

# JSON schema for the reviewer (LM Studio equivalent of Ollama's format="json").
REVIEW_SCHEMA = {
    "type": "object",
    "properties": {
        "verdict": {"type": "string", "enum": ["PASS", "FLAG"]},
        "issues": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "category": {"type": "string"},
                    "source_text": {"type": "string"},
                    "candidate_text": {"type": "string"},
                    "reason": {"type": "string"},
                },
                "required": ["category", "source_text", "candidate_text", "reason"],
            },
        },
    },
    "required": ["verdict", "issues"],
}

MEDICAL_INITIAL_PROMPT = (
    "Physician dictating an endoscopy report. Vocabulary may include "
    "esophagus, oesophagus, stomach, fundus, antrum, duodenum, pylorus, "
    "terminal ileum, colon, rectum, varices, gastropathy, gastritis, "
    "ulcer, polyp, biopsy, diverticulosis, incompetent cardia, and GERD."
)


# ============================================================
# PROMPTS
# ============================================================

CLUSTER_PROMPT = """
You are a lossless semantic segmenter for a medical endoscopy transcript.

Return valid JSON only, using this schema:
{"clusters":[{"type":"one allowed type","text":"verbatim contiguous text from the transcript"}]}

Allowed types:
esophagus, stomach, pylorus, duodenum, small_bowel, colon, rectum,
conclusion, recommendation, other, unknown.

PRIMARY OBJECTIVE:
Segment the transcript into meaningful anatomical or reporting sections
while preserving its source text exactly.
Classify each segment independently.
Text preservation is mandatory; classification should be attempted
whenever reasonably possible.

STRICT RULES:

Treat the original transcript as immutable source text.

Every cluster's text must be copied verbatim from one contiguous span
of the source.

Do not correct spelling, grammar, medical terminology, punctuation,
capitalization, numbers, names, or apparent transcription errors.

Do not summarize, paraphrase, normalize, rewrite, or invent anything.

Do not omit, duplicate, reorder, or move any text.

Preserve all original punctuation and whitespace.

Keep clusters in the same order as their corresponding spans in the source.

Split at meaningful changes in anatomical location, findings,
or reporting purpose.

Prefer multiple meaningful clusters when the transcript contains
distinct findings or anatomical sections.

Keep each finding with the words describing it.

Avoid splitting multi-word expressions, names, medical terms, negations,
measurements, or other connected phrases across clusters.

Do not split a phrase merely to meet a target length.

Prefer boundaries between complete findings or sentences.

If a sentence mentions multiple anatomical locations, split it only
where the source can be divided into contiguous spans without changing
the wording or order.

If a boundary is uncertain, keep the connected phrase together.

If a span cannot reasonably be classified, assign that span "unknown".

An ambiguous span must not cause otherwise classifiable spans
to be assigned "unknown".

Do not infer missing anatomical sections or clinical findings.

Use "conclusion" only for an explicitly stated conclusion or summary.

Use "recommendation" only for explicitly stated advice or instructions.

Do not create empty clusters.

Use as few clusters as practical while preserving meaningful
anatomical and reporting sections.

Use one full-transcript "unknown" cluster only when the transcript
genuinely cannot be segmented or classified.

SOURCE PRESERVATION:
The concatenation of all cluster text fields, in their original order,
must reproduce the original transcript exactly, including whitespace
and punctuation.
Do not insert separators between clusters.
Preserve boundary whitespace within the original source spans.
Never add spaces, punctuation, or other characters to make clusters fit.

OUTPUT REQUIREMENTS:

Output valid JSON only.

Use exactly the "clusters" array with "type" and "text" fields.

Do not include Markdown fences, explanations, confidence scores,
or additional fields.

Example output shape:
""" + json.dumps(CLUSTER_SCHEMA_EXAMPLE, ensure_ascii=False)


REPAIR_CLUSTER_PROMPT = """Your previous segmentation failed lossless validation.

Return corrected valid JSON only using this schema:
{{"clusters":[{{"type":"one allowed type","text":"verbatim contiguous text from the transcript"}}]}}

Allowed types: esophagus, stomach, pylorus, duodenum, small_bowel, colon,
rectum, conclusion, recommendation, other, unknown.

ORIGINAL TRANSCRIPT:
{transcript}

VALIDATION FAILURE:
{failure}

STRICT REPAIR RULES:
- The original transcript is immutable.
- Fix the segmentation, not the transcript.
- Do not correct spelling, grammar, terminology, punctuation, capitalization,
  numbers, names, or apparent transcription errors.
- Do not add, remove, duplicate, reorder, or paraphrase any source text.
- Every cluster text must be copied verbatim from one contiguous source span.
- Keep multi-word phrases, names, medical terms, negations, and measurements together
  whenever possible.
- Prefer complete finding/sentence boundaries over arbitrary word-count boundaries.
- Use "unknown" if classification is uncertain.
- If you cannot guarantee a lossless segmentation, return the entire original
  transcript as one "unknown" cluster.
- The cluster texts joined in order with a single space must reproduce the original
  transcript after whitespace normalization.
- Return JSON only. No Markdown fences or explanation.
"""

CORRECT_CLUSTER_PROMPT = """Correct the SOURCE TRANSCRIPT into clear medical report text.

Rules:
- The source transcript is the sole authority for this patient's findings.
- Use retrieved references only for medical spelling, terminology, and phrasing.
- Never add, remove, infer, or change clinical information based on references.
- Preserve all numbers, grades, anatomical locations, findings, negations, and recommendations.
- Do not add specificity or severity not stated in the source (e.g. "whole", "mild", "severe").
- Make minimal, high-confidence corrections. If a medical term is ambiguous, do not guess.
- If no correction is needed, return the source unchanged.
- Output ONLY the corrected text.

SOURCE TRANSCRIPT:
{source}

RETRIEVED REFERENCES:
{retrieved}

CORRECTED TEXT:
"""

REVIEW_CLUSTER_PROMPT = """You are an independent auditor of a corrected medical endoscopy transcript.
Compare the SOURCE with the CANDIDATE. The SOURCE is authoritative. Do not use outside
medical knowledge to invent corrections. Judge whether the candidate preserves the source.

Flag only meaningful problems: added/removed/inferred findings, changed numbers or grades,
changed anatomy, changed severity, changed negation, or a guessed medical term.
Grammar and punctuation changes alone are acceptable.

Return JSON only in this exact shape:
{{
  "verdict": "PASS" or "FLAG",
  "issues": [
    {{"category": "UNSUPPORTED_ADDITION|CONTRADICTION|OMISSION|POSSIBLE_TRANSCRIPTION_ERROR", "source_text": "...", "candidate_text": "...", "reason": "brief explanation"}}
  ]
}}

Use PASS with an empty issues list when no meaningful issue is found. Use FLAG when at least
one issue is found or the source is ambiguous enough that a medical term may have been guessed.
Do not rewrite the candidate. Do not return Markdown or extra text.

SOURCE:
{source}

CANDIDATE:
{candidate}
"""

REVISE_CLUSTER_PROMPT = """Revise the candidate using the review findings below.
The original source is authoritative. Fix only the reported fidelity problems. Do not add
clinical information, do not guess ambiguous medical terms, and preserve all supported facts.
If an issue cannot be resolved confidently from the source alone, return the original source.
Output only the revised text.

SOURCE:
{source}

CANDIDATE:
{candidate}

REVIEW FINDINGS:
{issues}

REVISED TEXT:
"""


# ============================================================
# HELPERS
# ============================================================

def log_section(title: str) -> None:
    logger.info("=" * 60)
    logger.info(title)
    logger.info("=" * 60)


def normalize_whitespace(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def strip_code_fences(text: str) -> str:
    text = text.strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json|text)?\s*", "", text, flags=re.IGNORECASE)
        text = re.sub(r"\s*```$", "", text)
    return text.strip()


def parse_json_response(raw: str) -> dict[str, Any]:
    raw = strip_code_fences(raw)
    start, end = raw.find("{"), raw.rfind("}")
    if start < 0 or end <= start:
        raise ValueError("Model response did not contain a JSON object.")
    parsed = json.loads(raw[start:end + 1])
    if not isinstance(parsed, dict) or not isinstance(parsed.get("clusters"), list):
        raise ValueError("JSON must contain a 'clusters' list.")
    return parsed


def validate_clusters(original: str, clusters: list[dict[str, Any]]) -> tuple[bool, str]:
    if not isinstance(clusters, list) or not clusters:
        return False, "The clusters list is empty or invalid."

    cleaned: list[str] = []
    for i, item in enumerate(clusters, start=1):
        if not isinstance(item, dict):
            return False, f"Cluster {i} is not an object."
        kind = item.get("type")
        text = item.get("text")
        if kind not in CLUSTER_TYPES:
            return False, f"Cluster {i} has invalid type: {kind!r}."
        if not isinstance(text, str) or not text.strip():
            return False, f"Cluster {i} has empty or non-string text."
        cleaned.append(text)

    expected = normalize_whitespace(original)
    reconstructed = normalize_whitespace(" ".join(cleaned))

    if reconstructed != expected:
        expected_tokens = expected.split()
        actual_tokens = reconstructed.split()
        mismatch_at = next(
            (i for i, (a, b) in enumerate(zip(expected_tokens, actual_tokens)) if a != b),
            min(len(expected_tokens), len(actual_tokens)),
        )
        expected_token = repr(expected_tokens[mismatch_at]) if mismatch_at < len(expected_tokens) else "<END>"
        actual_token = repr(actual_tokens[mismatch_at]) if mismatch_at < len(actual_tokens) else "<END>"
        return False, (
            "Lossless validation failed. "
            f"First differing whitespace-delimited token index={mismatch_at}; "
            f"original={expected_token}; reconstructed={actual_token}; "
            f"original token count={len(expected_tokens)}; "
            f"reconstructed token count={len(actual_tokens)}. "
            "Do not edit source text; correct the segmentation only."
        )
    return True, "OK"


def fallback_chunk_transcript(transcript: str, max_words: int = 25) -> list[dict[str, str]]:
    """Conservative sentence-aware fallback that preserves every original character."""
    if not transcript or not transcript.strip():
        return []

    boundaries = [m.end() for m in re.finditer(r"[.!?]+(?=\s|$)", transcript)]
    if not boundaries:
        return [{"type": "unknown", "text": transcript}]

    chunks: list[str] = []
    start = 0
    chunk_start = 0
    current_words = 0

    for boundary in boundaries:
        sentence_end = boundary
        while sentence_end < len(transcript) and transcript[sentence_end].isspace():
            sentence_end += 1

        sentence = transcript[start:sentence_end]
        sentence_words = len(re.findall(r"\S+", sentence))

        if start < sentence_end:
            if chunks and current_words + sentence_words > max_words:
                chunks.append(transcript[chunk_start:start])
                current_words = 0
            if not chunks or current_words == 0:
                chunk_start = start
            current_words += sentence_words
            start = sentence_end

    if start < len(transcript):
        trailing = transcript[start:]
        trailing_words = len(re.findall(r"\S+", trailing))
        if current_words and current_words + trailing_words > max_words:
            chunks.append(transcript[chunk_start:start])
            chunks.append(trailing)
        elif chunks:
            chunks.append(transcript[chunk_start:] if current_words else trailing)
        else:
            chunks.append(transcript)

    chunks = [c for c in chunks if c]

    if "".join(chunks) != transcript:
        return [{"type": "unknown", "text": transcript}]
    return [{"type": "unknown", "text": c} for c in chunks]


def decode_audio_with_av(audio_path: str) -> np.ndarray:
    chunks = []
    bad_packets = 0

    with av.open(audio_path) as container:
        audio_stream = container.streams.audio[0]
        resampler = av.AudioResampler(format="fltp", layout="mono", rate=16000)

        for packet in container.demux(audio_stream):
            try:
                frames = packet.decode()
            except av.error.FFmpegError:
                bad_packets += 1
                continue
            for frame in frames:
                for resampled in resampler.resample(frame):
                    chunks.append(resampled.to_ndarray().reshape(-1))

        try:
            for resampled in resampler.resample(None):
                chunks.append(resampled.to_ndarray().reshape(-1))
        except av.error.FFmpegError:
            pass

    if not chunks:
        raise RuntimeError("No audio frames could be decoded.")

    audio = np.concatenate(chunks).astype(np.float32)
    logger.info("Decoded duration: %.2f s (bad packets skipped: %d)", len(audio) / 16000, bad_packets)
    return audio


def create_docx(report: str, output_path: str) -> None:
    document = Document()
    style = document.styles["Normal"]
    style.font.name = "Times New Roman"
    style.font.size = Pt(12)

    header = document.add_paragraph()
    header.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = header.add_run("_" * 46)
    run.bold = True
    run.font.size = Pt(14)

    document.add_paragraph()
    table = document.add_table(rows=1, cols=2)
    table.autofit = True
    table.cell(0, 0).text = "Name: __________________________"
    table.cell(0, 1).text = "Date: __________________________"
    document.add_paragraph()

    for line in report.splitlines():
        document.add_paragraph(line)

    for _ in range(4):
        document.add_paragraph()

    signature = document.add_paragraph()
    signature.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    run = signature.add_run("Endoscopist")
    run.bold = True
    run.font.size = Pt(12)

    signature_line = document.add_paragraph()
    signature_line.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    signature_line.add_run("_" * 26)

    document.save(output_path)


# ============================================================
# SERVICE
# ============================================================

class ReportService:
    """Audio -> transcript -> clusters -> RAG-assisted correction -> reviewed .docx."""

    def __init__(self) -> None:
        self._whisper: WhisperModel | None = None
        # self._ollama: Client | None = None   # Ollama (disabled)
        self._llm: OpenAI | None = None

    # ---- lifecycle -------------------------------------------------

    def load(self) -> None:
        if self.is_loaded():
            return
        logger.info("Loading Whisper model %s...", CFG.whisper_model)
        self._whisper = WhisperModel(
            CFG.whisper_model,
            device=CFG.whisper_device,
            compute_type=CFG.whisper_compute_type,
        )
        # self._ollama = Client(host=CFG.ollama_host)   # Ollama (disabled)
        self._llm = OpenAI(
            base_url=CFG.llm_base_url,
            api_key=CFG.llm_api_key,
            timeout=CFG.llm_timeout_seconds,
        )
        logger.info("Whisper model loaded.")

    def is_loaded(self) -> bool:
        # return self._whisper is not None and self._ollama is not None   # Ollama (disabled)
        return self._whisper is not None and self._llm is not None

    # ---- LLM -------------------------------------------------------

    # --- Ollama version (disabled) ---
    # def _call_model(self, prompt: str, model: str | None = None,
    #                 temperature: float | None = None, json_mode: bool = False) -> str:
    #     kwargs: dict[str, Any] = {
    #         "model": model or CFG.ollama_model,
    #         "messages": [{"role": "user", "content": prompt}],
    #         "options": {"temperature": CFG.ollama_temperature if temperature is None else temperature},
    #     }
    #     if json_mode:
    #         kwargs["format"] = "json"
    #     response = self._ollama.chat(**kwargs)
    #     return response.message.content.strip()

    # --- LM Studio version ---
    def _call_model(
        self,
        prompt: str,
        model: str | None = None,
        temperature: float | None = None,
        json_mode: bool = False,
    ) -> str:
        selected_model = model or CFG.llm_model
        kwargs: dict[str, Any] = {
            "model": selected_model,
            "messages": [{"role": "user", "content": prompt}],
            "temperature": CFG.llm_temperature if temperature is None else temperature,
            # Qwen2.5 sampling defaults (verify with: ollama show qwen2.5:7b --modelfile)
            "top_p": CFG.llm_top_p,
            "extra_body": {
                "top_k": CFG.llm_top_k,
                "repeat_penalty": CFG.llm_repeat_penalty,
            },
        }
        if json_mode:
            # Equivalent of Ollama's format="json".
            kwargs["response_format"] = {
                "type": "json_schema",
                "json_schema": {"name": "review", "strict": True, "schema": REVIEW_SCHEMA},
            }

        response = self._llm.chat.completions.create(**kwargs)
        choice = response.choices[0]
        logger.info("LLM model=%s finish_reason=%s", selected_model, choice.finish_reason)
        if choice.finish_reason == "length":
            logger.warning("LLM output was truncated (finish_reason=length). Increase context length.")
        return (choice.message.content or "").strip()

    # ---- pipeline stages -------------------------------------------

    def _transcribe(self, audio_path: str) -> str:
        audio = decode_audio_with_av(audio_path)
        segments, _ = self._whisper.transcribe(
            audio,
            language=CFG.whisper_language,
            beam_size=CFG.whisper_beam_size,
            vad_filter=False,
            condition_on_previous_text=False,
            initial_prompt=MEDICAL_INITIAL_PROMPT,
        )
        parts = []
        for segment in segments:
            logger.info("[%.2f-%.2f] %s", segment.start, segment.end, segment.text)
            parts.append(segment.text)
        return normalize_whitespace(" ".join(parts))

    def _cluster(self, transcript: str) -> list[dict[str, str]]:
        raw = self._call_model(CLUSTER_PROMPT + "\n\nORIGINAL TRANSCRIPT:\n" + transcript)
        failure = ""

        for attempt in range(CFG.cluster_retries + 1):
            try:
                clusters = parse_json_response(raw)["clusters"]
                valid, failure = validate_clusters(transcript, clusters)
                if valid:
                    return [{"type": c["type"], "text": c["text"]} for c in clusters]
            except (ValueError, json.JSONDecodeError, TypeError) as exc:
                failure = str(exc)

            if attempt < CFG.cluster_retries:
                log_section(f"CLUSTER VALIDATION FAILED - RETRY {attempt + 1}")
                logger.warning(failure)
                raw = self._call_model(
                    REPAIR_CLUSTER_PROMPT.format(transcript=transcript, failure=failure)
                )

        log_section("CLUSTERING FALLBACK")
        logger.warning("Qwen segmentation failed validation. Using sentence-aware fallback.")
        return fallback_chunk_transcript(transcript)

    def _retrieve(self, cluster: dict[str, str]) -> list[dict[str, Any]]:
        try:
            results = rag_service.search(
                cluster["text"], limit=CFG.rag_top_k, min_score=CFG.rag_min_score
            )
        except Exception as exc:
            logger.error("RAG error for [%s]: %s", cluster["type"], exc)
            return []

        logger.info("RETRIEVED RESULTS for [%s]:", cluster["type"])
        if results:
            for j, result in enumerate(results, start=1):
                score = result.get("score")
                score_text = f"{float(score):.4f}" if score is not None else "N/A"
                logger.info("#%d score=%s %s", j, score_text, result.get("text", ""))
        else:
            logger.info("No relevant RAG results.")
        return results

    @staticmethod
    def _build_retrieved_context(results: list[dict[str, Any]]) -> str:
        seen: set[str] = set()
        lines: list[str] = []
        for result in results:
            text = normalize_whitespace(str(result.get("text", "")))
            if not text or text.casefold() in seen:
                continue
            seen.add(text.casefold())
            score = result.get("score")
            prefix = f"[score={float(score):.4f}] " if score is not None else ""
            lines.append(prefix + text)
        return "\n".join(lines) if lines else "(No retrieved examples.)"

    def _correct(self, cluster: dict[str, str], results: list[dict[str, Any]]) -> str:
        prompt = CORRECT_CLUSTER_PROMPT.format(
            source=cluster["text"],
            retrieved=self._build_retrieved_context(results),
        )
        corrected = strip_code_fences(self._call_model(prompt)).strip()
        return corrected or cluster["text"]

    def _review(self, source: str, candidate: str) -> dict[str, Any]:
        """Return PASS/FLAG from a fresh reviewer call; fail closed if review fails."""
        prompt = REVIEW_CLUSTER_PROMPT.format(source=source, candidate=candidate)
        try:
            raw = self._call_model(
                prompt,
                model=CFG.reviewer_model,
                temperature=CFG.reviewer_temperature,
                json_mode=True,
            )
            parsed = json.loads(strip_code_fences(raw))
            verdict = str(parsed.get("verdict", "")).upper()
            issues = parsed.get("issues", [])
            if verdict not in {"PASS", "FLAG"} or not isinstance(issues, list):
                raise ValueError("Reviewer JSON has an invalid verdict or issues list.")
            if verdict == "PASS" and issues:
                # Inconsistent reviewer response: treat it as a flag, not a pass.
                verdict = "FLAG"
            return {"verdict": verdict, "issues": issues}
        except Exception as exc:
            logger.error("Reviewer call/parse failed; failing closed: %s", exc)
            return {
                "verdict": "FLAG",
                "issues": [{
                    "category": "POSSIBLE_TRANSCRIPTION_ERROR",
                    "source_text": source,
                    "candidate_text": candidate,
                    "reason": "Independent review failed; human review is required.",
                }],
            }

    def _correct_and_review(
        self, cluster: dict[str, str], results: list[dict[str, Any]]
    ) -> tuple[str, dict[str, Any]]:
        """Correct, review independently, and retry once using review feedback."""
        source = cluster["text"]
        candidate = self._correct(cluster, results)
        review = self._review(source, candidate)

        for attempt in range(CFG.reviewer_retry_limit):
            if review["verdict"] == "PASS":
                break
            log_section(f"REVIEW FLAG - {cluster['type']} - REVISION {attempt + 1}")
            logger.info(json.dumps(review["issues"], ensure_ascii=False, indent=2))
            revise_prompt = REVISE_CLUSTER_PROMPT.format(
                source=source,
                candidate=candidate,
                issues=json.dumps(review["issues"], ensure_ascii=False),
            )
            revised = strip_code_fences(self._call_model(revise_prompt)).strip()
            candidate = revised or source
            review = self._review(source, candidate)

        if review["verdict"] == "FLAG":
            logger.warning("REVIEW STATUS: FLAG - keeping source text; human review required.")
            candidate = source
        else:
            logger.info("REVIEW STATUS: PASS")
        return candidate, review

    # ---- public API ------------------------------------------------

    def generate(self, audio_path: str, output_dir: str) -> str:
        """Run the full pipeline and return the path to the generated .docx."""
        if not self.is_loaded():
            raise RuntimeError("ReportService is not loaded. Call report_service.load() first.")
        if not os.path.isfile(audio_path):
            raise FileNotFoundError(f"Audio file not found: {audio_path}")

        log_section("TRANSCRIBE FULL AUDIO")
        transcript = self._transcribe(audio_path)
        logger.info(transcript)
        if not transcript:
            raise RuntimeError("Whisper returned an empty transcript.")

        log_section("CLUSTER TRANSCRIPT")
        clusters = self._cluster(transcript)
        for i, cluster in enumerate(clusters, start=1):
            logger.info("%d. [%s] %s", i, cluster["type"], cluster["text"])

        corrected_clusters: list[str] = []
        for i, cluster in enumerate(clusters, start=1):
            log_section(f"CLUSTER {i}/{len(clusters)} - {cluster['type']}")
            logger.info("SOURCE: %s", cluster["text"])
            results = self._retrieve(cluster)
            corrected, review = self._correct_and_review(cluster, results)
            logger.info("REVIEW VERDICT: %s", review["verdict"])
            if review["issues"]:
                logger.info(json.dumps(review["issues"], ensure_ascii=False, indent=2))
            logger.info("FINAL CLUSTER: %s", corrected)
            corrected_clusters.append(corrected)

        report = "\n\n".join(t.strip() for t in corrected_clusters if t.strip())

        os.makedirs(output_dir, exist_ok=True)
        txt_path = os.path.join(output_dir, "formatted_report.txt")
        docx_path = os.path.join(output_dir, "report.docx")

        with open(txt_path, "w", encoding="utf-8") as f:
            f.write(report)
        create_docx(report, docx_path)

        log_section("REPORT GENERATED")
        logger.info("TXT:  %s", txt_path)
        logger.info("DOCX: %s", docx_path)
        return docx_path


report_service = ReportService()