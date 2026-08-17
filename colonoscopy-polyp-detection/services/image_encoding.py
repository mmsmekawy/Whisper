# CORRECTED CODE
import base64
import cv2

def encode_detection_result(original_image, colored_image, mask_image):
    # Pass original_image and colored_image directly as BGR to cv2.imencode
    _, orig_buffer = cv2.imencode('.jpg', original_image, [cv2.IMWRITE_JPEG_QUALITY, 90])
    original_base64 = base64.b64encode(orig_buffer).decode('utf-8')

    _, colored_buffer = cv2.imencode('.jpg', colored_image, [cv2.IMWRITE_JPEG_QUALITY, 90])
    colored_base64 = base64.b64encode(colored_buffer).decode('utf-8')

    # Mask is single-channel grayscale (0-255)
    _, mask_buffer = cv2.imencode('.png', mask_image)
    mask_base64 = base64.b64encode(mask_buffer).decode('utf-8')

    return {
        'original_image': f'data:image/jpeg;base64,{original_base64}',
        'colored_image': f'data:image/jpeg;base64,{colored_base64}',
        'mask_image': f'data:image/png;base64,{mask_base64}'
    }