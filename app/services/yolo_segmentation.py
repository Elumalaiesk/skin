"""YOLO-based segmentation using a local `best.pt` (Ultralytics).

This supports Ultralytics YOLO segmentation models (task=segment) which provide
pixel masks. If the model is detection-only (no masks), this service returns None.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from datetime import datetime
from typing import Optional

import numpy as np
from PIL import Image

from app.config import MASKS_DIR, OVERLAYS_DIR, YOLO_SEG_WEIGHTS_PATH


@dataclass
class YoloSegOutput:
    mask_abs: str
    overlay_abs: str
    mask_rel: str
    overlay_rel: str
    instances: int
    max_confidence: float
    top_label: str | None
    top_label_confidence: float | None
    mask_nonempty: bool
    notes: str


_MODEL = None
_MODEL_LOAD_ERROR: Optional[str] = None
_LAST_RUN_INFO: Optional[str] = None


def _static_rel(abs_path: str) -> str:
    static_root = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "static"))
    rel = os.path.relpath(abs_path, start=static_root)
    return rel.replace("\\", "/")


def _get_model():
    global _MODEL, _MODEL_LOAD_ERROR
    if _MODEL is not None or _MODEL_LOAD_ERROR is not None:
        return _MODEL

    try:
        from ultralytics import YOLO  # type: ignore
    except Exception as e:
        _MODEL_LOAD_ERROR = f"ultralytics import failed: {e}"
        return None

    try:
        weights = YOLO_SEG_WEIGHTS_PATH
        if not weights or not os.path.exists(weights):
            _MODEL_LOAD_ERROR = f"weights not found at {weights}"
            return None
        _MODEL = YOLO(weights)
        return _MODEL
    except Exception as e:
        _MODEL_LOAD_ERROR = f"model load failed: {e}"
        return None


def _combine_masks(result) -> Optional[np.ndarray]:
    # Ultralytics result has .masks for segmentation models
    masks = getattr(result, "masks", None)
    if masks is None:
        return None
    data = getattr(masks, "data", None)
    if data is None:
        return None

    # data is torch Tensor [n, h, w]
    try:
        n = int(getattr(data, "shape")[0])
        if n == 0:
            # No instances predicted; return a blank mask of the original image shape
            orig = getattr(result, "orig_shape", None)
            if orig and len(orig) == 2:
                h, w = int(orig[0]), int(orig[1])
                return np.zeros((h, w), dtype=np.uint8)
            return None

        combined = data.any(dim=0).cpu().numpy().astype(np.uint8) * 255
        return combined
    except Exception:
        return None


def segment_image_to_files(image_abs_path: str, project_id: int) -> Optional[YoloSegOutput]:
    """Run YOLO segmentation and write mask + overlay to disk.

    Returns None if YOLO is not available or model does not output masks.
    """
    global _LAST_RUN_INFO
    _LAST_RUN_INFO = None

    model = _get_model()
    if model is None:
        _LAST_RUN_INFO = _MODEL_LOAD_ERROR or "model_not_loaded"
        return None

    os.makedirs(MASKS_DIR, exist_ok=True)
    os.makedirs(OVERLAYS_DIR, exist_ok=True)

    try:
        img = Image.open(image_abs_path).convert("RGB")
    except Exception:
        return None

    try:
        # Pass an in-memory array to avoid OpenCV path read issues on Windows.
        img_np = np.array(img)
        results = model.predict(source=img_np, verbose=False)
        if not results:
            _LAST_RUN_INFO = "predict_returned_no_results"
            return None
        r0 = results[0]
    except Exception as e:
        _LAST_RUN_INFO = f"predict_failed: {e}"
        return None

    # Extract confidence stats (+ class labels) from boxes if available
    instances = 0
    max_conf = 0.0
    top_label: str | None = None
    top_label_conf: float | None = None
    class_counts: dict[str, int] = {}
    try:
        boxes = getattr(r0, "boxes", None)
        if boxes is not None and getattr(boxes, "conf", None) is not None:
            conf_t = boxes.conf
            instances = int(conf_t.shape[0])
            if instances > 0:
                max_conf = float(conf_t.max().item())

            # Best-effort class extraction (only works if model is multi-class)
            cls_t = getattr(boxes, "cls", None)
            if cls_t is not None and instances > 0:
                try:
                    conf_np = conf_t.detach().cpu().numpy()
                    cls_np = cls_t.detach().cpu().numpy()
                    best_idx = int(conf_np.argmax())
                    best_cls_id = int(cls_np[best_idx])
                    top_label_conf = float(conf_np[best_idx])

                    names = getattr(model, "names", None) or {}
                    top_label = str(names.get(best_cls_id, best_cls_id))

                    for cls_id in cls_np:
                        cls_id_int = int(cls_id)
                        name = str(names.get(cls_id_int, cls_id_int))
                        class_counts[name] = class_counts.get(name, 0) + 1
                except Exception:
                    pass
    except Exception:
        pass

    mask_arr = _combine_masks(r0)
    if mask_arr is None:
        # If a segmentation model predicts no masks, create a blank mask instead of falling back
        masks = getattr(r0, "masks", None)
        if masks is None:
            _LAST_RUN_INFO = "no_masks_predicted"
            mask_arr = np.zeros((img.size[1], img.size[0]), dtype=np.uint8)
        else:
            _LAST_RUN_INFO = "mask_tensor_unavailable"
            mask_arr = np.zeros((img.size[1], img.size[0]), dtype=np.uint8)

    mask_nonempty = bool(mask_arr.max() > 0)

    mask_img = Image.fromarray(mask_arr, mode="L")

    # Ultralytics masks can be at model resolution; ensure it matches the original image size
    if mask_img.size != img.size:
        _LAST_RUN_INFO = (_LAST_RUN_INFO + "; " if _LAST_RUN_INFO else "") + f"mask_resized_from={mask_img.size}_to={img.size}"
        mask_img = mask_img.resize(img.size, resample=Image.NEAREST)

    # Overlay: red mask with alpha over original
    rgba = img.convert("RGBA")
    red = Image.new("RGBA", img.size, (220, 38, 38, 0))
    # alpha proportional to mask
    alpha = mask_img.point(lambda p: 110 if p > 0 else 0)
    red.putalpha(alpha)
    overlay = Image.alpha_composite(rgba, red).convert("RGB")

    stamp = datetime.utcnow().strftime("%Y%m%d%H%M%S")
    mask_abs = os.path.join(MASKS_DIR, f"yolo_mask_{project_id}_{stamp}.png")
    overlay_abs = os.path.join(OVERLAYS_DIR, f"yolo_overlay_{project_id}_{stamp}.jpg")
    mask_img.save(mask_abs)
    overlay.save(overlay_abs, quality=92)

    notes = "yolo_segmentation=true"
    if _LAST_RUN_INFO:
        notes += f"; { _LAST_RUN_INFO }"
    notes += f"; instances={instances}; max_conf={max_conf:.4f}; mask_nonempty={str(mask_nonempty).lower()}"
    if top_label is not None and top_label_conf is not None:
        notes += f"; top_label={top_label}; top_label_conf={top_label_conf:.4f}"
    if class_counts:
        summary = ",".join([f"{k}:{v}" for k, v in sorted(class_counts.items(), key=lambda kv: (-kv[1], kv[0]))])
        notes += f"; label_counts={summary}"

    return YoloSegOutput(
        mask_abs=mask_abs,
        overlay_abs=overlay_abs,
        mask_rel=_static_rel(mask_abs),
        overlay_rel=_static_rel(overlay_abs),
        instances=instances,
        max_confidence=max_conf,
        top_label=top_label,
        top_label_confidence=top_label_conf,
        mask_nonempty=mask_nonempty,
        notes=notes,
    )


def model_status() -> str:
    _get_model()
    if _MODEL is not None:
        return "loaded"
    return _MODEL_LOAD_ERROR or "not_loaded"


def last_run_info() -> Optional[str]:
    return _LAST_RUN_INFO
