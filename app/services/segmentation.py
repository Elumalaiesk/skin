"""PIDNet inference service stub."""
from ..models.pidnet import load_pidnet_model, run_segmentation

MODEL = None

def init_segmentation():
    global MODEL
    MODEL = load_pidnet_model()


def segment_image(image):
    return run_segmentation(image)
