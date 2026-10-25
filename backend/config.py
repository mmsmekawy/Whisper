import os
import torch

BASE_DIR = os.path.dirname(os.path.abspath(__file__))

MODEL_PATH = os.path.join(
    BASE_DIR,
    "model",
    "endosight_resnet30_final.pt"
)

IMAGE_SIZE = (352, 352)  # Use the training notebook's S value
PROCESS_TIMEOUT = 300
PORT = int(os.environ.get("PORT", 5000))

DEVICE = "cuda" if torch.cuda.is_available() else "cpu"
