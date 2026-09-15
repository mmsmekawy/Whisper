import os
import torch

BASE_DIR = os.path.dirname(os.path.abspath(__file__))

MODEL_PATH = os.path.join(
    BASE_DIR,
    "model",
    "best_polyp_segmentation_model_e15.pth"
)

IMAGE_SIZE = (512, 512)

PROCESS_TIMEOUT = 300  # seconds

PORT = int(os.environ.get("PORT", 5000))

DEVICE = "cuda" if torch.cuda.is_available() else "cpu"