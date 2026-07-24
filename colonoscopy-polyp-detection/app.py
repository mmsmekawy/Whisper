import os
import sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), 'model'))
from flask import Flask, request, jsonify, send_file
from flask_cors import CORS
import cv2
import torch
import numpy as np
from PIL import Image
import io
import base64
import tempfile
import uuid
import threading
import time
from polyp_det import example, val_transform, run_inference, process_video, process_video_to_memory
from flask import render_template

app = Flask(__name__)
CORS(app)

# Global variables for tracking active processes
active_processes = {}
process_lock = threading.Lock()

# Load the model
device = 'cuda' if torch.cuda.is_available() else 'cpu'
print(f"Using device: {device}")

model = None
model_path = os.path.join('model', 'best_polyp_segmentation_model_e15.pth')

try:
    print("Loading polyp detection model...")
    model = example().to(device)
    
    if os.path.exists(model_path):
        model.load_state_dict(torch.load(model_path, map_location=device))
        print("✅ Model loaded successfully")
    else:
        print(f"❌ Model file not found at {model_path}")
        print("Please ensure the model file is in the correct location")
        print("The application will still run but won't be able to process images.")
except Exception as e:
    print(f"❌ Error loading model: {e}")
    print("The application will still run but won't be able to process images.")

def generate_session_id():
    """Generate a unique session ID for tracking processes"""
    return str(uuid.uuid4())

def cleanup_expired_processes():
    """Clean up processes that have been running for too long (5 minutes)"""
    current_time = time.time()
    with process_lock:
        expired_sessions = []
        for session_id, process_info in active_processes.items():
            if current_time - process_info['start_time'] > 300:  # 5 minutes
                expired_sessions.append(session_id)
        
        for session_id in expired_sessions:
            del active_processes[session_id]
            print(f"Cleaned up expired process: {session_id}")

def process_image_with_model(image_array, session_id=None):
    """Process image with the polyp detection model"""
    if model is None:
        raise Exception("Model not loaded. Please check if the model file exists.")
        
    try:
        # Check if process was cancelled
        if session_id and session_id in active_processes:
            if active_processes[session_id].get('cancelled', False):
                raise Exception("Processing was cancelled")
        
        # Convert to RGB if needed
        if len(image_array.shape) == 3 and image_array.shape[2] == 3:
            image_rgb = cv2.cvtColor(image_array, cv2.COLOR_BGR2RGB)
        else:
            image_rgb = image_array
            
        # Resize to 512x512
        image_resized = cv2.resize(image_rgb, (512, 512))
        
        # Convert to tensor and apply transforms
        image_tensor = torch.from_numpy(image_resized).permute(2, 0, 1)
        image_tensor = val_transform(image_tensor)
        
        # Check for cancellation before inference
        if session_id and session_id in active_processes:
            if active_processes[session_id].get('cancelled', False):
                raise Exception("Processing was cancelled")
        
        # Run inference
        pred_mask = run_inference(model, image_tensor, device)
        
        # Check for cancellation after inference
        if session_id and session_id in active_processes:
            if active_processes[session_id].get('cancelled', False):
                raise Exception("Processing was cancelled")
        
        # Convert mask to binary
        mask_np = pred_mask[0].cpu().numpy()
        mask_uint8 = (mask_np * 255).astype(np.uint8)
        mask_resized = cv2.resize(mask_uint8, (512, 512), interpolation=cv2.INTER_NEAREST)
        
        # Find contours and draw bounding boxes
        contours, _ = cv2.findContours(mask_resized, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        boxes = []
        
        # Create result image with bounding boxes
        result_image = image_resized.copy()
        
        for contour in contours:
            if cv2.contourArea(contour) > 10:  # Filter small contours
                x, y, w, h = cv2.boundingRect(contour)
                cv2.rectangle(result_image, (x, y), (x + w, y + h), (0, 255, 0), 2)
                boxes.append({
                    'x': int(x),
                    'y': int(y),
                    'width': int(w),
                    'height': int(h),
                    'area': int(w * h)
                })
        
        return result_image, boxes, mask_uint8
        
    except Exception as e:
        print(f"Error processing image: {str(e)}")
        return None, [], None

@app.route('/api/process-image', methods=['POST'])
def process_image():
    """API endpoint to process uploaded image"""
    session_id = None
    try:
        if 'image' not in request.files:
            return jsonify({'error': 'No image file provided'}), 400
        
        file = request.files['image']
        if file.filename == '':
            return jsonify({'error': 'No file selected'}), 400
        
        # Generate session ID for tracking
        session_id = generate_session_id()
        
        # Register this process
        with process_lock:
            active_processes[session_id] = {
                'type': 'image',
                'start_time': time.time(),
                'cancelled': False
            }
        
        # Clean up expired processes
        cleanup_expired_processes()
        
        # Read image
        image_bytes = file.read()
        image_array = np.frombuffer(image_bytes, np.uint8)
        image = cv2.imdecode(image_array, cv2.IMREAD_COLOR)
        
        if image is None:
            return jsonify({'error': 'Invalid image file'}), 400
        
        # Process image with model
        result_image, boxes, mask = process_image_with_model(image, session_id)
        
        if result_image is None:
            return jsonify({'error': 'Failed to process image'}), 500
        
        # Convert result image to base64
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
            'session_id': session_id
        })
        
    except Exception as e:
        print(f"Error in API endpoint: {str(e)}")
        return jsonify({'error': f'Server error: {str(e)}'}), 500
    finally:
        # Clean up session
        if session_id:
            with process_lock:
                if session_id in active_processes:
                    del active_processes[session_id]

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
        
        with process_lock:
            if session_id in active_processes:
                active_processes[session_id]['cancelled'] = True
                print(f"Marked process {session_id} for cancellation")
                return jsonify({'success': True, 'message': 'Process marked for cancellation'})
            else:
                return jsonify({'error': 'Process not found'}), 404
                
    except Exception as e:
        print(f"Error cancelling process: {str(e)}")
        return jsonify({'error': f'Server error: {str(e)}'}), 500

@app.route('/api/active-processes', methods=['GET'])
def get_active_processes():
    """API endpoint to get information about active processes"""
    try:
        with process_lock:
            cleanup_expired_processes()
            active_count = len(active_processes)
            return jsonify({
                'active_processes': active_count,
                'processes': list(active_processes.keys())
            })
    except Exception as e:
        print(f"Error getting active processes: {str(e)}")
        return jsonify({'error': f'Server error: {str(e)}'}), 500

@app.route('/api/health', methods=['GET'])
def health_check():
    """Health check endpoint"""
    return jsonify({
        'status': 'healthy',
        'model_loaded': model is not None,
        'model_file_exists': os.path.exists(model_path),
        'device': device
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
    """API endpoint to process uploaded video"""
    session_id = None
    try:
        if 'video' not in request.files:
            return jsonify({'error': 'No video file provided'}), 400
        
        file = request.files['video']
        if file.filename == '':
            return jsonify({'error': 'No file selected'}), 400
        
        # Generate session ID for tracking
        session_id = generate_session_id()
        
        # Register this process
        with process_lock:
            active_processes[session_id] = {
                'type': 'video',
                'start_time': time.time(),
                'cancelled': False
            }
        
        # Clean up expired processes
        cleanup_expired_processes()
        
        # Create temporary file for input
        input_temp = tempfile.NamedTemporaryFile(delete=False, suffix='.mp4')
        
        try:
            # Save uploaded video to temporary file
            file.save(input_temp.name)
            input_temp.close()
            
            # Check if process was cancelled
            if session_id in active_processes and active_processes[session_id].get('cancelled', False):
                raise Exception("Processing was cancelled")
            
            # Process video using the model
            if model is None:
                return jsonify({'error': 'Model not loaded. Please check if the model file exists.'}), 500
            
            # Use the new memory-based processing function
            video_data, log_data = process_video_to_memory(input_temp.name, model, device)

            if video_data is None:
                return jsonify({'error': 'Failed to process video'}), 500
            
            # Convert video to base64 for sending to frontend
            video_base64 = base64.b64encode(video_data).decode('utf-8')
            
            return jsonify({
                'success': True,
                'processed_video': video_base64,
                'detection_log': log_data,
                'message': 'Video processed successfully',
                'session_id': session_id
            })
            
        finally:
            # Clean up temporary input file
            try:
                if os.path.exists(input_temp.name):
                    os.unlink(input_temp.name)
            except:
                pass
        
    except Exception as e:
        print(f"Error in video processing endpoint: {str(e)}")
        return jsonify({'error': f'Server error: {str(e)}'}), 500
    finally:
        # Clean up session
        if session_id:
            with process_lock:
                if session_id in active_processes:
                    del active_processes[session_id]

def periodic_cleanup():
    """Periodic cleanup of expired processes"""
    while True:
        try:
            time.sleep(60)  # Run every minute
            cleanup_expired_processes()
        except Exception as e:
            print(f"Error in periodic cleanup: {e}")

if __name__ == '__main__':
    port = int(os.environ.get('PORT', 5000))
    app.run(host='0.0.0.0', port=port, debug=False) 