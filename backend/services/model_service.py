import os
import sys
import torch

# Allow importing from /model
# sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "model"))

from model.polyp_det import example
from config import MODEL_PATH, DEVICE


class ModelService:
    def __init__(self):
        self.device = DEVICE
        self.model = None

    def load(self):
        """Load the segmentation model."""

        print(f"Using device: {self.device}")
        print("Loading polyp detection model...")

        try:
            self.model = example().to(self.device)

            if not os.path.exists(MODEL_PATH):
                raise FileNotFoundError(
                    f"Model file not found:\n{MODEL_PATH}"
                )

            self.model.load_state_dict(
                torch.load(
                    MODEL_PATH,
                    map_location=self.device
                )
            )

            self.model.eval()

            print("✅ Model loaded successfully")

        except Exception as e:
            print(f"❌ Error loading model: {e}")
            self.model = None

    def get_model(self):
        if self.model is None:
            raise RuntimeError("Model has not been loaded.")

        return self.model

    def get_device(self):
        return self.device

    def is_loaded(self):
        return self.model is not None


model_service = ModelService()