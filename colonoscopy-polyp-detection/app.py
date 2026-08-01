import os
from services.video_service import process_video, convert_to_playable_mp4
from flask import Flask, request, jsonify, send_file, render_template
from flask_cors import CORS
from services.process_manager import process_manager
import cv2
import numpy as np
import base64

import time
from services.image_service import process_image2
from config import  MODEL_PATH
from services.model_service import model_service

from datetime import datetime

# Base directory for storing procedure captures
BASE_CAPTURES_DIR = 'saved_captures'
os.makedirs(BASE_CAPTURES_DIR, exist_ok=True)

# Tracks the currently active procedure session directory
current_session_folder = None

app = Flask(__name__)
CORS(app)



# Load model
model_service.load()


@app.route('/api/start-session', methods=['POST'])
def start_session():
  """Starts a new procedure session using Patient Identifier + Date & Time."""
  global current_session_folder

  # Get patient identifier from request payload (default to 'Patient_1' if not provided)
  data = request.get_json() if request.is_json else {}
  patient_id = data.get('patient_id', 'Patient_1').replace(' ', '_')

  # Generate date-timestamp
  timestamp = datetime.now().strftime('%Y-%m-%d_%H-%M-%S')

  # Construct meaningful folder name: session_Patient_1_2026-08-01_11-40-00
  folder_name = f'session_{patient_id}_{timestamp}'
  current_session_folder = os.path.join(BASE_CAPTURES_DIR, folder_name)

  os.makedirs(current_session_folder, exist_ok=True)

  return jsonify({
      'success': True,
      'message': 'New patient session started',
      'session_folder': current_session_folder,
  })


@app.route('/api/end-session', methods=['POST'])
def end_session():
  """Closes the current session."""
  global current_session_folder
  completed_folder = current_session_folder
  current_session_folder = None

  return jsonify({
      'success': True,
      'message': 'Session ended',
      'completed_session': completed_folder,
  })


@app.route('/api/process-image', methods=['POST'])
def process_image():  # -> tuple[Any, Literal[400]] | tuple[Any, Literal[500]] | Any:
  """API endpoint to process uploaded image and save polyp detections into session folders."""
  session_id = None
  try:
    if 'image' not in request.files:
      return jsonify({'error': 'No image file provided'}), 400

    file = request.files['image']
    if file.filename == '':
      return jsonify({'error': 'No file selected'}), 400

    session_id = process_manager.generate_session_id()

    process_manager.register(session_id, 'image')
    process_manager.cleanup_expired()
    # Read image
    image_bytes = file.read()
    image_array = np.frombuffer(image_bytes, np.uint8)
    image = cv2.imdecode(image_array, cv2.IMREAD_COLOR)

    if image is None:
      return jsonify({'error': 'Invalid image file'}), 400

    # Process image with model
    result_image, boxes, mask = process_image2(image, session_id)

    if result_image is None:
      return jsonify({'error': 'Failed to process image'}), 500

    # SESSION-BASED IMAGE SAVING LOGIC
    global current_session_folder

    # Fallback: Create folder if doctor didn't explicitly press 'Start Session'
    if current_session_folder is None:
      timestamp = datetime.now().strftime('%Y-%m-%d_%H-%M-%S')
      current_session_folder = os.path.join(
          BASE_CAPTURES_DIR, f'session_{timestamp}'
      )
      os.makedirs(current_session_folder, exist_ok=True)

    # Save frame to disk only if polyps/detections are found
    if boxes and len(boxes) > 0:
      frame_timestamp = datetime.now().strftime('%H-%M-%S_%f')[:-3]
      image_filename = f'polyp_detection_{frame_timestamp}.jpg'
      save_path = os.path.join(current_session_folder, image_filename)

      # Save the annotated BGR result image directly
      cv2.imwrite(save_path, result_image)

    # Convert result image to base64 for browser preview
    result_image_rgb = cv2.cvtColor(result_image, cv2.COLOR_BGR2RGB)
    _, buffer = cv2.imencode('.jpg', result_image_rgb)
    result_base64 = base64.b64encode(buffer).decode('utf-8')

    # Convert mask to base64 if available
    mask_base64 = None
    if mask is not None:
      _, mask_buffer = cv2.imencode('.jpg', mask)
      mask_base64 = base64.b64encode(mask_buffer).decode('utf-8')

    return jsonify({
        'success': True,
        'result_image': result_base64,
        'mask_image': mask_base64,
        'detections': boxes,
        'detection_count': len(boxes),
        'session_id': session_id,
    })

  except Exception as e:
    print(f'Error in API endpoint: {str(e)}')
    return jsonify({'error': f'Server error: {str(e)}'}), 500
  finally:
    # Clean up session
    if session_id:
      process_manager.remove(session_id)

@app.route('/api/convert-video', methods=['POST'])
def convert_video_endpoint():
    """
    Fast transcode of an uploaded video into a browser-playable H.264 MP4.
    This does NOT run the AI model - it's purely so formats the <video> tag
    can't natively play (wmv, mov/hevc, avi, etc.) can be previewed and
    frame-sampled in the browser.
    """
    try:
        if 'video' not in request.files:
            return jsonify({'error': 'No video file provided'}), 400

        file = request.files['video']
        if file.filename == '':
            return jsonify({'error': 'No file selected'}), 400

        video_bytes = convert_to_playable_mp4(file)
        video_base64 = base64.b64encode(video_bytes).decode('utf-8')

        return jsonify({
            'success': True,
            'converted_video': video_base64
        })

    except Exception as e:
        print(f"Error converting video: {str(e)}")
        return jsonify({'error': str(e)}), 500

@app.route('/api/cancel-process', methods=['POST'])
def cancel_process():
    """API endpoint to cancel ongoing processing"""
    try:
        # Handle both JSON and form data (for sendBeacon compatibility)
        session_id = None
        
        if request.is_json:
            data = request.get_json()
            session_id = data.get('session_id') if data else None
        else:
            # Handle form data from sendBeacon
            session_id = request.form.get('session_id')
            if not session_id:
                # Try to parse JSON from raw data
                try:
                    raw_data = request.get_data(as_text=True)
                    import json
                    data = json.loads(raw_data)
                    session_id = data.get('session_id')
                except:
                    pass
        
        if not session_id:
            return jsonify({'error': 'No session ID provided'}), 400
        if process_manager.cancel(session_id):
            print(f"Marked process {session_id} for cancellation")
            return jsonify({
                "success": True,
                "message": "Process marked for cancellation"
            })

        return jsonify({
            "error": "Process not found"
        }), 404
    except Exception as e:
        print(f"Error cancelling process: {str(e)}")
        return jsonify({'error': f'Server error: {str(e)}'}), 500

@app.route('/api/active-processes', methods=['GET'])
def get_active_processes():
    """API endpoint to get information about active processes"""
    process_manager.cleanup_expired()

    return jsonify({
    "active_processes": process_manager.count(),
    "processes": list(
        process_manager.get_active_processes().keys()
    )
})

@app.route('/api/health', methods=['GET'])
def health_check():
    """Health check endpoint"""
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
    """Serve the upload page"""
    return send_file(os.path.join('templates', 'upload.html'))

@app.route('/upload_video.html')
def upload_video():
    """Serve the video upload page"""
    return send_file(os.path.join('templates', 'upload_video.html'))

@app.route('/live_stream.html')
def live_stream():
    """Serve the live stream page"""
    return send_file(os.path.join('templates', 'live_stream.html'))

@app.route('/<path:filename>')
def serve_static(filename):
    """Serve static files (CSS, images, etc.)"""
    try:
        return send_file(filename)
    except:
        return "File not found", 404

@app.route('/api/process-video', methods=['POST'])
def process_video_endpoint():
    session_id = None

    try:
        if 'video' not in request.files:
            return jsonify({'error': 'No video file provided'}), 400

        file = request.files['video']

        if file.filename == '':
            return jsonify({'error': 'No file selected'}), 400

        session_id = process_manager.generate_session_id()

        process_manager.register(session_id, "video")
        process_manager.cleanup_expired()

        video_data, log_data = process_video(
            file,
            session_id
        )

        video_base64 = base64.b64encode(video_data).decode("utf-8")

        return jsonify({
            "success": True,
            "processed_video": video_base64,
            "detection_log": log_data,
            "message": "Video processed successfully",
            "session_id": session_id
        })

    except Exception as e:
        print(f"Error in video processing endpoint: {e}")

        return jsonify({
            "error": f"Server error: {e}"
        }), 500

    finally:
        if session_id:
            process_manager.remove(session_id)
def periodic_cleanup():
    """Periodic cleanup of expired processes"""
    while True:
        try:
            time.sleep(60)  # Run every minute
            process_manager.cleanup_expired()
        except Exception as e:
            print(f"Error in periodic cleanup: {e}")

if __name__ == '__main__':
    port = int(os.environ.get('PORT', 5000))
    app.run(host='0.0.0.0', port=port, debug=False)