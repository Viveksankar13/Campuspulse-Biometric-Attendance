"""Download required ONNX facial analysis models if not already cached locally.

Usage (from repository root):
    python scripts/download_models.py
"""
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


def main() -> None:
    MODELS_DIR.mkdir(parents=True, exist_ok=True)

    yunet_path = MODELS_DIR / "face_detection_yunet_2023mar.onnx"
    if not yunet_path.exists():
        print("Downloading face_detection_yunet_2023mar.onnx...")
        urllib.request.urlretrieve(YUNET_URL, yunet_path)

    arcface_path = MODELS_DIR / "w600k_r50.onnx"
    landmark_path = MODELS_DIR / "2d106det.onnx"
    if not arcface_path.exists() or not landmark_path.exists():
        zip_path = MODELS_DIR / "buffalo_l.zip"
        print("Downloading InsightFace buffalo_l archive...")
        urllib.request.urlretrieve(BUFFALO_L_URL, zip_path)
        with zipfile.ZipFile(zip_path, "r") as zf:
            for member in ("w600k_r50.onnx", "2d106det.onnx"):
                target = MODELS_DIR / member
                if not target.exists():
                    zf.extract(member, MODELS_DIR)
        zip_path.unlink(missing_ok=True)

    print(f"ONNX models ready in {MODELS_DIR}")


if __name__ == "__main__":
    main()
