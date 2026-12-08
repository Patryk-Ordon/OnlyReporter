"""Tekst na ekranie (detektor DBNet z RapidOCR) oraz tablice rejestracyjne (YOLOv11 z Hugging Face)."""
import threading

import cv2
import numpy as np
import onnxruntime as ort

from .hub import model_path

TEXT_DET_MAX_SIDE = 1280
PLATE_INPUT = 640
PLATE_CONF = 0.35


def _session(path) -> ort.InferenceSession:
    so = ort.SessionOptions()
    so.intra_op_num_threads = 0
    return ort.InferenceSession(str(path), so, providers=["CPUExecutionProvider"])


class TextEngine:
    _lock = threading.Lock()
    _inst = None

    def __init__(self):
        from rapidocr_onnxruntime import RapidOCR

        self.ocr = RapidOCR()
        self.plates = _session(model_path("plates"))

    @classmethod
    def get(cls) -> "TextEngine":
        with cls._lock:
            if cls._inst is None:
                cls._inst = TextEngine()
            return cls._inst

    def detect_text(self, frame: np.ndarray) -> list[tuple[float, float, float, float]]:
        h, w = frame.shape[:2]
        scale = min(1.0, TEXT_DET_MAX_SIDE / max(h, w))
        small = cv2.resize(frame, (int(w * scale), int(h * scale))) if scale < 1 else frame
        boxes, _ = self.ocr(small, use_det=True, use_cls=False, use_rec=False)
        out = []
        for poly in boxes or []:
            pts = np.asarray(poly, dtype=np.float32) / scale
            x1, y1 = pts.min(axis=0)
            x2, y2 = pts.max(axis=0)
            out.append((float(x1), float(y1), float(x2), float(y2)))
        return out

    def detect_plates(self, frame: np.ndarray) -> list[tuple[float, float, float, float]]:
        h, w = frame.shape[:2]
        r = PLATE_INPUT / max(h, w)
        nw, nh = int(round(w * r)), int(round(h * r))
        canvas = np.full((PLATE_INPUT, PLATE_INPUT, 3), 114, np.uint8)
        canvas[:nh, :nw] = cv2.resize(frame, (nw, nh))
        blob = canvas[:, :, ::-1].transpose(2, 0, 1)[None].astype(np.float32) / 255.0
        pred = self.plates.run(None, {"images": blob})[0][0].T  # N x 5
        pred = pred[pred[:, 4] >= PLATE_CONF]
        if not len(pred):
            return []
        cx, cy, bw, bh, sc = pred.T
        rects = np.stack([cx - bw / 2, cy - bh / 2, bw, bh], axis=1) / r
        keep = cv2.dnn.NMSBoxes(rects.tolist(), sc.tolist(), PLATE_CONF, 0.45)
        out = []
        for i in np.array(keep).flatten():
            x, y, ww, hh = rects[i]
            out.append((float(x), float(y), float(x + ww), float(y + hh)))
        return out
