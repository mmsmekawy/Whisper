
import cv2
import numpy as np

from model.polyp_det import predict_image
from services.model_service import model_service
from services.process_manager import process_manager


DISPLAY_SIZE = (512, 512)


def process_image2(image_array, session_id=None):
    """
    Process an image using the new EndoSight model.

    Returns:
        original_image: 512x512 BGR image
        colored_image: 512x512 BGR image with blue segmentation overlay
                       and green bounding boxes
        boxes: list of bounding-box dictionaries
        mask: 512x512 uint8 binary mask, values 0 or 255
    """
    try:
        if not model_service.is_loaded():
            raise RuntimeError(
                "EndoSight model is not loaded. "
                "Check model_service.load() during startup."
            )

        if image_array is None or not isinstance(image_array, np.ndarray):
            raise ValueError("Invalid image input.")

        if image_array.size == 0:
            raise ValueError("The input image is empty.")

        if len(image_array.shape) != 3 or image_array.shape[2] != 3:
            raise ValueError("Expected a 3-channel BGR image.")

        if session_id and process_manager.is_cancelled(session_id):
            raise RuntimeError("Processing was cancelled.")

        # Keep the original-resolution BGR image for model preprocessing.
        original_bgr = image_array.copy()

        model = model_service.get_model()
        device = model_service.get_device()

        # Uses checkpoint preprocessing, TTA, classification gate,
        # threshold, and connected-component filtering.
        prediction = predict_image(
            model=model,
            bgr=original_bgr,
            device=device,
        )

        if session_id and process_manager.is_cancelled(session_id):
            raise RuntimeError("Processing was cancelled.")

        # Resize only for display. Inference used the original input image.
        original_image = cv2.resize(
            original_bgr,
            DISPLAY_SIZE,
            interpolation=cv2.INTER_AREA,
        )

        mask = cv2.resize(
            prediction["mask_full"].astype(np.uint8),
            DISPLAY_SIZE,
            interpolation=cv2.INTER_NEAREST,
        )

        mask_uint8 = (mask > 0).astype(np.uint8) * 255
        mask_bool = mask_uint8 > 0

        # Blue segmentation overlay in OpenCV BGR color order.
        blue_bgr = (255, 0, 0)
        alpha = 0.65

        blue_layer = np.zeros_like(original_image)
        blue_layer[:] = blue_bgr

        blended = cv2.addWeighted(
            original_image,
            1.0 - alpha,
            blue_layer,
            alpha,
            0,
        )

        colored_image = original_image.copy()
        colored_image[mask_bool] = blended[mask_bool]

        # Find connected regions and draw green bounding boxes.
        contours, _ = cv2.findContours(
            mask_uint8.copy(),
            cv2.RETR_EXTERNAL,
            cv2.CHAIN_APPROX_SIMPLE,
        )

        boxes = []
        green_bgr = (0, 255, 0)

        for contour in contours:
            contour_area = cv2.contourArea(contour)

            if contour_area <= 10:
                continue

            x, y, w, h = cv2.boundingRect(contour)

            cv2.rectangle(
                colored_image,
                (x, y),
                (x + w, y + h),
                green_bgr,
                2,
            )

            boxes.append({
                "x": int(x),
                "y": int(y),
                "width": int(w),
                "height": int(h),
                "area": int(contour_area),
            })

        return original_image, colored_image, boxes, mask_uint8

    except Exception as e:
        print(f"Error processing image: {e}")
        return None, None, [], None
