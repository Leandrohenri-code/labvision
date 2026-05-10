import cv2
import numpy as np


def assess_quality(img_bgr: np.ndarray) -> dict:
    gray = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2GRAY)
    hsv = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2HSV)

    brightness = float(np.mean(hsv[:, :, 2])) / 255.0

    contrast = float(np.std(gray.astype(np.float32))) / 128.0
    contrast = min(1.0, max(0.0, contrast))

    lap_var = float(cv2.Laplacian(gray, cv2.CV_64F).var())
    blur = min(1.0, lap_var / 100.0)

    brightness_ok = 0.3 <= brightness <= 0.85
    contrast_ok = contrast > 0.2
    blur_ok = blur > 0.5

    ok_count = sum([brightness_ok, contrast_ok, blur_ok])
    if ok_count == 3:
        overall = "good"
    elif ok_count == 2:
        overall = "acceptable"
    else:
        overall = "poor"

    return {
        "brightness": round(brightness, 3),
        "contrast": round(contrast, 3),
        "blur": round(blur, 3),
        "overall": overall,
    }
