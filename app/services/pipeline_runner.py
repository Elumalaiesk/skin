"""Runs the skin AI pipeline for a project.

Current ML models are placeholders in this repo. This runner falls back to a safe
"demo" pipeline that generates blank mask/overlay and a placeholder prediction.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from datetime import datetime

from PIL import Image, ImageEnhance

from app.config import MASKS_DIR, OVERLAYS_DIR
from app.services.pipeline import run_pipeline
from app.services.yolo_segmentation import last_run_info, model_status, segment_image_to_files


@dataclass
class PipelineOutput:
    mask_abs: str | None
    overlay_abs: str | None
    mask_rel: str | None
    overlay_rel: str | None
    prediction: str
    confidence: float
    report_text: str
    notes: str


def _rel_from_static(abs_path: str) -> str:
    static_root = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "static"))
    rel = os.path.relpath(abs_path, start=static_root)
    return rel.replace("\\", "/")


def _demo_pipeline(image: Image.Image, project_id: int) -> PipelineOutput:
    os.makedirs(MASKS_DIR, exist_ok=True)
    os.makedirs(OVERLAYS_DIR, exist_ok=True)

    mask = Image.new("L", image.size, 0)
    overlay = ImageEnhance.Color(image.convert("RGB")).enhance(1.05)
    overlay = ImageEnhance.Contrast(overlay).enhance(1.03)

    stamp = datetime.utcnow().strftime("%Y%m%d%H%M%S")
    mask_abs = os.path.join(MASKS_DIR, f"mask_{project_id}_{stamp}.png")
    overlay_abs = os.path.join(OVERLAYS_DIR, f"overlay_{project_id}_{stamp}.jpg")
    mask.save(mask_abs)
    overlay.save(overlay_abs, quality=92)

    return PipelineOutput(
        mask_abs=mask_abs,
        overlay_abs=overlay_abs,
        mask_rel=_rel_from_static(mask_abs),
        overlay_rel=_rel_from_static(overlay_abs),
        prediction="Model not configured",
        confidence=0.0,
        report_text="Pipeline ran in demo mode. Configure PIDNet/EfficientNet models to get real results.",
        notes="demo_mode=true",
    )


def run_pipeline_for_image_path(image_abs_path: str, project_id: int) -> PipelineOutput:
    # Prefer YOLO segmentation if configured
    try:
        yolo_out = segment_image_to_files(image_abs_path, project_id)
        if yolo_out is not None:
            if yolo_out.instances > 0 or yolo_out.mask_nonempty:
                if yolo_out.top_label:
                    prediction = f"Detected: {yolo_out.top_label}"
                    report = (
                        f"YOLO segmentation detected region(s) labeled '{yolo_out.top_label}'. "
                        "This label comes from the YOLO model classes (not a clinical diagnosis)."
                    )
                else:
                    prediction = "Lesion detected"
                    report = "YOLO segmentation detected a lesion region. Classification not configured yet."
            else:
                prediction = "No lesion detected"
                report = "YOLO segmentation found no lesion instances for this image."

            return PipelineOutput(
                mask_abs=yolo_out.mask_abs,
                overlay_abs=yolo_out.overlay_abs,
                mask_rel=yolo_out.mask_rel,
                overlay_rel=yolo_out.overlay_rel,
                prediction=prediction,
                confidence=float(yolo_out.top_label_confidence or yolo_out.max_confidence or 0.0),
                report_text=report,
                notes=yolo_out.notes,
            )
    except Exception as e:
        status = model_status()
        info = f"exception: {e}"
        return PipelineOutput(
            mask_abs=None,
            overlay_abs=None,
            mask_rel=None,
            overlay_rel=None,
            prediction="AI unavailable",
            confidence=0.0,
            report_text=f"YOLO segmentation crashed. status={status}. info={info}",
            notes=f"yolo_segmentation_failed; status={status}; info={info}",
        )

    # YOLO not available or failed
    status = model_status()
    info = last_run_info()
    return PipelineOutput(
        mask_abs=None,
        overlay_abs=None,
        mask_rel=None,
        overlay_rel=None,
        prediction="AI unavailable",
        confidence=0.0,
        report_text=f"YOLO segmentation could not run. status={status}. info={info or '-'}",
        notes=f"yolo_segmentation_failed; status={status}; info={info or '-'}",
    )
