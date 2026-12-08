"""Prosty tracker IoU z predykcją ruchu. Detekcja nie działa w każdej klatce, więc między detekcjami
pozycja jest ekstrapolowana, a ślad trzyma się jeszcze przez max_age klatek po zgubieniu obiektu,
żeby pojedyncza nieudana detekcja nie odsłoniła twarzy ani tablicy."""
from dataclasses import dataclass, field

import numpy as np


def iou(a, b) -> float:
    ix1, iy1 = max(a[0], b[0]), max(a[1], b[1])
    ix2, iy2 = min(a[2], b[2]), min(a[3], b[3])
    inter = max(0.0, ix2 - ix1) * max(0.0, iy2 - iy1)
    union = (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - inter
    return inter / union if union > 0 else 0.0


@dataclass
class Track:
    tid: int
    box: np.ndarray
    last: int
    vel: np.ndarray = field(default_factory=lambda: np.zeros(4))
    hits: int = 1
    sims: list = field(default_factory=list)

    def at(self, frame_idx: int) -> np.ndarray:
        return self.box + self.vel * min(frame_idx - self.last, 15)

    @property
    def is_reporter(self) -> bool:
        from .faces import SFACE_COSINE_THRESHOLD

        return bool(self.sims) and float(np.mean(self.sims[-5:])) >= SFACE_COSINE_THRESHOLD


class Tracker:
    def __init__(self, max_age: int):
        self.max_age = max_age
        self.tracks: list[Track] = []
        self._next = 1
        self.total = 0

    def update(self, frame_idx: int, dets: list) -> tuple[list[Track], list[tuple[Track, int]]]:
        """dets: lista (x1,y1,x2,y2). Zwraca (nowe ślady, [(ślad, indeks detekcji)] dla dopasowanych)."""
        pairs = []
        for ti, t in enumerate(self.tracks):
            pb = t.at(frame_idx)
            for di, d in enumerate(dets):
                v = iou(pb, d)
                if v > 0.1:
                    pairs.append((v, ti, di))
        pairs.sort(reverse=True)
        used_t, used_d, matched = set(), set(), []
        for _, ti, di in pairs:
            if ti in used_t or di in used_d:
                continue
            used_t.add(ti)
            used_d.add(di)
            t, d = self.tracks[ti], np.asarray(dets[di], dtype=np.float64)
            dt = max(1, frame_idx - t.last)
            t.vel = 0.5 * t.vel + 0.5 * (d - t.box) / dt
            t.box, t.last, t.hits = d, frame_idx, t.hits + 1
            matched.append((t, di))
        born = []
        for di, d in enumerate(dets):
            if di not in used_d:
                t = Track(self._next, np.asarray(d, dtype=np.float64), frame_idx)
                self._next += 1
                self.total += 1
                self.tracks.append(t)
                born.append(t)
                matched.append((t, di))
        self.tracks = [t for t in self.tracks if frame_idx - t.last <= self.max_age]
        return born, matched

    def boxes(self, frame_idx: int, skip_reporter: bool = False) -> list[np.ndarray]:
        return [t.at(frame_idx) for t in self.tracks if not (skip_reporter and t.is_reporter)]
