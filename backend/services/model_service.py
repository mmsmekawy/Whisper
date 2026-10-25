
import os
import torch

from model.endosight_model import EndoSight
from config import MODEL_PATH, DEVICE


class ModelService:
    def __init__(self):
        self.device = DEVICE
        self.model = None
        self.postproc = {}
        self.bundle = None

    def load(self):
        print(f"Using device: {self.device}")
        print("Loading EndoSight model...")

        if not os.path.exists(MODEL_PATH):
            raise FileNotFoundError(
                f"Model file not found: {MODEL_PATH}"
            )

        try:
            # Only load with weights_only=False for your own trusted file.
            checkpoint = torch.load(
                MODEL_PATH,
                map_location=self.device,
                weights_only=False
            )

            self.model = EndoSight(pretrained=False).to(self.device)

            self.model.load_state_dict(
                checkpoint["state_dict"],
                strict=True
            )

            self.model.eval()

            self.postproc = checkpoint.get("postproc", {})
            self.bundle = checkpoint

            print("EndoSight loaded successfully.")
            print("Image size:", checkpoint.get("img_size"))
            print("Postprocessing:", self.postproc)

        except Exception:
            self.model = None
            self.postproc = {}
            self.bundle = None
            raise

    def get_model(self):
        if self.model is None:
            raise RuntimeError("Model has not been loaded.")
        return self.model

    def get_device(self):
        return self.device

    def get_postproc(self):
        return self.postproc

    def get_bundle(self):
        return self.bundle

    def is_loaded(self):
        return self.model is not None


model_service = ModelService()
