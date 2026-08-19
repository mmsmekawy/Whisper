import atexit
import base64
import logging
import os
import tempfile
import time
import json
from flask import Response

import cv2
import numpy as np
from flask import Flask, jsonify, request, send_file
from flask_cors import CORS

from config import MODEL_PATH
from services.image_service import process_image2
from services.model_service import model_service
from services.process_manager import process_manager
from services.video_service import convert_to_playable_mp4

# Configure Logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

app = Flask(__name__)

# Allow Angular frontend to communicate with Flask backend
CORS(
    app,
    resources={
        r"/api/*": {
            "origins": [
                "http://localhost:4200"
            ]
        }
    }
)

# Allow large video uploads (up to 1 GB)
app.config['MAX_CONTENT_LENGTH'] = 1000 * 1024 * 1024

# Set up temporary directory for converted videos with auto-cleanup on exit
temp_dir_obj = tempfile.TemporaryDirectory()
TEMP_VIDEO_DIR = temp_dir_obj.name


def cleanup_temp_dir():
    try:
        temp_dir_obj.cleanup()
        logger.info("Temporary video directory cleaned up successfully.")
    except Exception as e:
        logger.error(f"Error during temp directory cleanup: {e}")


atexit.register(cleanup_temp_dir)

# Load AI model when backend starts
model_service.load()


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
            # Support both key naming conventions ("width"/"height" from
            # process_image2, or "w"/"h" from other producers).
            w = int(box.get('width', box.get('w', 0)))
            h = int(box.get('height', box.get('h', 0)))
            cv2.rectangle(bbox_img, (x, y), (x + w, y + h), (0, 255, 0), 2)
        elif isinstance(box, (list, tuple)) and len(box) >= 4:
            x1, y1, x2, y2 = map(int, box[:4])
            cv2.rectangle(bbox_img, (x1, y1), (x2, y2), (0, 255, 0), 2)

    return bbox_img


# =========================================================
# IMAGE PROCESSING
# =========================================================
@app.route('/api/process-image', methods=['POST'])
def process_image():
    session_id = None

    try:
        if 'image' not in request.files:
            return jsonify({'error': 'No image file provided'}), 400

        file = request.files['image']

        if file.filename == '':
            return jsonify({'error': 'No file selected'}), 400

        # Create processing session
        session_id = process_manager.generate_session_id()
        process_manager.register(session_id, "image")

        # Read image from stream
        image_bytes = file.read()
        image_array = np.frombuffer(image_bytes, np.uint8)
        image = cv2.imdecode(image_array, cv2.IMREAD_COLOR)

        if image is None:
            return jsonify({'error': 'Invalid image file'}), 400

        # Run AI detection
        original_image, colored_image, boxes, mask = process_image2(
            image, session_id
        )

        if colored_image is None:
            return jsonify({'error': 'Failed to process image'}), 500

        # Draw green bounding boxes only (without blue fill mask)
        bbox_image = draw_bounding_boxes_only(original_image, boxes)

        # -------------------------------------------------
        # ENCODE IMAGES TO BASE64 (BGR -> RGB FIX)
        # -------------------------------------------------
        original_rgb = cv2.cvtColor(original_image, cv2.COLOR_BGR2RGB)
        bbox_rgb = cv2.cvtColor(bbox_image, cv2.COLOR_BGR2RGB)
        colored_rgb = cv2.cvtColor(colored_image, cv2.COLOR_BGR2RGB)

        _, orig_buffer = cv2.imencode(
            '.jpg', original_rgb, [cv2.IMWRITE_JPEG_QUALITY, 90]
        )
        original_base64 = base64.b64encode(orig_buffer).decode('utf-8')

        _, bbox_buffer = cv2.imencode(
            '.jpg', bbox_rgb, [cv2.IMWRITE_JPEG_QUALITY, 90]
        )
        bbox_base64 = base64.b64encode(bbox_buffer).decode('utf-8')

        _, colored_buffer = cv2.imencode(
            '.jpg', colored_rgb, [cv2.IMWRITE_JPEG_QUALITY, 90]
        )
        colored_base64 = base64.b64encode(colored_buffer).decode('utf-8')

        mask_base64 = None
        if mask is not None:
            mask_to_encode = cv2.cvtColor(mask, cv2.COLOR_BGR2RGB) if len(mask.shape) == 3 else mask
            _, mask_buffer = cv2.imencode(
                '.jpg', mask_to_encode, [cv2.IMWRITE_JPEG_QUALITY, 80]
            )
            mask_base64 = base64.b64encode(mask_buffer).decode('utf-8')

        # -------------------------------------------------
        # RESPONSE
        # -------------------------------------------------
        return jsonify({
            'success': True,
            'original_image': original_base64,
            'bbox_image': bbox_base64,
            'colored_image': colored_base64,
            'mask_image': mask_base64,
            'detections': boxes,
            'detection_count': len(boxes),
            'session_id': session_id
        })

    except Exception as e:
        logger.error(f"Error in image processing endpoint: {str(e)}", exc_info=True)
        return jsonify({'error': f'Server error: {str(e)}'}), 500

    finally:
        if session_id:
            process_manager.remove(session_id)

# =========================================================
# VIDEO CONVERSION
# =========================================================

@app.route('/api/convert-video', methods=['POST'])
def convert_video_endpoint():
    logger.info("========== CONVERT VIDEO START ==========")

    try:
        if 'video' not in request.files:
            logger.error("Conversion failed: No video file in request.")
            return jsonify({'error': 'No video file provided'}), 400

        file = request.files['video']
        logger.info(f"Received file: {file.filename}")

        if file.filename == '':
            logger.error("Conversion failed: Empty filename.")
            return jsonify({'error': 'No file selected'}), 400

        logger.info("Starting FFmpeg conversion...")
        video_bytes = convert_to_playable_mp4(file)
        logger.info(f"FFmpeg conversion finished. Bytes produced: {len(video_bytes)}")

        temp_filename = f"converted_{int(time.time())}_{os.urandom(4).hex()}.mp4"
        temp_path = os.path.join(TEMP_VIDEO_DIR, temp_filename)

        logger.info(f"Saving converted video to: {temp_path}")
        with open(temp_path, 'wb') as f:
            f.write(video_bytes)

        response = {
            'success': True,
            'stream_url': f'/api/stream-video/{temp_filename}'
        }

        logger.info("========== CONVERT VIDEO END ==========")
        return jsonify(response)

    except Exception as e:
        logger.error(f"Conversion Error: {str(e)}", exc_info=True)
        return jsonify({'error': str(e)}), 500


# =========================================================
# STREAM CONVERTED VIDEO
# =========================================================

@app.route('/api/stream-video/<filename>', methods=['GET'])
def stream_video(filename):
    """Serve a temporarily converted MP4 video to the client."""
    file_path = os.path.join(TEMP_VIDEO_DIR, filename)

    if not os.path.exists(file_path):
        return jsonify({'error': 'File not found or expired'}), 404

    try:
        return send_file(
            file_path,
            mimetype='video/mp4',
            as_attachment=False,
            conditional=True  # Enables HTTP Range requests for video seeking
        )
    except Exception as e:
        logger.error(f"Error streaming video file {filename}: {str(e)}")
        return jsonify({'error': 'Failed to stream video file'}), 500


# =========================================================
# CANCEL PROCESS
# =========================================================

@app.route('/api/cancel-process', methods=['POST'])
def cancel_process():
    try:
        data = request.get_json(silent=True) or {}
        session_id = data.get('session_id') or request.form.get('session_id')

        if not session_id:
            return jsonify({'error': 'No session ID provided'}), 400

        if process_manager.cancel(session_id):
            return jsonify({
                'success': True,
                'message': 'Process marked for cancellation'
            })

        return jsonify({'error': 'Process not found'}), 404

    except Exception as e:
        logger.error(f"Error canceling process: {str(e)}", exc_info=True)
        return jsonify({'error': f'Server error: {str(e)}'}), 500


# =========================================================
# ACTIVE PROCESSES
# =========================================================

@app.route('/api/active-processes', methods=['GET'])
def get_active_processes():
    process_manager.cleanup_expired()

    return jsonify({
        'active_processes': process_manager.count(),
        'processes': list(process_manager.get_active_processes().keys())
    })


# =========================================================
# HEALTH CHECK
# =========================================================

@app.route('/api/health', methods=['GET'])
def health_check():
    return jsonify({
        'status': 'healthy',
        'model_loaded': model_service.is_loaded(),
        'model_file_exists': os.path.exists(MODEL_PATH),
        'device': model_service.get_device()
    })


# =========================================================
# VIDEO REVIEW ENDPOINTS
# =========================================================

@app.route('/api/review/start', methods=['POST'])
def start_review():
    try:
        if 'video' not in request.files:
            return jsonify({'error': 'No video file provided'}), 400

        file = request.files['video']
        if file.filename == '':
            return jsonify({'error': 'No file selected'}), 400

        # Generate session ID for tracking
        session_id = process_manager.generate_session_id()
        process_manager.register(session_id, "video_review")

        # Save temporary video file for processing
        temp_filename = f"review_{session_id}_{int(time.time())}.mp4"
        temp_path = os.path.join(TEMP_VIDEO_DIR, temp_filename)
        file.save(temp_path)

        return jsonify({
            'success': True,
            'session_id': session_id
        })

    except Exception as e:
        logger.error(f"Error starting video review: {str(e)}", exc_info=True)
        return jsonify({'error': f'Server error: {str(e)}'}), 500


@app.route('/api/review/stream/<session_id>', methods=['GET'])
def stream_review(session_id):
    """Server-Sent Events (SSE) stream for emitting frame detection results."""
    def generate():
        # Clean up temporary video after streaming completes
        matching_files = [
            f for f in os.listdir(TEMP_VIDEO_DIR) if f.startswith(f"review_{session_id}_")
        ]
        video_path = os.path.join(TEMP_VIDEO_DIR, matching_files[0]) if matching_files else None

        try:
            if not video_path or not os.path.exists(video_path):
                yield f"event: error\ndata: {json.dumps({'message': 'Video session not found'})}\n\n"
                return

            cap = cv2.VideoCapture(video_path)
            frame_number = 0
            fps = cap.get(cv2.CAP_PROP_FPS) or 30.0

            while cap.isOpened():
                if process_manager.is_cancelled(session_id):
                    yield f"event: error\ndata: {json.dumps({'message': 'Processing cancelled'})}\n\n"
                    break

                ret, frame = cap.read()
                if not ret:
                    break

                frame_number += 1
                # Process 1 frame every second (adjust step as needed)
                if frame_number % int(fps) != 0:
                    continue

                timestamp = frame_number / fps

                # Process frame using AI model
                orig_img, col_img, boxes, mask = process_image2(frame, session_id)

                if col_img is None or len(boxes) == 0:
                    continue  # Skip frames with no polyp detections

                # Generate bbox-only frame (green box, no blue overlay fill)
                bbox_img = draw_bounding_boxes_only(orig_img, boxes)

                # Channel swap (BGR -> RGB fix) before encoding
                orig_rgb = cv2.cvtColor(orig_img, cv2.COLOR_BGR2RGB)
                bbox_rgb = cv2.cvtColor(bbox_img, cv2.COLOR_BGR2RGB)
                col_rgb = cv2.cvtColor(col_img, cv2.COLOR_BGR2RGB)

                _, orig_buf = cv2.imencode('.jpg', orig_rgb, [cv2.IMWRITE_JPEG_QUALITY, 85])
                _, bbox_buf = cv2.imencode('.jpg', bbox_rgb, [cv2.IMWRITE_JPEG_QUALITY, 85])
                _, col_buf = cv2.imencode('.jpg', col_rgb, [cv2.IMWRITE_JPEG_QUALITY, 85])

                mask_base64 = None
                if mask is not None:
                    mask_rgb = cv2.cvtColor(mask, cv2.COLOR_BGR2RGB) if len(mask.shape) == 3 else mask
                    _, mask_buf = cv2.imencode('.jpg', mask_rgb, [cv2.IMWRITE_JPEG_QUALITY, 80])
                    mask_base64 = base64.b64encode(mask_buf).decode('utf-8')

                frame_payload = {
                    'filename': f"frame_{frame_number}.jpg",
                    'frame_number': frame_number,
                    'timestamp': round(timestamp, 2),
                    'original_image': base64.b64encode(orig_buf).decode('utf-8'),
                    'bbox_image': base64.b64encode(bbox_buf).decode('utf-8'),
                    'colored_image': base64.b64encode(col_buf).decode('utf-8'),
                    'mask_image': mask_base64,
                    'detection_count': len(boxes),
                    'detections': boxes
                }

                # Emit event to Angular EventSource
                yield f"event: image\ndata: {json.dumps(frame_payload)}\n\n"

            cap.release()
            yield "event: done\ndata: {}\n\n"

        except Exception as e:
            logger.error(f"Error in review stream: {str(e)}", exc_info=True)
            yield f"event: error\ndata: {json.dumps({'message': str(e)})}\n\n"

        finally:
            process_manager.remove(session_id)
            if video_path and os.path.exists(video_path):
                try:
                    os.remove(video_path)
                except OSError:
                    pass

    return Response(generate(), mimetype='text/event-stream')


# =========================================================
# START FLASK SERVER
# =========================================================

if __name__ == '__main__':
    port = int(os.environ.get('PORT', 5000))

    app.run(
        host='0.0.0.0',
        port=port,
        debug=False
    )