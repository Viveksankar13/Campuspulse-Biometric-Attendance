"""Download required ONNX facial analysis models if not already cached locally.

Usage (from repository root):
    python scripts/download_models.py
"""
import os
from pathlib import Path
import urllib.request
import zipfile

ROOT_DIR = Path(__file__).resolve().parents[1]
MODELS_DIR = ROOT_DIR / "backend" / "app" / "assets" / "models"

YUNET_URL = (
    "https://github.com/opencv/opencv_zoo/raw/main/models/"
    "face_detection_yunet/face_detection_yunet_2023mar.onnx"
)
BUFFALO_L_URL = "https://github.com/deepinsight/insightface/releases/download/v0.7/buffalo_l.zip"
BUFFALO_S_URL = "https://github.com/deepinsight/insightface/releases/download/v0.7/buffalo_s.zip"


def main() -> None:
    MODELS_DIR.mkdir(parents=True, exist_ok=True)
    arcface_model = os.environ.get("FACE_ARCFACE_MODEL", "w600k_r50.onnx").strip() or "w600k_r50.onnx"
    use_mobile = arcface_model == "w600k_mbf.onnx"
    archive_url = BUFFALO_S_URL if use_mobile else BUFFALO_L_URL
    archive_name = "buffalo_s.zip" if use_mobile else "buffalo_l.zip"

    yunet_path = MODELS_DIR / "face_detection_yunet_2023mar.onnx"
    if not yunet_path.exists():
        print("Downloading face_detection_yunet_2023mar.onnx...")
        urllib.request.urlretrieve(YUNET_URL, yunet_path)

    arcface_path = MODELS_DIR / arcface_model
    landmark_path = MODELS_DIR / "2d106det.onnx"
    if not arcface_path.exists() or not landmark_path.exists():
        zip_path = MODELS_DIR / archive_name
        print(f"Downloading InsightFace {archive_name}...")
        urllib.request.urlretrieve(archive_url, zip_path)
        with zipfile.ZipFile(zip_path, "r") as zf:
            for member in (arcface_model, "2d106det.onnx"):
                target = MODELS_DIR / member
                if not target.exists():
                    zf.extract(member, MODELS_DIR)
        zip_path.unlink(missing_ok=True)

    print(f"ONNX models ready in {MODELS_DIR} (arcface={arcface_model})")


if __name__ == "__main__":
    main()
