import cv2
import torch
from torch import nn
from torchvision import models
import numpy as np
import torchvision.transforms.v2 as v2
import base64
import os

# ==========================================
# Neural Network Architecture
# ==========================================
class example(nn.Module):
    def __init__(self):
        super().__init__()
        resnet34 = models.resnet34(weights=None)
            
        self.encoder0 = nn.Sequential(resnet34.conv1, resnet34.relu, resnet34.maxpool)
        self.encoder1 = resnet34.layer1
        self.encoder2 = resnet34.layer2
        self.encoder3 = resnet34.layer3
        self.encoder4 = resnet34.layer4

        self.decoder44 = self.decoder_fn(512, 256)
        self.decoder43 = self.decoder_fn(256, 128)
        self.decoder42 = self.decoder_fn(128, 64)
        self.decoder41 = self.decoder_fn(64, 32)

        self.decoder33 = self.decoder_fn(256, 128)
        self.decoder32 = self.decoder_fn(128, 64)
        self.decoder31 = self.decoder_fn(64, 32)

        self.decoder22 = self.decoder_fn(128, 64)
        self.decoder21 = self.decoder_fn(64, 32)

        self.decoder11 = self.decoder_fn(64, 32)

        self.final_conv = nn.Conv2d(in_channels=32 * 4, out_channels=1, kernel_size=1)
        self.activation = nn.Sigmoid()

    def decoder_fn(self, input_ch, out_ch):
        return nn.Sequential(
            nn.Upsample(scale_factor=2, mode='bilinear'),
            nn.Conv2d(in_channels=input_ch, out_channels=out_ch, kernel_size=3, padding=1),
            nn.BatchNorm2d(out_ch),
            nn.ReLU(inplace=True),
            nn.Conv2d(in_channels=out_ch, out_channels=out_ch, kernel_size=3, padding=1),
            nn.BatchNorm2d(out_ch),
            nn.ReLU(inplace=True)
        )

    def forward(self, X):
        X0 = self.encoder0(X)
        X1 = self.encoder1(X0)
        X2 = self.encoder2(X1)
        X3 = self.encoder3(X2)  
        X4 = self.encoder4(X3)

        y44 = self.decoder44(X4)
        y43 = self.decoder43(y44)
        y42 = self.decoder42(y43)
        y41 = self.decoder41(y42)

        in33 = X3 + y44
        y33 = self.decoder33(in33)
        in32 = y33 + y43
        y32 = self.decoder32(in32)
        in31 = y32 + y42
        y31 = self.decoder31(in31)

        in22 = X2 + in32
        y22 = self.decoder22(in22)
        in21 = y22 + in31
        y21 = self.decoder21(in21)

        in11 = X1 + in21
        y11 = self.decoder11(in11)

        y = torch.cat([y41, y31, y21, y11], dim=1)
        y = self.final_conv(y)
        return y


# Transforms & Setup
val_transform = v2.Compose([
    v2.ToImage(),
    v2.ToDtype(torch.float, scale=True),
    v2.Resize((512, 512)),
    v2.Normalize(mean=[0.485, 0.456, 0.406],
                 std=[0.229, 0.224, 0.225])
])

device = 'cuda' if torch.cuda.is_available() else 'cpu'

# Load Model Lazy Singleton
_model_instance = None

def get_model(weights_path=None):
    global _model_instance
    if _model_instance is None:
        model = example()
        if weights_path and os.path.exists(weights_path):
            state_dict = torch.load(weights_path, map_location=device)
            model.load_state_dict(state_dict)
        model.to(device)
        model.eval()
        _model_instance = model
    return _model_instance


# ==========================================
# Inference Functions
# ==========================================
def run_inference(model, image_tensor, device):
    model.eval()
    with torch.inference_mode():
        input_tensor = image_tensor.unsqueeze(0).to(device)
        output = model(input_tensor)
        prediction = (torch.sigmoid(output) >= 0.5).float()
    return prediction.squeeze(0)


def draw_predicted_boxes(frame, model, device, show_blue_fill=False):
    frame_resized = cv2.resize(frame, (512, 512))
    frame_rgb = cv2.cvtColor(frame_resized, cv2.COLOR_BGR2RGB)

    image_tensor = torch.from_numpy(frame_rgb).permute(2, 0, 1)
    image_tensor = val_transform(image_tensor)

    pred_mask = run_inference(model, image_tensor, device)

    mask_np = pred_mask[0].cpu().numpy()
    mask_uint8 = (mask_np * 255).astype(np.uint8)
    mask_resized = cv2.resize(mask_uint8, (512, 512), interpolation=cv2.INTER_NEAREST)
    mask_bool = mask_resized > 127

    colored_frame = frame_resized.copy()

    # Apply blue overlay if enabled
    if show_blue_fill:
        blue_bgr = (255, 0, 0)
        blue_layer = np.zeros_like(frame_resized)
        blue_layer[:] = blue_bgr
        alpha = 0.65
        blended = cv2.addWeighted(frame_resized, 1 - alpha, blue_layer, alpha, 0)
        colored_frame[mask_bool] = blended[mask_bool]

    # Bounding boxes
    contours, _ = cv2.findContours(mask_resized, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    boxes = []
    green_bgr = (0, 255, 0)

    for contour in contours:
        if cv2.contourArea(contour) > 10:
            x, y, w, h = cv2.boundingRect(contour)
            cv2.rectangle(colored_frame, (x, y), (x + w, y + h), green_bgr, 2)
            boxes.append((x, y, x + w, y + h))

    return colored_frame, boxes, mask_uint8


def frame_to_base64(frame):
    _, buffer = cv2.imencode('.jpg', frame)
    return base64.b64encode(buffer).decode('utf-8')


def process_single_frame(frame, model, device):
    frame_resized = cv2.resize(frame, (512, 512))
    
    colored_frame, boxes, mask = draw_predicted_boxes(frame, model, device, show_blue_fill=True)
    bbox_frame, _, _ = draw_predicted_boxes(frame, model, device, show_blue_fill=False)

    return {
        'original_image': frame_to_base64(frame_resized),
        'colored_image': frame_to_base64(colored_frame),
        'bbox_image': frame_to_base64(bbox_frame),
        'mask_image': frame_to_base64(mask) if len(boxes) > 0 else None,
        'detection_count': len(boxes),
        'detections': boxes
    }


# ==========================================
# Video Processing Function for Event Source
# ==========================================
def process_video_to_memory(video_path, frame_skip=5, weights_path=None):
    """
    Yields frames that contain polyps for SSE streaming.
    """
    model = get_model(weights_path)
    cap = cv2.VideoCapture(video_path)
    
    if not cap.isOpened():
        raise ValueError(f"Unable to open video source: {video_path}")

    fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
    frame_idx = 0

    try:
        while cap.isOpened():
            ret, frame = cap.read()
            if not ret:
                break

            if frame_idx % frame_skip == 0:
                result = process_single_frame(frame, model, device)

                # Only yield if polyps were detected
                if result['detection_count'] > 0:
                    timestamp = round(frame_idx / fps, 2)
                    filename = f"frame_{frame_idx:06d}.jpg"

                    yield {
                        'filename': filename,
                        'frame_number': frame_idx,
                        'timestamp': timestamp,
                        'original_image': result['original_image'],
                        'colored_image': result['colored_image'],
                        'bbox_image': result['bbox_image'],
                        'mask_image': result['mask_image'],
                        'detection_count': result['detection_count'],
                        'detections': result['detections']
                    }

            frame_idx += 1

    finally:
        cap.release()