import base64
import os
import tempfile
import time
import cv2
import numpy as np
from flask import Flask, jsonify, render_template, request, send_file
from flask_cors import CORS

from config import MODEL_PATH
from services.image_service import process_image2
from services.model_service import model_service
from services.process_manager import process_manager
from services.video_service import convert_to_playable_mp4, process_video

app = Flask(__name__)
CORS(app)

# Allow larger file uploads (e.g., 1 GB max content length)
app.config['MAX_CONTENT_LENGTH'] = 1000 * 1024 * 1024

# Directory for streaming large temporary videos
TEMP_VIDEO_DIR = tempfile.mkdtemp()

model_service.load()


@app.route('/api/process-image', methods=['POST'])
def process_image():
    session_id = None
    try:
        if 'image' not in request.files:
            return jsonify({'error': 'No image file provided'}), 400

        file = request.files['image']
        if file.filename == '':
            return jsonify({'error': 'No file selected'}), 400

        session_id = process_manager.generate_session_id()
        process_manager.register(session_id, "image")

        image_bytes = file.read()
        image_array = np.frombuffer(image_bytes, np.uint8)
        image = cv2.imdecode(image_array, cv2.IMREAD_COLOR)

        if image is None:
            return jsonify({'error': 'Invalid image file'}), 400

        original_image, colored_image, boxes, mask = process_image2(image, session_id)

        if colored_image is None:
            return jsonify({'error': 'Failed to process image'}), 500

        # Encode ORIGINAL image (bottom layer for the slider)
        original_rgb = cv2.cvtColor(original_image, cv2.COLOR_BGR2RGB)
        _, orig_buffer = cv2.imencode('.jpg', original_rgb, [cv2.IMWRITE_JPEG_QUALITY, 90])
        original_base64 = base64.b64encode(orig_buffer).decode('utf-8')

        # Encode COLORED image (top layer, revealed/hidden by the slider)
        colored_rgb = cv2.cvtColor(colored_image, cv2.COLOR_BGR2RGB)
        _, colored_buffer = cv2.imencode('.jpg', colored_rgb, [cv2.IMWRITE_JPEG_QUALITY, 90])
        colored_base64 = base64.b64encode(colored_buffer).decode('utf-8')

        mask_base64 = None
        if mask is not None:
            _, mask_buffer = cv2.imencode('.jpg', mask, [cv2.IMWRITE_JPEG_QUALITY, 80])
            mask_base64 = base64.b64encode(mask_buffer).decode('utf-8')

        return jsonify({
            'success': True,
            'original_image': original_base64,
            'colored_image': colored_base64,
            'mask_image': mask_base64,
            'detections': boxes,
            'detection_count': len(boxes),
            'session_id': session_id
        })

    except Exception as e:
        print(f"Error in API endpoint: {str(e)}")
        return jsonify({'error': f'Server error: {str(e)}'}), 500
    finally:
        if session_id:
            process_manager.remove(session_id)


@app.route('/api/convert-video', methods=['POST'])
def convert_video_endpoint():
    """
    Transcodes large uploaded videos to temporary MP4 files and serves
    them directly via stream rather than base64 strings.
    """
    try:
        if 'video' not in request.files:
            return jsonify({'error': 'No video file provided'}), 400

        file = request.files['video']
        if file.filename == '':
            return jsonify({'error': 'No file selected'}), 400

        # Process conversion
        video_bytes = convert_to_playable_mp4(file)

        # Save converted video to temporary file to avoid base64 JSON payload overflow
        temp_filename = f"converted_{int(time.time())}_{os.urandom(4).hex()}.mp4"
        temp_path = os.path.join(TEMP_VIDEO_DIR, temp_filename)

        with open(temp_path, 'wb') as f:
            f.write(video_bytes)

        return jsonify({
            'success': True,
            'stream_url': f'/api/stream-video/{temp_filename}'
        })

    except Exception as e:
        print(f"Error converting video: {str(e)}")
        return jsonify({'error': str(e)}), 500


@app.route('/api/stream-video/<filename>', methods=['GET'])
def stream_video(filename):
    """Serve temporary converted video directly to HTML5 video element."""
    file_path = os.path.join(TEMP_VIDEO_DIR, filename)
    if not os.path.exists(file_path):
        return jsonify({'error': 'File not found or expired'}), 404
    return send_file(file_path, mimetype='video/mp4')


@app.route('/api/cancel-process', methods=['POST'])
def cancel_process():
    try:
        session_id = None
        if request.is_json:
            data = request.get_json()
            session_id = data.get('session_id') if data else None
        else:
            session_id = request.form.get('session_id')
            if not session_id:
                try:
                    raw_data = request.get_data(as_text=True)
                    import json
                    data = json.loads(raw_data)
                    session_id = data.get('session_id')
                except Exception:
                    pass

        if not session_id:
            return jsonify({'error': 'No session ID provided'}), 400

        if process_manager.cancel(session_id):
            return jsonify({"success": True, "message": "Process marked for cancellation"})

        return jsonify({"error": "Process not found"}), 404
    except Exception as e:
        return jsonify({'error': f'Server error: {str(e)}'}), 500


@app.route('/api/active-processes', methods=['GET'])
def get_active_processes():
    process_manager.cleanup_expired()
    return jsonify({
        "active_processes": process_manager.count(),
        "processes": list(process_manager.get_active_processes().keys())
    })


@app.route('/api/health', methods=['GET'])
def health_check():
    return jsonify({
        'status': 'healthy',
        'model_loaded': model_service.is_loaded(),
        'model_file_exists': os.path.exists(MODEL_PATH),
        'device': model_service.get_device()
    })


@app.route("/")
def index():
    return render_template("index.html")


@app.route('/upload.html')
def upload():
    return send_file(os.path.join('templates', 'upload.html'))


@app.route('/upload_video.html')
def upload_video():
    return send_file(os.path.join('templates', 'upload_video.html'))


@app.route('/live_stream.html')
def live_stream():
    return send_file(os.path.join('templates', 'live_stream.html'))


@app.route('/<path:filename>')
def serve_static(filename):
    try:
        return send_file(filename)
    except Exception:
        return "File not found", 404


if __name__ == '__main__':
    port = int(os.environ.get('PORT', 5000))
    app.run(host='0.0.0.0', port=port, debug=False)