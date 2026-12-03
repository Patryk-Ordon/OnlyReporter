-- BAZA DANYCH: System Anonimizacji Danych Osobowych (Wideo / Audio / RTSP)


CREATE DATABASE IF NOT EXISTS `system_anonimizacji`
  CHARACTER SET utf8mb4
  COLLATE utf8mb4_unicode_ci;

USE `system_anonimizacji`;

SET NAMES utf8mb4;
SET time_zone = '+00:00';

-- Wyłączenie sprawdzania kluczy obcych na czas przebudowy schematu
SET FOREIGN_KEY_CHECKS = 0;

DROP VIEW IF EXISTS `v_pliki_wygasle`;
DROP VIEW IF EXISTS `v_statystyki_globalne`;
DROP VIEW IF EXISTS `v_statystyki_per_plik`;

DROP EVENT IF EXISTS `evt_retencja_danych`;
DROP EVENT IF EXISTS `evt_reset_limitu_dobowego`;

DROP PROCEDURE IF EXISTS `sp_wyczysc_wygasle_pliki`;
DROP PROCEDURE IF EXISTS `sp_resetuj_limity_dobowe`;

DROP TRIGGER IF EXISTS `trg_zadania_before_insert`;
DROP TRIGGER IF EXISTS `trg_zadania_after_insert`;
DROP TRIGGER IF EXISTS `trg_zadania_after_update`;

DROP TABLE IF EXISTS `logi_retencji_i_audytu`;
DROP TABLE IF EXISTS `statystyki_przetwarzania`;
DROP TABLE IF EXISTS `pliki_wynikowe`;
DROP TABLE IF EXISTS `zadania_anonimizacji`;
DROP TABLE IF EXISTS `wzorce_reporterow`;
DROP TABLE IF EXISTS `uzytkownicy`;

SET FOREIGN_KEY_CHECKS = 1;

-- ============================================================================
-- 1. TABELA: uzytkownicy
-- Obsługa logowania 2FA (TOTP) oraz modułu cyfrowego dobrostanu (s/dobę)
-- ============================================================================
CREATE TABLE `uzytkownicy` (
  `id_uzytkownika` INT UNSIGNED NOT NULL AUTO_INCREMENT,
  `login` VARCHAR(64) NOT NULL,
  `haslo_hash` VARCHAR(255) NOT NULL,
  `sekret_2fa` VARCHAR(64) NOT NULL COMMENT 'Sekret TOTP do weryfikacji dwuskładnikowej 2FA',
  `rola` ENUM('operator', 'administrator') NOT NULL DEFAULT 'operator',
  `dzienny_limit_sek` INT UNSIGNED NOT NULL DEFAULT 28800 COMMENT 'Limit pracy aplikacji w s/dobę',
  `wykorzystany_czas_dzis_sek` INT UNSIGNED NOT NULL DEFAULT 0,
  `data_resetu_limitu` BIGINT UNSIGNED NOT NULL COMMENT 'Znacznik czasu UNIX epoch (UTC)',
  PRIMARY KEY (`id_uzytkownika`),
  UNIQUE KEY `uq_uzytkownicy_login` (`login`),
  CONSTRAINT `chk_uzytkownicy_limit` CHECK (`dzienny_limit_sek` > 0 AND `dzienny_limit_sek` <= 86400)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ============================================================================
-- 2. TABELA: wzorce_reporterow
-- Uśredniony wektor cech biometrycznych twarzy (embedding) z kilku zdjęć
-- ============================================================================
CREATE TABLE `wzorce_reporterow` (
  `id_wzorca` INT UNSIGNED NOT NULL AUTO_INCREMENT,
  `id_uzytkownika` INT UNSIGNED NOT NULL,
  `nazwa_reportera` VARCHAR(100) NOT NULL,
  `wektor_cech_twarzy` JSON NOT NULL COMMENT 'Wektor embedding wygenerowany z kilku zdjęć referencyjnych',
  `sciezka_zdjec_ref` VARCHAR(255) NOT NULL,
  `utworzono` BIGINT UNSIGNED NOT NULL COMMENT 'Znacznik czasu UNIX epoch (UTC)',
  PRIMARY KEY (`id_wzorca`),
  KEY `idx_wzorce_uzytkownik` (`id_uzytkownika`),
  CONSTRAINT `fk_wzorce_uzytkownik`
    FOREIGN KEY (`id_uzytkownika`) REFERENCES `uzytkownicy` (`id_uzytkownika`)
    ON DELETE CASCADE ON UPDATE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ============================================================================
-- 3. TABELA: zadania_anonimizacji
-- Konfiguracja zadań (twarz, audio, tekst/tablice), źródło (plik/RTSP), retencja
-- ============================================================================
CREATE TABLE `zadania_anonimizacji` (
  `id_zadania` INT UNSIGNED NOT NULL AUTO_INCREMENT,
  `id_uzytkownika` INT UNSIGNED NOT NULL,
  `id_wzorca_reportera` INT UNSIGNED NULL DEFAULT NULL,
  `typ_zrodla` ENUM('plik', 'rtsp') NOT NULL,
  `zrodlo_uri` VARCHAR(512) NOT NULL,
  `format_wejsciowy` ENUM('MP4', 'MOV', 'MP3') NOT NULL,
  `rozdzielczosc` VARCHAR(16) NOT NULL COMMENT 'Od 1280x720 (720p) do 3840x2160 (4K) lub audio',
  `maskuj_twarze` TINYINT(1) NOT NULL DEFAULT 1,
  `anonimizuj_glos` TINYINT(1) NOT NULL DEFAULT 1,
  `maskuj_tekst_tablice` TINYINT(1) NOT NULL DEFAULT 1,
  `retencja_sek` INT UNSIGNED NOT NULL COMMENT 'Czas przechowywania od 5 s do 604800 s (7 dni)',
  `status` ENUM('oczekuje', 'przetwarzanie', 'zakonczone', 'blad') NOT NULL DEFAULT 'oczekuje',
  `start_epoch` BIGINT UNSIGNED NOT NULL,
  `koniec_epoch` BIGINT UNSIGNED NOT NULL DEFAULT 0,
  PRIMARY KEY (`id_zadania`),
  KEY `idx_zadania_uzytkownik` (`id_uzytkownika`),
  KEY `idx_zadania_wzorzec` (`id_wzorca_reportera`),
  KEY `idx_zadania_status` (`status`),
  CONSTRAINT `fk_zadania_uzytkownik`
    FOREIGN KEY (`id_uzytkownika`) REFERENCES `uzytkownicy` (`id_uzytkownika`)
    ON DELETE RESTRICT ON UPDATE CASCADE,
  CONSTRAINT `fk_zadania_wzorzec`
    FOREIGN KEY (`id_wzorca_reportera`) REFERENCES `wzorce_reporterow` (`id_wzorca`)
    ON DELETE SET NULL ON UPDATE CASCADE,
  -- Control: zakres retencji od 5 sekund do 7 dni (604800 s)
  CONSTRAINT `chk_zadania_retencja`
    CHECK (`retencja_sek` BETWEEN 5 AND 604800),
  -- Control: wymagane zaznaczenie co najmniej jednej opcji anonimizacji
  CONSTRAINT `chk_zadania_parametry`
    CHECK (`maskuj_twarze` = 1 OR `anonimizuj_glos` = 1 OR `maskuj_tekst_tablice` = 1),
  CONSTRAINT `chk_zadania_flagi`
    CHECK (`maskuj_twarze` IN (0, 1) AND `anonimizuj_glos` IN (0, 1) AND `maskuj_tekst_tablice` IN (0, 1)),
  -- Control: rozdzielczości wideo od 720p do 4K (dla MP3 dopuszczalne 'audio')
  CONSTRAINT `chk_zadania_rozdzielczosc`
    CHECK (`rozdzielczosc` IN ('1280x720', '1920x1080', '2560x1440', '3840x2160') OR (`format_wejsciowy` = 'MP3' AND `rozdzielczosc` = 'audio'))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ============================================================================
-- 4. TABELA: pliki_wynikowe
-- Ścieżki do plików po pseudoanonimizacji oraz zaszyfrowanych oryginałów AES-256
-- ============================================================================
CREATE TABLE `pliki_wynikowe` (
  `id_pliku` INT UNSIGNED NOT NULL AUTO_INCREMENT,
  `id_zadania` INT UNSIGNED NOT NULL,
  `sciezka_zanonimizowana` VARCHAR(512) NOT NULL,
  `sciezka_oryginal_aes256` VARCHAR(512) NOT NULL,
  `iv_szyfrowania` BINARY(16) NOT NULL COMMENT 'Wektor inicjalizujący IV (128-bit) dla szyfru AES-256',
  `rozmiar_bajt` BIGINT UNSIGNED NOT NULL,
  `czas_trwania_sek` INT UNSIGNED NOT NULL COMMENT 'Maksymalnie 1800 s (30 minut)',
  `wygasa_epoch` BIGINT UNSIGNED NOT NULL COMMENT 'Znacznik czasu automatycznego usunięcia (TTL)',
  PRIMARY KEY (`id_pliku`),
  KEY `idx_pliki_zadanie` (`id_zadania`),
  KEY `idx_pliki_wygasa` (`wygasa_epoch`),
  CONSTRAINT `fk_pliki_zadanie`
    FOREIGN KEY (`id_zadania`) REFERENCES `zadania_anonimizacji` (`id_zadania`)
    ON DELETE CASCADE ON UPDATE CASCADE,
  -- Control: maksymalna długość nagrania wynosi 30 minut (1800 s)
  CONSTRAINT `chk_pliki_czas_trwania`
    CHECK (`czas_trwania_sek` <= 1800)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ============================================================================
-- 5. TABELA: statystyki_przetwarzania
-- Metryki per plik/strumień oraz źródło agregacji globalnej
-- ============================================================================
CREATE TABLE `statystyki_przetwarzania` (
  `id_statystyki` INT UNSIGNED NOT NULL AUTO_INCREMENT,
  `id_zadania` INT UNSIGNED NOT NULL,
  `wyciete_slowa` INT UNSIGNED NOT NULL DEFAULT 0,
  `srednia_wydajnosc_fps` DECIMAL(6,2) NOT NULL DEFAULT 0.00,
  `przetworzone_dane_gb` DECIMAL(10,4) NOT NULL DEFAULT 0.0000,
  `zarejestrowano_epoch` BIGINT UNSIGNED NOT NULL,
  PRIMARY KEY (`id_statystyki`),
  KEY `idx_statystyki_zadanie` (`id_zadania`),
  CONSTRAINT `fk_statystyki_zadanie`
    FOREIGN KEY (`id_zadania`) REFERENCES `zadania_anonimizacji` (`id_zadania`)
    ON DELETE CASCADE ON UPDATE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ============================================================================
-- 6. TABELA: logi_retencji_i_audytu
-- Dziennik zdarzeń bezpieczeństwa, retencji TTL oraz limitów cyfrowego dobrostanu
-- ============================================================================
CREATE TABLE `logi_retencji_i_audytu` (
  `id_logu` INT UNSIGNED NOT NULL AUTO_INCREMENT,
  `id_zadania` INT UNSIGNED NULL DEFAULT NULL,
  `typ_zdarzenia` ENUM('start', 'koniec', 'usuniecie_ttl', 'limit_24h') NOT NULL,
  `szczegoly` VARCHAR(255) NOT NULL,
  `zdarzenie_epoch` BIGINT UNSIGNED NOT NULL,
  PRIMARY KEY (`id_logu`),
  KEY `idx_logi_zadanie` (`id_zadania`),
  KEY `idx_logi_epoch` (`zdarzenie_epoch`),
  CONSTRAINT `fk_logi_zadanie`
    FOREIGN KEY (`id_zadania`) REFERENCES `zadania_anonimizacji` (`id_zadania`)
    ON DELETE SET NULL ON UPDATE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ============================================================================
-- WIDOKI RAPORTOWE (Statystyki per plik, globalne oraz kolejka retencji)
-- ============================================================================

-- Statystyki per plik / strumień
CREATE VIEW `v_statystyki_per_plik` AS
SELECT
  z.`id_zadania`,
  u.`login` AS `operator`,
  z.`typ_zrodla`,
  z.`format_wejsciowy`,
  z.`rozdzielczosc`,
  z.`status`,
  COALESCE(SUM(s.`wyciete_slowa`), 0) AS `wyciete_slowa`,
  COALESCE(ROUND(AVG(s.`srednia_wydajnosc_fps`), 2), 0.00) AS `srednia_wydajnosc_fps`,
  COALESCE(SUM(s.`przetworzone_dane_gb`), 0.0000) AS `przetworzone_dane_gb`
FROM `zadania_anonimizacji` z
JOIN `uzytkownicy` u ON z.`id_uzytkownika` = u.`id_uzytkownika`
LEFT JOIN `statystyki_przetwarzania` s ON z.`id_zadania` = s.`id_zadania`
GROUP BY
  z.`id_zadania`, u.`login`, z.`typ_zrodla`, z.`format_wejsciowy`, z.`rozdzielczosc`, z.`status`;

-- Statystyki globalne systemu
CREATE VIEW `v_statystyki_globalne` AS
SELECT
  COUNT(DISTINCT `id_zadania`) AS `liczba_przetworzonych_zadan`,
  COALESCE(SUM(`wyciete_slowa`), 0) AS `globalnie_wyciete_slowa`,
  COALESCE(ROUND(AVG(`srednia_wydajnosc_fps`), 2), 0.00) AS `globalna_srednia_fps`,
  COALESCE(SUM(`przetworzone_dane_gb`), 0.0000) AS `globalnie_przetworzone_gb`
FROM `statystyki_przetwarzania`;

-- Lista plików gotowych do usunięcia przez Retention Daemon
CREATE VIEW `v_pliki_wygasle` AS
SELECT
  `id_pliku`,
  `id_zadania`,
  `sciezka_zanonimizowana`,
  `sciezka_oryginal_aes256`,
  `wygasa_epoch`
FROM `pliki_wynikowe`
WHERE `wygasa_epoch` <= UNIX_TIMESTAMP();

-- ============================================================================
-- WYZWALACZE (Kontrola cyfrowego dobrostanu s/dobę oraz audyt zdarzeń)
-- ============================================================================
DELIMITER //

CREATE TRIGGER `trg_zadania_before_insert`
BEFORE INSERT ON `zadania_anonimizacji`
FOR EACH ROW
BEGIN
  DECLARE v_limit INT UNSIGNED;
  DECLARE v_wykorzystany INT UNSIGNED;

  SELECT `dzienny_limit_sek`, `wykorzystany_czas_dzis_sek`
    INTO v_limit, v_wykorzystany
  FROM `uzytkownicy`
  WHERE `id_uzytkownika` = NEW.`id_uzytkownika`;

  IF v_wykorzystany >= v_limit THEN
    SIGNAL SQLSTATE '45000'
      SET MESSAGE_TEXT = 'Blokada cyfrowego dobrostanu: przekroczono dzienny limit pracy aplikacji (s/dobe).';
  END IF;
END//

CREATE TRIGGER `trg_zadania_after_insert`
AFTER INSERT ON `zadania_anonimizacji`
FOR EACH ROW
BEGIN
  INSERT INTO `logi_retencji_i_audytu` (`id_zadania`, `typ_zdarzenia`, `szczegoly`, `zdarzenie_epoch`)
  VALUES (
    NEW.`id_zadania`,
    'start',
    CONCAT('Uruchomiono zadanie (', NEW.`typ_zrodla`, ', ', NEW.`format_wejsciowy`, ', ', NEW.`rozdzielczosc`, ')'),
    NEW.`start_epoch`
  );
END//

CREATE TRIGGER `trg_zadania_after_update`
AFTER UPDATE ON `zadania_anonimizacji`
FOR EACH ROW
BEGIN
  DECLARE v_czas_sesji INT UNSIGNED;

  IF OLD.`status` <> 'zakonczone' AND NEW.`status` = 'zakonczone' AND NEW.`koniec_epoch` >= NEW.`start_epoch` THEN
    SET v_czas_sesji = NEW.`koniec_epoch` - NEW.`start_epoch`;

    UPDATE `uzytkownicy`
       SET `wykorzystany_czas_dzis_sek` = `wykorzystany_czas_dzis_sek` + v_czas_sesji
     WHERE `id_uzytkownika` = NEW.`id_uzytkownika`;

    INSERT INTO `logi_retencji_i_audytu` (`id_zadania`, `typ_zdarzenia`, `szczegoly`, `zdarzenie_epoch`)
    VALUES (
      NEW.`id_zadania`,
      'koniec',
      CONCAT('Zakończono zadanie anonimizacji. Czas pracy: ', v_czas_sesji, ' s.'),
      NEW.`koniec_epoch`
    );
  END IF;
END//

-- ============================================================================
-- PROCEDURY SKŁADOWANE I ZDARZENIA (Retencja danych oraz reset limitów)
-- ============================================================================
CREATE PROCEDURE `sp_wyczysc_wygasle_pliki`()
BEGIN
  INSERT INTO `logi_retencji_i_audytu` (`id_zadania`, `typ_zdarzenia`, `szczegoly`, `zdarzenie_epoch`)
  SELECT
    `id_zadania`,
    'usuniecie_ttl',
    CONCAT('Usunięto wygasły plik (id_pliku=', `id_pliku`, ') po upływie okresu retencji.'),
    UNIX_TIMESTAMP()
  FROM `pliki_wynikowe`
  WHERE `wygasa_epoch` <= UNIX_TIMESTAMP();

  DELETE FROM `pliki_wynikowe`
  WHERE `wygasa_epoch` <= UNIX_TIMESTAMP();
END//

CREATE PROCEDURE `sp_resetuj_limity_dobowe`()
BEGIN
  UPDATE `uzytkownicy`
     SET `wykorzystany_czas_dzis_sek` = 0,
         `data_resetu_limitu` = UNIX_TIMESTAMP()
   WHERE (UNIX_TIMESTAMP() - `data_resetu_limitu`) >= 86400;
END//

DELIMITER ;

-- Harmonogram automatycznego czyszczenia wygasłych rekordów i resetu limitów
CREATE EVENT IF NOT EXISTS `evt_retencja_danych`
  ON SCHEDULE EVERY 5 SECOND
  DO CALL `sp_wyczysc_wygasle_pliki`();

CREATE EVENT IF NOT EXISTS `evt_reset_limitu_dobowego`
  ON SCHEDULE EVERY 1 HOUR
  DO CALL `sp_resetuj_limity_dobowe`();
