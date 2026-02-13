"""EfficientNet inference service stub."""
from ..models.effnet import load_effnet_model, classify_roi

MODEL = None

def init_classification():
    global MODEL
    MODEL = load_effnet_model()


def classify_image_roi(roi):
    return classify_roi(roi)
