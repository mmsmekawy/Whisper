
import os
import cv2
import torch
import numpy as np
import tempfile
import subprocess

from pathlib import Path
from PIL import Image
from tqdm import tqdm

from services.model_service import model_service


# ============================================================
# CHECKPOINT CONFIGURATION
# ============================================================

OUTPUT_SIZE = (512, 512)


def _get_runtime_config():
    """Read preprocessing and postprocessing settings from the loaded checkpoint."""
    bundle = model_service.get_bundle()
    params = model_service.get_postproc()

    if not bundle:
        raise RuntimeError(
            "EndoSight checkpoint is not loaded. "
            "Call model_service.load() during FastAPI startup first."
        )

    required = ("thr", "min_area", "gate")
    missing = [key for key in required if key not in params]
    if missing:
        raise RuntimeError(
            f"Checkpoint postprocessing configuration is missing: {missing}"
        )

    return bundle, params


# ============================================================
# PREPROCESSING
# Must match the training notebook
# ============================================================

def green_inset_box(im):
    """Locate the green inset in the lower-left part of an endoscopy image."""
    h, w = im.shape[:2]

    y0 = int(h * 0.5)
    sub = im[y0:, :int(w * 0.5)]

    if sub.size == 0:
        return None

    b, g, r = [
        sub[..., i].astype(np.int16)
        for i in range(3)
    ]

    mask = (g > 120) & (g - r > 70) & (g - b > 70)

    if mask.sum() < 0.0004 * h * w:
        return None

    ys, xs = np.where(mask)

    x0, x1 = xs.min(), xs.max()
    yy0, yy1 = ys.min() + y0, ys.max() + y0

    mx = int(0.35 * (x1 - x0 + 1)) + 4
    my = int(0.35 * (yy1 - yy0 + 1)) + 4

    return (
        max(0, x0 - mx),
        max(0, yy0 - my),
        min(w, x1 + mx),
        min(h, yy1 + my),
    )


def blank_inset(im):
    """Black out the green inset area when one is detected."""
    box = green_inset_box(im)

    if box is None:
        return im

    im = im.copy()
    x0, y0, x1, y1 = box
    im[y0:y1, x0:x1] = 0

    return im


def preprocess_for_model(bgr, bundle=None):
    """
    Reproduce training preprocessing:
      1. Optional blank inset.
      2. Resize to cache_size.
      3. Resize to img_size.
    """
    if bundle is None:
        bundle, _ = _get_runtime_config()

    image = bgr.copy()

    if bool(bundle.get("blank_inset", False)):
        image = blank_inset(image)

    cache_size = int(
        bundle.get("cache_size", bundle.get("img_size", 352))
    )
    img_size = int(bundle.get("img_size", 352))

    image = cv2.resize(
        image,
        (cache_size, cache_size),
        interpolation=cv2.INTER_AREA,
    )

    image = cv2.resize(
        image,
        (img_size, img_size),
        interpolation=cv2.INTER_AREA,
    )

    return image


def to_tensor(rgb_u8, bundle=None):
    """Convert RGB uint8 image to a normalized CHW float tensor."""
    if bundle is None:
        bundle, _ = _get_runtime_config()

    mean = np.asarray(
        bundle.get("mean", [0.485, 0.456, 0.406]),
        dtype=np.float32,
    ).reshape(1, 1, 3)

    std = np.asarray(
        bundle.get("std", [0.229, 0.224, 0.225]),
        dtype=np.float32,
    ).reshape(1, 1, 3)

    image = rgb_u8.astype(np.float32) / 255.0
    image = (image - mean) / std

    image = np.ascontiguousarray(image.transpose(2, 0, 1))

    return torch.from_numpy(image)


# ============================================================
# POSTPROCESSING
# Uses the exact parameters saved in the checkpoint
# ============================================================

def postprocess_one(prob, cls_p, params):
    """Apply classification gate, threshold, and connected-component filtering."""
    if params.get("gate", 0) > 0 and cls_p < params["gate"]:
        return np.zeros(prob.shape, dtype=np.uint8)

    binary = (
        np.asarray(prob, dtype=np.float32) > params["thr"]
    ).astype(np.uint8)

    min_area = int(params.get("min_area", 0))

    if min_area > 0 and binary.any():
        count, labels, stats, _ = cv2.connectedComponentsWithStats(
            binary,
            connectivity=8,
        )

        keep = np.zeros(count, dtype=bool)
        keep[1:] = stats[1:, cv2.CC_STAT_AREA] >= min_area

        binary = keep[labels].astype(np.uint8)

    return binary


# ============================================================
# MODEL INFERENCE
# ============================================================

@torch.inference_mode()
def predict_image(model, bgr, device=None, bundle=None, params=None, tta=None):
    """
    Run EndoSight inference on one original BGR image.

    Returns:
        prob:       segmentation probability map at model input resolution
        polyp_score: image-level classification probability
        mask:       postprocessed binary mask at model input resolution
        mask_full:  postprocessed mask resized to original image dimensions
        prob_full:  probability map resized to original image dimensions
    """
    if bundle is None or params is None:
        loaded_bundle, loaded_params = _get_runtime_config()

        if bundle is None:
            bundle = loaded_bundle

        if params is None:
            params = loaded_params

    if device is None:
        device = model_service.get_device()

    device = torch.device(device)

    if tta is None:
        tta = bool(params.get("tta", True))

    original_h, original_w = bgr.shape[:2]

    preprocessed = preprocess_for_model(bgr, bundle)
    rgb = cv2.cvtColor(preprocessed, cv2.COLOR_BGR2RGB)

    x = to_tensor(rgb, bundle).unsqueeze(0).to(device)

    model.eval()

    # Original image prediction
    seg_logits, cls_logits = model(x)

    prob_tensor = torch.sigmoid(seg_logits.float())
    cls_tensor = torch.sigmoid(cls_logits.float()).reshape(-1)

    # Horizontal-flip test-time augmentation
    if tta:
        flipped_x = torch.flip(x, dims=[3])
        flipped_seg, flipped_cls = model(flipped_x)

        flipped_prob = torch.flip(
            torch.sigmoid(flipped_seg.float()),
            dims=[3],
        )

        flipped_cls_prob = torch.sigmoid(
            flipped_cls.float()
        ).reshape(-1)

        prob_tensor = (prob_tensor + flipped_prob) / 2.0
        cls_tensor = (cls_tensor + flipped_cls_prob) / 2.0

    prob = prob_tensor[0, 0].cpu().numpy()
    cls_score = float(cls_tensor[0].cpu().item())

    mask = postprocess_one(prob, cls_score, params)

    mask_full = cv2.resize(
        mask,
        (original_w, original_h),
        interpolation=cv2.INTER_NEAREST,
    )

    prob_full = cv2.resize(
        prob,
        (original_w, original_h),
        interpolation=cv2.INTER_LINEAR,
    )

    return {
        "prob": prob,
        "polyp_score": cls_score,
        "mask": mask,
        "mask_full": mask_full,
        "prob_full": prob_full,
        "predicted_fraction": float(mask.mean()),
    }


def run_inference(model, image_tensor, device, params=None):
    """
    Compatibility helper for callers that already have a normalized tensor.

    For full training-matched preprocessing and TTA, use predict_image().
    """
    if params is None:
        _, params = _get_runtime_config()

    model.eval()

    with torch.inference_mode():
        x = image_tensor.unsqueeze(0).to(device)

        seg_logits, cls_logits = model(x)

        prob = torch.sigmoid(seg_logits.float())
        cls_score = float(
            torch.sigmoid(cls_logits.float()).reshape(-1)[0].item()
        )

        mask = postprocess_one(
            prob[0, 0].cpu().numpy(),
            cls_score,
            params,
        )

    return torch.from_numpy(mask).unsqueeze(0)


# ============================================================
# VISUALIZATION AND BOUNDING BOXES
# ============================================================

def compute_sweep_slider_pos(frame_idx, total_frames):
    """Return a slider position sweeping from left to right over a video."""
    if total_frames <= 1:
        return 0.5

    return float(np.clip(frame_idx / (total_frames - 1), 0.0, 1.0))


def _write_log(log_file, message):
    if log_file is None:
        return

    try:
        log_file.write(message + "\n")
        log_file.flush()
    except (AttributeError, OSError):
        pass


def _render_prediction(frame, mask_full, slider_pos=0.5):
    """Create the blue-mask overlay, green boxes, and comparison slider."""
    output_frame = cv2.resize(
        frame,
        OUTPUT_SIZE,
        interpolation=cv2.INTER_AREA,
    )

    mask = cv2.resize(
        mask_full.astype(np.uint8),
        OUTPUT_SIZE,
        interpolation=cv2.INTER_NEAREST,
    )

    mask = (mask > 0).astype(np.uint8)
    colored = output_frame.copy()

    # Blue mask overlay (BGR)
    blue = np.zeros_like(output_frame)
    blue[:, :] = (255, 0, 0)

    mask_pixels = mask.astype(bool)

    colored[mask_pixels] = cv2.addWeighted(
        output_frame[mask_pixels],
        0.55,
        blue[mask_pixels],
        0.45,
        0,
    )

    # Draw a green bounding box for each sufficiently large contour.
    contours, _ = cv2.findContours(
        mask * 255,
        cv2.RETR_EXTERNAL,
        cv2.CHAIN_APPROX_SIMPLE,
    )

    boxes = []

    for contour in contours:
        area = cv2.contourArea(contour)

        if area <= 10:
            continue

        x, y, w, h = cv2.boundingRect(contour)
        boxes.append({
            "x": int(x),
            "y": int(y),
            "width": int(w),
            "height": int(h),
            "area": float(area),
        })

        cv2.rectangle(
            colored,
            (x, y),
            (x + w, y + h),
            (0, 255, 0),
            2,
        )

    # Comparison slider: original on the left, prediction on the right.
    slider_pos = float(np.clip(slider_pos, 0.0, 1.0))
    split_x = int(slider_pos * OUTPUT_SIZE[0])

    result = output_frame.copy()
    result[:, split_x:] = colored[:, split_x:]

    cv2.line(
        result,
        (split_x, 0),
        (split_x, OUTPUT_SIZE[1] - 1),
        (255, 255, 255),
        2,
    )

    return result, boxes


def draw_predicted_boxes(
    frame,
    model,
    device,
    slider_pos=0.5,
    frame_idx=None,
    fps=None,
    log_file=None,
):
    """
    Predict and draw the mask and boxes.

    Returns the processed 512x512 BGR frame, preserving the common
    video-writer usage pattern.
    """
    bundle, params = _get_runtime_config()

    prediction = predict_image(
        model=model,
        bgr=frame,
        device=device,
        bundle=bundle,
        params=params,
    )

    result, boxes = _render_prediction(
        frame,
        prediction["mask_full"],
        slider_pos=slider_pos,
    )

    if frame_idx is not None and fps is not None and fps > 0:
        timestamp = frame_idx / fps
        time_text = f"{int(timestamp // 60):02d}:{timestamp % 60:05.2f}"
        _write_log(
            log_file,
            f"Frame {frame_idx} | {time_text} | "
            f"Polyp score: {prediction['polyp_score']:.4f} | "
            f"Boxes: {len(boxes)}",
        )

    return result


# ============================================================
# IMAGE PROCESSING
# ============================================================

def process_image(
    input_path,
    output_path,
    model=None,
    device=None,
    slider_pos=0.5,
):
    """Process an image and save the annotated result."""
    if model is None:
        model = model_service.get_model()

    if device is None:
        device = model_service.get_device()

    if isinstance(input_path, Image.Image):
        rgb = np.array(input_path.convert("RGB"))
        frame = cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR)
    elif isinstance(input_path, np.ndarray):
        frame = input_path.copy()
    else:
        frame = cv2.imread(str(input_path))

    if frame is None:
        raise ValueError(f"Could not read input image: {input_path}")

    result = draw_predicted_boxes(
        frame,
        model,
        device,
        slider_pos=slider_pos,
    )

    output_path = str(output_path)
    output_dir = os.path.dirname(output_path)

    if output_dir:
        os.makedirs(output_dir, exist_ok=True)

    if not cv2.imwrite(output_path, result):
        raise RuntimeError(f"Could not save processed image: {output_path}")

    return output_path


# ============================================================
# VIDEO PROCESSING
# ============================================================

def process_video(
    input_path,
    output_path,
    model=None,
    device=None,
    log_file=None,
):
    """
    Process a video and save the annotated video.

    Returns:
        (success, log_data)
    """
    if model is None:
        model = model_service.get_model()

    if device is None:
        device = model_service.get_device()

    cap = cv2.VideoCapture(str(input_path))

    if not cap.isOpened():
        raise ValueError(f"Could not open input video: {input_path}")

    fps = cap.get(cv2.CAP_PROP_FPS)
    if not np.isfinite(fps) or fps <= 0:
        fps = 25.0

    total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))

    output_path = str(output_path)
    output_dir = os.path.dirname(output_path)

    if output_dir:
        os.makedirs(output_dir, exist_ok=True)

    fourcc = cv2.VideoWriter_fourcc(*"mp4v")
    writer = cv2.VideoWriter(
        output_path,
        fourcc,
        fps,
        OUTPUT_SIZE,
    )

    if not writer.isOpened():
        cap.release()
        raise RuntimeError(f"Could not create output video: {output_path}")

    log_data = []

    try:
        frame_idx = 0

        progress = tqdm(
            total=total_frames if total_frames > 0 else None,
            desc="Processing video",
        )

        while True:
            success, frame = cap.read()

            if not success:
                break

            slider_pos = compute_sweep_slider_pos(
                frame_idx,
                total_frames,
            )

            bundle, params = _get_runtime_config()

            prediction = predict_image(
                model=model,
                bgr=frame,
                device=device,
                bundle=bundle,
                params=params,
            )

            rendered, boxes = _render_prediction(
                frame,
                prediction["mask_full"],
                slider_pos=slider_pos,
            )

            writer.write(rendered)

            timestamp = frame_idx / fps

            record = {
                "frame": frame_idx,
                "timestamp": round(timestamp, 3),
                "polyp_score": prediction["polyp_score"],
                "predicted_fraction": prediction["predicted_fraction"],
                "boxes": boxes,
                "box_count": len(boxes),
            }

            log_data.append(record)

            _write_log(
                log_file,
                f"Frame {frame_idx} | {timestamp:.2f}s | "
                f"Polyp score: {prediction['polyp_score']:.4f} | "
                f"Boxes: {len(boxes)}",
            )

            frame_idx += 1
            progress.update(1)

        progress.close()

    finally:
        cap.release()
        writer.release()

    return True, log_data


# ============================================================
# VIDEO CONVERSION
# ============================================================

def convert_avi_to_mp4(avi_path, mp4_path):
    """Convert an AVI file to MP4 using FFmpeg."""
    avi_path = str(avi_path)
    mp4_path = str(mp4_path)

    output_dir = os.path.dirname(mp4_path)

    if output_dir:
        os.makedirs(output_dir, exist_ok=True)

    command = [
        "ffmpeg",
        "-y",
        "-i", avi_path,
        "-c:v", "libx264",
        "-preset", "fast",
        "-pix_fmt", "yuv420p",
        "-movflags", "+faststart",
        mp4_path,
    ]

    try:
        result = subprocess.run(
            command,
            capture_output=True,
            text=True,
            check=False,
        )
    except FileNotFoundError as exc:
        raise RuntimeError(
            "FFmpeg was not found. Install FFmpeg and ensure it is on PATH."
        ) from exc

    if result.returncode != 0:
        raise RuntimeError(
            "FFmpeg conversion failed:\n" + result.stderr[-3000:]
        )

    if not os.path.exists(mp4_path) or os.path.getsize(mp4_path) == 0:
        raise RuntimeError("FFmpeg did not produce a valid MP4 file.")

    return mp4_path


def process_video_to_memory(
    input_path,
    model=None,
    device=None,
    log_file=None,
):
    """
    Process a video, convert the output to MP4, and return its bytes.

    Returns:
        (video_bytes, log_data)
    """
    if model is None:
        model = model_service.get_model()

    if device is None:
        device = model_service.get_device()

    temp_dir = tempfile.mkdtemp(prefix="endosight_")

    avi_path = os.path.join(temp_dir, "processed.avi")
    mp4_path = os.path.join(temp_dir, "processed.mp4")

    try:
        success, log_data = process_video(
            input_path=input_path,
            output_path=avi_path,
            model=model,
            device=device,
            log_file=log_file,
        )

        if not success:
            raise RuntimeError("Video processing failed.")

        convert_avi_to_mp4(avi_path, mp4_path)

        with open(mp4_path, "rb") as file:
            video_bytes = file.read()

        return video_bytes, log_data

    finally:
        # Clean up temporary video files after reading the MP4 into memory.
        for path in (avi_path, mp4_path):
            try:
                if os.path.exists(path):
                    os.remove(path)
            except OSError:
                pass

        try:
            os.rmdir(temp_dir)
        except OSError:
            pass
