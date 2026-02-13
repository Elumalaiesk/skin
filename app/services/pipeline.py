"""Pipeline: segmentation -> ROI extraction -> classification."""
from .segmentation import segment_image
from .classification import classify_image_roi


def run_pipeline(image):
    mask = segment_image(image)
    # ROI extraction logic would go here
    rois = []
    results = [classify_image_roi(r) for r in rois]
    return {"mask": mask, "results": results}
