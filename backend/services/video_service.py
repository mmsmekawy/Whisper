# import os
# import tempfile
# import subprocess
# import sys
# sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "model"))

# from polyp_det import process_video_to_memory
# import polyp_det
# print("Using polyp_det from:", polyp_det.__file__)

# from services.model_service import model_service
# from services.process_manager import process_manager


# def process_video(file, session_id=None):
#     """
#     Process an uploaded video.

#     Returns:
#         (video_data, log_data)
#     """

#     if not model_service.is_loaded():
#         raise Exception(
#             "Model not loaded. Please check if the model file exists."
#         )

#     input_temp = tempfile.NamedTemporaryFile(
#         delete=False,
#         suffix=".mp4"
#     )

#     try:
#         file.save(input_temp.name)
#         input_temp.close()

#         if session_id and process_manager.is_cancelled(session_id):
#             raise Exception("Processing was cancelled")

#         model = model_service.get_model()
#         device = model_service.get_device()

#         video_data, log_data = process_video_to_memory(
#             input_temp.name,
#             model,
#             device
#         )

#         if session_id and process_manager.is_cancelled(session_id):
#             raise Exception("Processing was cancelled")

#         if video_data is None:
#             raise Exception("Failed to process video")

#         return video_data, log_data

#     finally:
#         try:
#             if os.path.exists(input_temp.name):
#                 os.unlink(input_temp.name)
#         except OSError:
#             pass


# def convert_to_playable_mp4(file, timeout=120):
#     """
#     Transcode an uploaded video (any format ffmpeg can read - wmv, mov, avi, etc.)
#     into a browser-playable H.264/AAC MP4. This is a fast re-encode, not AI
#     processing, meant purely so the <video> tag can display it.

#     Returns:
#         bytes of the converted MP4 file.

#     Raises:
#         RuntimeError if ffmpeg is missing or the conversion fails.
#     """
#     input_temp = tempfile.NamedTemporaryFile(
#         delete=False,
#         suffix=os.path.splitext(file.filename or "")[1] or ".bin"
#     )
#     output_path = input_temp.name + "_converted.mp4"

#     try:
#         file.save(input_temp.name)
#         input_temp.close()

#         try:
#             result = subprocess.run(
#                 [
#                     "ffmpeg", "-y",
#                     "-i", input_temp.name,
#                     "-c:v", "libx264",
#                     "-preset", "veryfast",
#                     "-crf", "23",
#                     "-pix_fmt", "yuv420p",
#                     "-c:a", "aac",
#                     "-movflags", "+faststart",
#                     output_path,
#                 ],
#                 capture_output=True,
#                 timeout=timeout,
#             )
#         except FileNotFoundError:
#             raise RuntimeError(
#                 "ffmpeg is not installed or not on PATH. Install it "
#                 "(e.g. 'sudo apt install ffmpeg' on Ubuntu/Debian, "
#                 "'brew install ffmpeg' on macOS, or add an ffmpeg build "
#                 "to PATH on Windows), then restart the server."
#             )

#         if result.returncode != 0:
#             stderr_tail = result.stderr.decode(errors="ignore")[-800:]
#             raise RuntimeError(f"ffmpeg conversion failed: {stderr_tail}")

#         with open(output_path, "rb") as f:
#             return f.read()

#     finally:
#         for p in (input_temp.name, output_path):
#             try:
#                 if os.path.exists(p):
#                     os.unlink(p)
#             except OSError:
#                 pass



import os
import tempfile
import subprocess

import model.polyp_det as polyp_det
from model.polyp_det import process_video_to_memory

from services.model_service import model_service
from services.process_manager import process_manager

print("Using polyp_det from:", polyp_det.__file__)

from services.model_service import model_service
from services.process_manager import process_manager


def process_video(file, session_id=None):
    """
    Process an uploaded video.

    Returns:
        (video_data, log_data)
    """

    if not model_service.is_loaded():
        raise Exception(
            "Model not loaded. Please check if the model file exists."
        )

    input_temp = tempfile.NamedTemporaryFile(
        delete=False,
        suffix=".mp4"
    )

    try:
        file.save(input_temp.name)
        input_temp.close()

        if session_id and process_manager.is_cancelled(session_id):
            raise Exception("Processing was cancelled")

        model = model_service.get_model()
        device = model_service.get_device()

        video_data, log_data = process_video_to_memory(
            input_temp.name,
            model,
            device
        )

        if session_id and process_manager.is_cancelled(session_id):
            raise Exception("Processing was cancelled")

        if video_data is None:
            raise Exception("Failed to process video")

        return video_data, log_data

    finally:
        try:
            if os.path.exists(input_temp.name):
                os.unlink(input_temp.name)
        except OSError:
            pass


def _run_ffmpeg_transcode(input_path, output_path, timeout=120):
    try:
        result = subprocess.run(
            [
                "ffmpeg", "-y",
                "-i", input_path,
                "-c:v", "libx264",
                "-preset", "veryfast",
                "-crf", "23",
                "-pix_fmt", "yuv420p",
                "-c:a", "aac",
                "-movflags", "+faststart",
                output_path,
            ],
            capture_output=True,
            timeout=timeout,
        )
    except FileNotFoundError:
        raise RuntimeError(
            "ffmpeg is not installed or not on PATH. Install it "
            "(e.g. 'sudo apt install ffmpeg' on Ubuntu/Debian, "
            "'brew install ffmpeg' on macOS, or add an ffmpeg build "
            "to PATH on Windows), then restart the server."
        )

    if result.returncode != 0:
        stderr_tail = result.stderr.decode(errors="ignore")[-800:]
        raise RuntimeError(f"ffmpeg conversion failed: {stderr_tail}")


def transcode_video_fast(input_path, timeout=120):
    """
    Re-encode an arbitrary input video into a compact, standard H.264 MP4
    with a fast preset.

    Why: OpenCV's VideoCapture can be very slow decoding some source
    codecs frame-by-frame (odd endoscopy-export formats, variable frame
    rate captures, etc). Doing one quick ffmpeg pass up front and then
    having cv2 read the resulting file is usually much faster overall
    for a pipeline like this one that reads a large fraction of frames.

    Returns the path to the transcoded file - caller must delete it when
    done (it's a temp sibling of input_path, not input_path itself).
    """
    output_path = input_path + "_fast.mp4"
    _run_ffmpeg_transcode(input_path, output_path, timeout=timeout)
    return output_path


# def convert_to_playable_mp4(file, timeout=120):
#     """
#     Transcode an uploaded video (any format ffmpeg can read - wmv, mov, avi, etc.)
#     into a browser-playable H.264/AAC MP4. This is a fast re-encode, not AI
#     processing, meant purely so the <video> tag can display it.

#     Returns:
#         bytes of the converted MP4 file.

#     Raises:
#         RuntimeError if ffmpeg is missing or the conversion fails.
#     """
#     input_temp = tempfile.NamedTemporaryFile(
#         delete=False,
#         suffix=os.path.splitext(file.filename or "")[1] or ".bin"
#     )
#     output_path = input_temp.name + "_converted.mp4"

#     try:
#         file.save(input_temp.name)
#         input_temp.close()

#         _run_ffmpeg_transcode(input_temp.name, output_path, timeout=timeout)

#         with open(output_path, "rb") as f:
#             return f.read()

#     finally:
#         for p in (input_temp.name, output_path):
#             try:
#                 if os.path.exists(p):
#                     os.unlink(p)
#             except OSError:
#                 pass

async def convert_to_playable_mp4(file, timeout=120):
    """
    Convert an uploaded FastAPI UploadFile into a browser-playable
    H.264/AAC MP4.

    Returns:
        bytes: Converted MP4 data.
    """

    input_temp = tempfile.NamedTemporaryFile(
        delete=False,
        suffix=os.path.splitext(file.filename or "")[1] or ".bin"
    )

    output_path = input_temp.name + "_converted.mp4"

    try:
        # FastAPI UploadFile -> write uploaded bytes to temp file
        file_data = await file.read()

        input_temp.write(file_data)
        input_temp.close()

        print(f"Temporary input file: {input_temp.name}")
        print("Starting FFmpeg conversion...")

        _run_ffmpeg_transcode(
            input_temp.name,
            output_path,
            timeout=timeout
        )

        with open(output_path, "rb") as f:
            return f.read()

    finally:
        for p in (input_temp.name, output_path):
            try:
                if os.path.exists(p):
                    os.unlink(p)
            except OSError:
                pass