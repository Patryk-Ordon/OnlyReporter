"""Pobieranie modeli z Hugging Face (raz, do katalogu MODELS_DIR, potem z cache)."""
from pathlib import Path

from huggingface_hub import hf_hub_download

from app.config import get_settings

MODELS = {
    "yunet": ("opencv/face_detection_yunet", "face_detection_yunet_2023mar.onnx"),
    "sface": ("opencv/face_recognition_sface", "face_recognition_sface_2021dec.onnx"),
    "plates": ("morsetechlab/yolov11-license-plate-detection", "license-plate-finetune-v1n.onnx"),
}


def model_path(name: str) -> Path:
    repo, fname = MODELS[name]
    return Path(hf_hub_download(repo_id=repo, filename=fname, cache_dir=str(get_settings().models_dir / "hf")))


def download_all() -> None:
    for n in MODELS:
        print("model", n, model_path(n))
    from .audio import load_whisper

    load_whisper()


if __name__ == "__main__":
    download_all()
