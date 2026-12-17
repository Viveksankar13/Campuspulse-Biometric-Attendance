from __future__ import annotations

import base64
import hashlib
import io
import math
import threading
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import cv2
import httpx
import numpy as np
import onnxruntime as ort
from fastapi import status
from PIL import Image, ImageOps
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.exceptions import AppError
from app.models.face_biometric import FaceBiometricProfile
from app.models.student import Student

settings = get_settings()

# Canonical 112x112 destination coordinates for ArcFace (InsightFace w600k_r50).
# Order: viewer's left eye, viewer's right eye, nose tip, viewer's left mouth corner, viewer's right mouth corner.
ARCFACE_DST_PTS = np.array(
    [
        [38.2946, 51.6963],
        [73.5318, 51.5014],
        [56.0252, 71.7366],
        [41.5493, 92.3655],
        [70.7299, 92.2041],
    ],
    dtype=np.float32,
)

MODEL_VERSION = "yunet-2023mar+2d106det+arcface-w600k-r50"


@dataclass
class FaceAnalysisResult:
    embedding: list[float]
    facial_features: dict[str, Any]
    quality_score: float
    normalized_jpeg_bytes: bytes
    image_sha256: str


@dataclass
class FaceMatchResult:
    matched: bool
    similarity_score: float
    threshold: float
    matched_profile_id: uuid.UUID | None
    live_analysis: FaceAnalysisResult
    liveness_passed: bool
    liveness_score: float


class _FaceEngine:
    """Thread-safe lazy singleton hosting YuNet detector, 2d106det landmarks, and ArcFace w600k_r50."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._loaded = False
        self._yunet_path: str = ""
        self._arcface_sess: ort.InferenceSession | None = None
        self._arcface_input: str = ""
        self._landmark_sess: ort.InferenceSession | None = None
        self._landmark_input: str = ""

    def ensure_loaded(self) -> None:
        if self._loaded:
            return
        with self._lock:
            if self._loaded:
                return
            models_dir = Path(settings.FACE_MODELS_DIR)
            yunet = models_dir / "face_detection_yunet_2023mar.onnx"
            preferred_arcface = models_dir / settings.FACE_ARCFACE_MODEL
            fallback_arcface = models_dir / (
                "w600k_mbf.onnx" if settings.FACE_ARCFACE_MODEL == "w600k_r50.onnx" else "w600k_r50.onnx"
            )
            arcface = preferred_arcface if preferred_arcface.exists() else fallback_arcface
            landmark = models_dir / "2d106det.onnx"

            missing = [str(p) for p in (yunet, arcface, landmark) if not p.exists()]
            if missing:
                raise AppError(
                    status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                    code="FACE_MODELS_UNAVAILABLE",
                    message=f"Face biometric ONNX models are missing: {', '.join(missing)}",
                )

            opts = ort.SessionOptions()
            opts.inter_op_num_threads = 1
            opts.intra_op_num_threads = 2
            opts.enable_cpu_mem_arena = False
            opts.enable_mem_pattern = False
            opts.enable_mem_reuse = True

            self._yunet_path = str(yunet)
            self._arcface_sess = ort.InferenceSession(
                str(arcface), sess_options=opts, providers=["CPUExecutionProvider"]
            )
            self._arcface_input = self._arcface_sess.get_inputs()[0].name

            self._landmark_sess = ort.InferenceSession(
                str(landmark), sess_options=opts, providers=["CPUExecutionProvider"]
            )
            self._landmark_input = self._landmark_sess.get_inputs()[0].name
            self._loaded = True

    def detect_faces(self, bgr: np.ndarray, *, score_threshold: float = 0.65) -> np.ndarray:
        self.ensure_loaded()
        h, w = bgr.shape[:2]
        detector = cv2.FaceDetectorYN.create(
            self._yunet_path,
            "",
            (w, h),
            score_threshold=score_threshold,
            nms_threshold=0.3,
            top_k=10,
        )
        _, faces = detector.detect(bgr)
        if faces is None:
            return np.empty((0, 15), dtype=np.float32)
        return faces

    def extract_landmarks_106(self, bgr: np.ndarray, bbox: np.ndarray) -> np.ndarray | None:
        self.ensure_loaded()
        assert self._landmark_sess is not None
        x, y, w, h = float(bbox[0]), float(bbox[1]), float(bbox[2]), float(bbox[3])
        if w <= 10 or h <= 10:
            return None

        center = (x + w / 2.0, y + h / 2.0)
        scale = 192.0 / (max(w, h) * 1.5)
        M = cv2.getRotationMatrix2D(center, 0.0, scale)
        M[0, 2] += 96.0 - center[0]
        M[1, 2] += 96.0 - center[1]

        warped = cv2.warpAffine(bgr, M, (192, 192), borderValue=(0, 0, 0))
        blob = cv2.dnn.blobFromImage(
            warped, 1.0, (192, 192), (0.0, 0.0, 0.0), swapRB=True, crop=False
        )
        raw = self._landmark_sess.run(None, {self._landmark_input: blob})[0][0]
        pts = raw.reshape((-1, 2)).copy()
        pts[:, 0] = (pts[:, 0] + 1.0) * 96.0
        pts[:, 1] = (pts[:, 1] + 1.0) * 96.0

        inv_M = cv2.invertAffineTransform(M)
        ones = np.ones((pts.shape[0], 1), dtype=np.float32)
        pts_h = np.hstack([pts, ones])
        orig_pts = (inv_M @ pts_h.T).T
        return orig_pts.astype(np.float32)

    def extract_arcface_embedding(self, aligned_112_bgr: np.ndarray) -> np.ndarray:
        self.ensure_loaded()
        assert self._arcface_sess is not None

        def _forward(img: np.ndarray) -> np.ndarray:
            blob = cv2.dnn.blobFromImage(
                img,
                1.0 / 127.5,
                (112, 112),
                (127.5, 127.5, 127.5),
                swapRB=True,
                crop=False,
            )
            vec = self._arcface_sess.run(None, {self._arcface_input: blob})[0][0].astype(np.float32)
            norm = float(np.linalg.norm(vec))
            return vec / norm if norm > 1e-8 else vec

        emb_orig = _forward(aligned_112_bgr)
        emb_flip = _forward(cv2.flip(aligned_112_bgr, 1))
        combined = emb_orig + emb_flip
        norm = float(np.linalg.norm(combined))
        return combined / norm if norm > 1e-8 else combined


_engine = _FaceEngine()


def decode_base64_image(image_b64: str) -> bytes:
    raw_str = image_b64.strip()
    if "," in raw_str and raw_str.startswith("data:"):
        raw_str = raw_str.split(",", 1)[1]
    try:
        data = base64.b64decode(raw_str, validate=True)
    except Exception as exc:
        raise AppError(
            status_code=status.HTTP_400_BAD_REQUEST,
            code="INVALID_IMAGE_ENCODING",
            message="Biometric image must be a valid base64-encoded JPEG, PNG, or WebP image.",
        ) from exc
    if not data or len(data) > settings.FACE_MAX_UPLOAD_BYTES:
        raise AppError(
            status_code=status.HTTP_400_BAD_REQUEST,
            code="INVALID_IMAGE_SIZE",
            message="Biometric image is empty or exceeds the maximum 8 MB limit.",
        )
    return data


def _load_upright_bgr(image_bytes: bytes) -> np.ndarray:
    if not image_bytes or len(image_bytes) > settings.FACE_MAX_UPLOAD_BYTES:
        raise AppError(
            status_code=status.HTTP_400_BAD_REQUEST,
            code="INVALID_IMAGE_SIZE",
            message="Biometric image is empty or exceeds the maximum 8 MB limit.",
        )
    try:
        with Image.open(io.BytesIO(image_bytes)) as img:
            img = ImageOps.exif_transpose(img).convert("RGB")
            if max(img.size) > 960:
                img.thumbnail((960, 960), Image.Resampling.LANCZOS)
            rgb = np.array(img, dtype=np.uint8)
    except Exception as exc:
        raise AppError(
            status_code=status.HTTP_400_BAD_REQUEST,
            code="INVALID_IMAGE_FORMAT",
            message="Unable to decode uploaded image. Please use JPEG, PNG, or WebP.",
        ) from exc

    return cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR)


def _enhance_luminance_for_detection(bgr: np.ndarray) -> np.ndarray:
    """Apply CLAHE on CIE LAB L-channel + gentle gamma lift so all skin tones & dim lighting detect cleanly."""
    lab = cv2.cvtColor(bgr, cv2.COLOR_BGR2LAB)
    l_chan, a_chan, b_chan = cv2.split(lab)
    clahe = cv2.createCLAHE(clipLimit=2.2, tileGridSize=(8, 8))
    l_eq = clahe.apply(l_chan)
    merged = cv2.merge((l_eq, a_chan, b_chan))
    enhanced = cv2.cvtColor(merged, cv2.COLOR_LAB2BGR)
    # Gentle gamma lift (gamma=0.80) for shadow detail without clipping highlights
    lut = np.array([((i / 255.0) ** 0.80) * 255 for i in range(256)], dtype=np.uint8)
    return cv2.LUT(enhanced, lut)


def _order_five_landmarks(face_row: np.ndarray) -> np.ndarray:
    """Return 5x2 points ordered: viewer-left eye, viewer-right eye, nose, viewer-left mouth, viewer-right mouth."""
    pts = np.array(
        [
            [face_row[4], face_row[5]],
            [face_row[6], face_row[7]],
            [face_row[8], face_row[9]],
            [face_row[10], face_row[11]],
            [face_row[12], face_row[13]],
        ],
        dtype=np.float32,
    )
    if pts[0, 0] > pts[1, 0]:
        pts[[0, 1]] = pts[[1, 0]]
    if pts[3, 0] > pts[4, 0]:
        pts[[3, 4]] = pts[[4, 3]]
    return pts


def _stabilize_low_light_crop(aligned_112: np.ndarray) -> np.ndarray:
    """Gently lift shadow detail in dim frames without distorting normal/bright skin tones."""
    lab = cv2.cvtColor(aligned_112, cv2.COLOR_BGR2LAB)
    median_l = float(np.median(lab[:, :, 0]))
    if median_l >= 75.0:
        return aligned_112
    gamma = max(0.65, min(0.95, median_l / 95.0))
    lut = np.array([((i / 255.0) ** gamma) * 255 for i in range(256)], dtype=np.uint8)
    return cv2.LUT(aligned_112, lut)


def _align_face_112(bgr: np.ndarray, five_pts: np.ndarray) -> np.ndarray:
    M, _ = cv2.estimateAffinePartial2D(five_pts, ARCFACE_DST_PTS, method=cv2.LMEDS)
    if M is None:
        raise AppError(
            status_code=status.HTTP_400_BAD_REQUEST,
            code="FACE_ALIGNMENT_FAILED",
            message="Could not align facial landmarks. Please face the camera straight on.",
        )
    return cv2.warpAffine(bgr, M, (112, 112), flags=cv2.INTER_LINEAR, borderValue=(0, 0, 0))


def _compute_facial_features_and_quality(
    *,
    bgr: np.ndarray,
    face_row: np.ndarray,
    five_pts: np.ndarray,
    aligned_112: np.ndarray,
    landmarks_106: np.ndarray | None,
) -> tuple[dict[str, Any], float]:
    """Compute tone-neutral quality metrics & structural facial geometry descriptors."""
    bx, by, bw, bh = float(face_row[0]), float(face_row[1]), float(face_row[2]), float(face_row[3])
    det_conf = float(face_row[14])

    # Tone-neutral quality checks on aligned 112x112 face crop using CIE LAB L-channel.
    lab_crop = cv2.cvtColor(aligned_112, cv2.COLOR_BGR2LAB)
    l_crop = lab_crop[:, :, 0]
    p5 = float(np.percentile(l_crop, 5))
    p50 = float(np.percentile(l_crop, 50))
    p95 = float(np.percentile(l_crop, 95))
    dynamic_range = p95 - p5

    # Laplacian sharpness on luminance channel
    sharpness = float(cv2.Laplacian(l_crop, cv2.CV_64F).var())

    if p95 < 24.0:
        raise AppError(
            status_code=status.HTTP_400_BAD_REQUEST,
            code="IMAGE_TOO_DARK",
            message="Lighting is too dim to analyze facial features. Move to a well-lit area.",
        )
    if p5 > 235.0:
        raise AppError(
            status_code=status.HTTP_400_BAD_REQUEST,
            code="IMAGE_OVEREXPOSED",
            message="Frame is overexposed. Avoid strong backlight or glare on your face.",
        )
    if dynamic_range < 18.0:
        raise AppError(
            status_code=status.HTTP_400_BAD_REQUEST,
            code="LOW_CONTRAST_FACE",
            message="Facial contrast is too flat to extract distinct features. Please adjust lighting.",
        )
    if sharpness < 18.0:
        raise AppError(
            status_code=status.HTTP_400_BAD_REQUEST,
            code="IMAGE_TOO_BLURRY",
            message="Image is too blurry for biometric analysis. Hold your device steady and try again.",
        )

    left_eye, right_eye, nose, left_mouth, right_mouth = five_pts
    dx_eyes = float(right_eye[0] - left_eye[0])
    dy_eyes = float(right_eye[1] - left_eye[1])
    inter_ocular = math.hypot(dx_eyes, dy_eyes)
    roll_deg = math.degrees(math.atan2(dy_eyes, max(dx_eyes, 1e-6)))

    if abs(roll_deg) > 22.0:
        raise AppError(
            status_code=status.HTTP_400_BAD_REQUEST,
            code="HEAD_TILT_TOO_LARGE",
            message="Please keep your head level with the camera for biometric verification.",
        )

    # Yaw symmetry: compare left-eye-to-nose and right-eye-to-nose horizontal offsets
    eye_mid_x = 0.5 * (float(left_eye[0]) + float(right_eye[0]))
    yaw_offset_ratio = abs(float(nose[0]) - eye_mid_x) / max(inter_ocular * 0.5, 1e-6)
    if yaw_offset_ratio > 0.55:
        raise AppError(
            status_code=status.HTTP_400_BAD_REQUEST,
            code="FACE_NOT_FRONTAL",
            message="Please face the camera directly so both sides of your face are clearly visible.",
        )

    mouth_width = float(math.hypot(right_mouth[0] - left_mouth[0], right_mouth[1] - left_mouth[1]))
    mouth_mid_y = 0.5 * (float(left_mouth[1]) + float(right_mouth[1]))
    nose_to_mouth = abs(mouth_mid_y - float(nose[1]))

    features: dict[str, Any] = {
        "detector_confidence": round(det_conf, 4),
        "face_box_px": {"width": round(bw, 1), "height": round(bh, 1)},
        "inter_ocular_px": round(inter_ocular, 2),
        "eye_to_face_width_ratio": round(inter_ocular / max(bw, 1.0), 4),
        "mouth_to_interocular_ratio": round(mouth_width / max(inter_ocular, 1.0), 4),
        "nose_to_mouth_ratio": round(nose_to_mouth / max(inter_ocular, 1.0), 4),
        "face_aspect_ratio": round(bh / max(bw, 1.0), 4),
        "head_roll_deg": round(roll_deg, 2),
        "yaw_symmetry_offset": round(yaw_offset_ratio, 4),
        "sharpness_laplacian": round(sharpness, 2),
        "luminance_dynamic_range": round(dynamic_range, 2),
        "luminance_median": round(p50, 2),
        "landmark_points_count": int(landmarks_106.shape[0]) if landmarks_106 is not None else 5,
    }

    if landmarks_106 is not None and landmarks_106.shape[0] >= 106:
        # 2d106det standard contour bounds for structural jaw/brow width & symmetry summary
        xs = landmarks_106[:, 0]
        ys = landmarks_106[:, 1]
        lm_w = float(np.max(xs) - np.min(xs))
        lm_h = float(np.max(ys) - np.min(ys))
        # Left/right symmetry around nose bridge
        left_spread = float(np.mean(np.abs(xs[xs < nose[0]] - nose[0]))) if np.any(xs < nose[0]) else 0.0
        right_spread = float(np.mean(np.abs(xs[xs > nose[0]] - nose[0]))) if np.any(xs > nose[0]) else 0.0
        contour_sym = 1.0 - abs(left_spread - right_spread) / max(left_spread + right_spread, 1e-6)
        features["contour_width_px"] = round(lm_w, 2)
        features["contour_height_px"] = round(lm_h, 2)
        features["facial_contour_symmetry"] = round(contour_sym, 4)

    # Composite quality score (0..100) using sharpness, dynamic range, detector confidence, and frontal pose
    sharp_score = min(1.0, sharpness / 180.0) * 35.0
    contrast_score = min(1.0, dynamic_range / 110.0) * 25.0
    pose_score = max(0.0, 1.0 - yaw_offset_ratio / 0.55) * 20.0
    det_score = min(1.0, det_conf) * 20.0
    quality_score = round(min(100.0, sharp_score + contrast_score + pose_score + det_score), 2)

    return features, quality_score


def analyze_face_image(image_bytes: bytes) -> FaceAnalysisResult:
    """Detect a single face (fair across lighting & skin tones), extract 106 landmarks + 512-d ArcFace embedding."""
    bgr = _load_upright_bgr(image_bytes)

    faces = _engine.detect_faces(bgr, score_threshold=0.65)
    used_enhanced = False
    if len(faces) == 0 or (len(faces) == 1 and float(faces[0][14]) < 0.75):
        enhanced = _enhance_luminance_for_detection(bgr)
        faces_enh = _engine.detect_faces(enhanced, score_threshold=0.62)
        if len(faces_enh) > 0:
            faces = faces_enh
            used_enhanced = True

    if len(faces) == 0:
        raise AppError(
            status_code=status.HTTP_400_BAD_REQUEST,
            code="NO_FACE_DETECTED",
            message="No face detected. Please position your face clearly inside the camera frame for biometric verification.",
        )

    # Filter out tiny background false positives (< 25% of largest detected face if main face is clear)
    if len(faces) > 1:
        areas = faces[:, 2] * faces[:, 3]
        max_area = float(np.max(areas))
        significant = faces[areas >= max_area * 0.28]
        if len(significant) > 1:
            raise AppError(
                status_code=status.HTTP_400_BAD_REQUEST,
                code="MULTIPLE_FACES_DETECTED",
                message="Multiple faces detected. Ensure only one student appears in the camera frame.",
            )
        faces = significant

    face_row = faces[0]
    bw, bh = float(face_row[2]), float(face_row[3])
    if min(bw, bh) < 64.0:
        raise AppError(
            status_code=status.HTTP_400_BAD_REQUEST,
            code="FACE_TOO_SMALL",
            message="Face is too far from the camera. Move closer so your face fills the biometric frame.",
        )

    five_pts = _order_five_landmarks(face_row)
    aligned_112 = _align_face_112(bgr, five_pts)

    landmark_source = _enhance_luminance_for_detection(bgr) if used_enhanced else bgr
    landmarks_106 = _engine.extract_landmarks_106(landmark_source, face_row[:4])

    facial_features, quality_score = _compute_facial_features_and_quality(
        bgr=bgr,
        face_row=face_row,
        five_pts=five_pts,
        aligned_112=aligned_112,
        landmarks_106=landmarks_106,
    )
    facial_features["enhanced_detection_pass"] = used_enhanced

    embedding_crop = _stabilize_low_light_crop(aligned_112)
    embedding_vec = _engine.extract_arcface_embedding(embedding_crop)

    # Encode clean upright normalized JPEG for storage
    h, w = bgr.shape[:2]
    store_bgr = bgr
    if max(h, w) > 720:
        scale = 720.0 / max(h, w)
        store_bgr = cv2.resize(bgr, (int(w * scale), int(h * scale)), interpolation=cv2.INTER_AREA)
    ok, buf = cv2.imencode(".jpg", store_bgr, [int(cv2.IMWRITE_JPEG_QUALITY), 90])
    if not ok:
        raise AppError(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            code="IMAGE_ENCODE_FAILED",
            message="Failed to encode normalized biometric image.",
        )
    jpeg_bytes = buf.tobytes()
    sha256_hex = hashlib.sha256(jpeg_bytes).hexdigest()

    return FaceAnalysisResult(
        embedding=[float(x) for x in embedding_vec.tolist()],
        facial_features=facial_features,
        quality_score=quality_score,
        normalized_jpeg_bytes=jpeg_bytes,
        image_sha256=sha256_hex,
    )


def cosine_similarity(vec_a: list[float], vec_b: list[float]) -> float:
    a = np.asarray(vec_a, dtype=np.float32)
    b = np.asarray(vec_b, dtype=np.float32)
    na = float(np.linalg.norm(a))
    nb = float(np.linalg.norm(b))
    if na <= 1e-8 or nb <= 1e-8 or a.shape != b.shape:
        return 0.0
    return float(np.dot(a / na, b / nb))


SUPABASE_STORAGE_PREFIX = "supabase://"


def _supabase_base_and_headers() -> tuple[str, dict[str, str]]:
    base_url = settings.SUPABASE_URL.strip().rstrip("/")
    key = settings.SUPABASE_SERVICE_ROLE_KEY.strip()
    headers = {"apikey": key}
    # Legacy service_role JWTs use Authorization Bearer; new sb_secret_ keys are not JWTs and use apikey only.
    if not key.startswith("sb_secret_"):
        headers["Authorization"] = f"Bearer {key}"
    return base_url, headers


def _save_biometric_image(student_id: uuid.UUID, profile_id: uuid.UUID, jpeg_bytes: bytes) -> str:
    base_dir = Path(settings.FACE_STORAGE_DIR).resolve()
    rel_path = Path(str(student_id)) / f"{profile_id}.jpg"
    full_path = (base_dir / rel_path).resolve()
    if not str(full_path).startswith(str(base_dir)):
        raise ValueError("Invalid biometric storage path")
    full_path.parent.mkdir(parents=True, exist_ok=True)
    full_path.write_bytes(jpeg_bytes)
    return rel_path.as_posix()


async def _supabase_upload_image(bucket: str, object_path: str, jpeg_bytes: bytes) -> str:
    base_url, headers = _supabase_base_and_headers()
    upload_url = f"{base_url}/storage/v1/object/{bucket}/{object_path}"
    upload_headers = {**headers, "Content-Type": "image/jpeg", "x-upsert": "true"}

    async with httpx.AsyncClient(timeout=20.0) as http:
        resp = await http.post(upload_url, headers=upload_headers, content=jpeg_bytes)
        if resp.status_code in (400, 404) and "not found" in resp.text.lower():
            # Create private bucket automatically on first upload if missing.
            await http.post(
                f"{base_url}/storage/v1/bucket",
                headers={**headers, "Content-Type": "application/json"},
                json={"id": bucket, "name": bucket, "public": False},
            )
            resp = await http.post(upload_url, headers=upload_headers, content=jpeg_bytes)

    if resp.status_code >= 400:
        raise AppError(
            status_code=status.HTTP_502_BAD_GATEWAY,
            code="BIOMETRIC_STORAGE_ERROR",
            message="Failed to persist facial biometric image to Supabase Storage.",
        )
    return f"{SUPABASE_STORAGE_PREFIX}{bucket}/{object_path}"


async def _save_biometric_image_async(
    student_id: uuid.UUID, profile_id: uuid.UUID, jpeg_bytes: bytes
) -> str:
    if settings.use_supabase_storage:
        bucket = settings.SUPABASE_STORAGE_BUCKET.strip() or "face-biometrics"
        object_path = f"{student_id}/{profile_id}.jpg"
        return await _supabase_upload_image(bucket, object_path, jpeg_bytes)
    return _save_biometric_image(student_id, profile_id, jpeg_bytes)


def resolve_biometric_image_path(rel_path: str) -> Path:
    base_dir = Path(settings.FACE_STORAGE_DIR).resolve()
    full_path = (base_dir / rel_path).resolve()
    if not str(full_path).startswith(str(base_dir)) or not full_path.is_file():
        raise AppError(
            status_code=status.HTTP_404_NOT_FOUND,
            code="BIOMETRIC_IMAGE_NOT_FOUND",
            message="Stored biometric image could not be found.",
        )
    return full_path


async def load_biometric_image_bytes(image_path: str) -> bytes:
    """Load facial biometric JPEG bytes from Supabase Storage or local disk."""
    if image_path.startswith(SUPABASE_STORAGE_PREFIX):
        if not settings.use_supabase_storage:
            raise AppError(
                status_code=status.HTTP_404_NOT_FOUND,
                code="BIOMETRIC_IMAGE_NOT_FOUND",
                message="Supabase Storage credentials are not configured for this biometric image.",
            )
        remainder = image_path[len(SUPABASE_STORAGE_PREFIX) :]
        if "/" not in remainder:
            raise AppError(
                status_code=status.HTTP_404_NOT_FOUND,
                code="BIOMETRIC_IMAGE_NOT_FOUND",
                message="Invalid stored biometric image reference.",
            )
        bucket, object_path = remainder.split("/", 1)
        base_url, headers = _supabase_base_and_headers()
        download_url = f"{base_url}/storage/v1/object/{bucket}/{object_path}"
        async with httpx.AsyncClient(timeout=20.0) as http:
            resp = await http.get(download_url, headers=headers)
        if resp.status_code != 200:
            raise AppError(
                status_code=status.HTTP_404_NOT_FOUND,
                code="BIOMETRIC_IMAGE_NOT_FOUND",
                message="Stored biometric image could not be found in cloud storage.",
            )
        return resp.content

    return resolve_biometric_image_path(image_path).read_bytes()


async def enroll_student_face(
    db: AsyncSession,
    *,
    student: Student,
    image_bytes: bytes,
    device_label: str | None = None,
    replace_existing: bool = False,
) -> FaceBiometricProfile:
    analysis = analyze_face_image(image_bytes)

    if replace_existing:
        await db.execute(
            update(FaceBiometricProfile)
            .where(
                FaceBiometricProfile.student_id == student.id,
                FaceBiometricProfile.revoked_at.is_(None),
            )
            .values(
                revoked_at=datetime.now(timezone.utc),
                revoked_reason="Replaced by newer biometric photo",
                is_primary=False,
            )
        )
    else:
        existing_res = await db.execute(
            select(FaceBiometricProfile).where(
                FaceBiometricProfile.student_id == student.id,
                FaceBiometricProfile.revoked_at.is_(None),
            )
        )
        if existing_res.scalars().first() is not None:
            # Mark older ones non-primary when adding a secondary angle/lighting sample
            await db.execute(
                update(FaceBiometricProfile)
                .where(
                    FaceBiometricProfile.student_id == student.id,
                    FaceBiometricProfile.revoked_at.is_(None),
                )
                .values(is_primary=False)
            )

    profile_id = uuid.uuid4()
    rel_path = await _save_biometric_image_async(student.id, profile_id, analysis.normalized_jpeg_bytes)

    profile = FaceBiometricProfile(
        id=profile_id,
        student_id=student.id,
        image_path=rel_path,
        image_sha256=analysis.image_sha256,
        embedding=analysis.embedding,
        facial_features=analysis.facial_features,
        quality_score=analysis.quality_score,
        device_label=(device_label or "Camera Facial Biometric").strip()[:120],
        model_version=MODEL_VERSION,
        is_primary=True,
    )
    db.add(profile)
    await db.commit()
    await db.refresh(profile)
    return profile


async def verify_student_face(
    db: AsyncSession,
    *,
    student: Student,
    frame_bytes_list: list[bytes],
) -> FaceMatchResult:
    if not frame_bytes_list:
        raise AppError(
            status_code=status.HTTP_400_BAD_REQUEST,
            code="FACE_IMAGE_REQUIRED",
            message="Please capture a live face photo to verify your identity.",
        )

    profiles_res = await db.execute(
        select(FaceBiometricProfile).where(
            FaceBiometricProfile.student_id == student.id,
            FaceBiometricProfile.revoked_at.is_(None),
        )
    )
    profiles = profiles_res.scalars().all()
    if not profiles:
        raise AppError(
            status_code=status.HTTP_400_BAD_REQUEST,
            code="FACE_NOT_ENROLLED",
            message="No face biometric image is registered for this student. Complete enrollment or add a face photo first.",
        )

    analyses = [analyze_face_image(raw) for raw in frame_bytes_list[:3]]

    # Multi-frame liveness & consistency check when 2+ frames are captured
    liveness_passed = True
    liveness_score = 1.0
    if len(analyses) >= 2:
        hashes = {a.image_sha256 for a in analyses}
        if len(hashes) < 2:
            raise AppError(
                status_code=status.HTTP_400_BAD_REQUEST,
                code="STATIC_FRAME_REPLAY",
                message="Live camera frames were identical. Please hold a live camera view during capture.",
            )
        inter_frame_sims = [
            cosine_similarity(analyses[0].embedding, a.embedding) for a in analyses[1:]
        ]
        min_frame_sim = min(inter_frame_sims)
        if min_frame_sim < 0.45:
            raise AppError(
                status_code=status.HTTP_400_BAD_REQUEST,
                code="INCONSISTENT_LIVE_FRAMES",
                message="Face changed across capture frames. Keep only your face steady in the frame.",
            )
        liveness_score = round(min_frame_sim, 4)

    # Average L2-normalized embeddings across live frames for higher lighting/pose robustness
    stacked = np.mean([np.asarray(a.embedding, dtype=np.float32) for a in analyses], axis=0)
    norm = float(np.linalg.norm(stacked))
    live_emb = (stacked / norm if norm > 1e-8 else stacked).tolist()

    best_score = -1.0
    best_profile: FaceBiometricProfile | None = None
    for prof in profiles:
        sim = cosine_similarity(live_emb, prof.embedding)
        if sim > best_score:
            best_score = sim
            best_profile = prof

    threshold = float(settings.FACE_MATCH_THRESHOLD)
    matched = best_profile is not None and best_score >= threshold

    if matched and best_profile is not None:
        best_profile.last_used_at = datetime.now(timezone.utc)
        await db.commit()

    return FaceMatchResult(
        matched=matched,
        similarity_score=round(max(0.0, best_score), 4),
        threshold=threshold,
        matched_profile_id=best_profile.id if best_profile else None,
        live_analysis=analyses[0],
        liveness_passed=liveness_passed,
        liveness_score=liveness_score,
    )
