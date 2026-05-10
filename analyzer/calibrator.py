import cv2
import numpy as np
import base64
from analyzer.classifier import get_calibration_mask, load_hsv_ranges, save_hsv_ranges


def preview_mask(img_bgr: np.ndarray, cond_name: str, ranges: dict) -> str:
    """Return base64 PNG of the HSV mask for the given condition."""
    mask = get_calibration_mask(img_bgr, cond_name, ranges)
    _, buf = cv2.imencode(".png", mask)
    return base64.b64encode(buf).decode("utf-8")


def get_current_ranges() -> dict:
    return load_hsv_ranges()


def update_ranges(new_ranges: dict):
    save_hsv_ranges(new_ranges)
