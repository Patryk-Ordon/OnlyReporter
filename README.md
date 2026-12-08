# OnlyReporter

Aplikacja webowa do pseudoanonimizacji nagrań reporterskich. Maskuje twarze (poza twarzą
reportera), napisy i tablice rejestracyjne, zmienia głos i wycina wypowiedziane dane, np. PESEL
czy numer telefonu. Obsługuje pliki MP4, MOV, MP3 i strumienie RTSP na żywo.

## Szybki start (do testów)

Potrzebny jest tylko **Docker Desktop** (Windows, macOS) albo Docker na Linuksie.

```bash
git clone https://github.com/Patryk-Ordon/OnlyReporter.git
cd OnlyReporter
./start.sh
```

Na Windowsie uruchom to w Git Bash lub WSL.

Potem otwórz **http://localhost:8000** i zaloguj się:

- login: `admin`
- hasło: `admin12345`

Pierwsze uruchomienie trwa kilka minut: Docker buduje obraz i pobiera modele AI (ok. 600 MB).
Dopóki modele się pobierają, zadania czekają w kolejce. Postęp: `docker compose logs -f worker`.

Na czas testów logowanie dwuetapowe (2FA) jest wyłączone.

### Co przetestować

1. **Nowe zadanie:** wyślij krótki film MP4 (720p lub większy) z twarzami i mową, zaznacz wszystkie opcje.
2. **Reporterzy:** dodaj 2 do 5 zdjęć swojej twarzy, potem wybierz siebie w nowym zadaniu. Twoja twarz zostanie widoczna.
3. **Czas przechowywania:** ustaw 5 sekund i sprawdź, że plik znika (zakładka Dziennik).
4. **Statystyki** i **Użytkownicy** (dodawanie kont, dzienny limit pracy).
5. **RTSP:** podaj adres kamery, np. `rtsp://192.168.1.50:554/live`.

### Przydatne komendy

```bash
docker compose ps              # czy wszystko działa
docker compose logs -f worker  # logi przetwarzania
docker compose down            # zatrzymanie (dane zostają)
docker compose down -v         # zatrzymanie i usunięcie wszystkich danych
```

## Z czego się składa

Wszystko działa w kontenerach Dockera:

| Kontener | Rola |
|---|---|
| `api` | serwer FastAPI (Python) i strona w React |
| `worker` | przetwarzanie nagrań (modele AI na CPU, GPU niepotrzebne) |
| `retention` | usuwa pliki po upływie czasu przechowywania |
| `mysql` | baza danych |
| `redis` | kolejka zadań |

Modele z Hugging Face: YuNet (twarze), SFace (rozpoznanie reportera), YOLOv11n (tablice),
PaddleOCR (tekst), faster-whisper (mowa PL/EN). Zmiany względem dokumentacji wymagań opisuje
[docs/ZMIANY.md](docs/ZMIANY.md).

## Wdrożenie na serwer

1. Uruchom `./start.sh` albo ręcznie skopiuj `.env.example` do `.env` i uzupełnij.
2. W `.env` zmień `ADMIN_PASSWORD` na mocne hasło (przed pierwszym startem) i ustaw `REQUIRE_2FA=true`.
3. HTTPS z darmowym certyfikatem: ustaw `DOMAIN=twoja.domena.pl` i `COOKIE_SECURE=true`, potem
   `docker compose --profile https up -d`.

Nie zmieniaj i nie zgub `MASTER_KEY`: szyfruje zapisane oryginały nagrań.

## Praca nad kodem bez Dockera

Dla osób, które zmieniają kod (szybsze przeładowanie). Wymagane: Python 3.11, Node 20+, ffmpeg.

```bash
docker compose -f docker-compose.dev.yml up -d   # tylko MySQL i Redis
cd backend
python3.11 -m venv .venv && .venv/bin/pip install -r requirements.txt
cp ../.env.example .env    # uzupełnij MASTER_KEY (openssl rand -base64 32) i ADMIN_PASSWORD
.venv/bin/uvicorn app.main:app --reload --port 8000   # terminal 1
.venv/bin/python -m worker.runner                     # terminal 2
.venv/bin/python -m worker.retention                  # terminal 3
cd ../frontend && npm install && npm run dev          # terminal 4: http://localhost:5173
```
