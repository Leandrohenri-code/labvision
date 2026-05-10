"""
Tube and plasma zone detector.

Strategy:
  1. Look for a tall rectangle (h/w > 2.5) in the image — typical tube shape.
  2. If none found, use the central vertical strip (middle 40% width).
  3. Plasma zone = upper 15-50% of the detected tube ROI
     (after centrifugation plasma floats to the top).

The central-strip fallback works well for straight-on tube photographs.
"""

import cv2
import numpy as np


def detect_tube_roi(img_bgr: np.ndarray) -> tuple[np.ndarray, dict]:
    """
    Returns (roi_bgr, info_dict) where info_dict contains bounding box
    coordinates relative to the original image (for overlay rendering).
    """
    h, w = img_bgr.shape[:2]
    gray = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2GRAY)
    blurred = cv2.GaussianBlur(gray, (7, 7), 0)

    # Try Canny + contours first (works on most photos)
    edges = cv2.Canny(blurred, 30, 100)
    contours, _ = cv2.findContours(edges, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)

    best = None
    best_score = 0
    for cnt in contours:
        x, y, cw, ch = cv2.boundingRect(cnt)
        if ch == 0 or cw == 0:
            continue
        ratio = ch / cw
        area_frac = (cw * ch) / (w * h)
        # Tube: tall (ratio > 2.5) and at least 5% of image area
        if ratio > 2.5 and area_frac > 0.05:
            score = ratio * area_frac
            if score > best_score:
                best_score = score
                best = (x, y, cw, ch)

    if best is not None:
        x, y, cw, ch = best
        # Small padding
        pad_x = max(4, int(cw * 0.05))
        pad_y = max(4, int(ch * 0.02))
        x1 = max(0, x - pad_x)
        y1 = max(0, y - pad_y)
        x2 = min(w, x + cw + pad_x)
        y2 = min(h, y + ch + pad_y)
        roi = img_bgr[y1:y2, x1:x2]
        info = {"x": x1, "y": y1, "width": x2 - x1, "height": y2 - y1,
                "method": "contour"}
        return roi, info

    # Fallback: central 40% horizontal strip
    x1 = int(w * 0.30)
    x2 = int(w * 0.70)
    roi = img_bgr[:, x1:x2]
    info = {"x": x1, "y": 0, "width": x2 - x1, "height": h, "method": "fallback"}
    return roi, info


def extract_plasma_zone(roi_bgr: np.ndarray) -> np.ndarray:
    """
    Returns the plasma zone: upper 15-50% of the tube ROI.
    The plasma layer floats above red blood cells after centrifugation.
    We avoid the very top (cap/cork area) and the very bottom (RBC layer).
    """
    h = roi_bgr.shape[0]
    y1 = max(0, int(h * 0.15))
    y2 = max(y1 + 1, int(h * 0.50))
    plasma = roi_bgr[y1:y2, :]
    if plasma.size == 0:
        return roi_bgr
    return plasma


def get_plasma_overlay_coords(img_bgr: np.ndarray) -> dict:
    """
    Return pixel coordinates of the plasma zone overlay for the frontend.
    """
    img_h, img_w = img_bgr.shape[:2]
    _, info = detect_tube_roi(img_bgr)

    roi_h = info["height"]
    y_plasma_start = info["y"] + int(roi_h * 0.15)
    y_plasma_end   = info["y"] + int(roi_h * 0.50)

    return {
        "x":        info["x"],
        "y":        y_plasma_start,
        "width":    info["width"],
        "height":   max(1, y_plasma_end - y_plasma_start),
        "img_width":  img_w,
        "img_height": img_h,
    }
