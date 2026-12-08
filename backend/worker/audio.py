"""Mowa: transkrypcja faster-whisper (PL/EN), wykrywanie danych wrażliwych w wypowiedzi,
wycinanie ich (wyciszenie + sygnał) i zmiana barwy głosu filtrem ffmpeg."""
import re
import subprocess
import threading
from dataclasses import dataclass
from pathlib import Path

from app.config import get_settings

_lock = threading.Lock()
_model = None


def load_whisper():
    global _model
    with _lock:
        if _model is None:
            from faster_whisper import WhisperModel

            s = get_settings()
            _model = WhisperModel(s.whisper_model, device=s.whisper_device, compute_type=s.whisper_compute_type,
                                  download_root=str(s.models_dir / "whisper"))
        return _model


@dataclass
class Word:
    text: str
    start: float
    end: float


NUMBER_WORDS = {
    # PL
    "zero", "jeden", "jedna", "jedno", "dwa", "dwie", "trzy", "cztery", "pięć", "sześć", "siedem", "osiem",
    "dziewięć", "dziesięć", "jedenaście", "dwanaście", "trzynaście", "czternaście", "piętnaście", "szesnaście",
    "siedemnaście", "osiemnaście", "dziewiętnaście", "dwadzieścia", "trzydzieści", "czterdzieści",
    "pięćdziesiąt", "sześćdziesiąt", "siedemdziesiąt", "osiemdziesiąt", "dziewięćdziesiąt", "sto", "dwieście",
    "trzysta", "czterysta", "pięćset", "sześćset", "siedemset", "osiemset", "dziewięćset", "tysiąc", "tysiące",
    "tysięcy", "milion", "miliony", "milionów",
    # EN
    "oh", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten", "eleven", "twelve",
    "thirteen", "fourteen", "fifteen", "sixteen", "seventeen", "eighteen", "nineteen", "twenty", "thirty",
    "forty", "fifty", "sixty", "seventy", "eighty", "ninety", "hundred", "thousand", "million", "double", "triple",
}
NAME_TRIGGERS = [("nazywam", "się"), ("mam", "na", "imię"), ("my", "name", "is"), ("i", "am"), ("jestem",)]
EMAIL_RE = re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+")


def _norm(t: str) -> str:
    return re.sub(r"[^\w@.+-]", "", t.lower()).strip(".")


def _is_numeric(t: str) -> bool:
    n = _norm(t).replace("-", "")
    return bool(n) and (n.isdigit() or n in NUMBER_WORDS)


def find_sensitive(words: list[Word]) -> list[int]:
    """Zwraca indeksy słów do wycięcia."""
    cut: set[int] = set()
    i = 0
    # ciągi liczb: PESEL, telefon, numer konta, karty, dowodu
    while i < len(words):
        if _is_numeric(words[i].text):
            j = i
            while j + 1 < len(words) and _is_numeric(words[j + 1].text):
                j += 1
            run = words[i:j + 1]
            digits = sum(len(re.sub(r"\D", "", w.text)) for w in run)
            spelled = sum(1 for w in run if _norm(w.text) in NUMBER_WORDS)
            if digits >= 6 or spelled >= 4 or digits + spelled >= 6:
                cut.update(range(i, j + 1))
            i = j + 1
        else:
            i += 1
    for k, w in enumerate(words):
        n = _norm(w.text)
        # adres e-mail lub mieszanka liter i cyfr typu ABC123456 (dowód osobisty, paszport)
        if EMAIL_RE.search(w.text):
            cut.add(k)
        elif n == "małpa":
            # adres podyktowany słownie: "jan małpa gmail kropka com"
            cut.update(range(max(0, k - 1), min(len(words), k + 4)))
        elif re.fullmatch(r"[a-z]{2,4}\d{5,}", n) or re.fullmatch(r"\d{2,}[a-z]+\d+", n):
            cut.add(k)
        elif n in ("pesel", "nip", "regon", "telefon", "telefonu", "phone"):
            # słowo-wyzwalacz: tnij kolejne słowa liczbowe nawet krótsze
            m = k + 1
            while m < len(words) and m <= k + 14 and (_is_numeric(words[m].text) or _norm(words[m].text) in ("to", "is", "numer", "number", "mój", "my")):
                if _is_numeric(words[m].text):
                    cut.add(m)
                m += 1
    # imię i nazwisko po frazie przedstawienia się
    low = [_norm(w.text) for w in words]
    for trig in NAME_TRIGGERS:
        L = len(trig)
        for k in range(len(words) - L):
            if tuple(low[k:k + L]) == trig:
                for m in range(k + L, min(k + L + 2, len(words))):
                    raw = words[m].text.strip(" ,.")
                    if raw[:1].isupper() and raw.isalpha():
                        cut.add(m)
                    else:
                        break
    return sorted(cut)


def transcribe(wav: Path) -> tuple[list[Word], str | None]:
    model = load_whisper()
    segments, info = model.transcribe(str(wav), word_timestamps=True, vad_filter=True, beam_size=5,
                                      condition_on_previous_text=False)
    words = []
    for seg in segments:
        for w in seg.words or []:
            words.append(Word(w.word.strip(), float(w.start), float(w.end)))
    return words, getattr(info, "language", None)


def intervals_for(words: list[Word], idx: list[int], pad: float = 0.08) -> list[tuple[float, float]]:
    iv = sorted((max(0.0, words[i].start - pad), words[i].end + pad) for i in idx)
    merged: list[list[float]] = []
    for a, b in iv:
        if merged and a <= merged[-1][1] + 0.05:
            merged[-1][1] = max(merged[-1][1], b)
        else:
            merged.append([a, b])
    return [(a, b) for a, b in merged]


PITCH = 0.82  # obniżenie wysokości głosu ok. 3,4 półtonu, czas trwania bez zmian


def audio_filter(intervals: list[tuple[float, float]], change_voice: bool, sr: int = 48000) -> str:
    chain = [f"aresample={sr}"]
    if change_voice:
        chain += [f"asetrate={int(sr * PITCH)}", f"aresample={sr}", f"atempo={1 / PITCH:.5f}"]
    if not intervals:
        return f"[0:a]{','.join(chain)}[aout]"
    expr = "+".join(f"between(t,{a:.3f},{b:.3f})" for a, b in intervals)
    chain.append(f"volume=enable='{expr}':volume=0")
    beep = (f"sine=frequency=1000:sample_rate={sr},volume=0.12,"
            f"volume=enable='not({expr})':volume=0")
    return (f"[0:a]{','.join(chain)}[v];{beep}[b];"
            f"[v][b]amix=inputs=2:duration=first:normalize=0[aout]")


def extract_wav(src: Path, dst: Path) -> None:
    subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-y", "-i", str(src), "-vn", "-ac", "1", "-ar", "16000",
                    str(dst)], check=True)


def process_audio(src: Path, dst: Path, change_voice: bool, codec_args: list[str]) -> dict:
    """Tworzy zanonimizowaną ścieżkę audio w dst. Zwraca informacje o wyciętych słowach."""
    wav = dst.with_suffix(".asr.wav")
    extract_wav(src, wav)
    try:
        words, lang = transcribe(wav)
    finally:
        wav.unlink(missing_ok=True)
    idx = find_sensitive(words)
    iv = intervals_for(words, idx)
    filt = audio_filter(iv, change_voice)
    script = dst.with_suffix(".filter.txt")
    script.write_text(filt)
    try:
        subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-y", "-i", str(src), "-filter_complex_script",
                        str(script), "-map", "[aout]", "-vn", *codec_args, str(dst)], check=True)
    finally:
        script.unlink(missing_ok=True)
    return {"wyciete_slowa": len(idx), "jezyk": lang, "liczba_slow": len(words)}
