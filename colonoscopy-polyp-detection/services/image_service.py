import cv2
import numpy as np
import torch
import os
import sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "model"))
from polyp_det import (
    val_transform,
    run_inference,
)

from services.model_service import model_service
from services.process_manager import process_manager


def process_image2(image_array, session_id=None):
    """
    Process image using the segmentation model.
    Returns:
        result_image, boxes, mask
    """

    if not model_service.is_loaded():
        raise Exception("Model not loaded. Please check if the model file exists.")

    try:
        if session_id and process_manager.is_cancelled(session_id):
            raise Exception("Processing was cancelled")

        if len(image_array.shape) == 3 and image_array.shape[2] == 3:
            image_rgb = cv2.cvtColor(image_array, cv2.COLOR_BGR2RGB)
        else:
            image_rgb = image_array

        image_resized = cv2.resize(image_rgb, (512, 512))

        image_tensor = torch.from_numpy(image_resized).permute(2, 0, 1)
        image_tensor = val_transform(image_tensor)

        if session_id and process_manager.is_cancelled(session_id):
            raise Exception("Processing was cancelled")

        model = model_service.get_model()
        device = model_service.get_device()

        pred_mask = run_inference(
            model,
            image_tensor,
            device
        )

        if session_id and process_manager.is_cancelled(session_id):
            raise Exception("Processing was cancelled")

        mask_np = pred_mask[0].cpu().numpy()
        mask_uint8 = (mask_np * 255).astype(np.uint8)

        mask_resized = cv2.resize(
            mask_uint8,
            (512, 512),
            interpolation=cv2.INTER_NEAREST
        )

        contours, _ = cv2.findContours(
            mask_resized,
            cv2.RETR_EXTERNAL,
            cv2.CHAIN_APPROX_SIMPLE
        )

        boxes = []

        result_image = image_resized.copy()

        for contour in contours:
            if cv2.contourArea(contour) <= 10:
                continue

            x, y, w, h = cv2.boundingRect(contour)

            cv2.rectangle(
                result_image,
                (x, y),
                (x + w, y + h),
                (0, 255, 0),
                2
            )

            boxes.append({
                "x": int(x),
                "y": int(y),
                "width": int(w),
                "height": int(h),
                "area": int(w * h)
            })

        return result_image, boxes, mask_uint8

    except Exception as e:
        print(f"Error processing image: {e}")
        return None, [], None