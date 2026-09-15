import os
import cv2

from services.image_service import process_image2
from services.image_encoding import encode_detection_result
from services.model_service import model_service
from services.process_manager import process_manager
from services.video_service import transcode_video_fast


def process_video_for_review_stream(
    input_path,
    session_id=None,
    frame_interval=10
):
    """
    Generator yielding detection frames via streaming as soon as they are processed.
    """
    if not model_service.is_loaded():
        raise RuntimeError("Model not loaded. Please check if the model file exists.")

    fast_path = None
    read_path = input_path

    try:
        fast_path = transcode_video_fast(input_path)
        read_path = fast_path
    except Exception as e:
        print(f"Fast transcode failed, falling back to original file: {e}")

    cap = cv2.VideoCapture(read_path)

    if not cap.isOpened():
        if fast_path and os.path.exists(fast_path):
            try:
                os.unlink(fast_path)
            except OSError:
                pass
        raise RuntimeError("Cannot open uploaded video source.")

    fps = cap.get(cv2.CAP_PROP_FPS)
    if fps <= 0:
        fps = 30.0

    frame_idx = 0

    try:
        while True:
            if session_id and process_manager.is_cancelled(session_id):
                print(f"Session {session_id} cancelled by user. Terminating loop.")
                raise RuntimeError("Processing was cancelled.")

            if frame_idx % frame_interval != 0:
                if not cap.grab():
                    break
                frame_idx += 1
                continue

            ret, frame = cap.read()
            if not ret:
                break

            original_image, colored_image, boxes, mask = process_image2(
                frame,
                session_id
            )

            if colored_image is not None and len(boxes) > 0:
                encoded = encode_detection_result(
                    original_image,
                    colored_image,
                    mask
                )

                yield {
                    "filename": f"frame_{frame_idx:06d}.jpg",
                    "frame_number": frame_idx,
                    "timestamp": round(frame_idx / fps, 2),
                    "original_image": encoded["original_image"],
                    "colored_image": encoded["colored_image"],
                    "mask_image": encoded["mask_image"],
                    "detection_count": len(boxes),
                    "detections": boxes
                }

            frame_idx += 1

    finally:
        cap.release()
        if fast_path and os.path.exists(fast_path):
            try:
                os.unlink(fast_path)
            except OSError:
                pass


def process_video_for_review(input_path, session_id=None, frame_interval=10):
    return list(
        process_video_for_review_stream(
            input_path,
            session_id=session_id,
            frame_interval=frame_interval
        )
    )