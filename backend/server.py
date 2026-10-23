import atexit
import base64
import json
import logging
import os
import shutil
import tempfile
import time
import cv2
import numpy as np
from fastapi import FastAPI, UploadFile, File, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import (
    FileResponse,
    JSONResponse,
    Response,
    StreamingResponse,
)
from pydantic import BaseModel
from starlette.background import BackgroundTask
from starlette.concurrency import run_in_threadpool
from config import MODEL_PATH
from services.image_service import process_image2
from services.model_service import model_service
from services.process_manager import process_manager
from services.video_service import convert_to_playable_mp4
from services.rag_service import rag_service
from services.report_service import report_service

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

app = FastAPI(
    title="Colonoscopy AI & Medical Report API",
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:4200"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

temp_dir_obj = tempfile.TemporaryDirectory()
TEMP_VIDEO_DIR = temp_dir_obj.name

def cleanup_temp_dir():
    try:
        temp_dir_obj.cleanup()
        logger.info("Temporary video directory cleaned up successfully.")
    except Exception as e:
        logger.error(f"Error during temp directory cleanup: {e}")

atexit.register(cleanup_temp_dir)

logger.info("Loading polyp detection model...")
model_service.load()
logger.info("Polyp detection model loaded.")

logger.info("Loading RAG service...")
rag_service.load()
logger.info("RAG service loaded.")

logger.info("Loading report service (Whisper)...")
report_service.load()
logger.info("Report service loaded.")

def draw_bounding_boxes_only(original_image: np.ndarray, boxes: list) -> np.ndarray:
    """
    Draws green bounding boxes on a clean copy of the original frame
    without applying any overlay mask fill.

    `boxes` (as produced by services.image_service.process_image2) are dicts
    shaped like: {"x": int, "y": int, "width": int, "height": int, "area": int}
    We also accept "w"/"h" and tuple/list (x1, y1, x2, y2) forms for
    robustness against other callers/formats.
    """
    bbox_img = original_image.copy()
    for box in boxes:
        if isinstance(box, dict):
            x = int(box.get('x', 0))
            y = int(box.get('y', 0))
            w = int(box.get('width', box.get('w', 0)))
            h = int(box.get('height', box.get('h', 0)))
            cv2.rectangle(bbox_img, (x, y), (x + w, y + h), (0, 255, 0), 2)
        elif isinstance(box, (list, tuple)) and len(box) >= 4:
            x1, y1, x2, y2 = map(int, box[:4])
            cv2.rectangle(bbox_img, (x1, y1), (x2, y2), (0, 255, 0), 2)
    return bbox_img

@app.get("/api/health")
async def health_check():
    return {
        "status": "healthy",
        "model_loaded": model_service.is_loaded(),
        "model_file_exists": os.path.exists(MODEL_PATH),
        "device": model_service.get_device(),
        "rag_loaded": rag_service.is_loaded(),
        "report_service_loaded": report_service.is_loaded(),
    }

@app.post("/api/process-image")
async def process_image(image: UploadFile = File(...)):
    session_id = None
    try:
        if not image.filename:
            raise HTTPException(status_code=400, detail="No file selected")
        session_id = process_manager.generate_session_id()
        process_manager.register(session_id, "image")
        image_bytes = await image.read()
        image_array = np.frombuffer(image_bytes, np.uint8)
        image_cv = cv2.imdecode(image_array, cv2.IMREAD_COLOR)

        if image_cv is None:
            raise HTTPException(status_code=400, detail="Invalid image file")
        original_image, colored_image, boxes, mask = process_image2(image_cv, session_id)

        if colored_image is None:
            raise HTTPException(status_code=500, detail="Failed to process image")
        bbox_image = draw_bounding_boxes_only(original_image, boxes)
        original_rgb = cv2.cvtColor(original_image, cv2.COLOR_BGR2RGB)
        success, orig_buffer = cv2.imencode(".jpg", original_rgb, [cv2.IMWRITE_JPEG_QUALITY, 90])

        if not success:
            raise HTTPException(status_code=500, detail="Failed to encode original image")
        original_base64 = base64.b64encode(orig_buffer).decode("utf-8")
        bbox_rgb = cv2.cvtColor(bbox_image, cv2.COLOR_BGR2RGB)
        success, bbox_buffer = cv2.imencode(".jpg", bbox_rgb, [cv2.IMWRITE_JPEG_QUALITY, 90])

        if not success:
            raise HTTPException(status_code=500, detail="Failed to encode bbox image")
        bbox_base64 = base64.b64encode(bbox_buffer).decode("utf-8")
        colored_rgb = cv2.cvtColor(colored_image, cv2.COLOR_BGR2RGB)
        success, colored_buffer = cv2.imencode(".jpg", colored_rgb, [cv2.IMWRITE_JPEG_QUALITY, 90])

        if not success:
            raise HTTPException(status_code=500, detail="Failed to encode colored image")
        colored_base64 = base64.b64encode(colored_buffer).decode("utf-8")
        mask_base64 = None
        
        if mask is not None:
            if len(mask.shape) == 3:
                mask_to_encode = cv2.cvtColor(mask, cv2.COLOR_BGR2RGB)
            else:
                mask_to_encode = mask
            success, mask_buffer = cv2.imencode(".jpg", mask_to_encode, [cv2.IMWRITE_JPEG_QUALITY, 80])
            if success:
                mask_base64 = base64.b64encode(mask_buffer).decode("utf-8")
        return {
            "success": True,
            "original_image": original_base64,
            "bbox_image": bbox_base64,
            "colored_image": colored_base64,
            "mask_image": mask_base64,
            "detections": boxes,
            "detection_count": len(boxes),
            "session_id": session_id,
        }
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error in image processing endpoint: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Server error: {str(e)}")
    finally:
        if session_id:
            process_manager.remove(session_id)

@app.post("/api/convert-video")
async def convert_video_endpoint(video: UploadFile = File(...)):
    logger.info("========== CONVERT VIDEO START ==========")
    try:
        if not video.filename:
            raise HTTPException(status_code=400, detail="No file selected")
        logger.info(f"Received file: {video.filename}")
        logger.info("Starting FFmpeg conversion...")
        video_bytes = await convert_to_playable_mp4(video)
        logger.info(f"FFmpeg conversion finished. Bytes produced: {len(video_bytes)}")
        temp_filename = f"converted_{int(time.time())}_{os.urandom(4).hex()}.mp4"
        temp_path = os.path.join(TEMP_VIDEO_DIR, temp_filename)
        logger.info(f"Saving converted video to: {temp_path}")
        with open(temp_path, "wb") as f:
            f.write(video_bytes)
        logger.info("========== CONVERT VIDEO END ==========")
        return {
            "success": True,
            "stream_url": f"/api/stream-video/{temp_filename}",
        }
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Conversion Error: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/api/stream-video/{filename}")
async def stream_video(filename: str):
    file_path = os.path.join(TEMP_VIDEO_DIR, filename)
    if not os.path.exists(file_path):
        raise HTTPException(status_code=404, detail="File not found or expired")
    try:
        return FileResponse(file_path, media_type="video/mp4", filename=None)
    except Exception as e:
        logger.error(f"Error streaming video file {filename}: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail="Failed to stream video file")

@app.post("/api/cancel-process")
async def cancel_process(data: dict):
    try:
        session_id = data.get("session_id")
        if not session_id:
            raise HTTPException(status_code=400, detail="No session ID provided")
        if process_manager.cancel(session_id):
            return {"success": True, "message": "Process marked for cancellation"}
        raise HTTPException(status_code=404, detail="Process not found")
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error canceling process: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Server error: {str(e)}")

@app.get("/api/active-processes")
async def get_active_processes():
    process_manager.cleanup_expired()
    return {
        "active_processes": process_manager.count(),
        "processes": list(process_manager.get_active_processes().keys()),
    }

@app.post("/api/review/start")
async def start_review(video: UploadFile = File(...)):
    try:
        if not video.filename:
            raise HTTPException(status_code=400, detail="No file selected")
        session_id = process_manager.generate_session_id()
        process_manager.register(session_id, "video_review")
        temp_filename = f"review_{session_id}_{int(time.time())}.mp4"
        temp_path = os.path.join(TEMP_VIDEO_DIR, temp_filename)
        with open(temp_path, "wb") as buffer:
            shutil.copyfileobj(video.file, buffer)
        return {"success": True, "session_id": session_id}
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error starting video review: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Server error: {str(e)}")

@app.get("/api/review/stream/{session_id}")
async def stream_review(session_id: str):
    async def generate():
        video_path = None
        try:
            matching_files = [
                f for f in os.listdir(TEMP_VIDEO_DIR)
                if f.startswith(f"review_{session_id}_")
            ]
            if matching_files:
                video_path = os.path.join(TEMP_VIDEO_DIR, matching_files[0])
            if not video_path or not os.path.exists(video_path):
                yield (
                    "event: error\n"
                    "data: " + json.dumps({"message": "Video session not found"}) + "\n\n"
                )
                return
            cap = cv2.VideoCapture(video_path)
            if not cap.isOpened():
                yield (
                    "event: error\n"
                    "data: " + json.dumps({"message": "Could not open video"}) + "\n\n"
                )
                return
            frame_number = 0
            fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
            while cap.isOpened():
                if process_manager.is_cancelled(session_id):
                    yield (
                        "event: error\n"
                        "data: " + json.dumps({"message": "Processing cancelled"}) + "\n\n"
                    )
                    break
                ret, frame = cap.read()
                if not ret:
                    break
                frame_number += 1
                if frame_number % int(fps) != 0:
                    continue
                timestamp = frame_number / fps
                orig_img, col_img, boxes, mask = process_image2(frame, session_id)
                if col_img is None or len(boxes) == 0:
                    continue
                bbox_img = draw_bounding_boxes_only(orig_img, boxes)
                orig_rgb = cv2.cvtColor(orig_img, cv2.COLOR_BGR2RGB)
                bbox_rgb = cv2.cvtColor(bbox_img, cv2.COLOR_BGR2RGB)
                col_rgb = cv2.cvtColor(col_img, cv2.COLOR_BGR2RGB)
                _, orig_buf = cv2.imencode(".jpg", orig_rgb, [cv2.IMWRITE_JPEG_QUALITY, 85])
                _, bbox_buf = cv2.imencode(".jpg", bbox_rgb, [cv2.IMWRITE_JPEG_QUALITY, 85])
                _, col_buf = cv2.imencode(".jpg", col_rgb, [cv2.IMWRITE_JPEG_QUALITY, 85])
                mask_base64 = None
                if mask is not None:
                    if len(mask.shape) == 3:
                        mask_rgb = cv2.cvtColor(mask, cv2.COLOR_BGR2RGB)
                    else:
                        mask_rgb = mask
                    _, mask_buf = cv2.imencode(".jpg", mask_rgb, [cv2.IMWRITE_JPEG_QUALITY, 80])
                    mask_base64 = base64.b64encode(mask_buf).decode("utf-8")
                frame_payload = {
                    "filename": f"frame_{frame_number}.jpg",
                    "frame_number": frame_number,
                    "timestamp": round(timestamp, 2),
                    "original_image": base64.b64encode(orig_buf).decode("utf-8"),
                    "bbox_image": base64.b64encode(bbox_buf).decode("utf-8"),
                    "colored_image": base64.b64encode(col_buf).decode("utf-8"),
                    "mask_image": mask_base64,
                    "detection_count": len(boxes),
                    "detections": boxes,
                }
                yield "event: image\ndata: " + json.dumps(frame_payload) + "\n\n"
            cap.release()
            yield "event: done\ndata: {}\n\n"
        except Exception as e:
            logger.error(f"Error in review stream: {e}", exc_info=True)
            yield "event: error\ndata: " + json.dumps({"message": str(e)}) + "\n\n"
        finally:
            process_manager.remove(session_id)
            if video_path and os.path.exists(video_path):
                try:
                    os.remove(video_path)
                except OSError:
                    pass
    return StreamingResponse(
        generate(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )

@app.post("/generate-report")
async def generate(audio: UploadFile = File(...)):
    work_dir = tempfile.mkdtemp(prefix="report_", dir=TEMP_VIDEO_DIR)
    try:
        if not audio.filename:
            raise HTTPException(status_code=400, detail="No audio file provided")
        audio_path = os.path.join(work_dir, os.path.basename(audio.filename))
        with open(audio_path, "wb") as buffer:
            shutil.copyfileobj(audio.file, buffer)
        report_path = await run_in_threadpool(
            report_service.generate, audio_path, work_dir
        )
        return FileResponse(
            report_path,
            media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            filename="report.docx",
            background=BackgroundTask(shutil.rmtree, work_dir, ignore_errors=True),
        )
    except HTTPException:
        shutil.rmtree(work_dir, ignore_errors=True)
        raise
    except Exception as e:
        shutil.rmtree(work_dir, ignore_errors=True)
        logger.error(f"Report generation error: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Report generation failed: {str(e)}")

class SearchRequest(BaseModel):
    query: str
    limit: int = 5

@app.post("/api/rag/search")
async def rag_search(request: SearchRequest):
    try:
        results = await run_in_threadpool(rag_service.search, request.query, request.limit)
        return {"query": request.query, "results": results}
    except Exception as e:
        logger.error(f"RAG search error: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"RAG search failed: {str(e)}")

@app.get("/")
async def root():
    return {
        "message": "Colonoscopy AI & Medical Report API",
        "status": "running",
    }