"""
OpenCV Zoo Model Downloader for GuardianDrive AI.
Downloads:
- YuNet (Face Detection ONNX model, ~230 KB)
- SFace (Face Recognition Feature Extractor ONNX model, ~37 MB)
from official OpenCV Model Zoo.
"""

import os
import urllib.request
import logging

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("model_downloader")

MODELS_DIR = os.path.dirname(os.path.abspath(__file__))

MODELS = {
    "yunet": {
        "filename": "face_detection_yunet_2023mar.onnx",
        "url": "https://github.com/opencv/opencv_zoo/raw/main/models/face_detection_yunet/face_detection_yunet_2023mar.onnx",
        "description": "YuNet Face Detector (ONNX)",
    },
    "sface": {
        "filename": "face_recognition_sface_2021dec.onnx",
        "url": "https://github.com/opencv/opencv_zoo/raw/main/models/face_recognition_sface/face_recognition_sface_2021dec.onnx",
        "description": "SFace Face Recognizer (ONNX)",
    },
}


def download_model(model_key: str, force: bool = False) -> str:
    """Download an ONNX model if not already present."""
    if model_key not in MODELS:
        raise ValueError(f"Unknown model key: {model_key}. Available: {list(MODELS.keys())}")

    model_info = MODELS[model_key]
    dest_path = os.path.join(MODELS_DIR, model_info["filename"])

    if os.path.exists(dest_path) and not force:
        logger.info(f"Model already present: {model_info['filename']} ({os.path.getsize(dest_path)} bytes)")
        return dest_path

    logger.info(f"Downloading {model_info['description']} from {model_info['url']}...")
    try:
        def progress_hook(block_num, block_size, total_size):
            if total_size > 0:
                percent = min(100.0, (block_num * block_size / total_size) * 100)
                if block_num % 100 == 0 or percent >= 100.0:
                    print(f"\rDownloading {model_info['filename']}: {percent:.1f}%", end="", flush=True)

        urllib.request.urlretrieve(model_info["url"], dest_path, reporthook=progress_hook)
        print()
        logger.info(f"Successfully downloaded {model_info['filename']} to {dest_path}")
        return dest_path
    except Exception as e:
        logger.warning(f"Could not download {model_info['filename']} online: {e}")
        # Return path even if not yet downloaded; downstream engines can detect file existence
        return dest_path


def ensure_models() -> dict[str, str]:
    """Ensure all required computer vision models are available."""
    os.makedirs(MODELS_DIR, exist_ok=True)
    paths = {}
    for key in MODELS:
        paths[key] = download_model(key)
    return paths


if __name__ == "__main__":
    ensure_models()
