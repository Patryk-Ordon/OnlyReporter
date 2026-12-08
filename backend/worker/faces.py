import threading

import cv2
import numpy as np

from .hub import model_path

# Próg podobieństwa kosinusowego SFace zalecany przez autorów modelu.
SFACE_COSINE_THRESHOLD = 0.363
DET_WIDTH = 1920


class FaceEngine:
    _lock = threading.Lock()
    _inst = None

    def __init__(self):
        self.det = cv2.FaceDetectorYN.create(str(model_path("yunet")), "", (320, 320), 0.5, 0.3, 5000)
        self.rec = cv2.FaceRecognizerSF.create(str(model_path("sface")), "")

    @classmethod
    def get(cls) -> "FaceEngine":
        with cls._lock:
            if cls._inst is None:
                cls._inst = FaceEngine()
            return cls._inst

    def detect(self, frame: np.ndarray, det_width: int = DET_WIDTH) -> list[np.ndarray]:
        """Zwraca wiersze YuNet przeskalowane do rozmiaru klatki: x,y,w,h, 5 punktów, score."""
        h, w = frame.shape[:2]
        scale = min(1.0, det_width / w)
        small = cv2.resize(frame, (int(w * scale), int(h * scale))) if scale < 1 else frame
        self.det.setInputSize((small.shape[1], small.shape[0]))
        _, faces = self.det.detect(small)
        if faces is None:
            return []
        out = []
        for f in faces:
            f = f.copy()
            f[:14] /= scale
            out.append(f)
        return out

    def embed(self, frame: np.ndarray, face: np.ndarray) -> np.ndarray:
        aligned = self.rec.alignCrop(frame, face)
        v = self.rec.feature(aligned).flatten().astype(np.float32)
        return v / (np.linalg.norm(v) + 1e-9)


def reference_embedding(images: list[np.ndarray]) -> tuple[list[float], int]:
    """Uśredniony wektor cech z kilku zdjęć. Z każdego zdjęcia bierze największą twarz."""
    eng = FaceEngine.get()
    vecs = []
    for img in images:
        faces = eng.detect(img, det_width=min(1280, img.shape[1]))
        if not faces:
            continue
        best = max(faces, key=lambda f: f[2] * f[3])
        vecs.append(eng.embed(img, best))
    if not vecs:
        return [], 0
    m = np.mean(vecs, axis=0)
    m = m / (np.linalg.norm(m) + 1e-9)
    return m.tolist(), len(vecs)


def is_same(v: np.ndarray, ref: np.ndarray) -> bool:
    return float(np.dot(v, ref)) >= SFACE_COSINE_THRESHOLD
