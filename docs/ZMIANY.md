# Zmiany względem dokumentacji wymagań

Wszystkie wymagania funkcjonalne (WF-01 do WF-11) i niefunkcjonalne zostały zachowane. Zmieniono
kilka decyzji technicznych z rozdziałów 7 i 8, żeby system dał się bez problemu uruchomić na
zwykłym serwerze Linux bez GPU i był prostszy w utrzymaniu przez trzyosobowy zespół.

## Technologia

| Dokumentacja | Implementacja | Powód |
|---|---|---|
| Backend API w Node.js | FastAPI (Python) | Worker AI i tak jest w Pythonie. Jeden język po stronie serwera to wspólne modele bazy, walidacja plików i kod szyfrowania, mniej usług do wdrożenia. Cały zespół zna Pythona. |
| Python + CUDA/GPU | CPU (ONNX Runtime, CTranslate2 int8) | Serwer bez GPU wystarcza; zmierzone opóźnienie RTSP ok. 11 do 12 s, poniżej limitu 15 s. Na GPU można podmienić `WHISPER_DEVICE=cuda`. |
| InsightFace + YOLOv8 dla twarzy | YuNet + SFace (OpenCV, modele z Hugging Face) | Licencja Apache/MIT (modele InsightFace są tylko do użytku niekomercyjnego), małe i szybkie na CPU, bez kompilacji. |
| PaddleOCR | detektor DBNet z PaddleOCR przez `rapidocr_onnxruntime` + YOLOv11n dla tablic | Te same modele PaddleOCR bez ciężkiego frameworka Paddle. Do maskowania wystarcza detekcja tekstu, bez rozpoznawania treści. |
| spaCy do wykrywania PESEL | reguły na transkrypcji (ciągi cyfr i liczebników PL/EN, e-mail, imię po przedstawieniu się) | PESEL i telefony to ciągi liczb: reguły są dokładniejsze niż NER i nie wymagają dodatkowego modelu. |
| WebSocket do statystyk na żywo | odpytywanie REST co 1,5 do 2 s | Działa za każdym proxy bez dodatkowej konfiguracji; przy tej skali brak różnicy dla użytkownika. |
| Podgląd WebRTC/HLS | HLS (hls.js) | Prostsze i niezależne od NAT. |
| AES-256 (tryb nieokreślony) | AES-256-CTR + HMAC-SHA256 | Szyfrowanie strumieniowe plików wielogigabajtowych z wykrywaniem modyfikacji. IV 16 B w `iv_szyfrowania`, zgodnie ze schematem. |

## Schemat bazy

Tabele i kolumny z rozdziału 4 są zachowane. Dodano:

- `uzytkownicy.aktywne_2fa`, `uzytkownicy.aktywny`: 2FA konfiguruje się przy pierwszym logowaniu; administrator może zablokować konto.
- `wzorce_reporterow.liczba_zdjec`: ile zdjęć faktycznie zawierało twarz.
- `zadania_anonimizacji.nazwa_pliku`, `postep`, `komunikat`, `utworzono`: pasek postępu i czytelne komunikaty błędów.
- `pliki_wynikowe.usuniety`: rekord zostaje po usunięciu plików jako ślad audytowy.
- `statystyki_przetwarzania.zamaskowane_twarze`, `zamaskowane_teksty`.
- `logi_retencji_i_audytu.id_uzytkownika` oraz typy zdarzeń `logowanie` i `blad`.

## Doprecyzowania

- Dzienny limit (WF-11) liczy czas przetwarzania zadań użytkownika. Reset o północy (`TIMEZONE`, domyślnie Europe/Warsaw). Po wyczerpaniu nie da się uruchomić zadania, a trwający strumień RTSP zostaje zatrzymany.
- Czas przechowywania liczy się od zakończenia przetwarzania. Przy retencji poniżej minuty strona zadania sama pobiera wynik, żeby operator zdążył go zapisać.
- Rozdzielczość 720p do 4K sprawdzana jest po krótszym boku (720 do 2160), więc obsługiwane są też nagrania pionowe.
- Wynik jest zawsze w H.264 (MP4) dla zgodności z przeglądarkami i telebimami; wejście może być H.264 lub H.265.
- Skuteczności z WNF-03 do WNF-05 zależą od materiału. Wybrane modele osiągają w publikowanych testach wartości w tych okolicach (np. YuNet na WIDER Face), ale ich spełnienie trzeba zweryfikować testami akceptacyjnymi na nagraniach klienta. Model mowy można zwiększyć (`WHISPER_MODEL=medium` lub `large-v3`) kosztem szybkości.
