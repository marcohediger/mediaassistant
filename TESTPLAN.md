# Testplan — MediaAssistant

> Dieses Dokument beschreibt **was** zu testen ist (Szenarien, erwartete
> Ergebnisse, Test-Skripte). Konkrete Test-**Resultate** eines Laufs
> (Datum × Skript × Pass/Fail, nur abstrakte Zahlen) stehen in
> [`TESTRESULTS.md`](TESTRESULTS.md) — nicht hier, weil sie sonst beim
> nächsten Release sofort veraltet sind.
>
> Test-Daten: Panasonic DMC-GF2 JPGs, DJI FC7203 JPGs, iPhone 12 Pro
> HEIC/MOV, Casio EX-S600 JPGs, generierte PNG/GIF/WebP/TIFF, UUID
> Messenger-Dateien.
>
> **Versions-Änderungen, die Tests betreffen**, gehören in `CHANGELOG.md` —
> nicht in dieses Dokument.

## Wie ausführen

Alle Skripte laufen im Dev-Container gegen echtes Immich, echte KI und die
echte Dev-DB (siehe `AGENTS.md`): `docker exec mediaassistant-dev python
/app/<skript> [Teile]`.

**Release-Gate** — vor jedem Release, alle Stories PASS (Abschnitt 15):

```bash
docker exec mediaassistant-dev python /app/test_startup_imports.py
docker exec mediaassistant-dev python /app/test_e2e_user_stories.py
```

| Skript | Was | Teile / Argumente |
|---|---|---|
| `test_e2e_user_stories.py` | E2E-User-Stories US-1 … US-49 (Release-Gate, Abschnitt 15) | `us1 us41 …` |
| `test_startup_imports.py` | Startpfad importierbar: `version`, `main`, `pipeline`, `filewatcher`, Routen; ExifTool ohne CVE-2026-151084; Pakete genau wie in `requirements.txt` (auch am gebauten Image) | — |
| `test_duplicate_fix.py` | Duplikat-Fix #38, Race-Conditions von `run_pipeline`/`reset_job_for_retry`, zirkuläre Duplikate, gleiche Dateien gleichzeitig (Abschnitt 13) | — |
| `test_retry_file_lifecycle.py` | Retry-File-Lifecycle gegen echtes Immich (sidecar+direct, Immich+Ablage, error+warning, Datei fehlt, hängender Zustand) | — |
| `test_testplan_final.py` | API/UI-Smoke-Tests zu den Abschnitten 1–12 | — |
| `test_ai_backends.py` | KI-Loadbalancer | — |
| `test_ai_key.py` | KI-Backends über die OpenAI-Schnittstelle: API-Key, Modelle prüfen, Ausfallsicherung | `K C F` |
| `test_sets_migration.py` | Migration in Sets auf Kopien (Dev, Live-Kopie, `neu`, `mehrfach:<db>`) | `[quelle]` |
| `test_sets_e2e.py` | Verarbeitungs-Sets: Scan, zwei Sets (S-US11), Immich nur einreihen (S-US12), Neustart während Immich-Job (S-US13) | — |
| `test_fileops.py` | `fileops` lokal: Protokoll, Register, Papierkorb, nichts überschreiben, gleiche Dateien gleichzeitig an denselben Ort, Abgleich nach Absturz und vor dem nächsten Lauf | — |
| `test_fileops_immich.py` | `fileops` gegen echtes Immich: Upload, späte Antwort, geteilte Assets, Papierkorb, Wiederherstellen, Ersetzen, Abgleich | — |
| `test_immich_trash.py` | Papierkorb von Immich 3.x: statt löschen, wiederherstellen, Zustand, Upload einer Datei im Papierkorb | — |
| `test_no_direct_file_ops.py` | Wächter: keine destruktive Dateioperation ausserhalb von `fileops.py` | — |
| `test_no_direct_step_result.py` | Wächter: `jobs.step_result` schreibt nur `runs.py` | — |
| `test_data_safety_local.py` | Reproducer der lokalen Datenverlust-Risiken (R-…), Pipeline pausiert | `R-05 …` |
| `test_data_safety_immich.py` | Reproducer der Datenverlust-Risiken mit Immich (R-…), Pipeline pausiert | `R-10e …` |
| `test_jobs_autoincrement.py` | R-26: Job-IDs werden nie zweimal vergeben | `[kopie.db]` |
| `test_module_runs.py` | `module_runs`: Schreiben über `runs.py`, Sicht `step_result`, Migration | `[kopie.db]` |
| `test_module_rerun.py` | Neu ausführen: Vorschau, Kaskade, veraltet, KI nur auf Wunsch, Immich-Modus, Abbruch | — |
| `test_executor.py` | Ausführung nach Abhängigkeiten: Register, IA-03 als Seiten-Task, Betriebsmittel-Grenzen | — |
| `test_history_view.py` | `job_view.module_blocks`, Verlauf, Exemplare, `/api/history/*`, Wiederherstellen, Bestandsprüfung | — |
| `test_storage.py` | Fehlendes Laufwerk (`storage.py`): Markierung, Pause, Parken, Scanner, Wartung ohne Laufwerk | `S1 … S12` |
| `test_immich_version.py` | Version von Immich: Anzeige, ungetestete Hauptversion, Wechsel im Systemlog; Assets ändern mit `PATCH`, sonst `PUT` | `V S L P R` |
| `test_loop_watchdog.py` | Wächter der Event-Loop: blockierte Loop → Stacks aller Threads im Systemlog | — |
| `test_sso_login.py` | SSO-Anmeldung gegen einen langsamen, stummen oder nicht erreichbaren SSO-Server; Ziel nach der Anmeldung | — |
| `test_idle_load.py` | Last im Leerlauf: Abfragepläne mit Index, Anfragen pro Sekunde, Diagnose `process`/`?profile=`, Speicher zurückgeben | `Q I D R` |
| `test_folder_structure.py` | Ordnerstruktur als Tags und Alben (`folder_path.py`, Optionen pro Set) | — |
| `test_tag_groups.py` | Tag-Gruppen und Werkzeug „Tags in Gruppen umstellen“ gegen echtes Immich | `e1 … e7 m` |
| `test_content_language.py` | Sprache der Inhalte: Sprachtabelle, Prompt, Fingerabdrücke, Gruppen-Namen, Geocoding | `T P F G O` |
| `test_tag_merge.py` | Werkzeuge „Schreibweisen zusammenführen“ und „Leere Tags löschen“ gegen echtes Immich und echte KI | `K S A R E L P D` |
| `test_place_tags.py` | Werkzeug „Falsche Orte korrigieren“ gegen echtes Immich | `K V A X` |
| `test_maintenance_results.py` | Ergebnisse der Werkzeuge und der Wartung über die Diagnose-API (`?task=`, `?status=&since=`), zu Unrecht Verwaiste | `B T O R A W` |
| `test_archive.py` | Werkzeug „Alte Ablage aufräumen“: Seite, Prüfen, Löschen, Diagnose, `fileops`-Sperre, Abbrechen; warum etwas nicht in Immich ist und Übernehmen in den Eingang (T) | `P C D G F X T` |
| `test_immich_dedup.py` | Duplikat-Auflösung mit echtem Immich (geteiltes Asset, Übertragung, Analyse-Kopie, Altbestand, „Alle löschen“) | `D6 … D14` |
| `test_dup_page_errors.py` | Duplikat-Seite und Duplikat-Fehler gegen echtes Immich | `L P M C V T A I` |
| `test_keep_flow.py` | „Behalten“ und „Kein Duplikat“ mit alten `folder_tags`, echte Router-Funktionen | — |
| `test_v29_merge.py` | Daten-Merge der Duplikat-Auflösung (FTAG-38 … FTAG-50), Ordner als rohe Pfade | — |
| `test_v29_stress.py` | Stress und Edge-Cases (Abschnitt 12c) gegen echtes Immich | — |
| `test_no_file_loss.py` | Datei-Verlust-Prävention (Abschnitt 12d) | — |
| `test_deep_edge.py` | Interaktions-Kombinationen und Races in eigener Sandbox, Pipeline pausiert | — |
| `test_shared_functions.py` | Funktionen aus `SHARED_FUNCTIONS.md` mit Grenz- und Fehleingaben (None, leer, ungültige Pfade und IDs) | — |
| `test_ia04_convert.py` | IA-04 ohne ImageMagick: GIF (erstes Bild), HEIC-Ausweichweg über Pillow | — |
| `test_ffmpeg_input.py` | ffmpeg/ffprobe nur mit den Demuxern der Video-Container (`FFMPEG_VIDEO_INPUT`) | `F1 F2` |

## 1. Pipeline-Steps

### IA-01: EXIF auslesen
- **IA01-01:** JPG mit vollständigen EXIF-Daten (Kamera, Datum, GPS) → alle Felder korrekt extrahiert
- **IA01-02:** HEIC mit EXIF → korrekt gelesen
- **IA01-03:** Datei ohne EXIF (z.B. Messenger-Bild) → `has_exif: false`
- **IA01-04:** Video (MP4/MOV) → Mime-Type und Dateityp korrekt erkannt
- **IA01-05:** Beschädigte Datei → Fehler wird gefangen, Pipeline bricht nicht ab
- **IA01-06:** file_size wird korrekt gespeichert
- **IA01-07:** Datum-Fallback auf FileModifyDate wenn DateTimeOriginal fehlt
- **IA01-08:** Video: ffprobe extrahiert Datum (creation_time) korrekt
- **IA01-09:** Video: ffprobe extrahiert GPS-Koordinaten aus ISO 6709 String
- **IA01-10:** Video: ISO 6709 Parser verarbeitet verschiedene Formate korrekt (mit/ohne Höhe, mit/ohne Vorzeichen)
- **IA01-11:** Video: GPS aus ISO 6709 wird als lat/lon in Metadaten gespeichert
- **IA01-12:** Video: Dauer (duration) wird als Rohwert und formatiert gespeichert (z.B. `125.4` → `2m 05s`)
- **IA01-13:** Video: Auflösung (width x height) korrekt extrahiert
- **IA01-14:** Video: Megapixel aus Auflösung berechnet
- **IA01-15:** Video: Codec (z.B. h264, hevc) korrekt extrahiert
- **IA01-16:** Video: Framerate (z.B. 30, 60) korrekt extrahiert
- **IA01-17:** Video: Bitrate korrekt extrahiert
- **IA01-18:** Video: Rotation korrekt extrahiert (z.B. 0, 90, 180, 270)
- **IA01-19:** Video: ffprobe liefert unvollständige Daten → vorhandene Felder gespeichert, fehlende ignoriert
- **IA01-20:** DNG (RAW): EXIF korrekt (Make, Model, Datum, GPS, Auflösung)
- **IA01-21:** DNG: Grosse Dateien (25MB–97MB) verarbeitet ohne Timeout
- **IA01-22:** PNG: file_type=PNG, mime=image/png korrekt
- **IA01-23:** WebP: file_type=WEBP, mime=image/webp korrekt
- **IA01-24:** GIF: file_type=GIF, mime=image/gif korrekt
- **IA01-25:** TIFF: file_type=TIFF, mime=image/tiff korrekt
- **IA01-26:** MOV: file_type=MOV, mime=video/quicktime, ffprobe-Metadaten korrekt

### IA-02: Duplikat-Erkennung
- **IA02-01:** Exaktes Duplikat (gleiche Datei nochmal) → SHA256-Match, Status "duplicate"
- **IA02-02:** Ähnliches Bild (z.B. leicht beschnitten) → pHash-Match unter Schwellwert
- **IA02-03:** Unterschiedliches Bild → kein Match, `status: ok`
- **IA02-04:** RAW-Format (DNG/CR2) → pHash via ExifTool PreviewImage berechnet
- **IA02-05:** Modul `duplikat_erkennung` deaktiviert → IA-02 `status: skipped, reason: module disabled`
- **IA02-06:** Duplikat eines Immich-Assets → korrekt erkannt
- **IA02-07:** Orphaned Job (Original-Datei gelöscht) → Match wird übersprungen
- **IA02-08:** JPG+DNG Paar mit keep_both=true → beide unabhängig verarbeitet
- **IA02-09:** JPG+DNG Paar mit keep_both=false → zweite Datei als `raw_jpg_pair` Duplikat
- **IA02-10:** pHash-Threshold 3 → weniger False Positives als Threshold 5
- **IA02-11:** Video: pHash aus Durchschnitt der IA-04 Frames berechnet (post-IA-04 Check)
- **IA02-12:** Video: Re-encoded Video (anderer Codec/Bitrate) → pHash-Match, als "similar" Duplikat erkannt
- **IA02-13:** Video: Exakte Kopie eines Videos → SHA256-Match, als "exact" Duplikat erkannt

### IA-03: Geocoding
- **IA03-01:** Bild mit GPS-Koordinaten → Land, Stadt, Stadtteil aufgelöst
- **IA03-02:** Bild ohne GPS → `status: skipped`
- **IA03-03:** Nominatim-Provider → korrekte Ergebnisse
- **IA03-04:** Modul `geocoding` deaktiviert → IA-03 `status: skipped, reason: module disabled`
- **IA03-05:** Geocoding-Server nicht erreichbar → Fehler gefangen, Step übersprungen, Pipeline läuft weiter
- **IA03-06:** DJI-Drohne GPS → korrekt aufgelöst
- **IA03-07:** Video GPS (ffprobe ISO 6709) → korrekt geocodiert

### IA-04: Temp. Konvertierung für KI
- **IA04-01:** JPG/PNG/WebP → keine Konvertierung, `converted: false`
- **IA04-02:** HEIC → temp JPEG erstellt, KI-Analyse erfolgreich
- **IA04-03:** DNG/CR2/NEF/ARW → PreviewImage extrahiert als temp JPEG
- **IA04-04:** GIF → erstes Bild über Pillow als temp JPEG (seit 3.0.1, `test_ia04_convert.py`)
- **IA04-05:** TIFF → keine Konvertierung nötig, direkt analysierbar
- **IA04-06:** Konvertierung fehlgeschlagen → Fehler gefangen (z. B. korruptes Video)
- **IA04-07:** Video mit `video.thumbnail_enabled` an (Einstellungen) → mehrere Thumbnails extrahiert (`video.thumbnail_frames`); aus → `converted: false, reason: video thumbnail disabled`
- **IA04-08:** Video-Thumbnail: Dauer korrekt ermittelt, Frames gleichmässig verteilt
- **IA04-09:** Video-Thumbnail: ffmpeg nicht verfügbar / Fehler → Fehler gefangen, `converted: false`
- **IA04-10:** MOV Video → 5 Thumbnails extrahiert, KI-Analyse erfolgreich

### IA-05: KI-Analyse
- **IA05-01:** Persönliches Foto → `type: personliches_foto`, sinnvolle Tags
- **IA05-02:** Screenshot → `type: screenshot` (Statusleiste, Navigationsbar erkannt)
- **IA05-03:** Internet-Bild → `type: sourceless` (generierte PNG/WebP/TIFF, : kein internet_image mehr)
- **IA05-04:** KI-Backend nicht erreichbar → Fehler gefangen, Fallback-Werte gesetzt
- **IA05-05:** Beide KI-Module (`ki_analyse`, `ki_analyse_2`) deaktiviert → IA-05 `status: skipped, reason: not configured`
- **IA05-06:** Metadata-Kontext (EXIF, Geo, Dateigrösse) wird an KI übergeben
- **IA05-07:** Kategorien aus DB werden im Prompt übergeben
- **IA05-08:** Statische Regel-Vorklassifikation wird der KI als Kontext mitgegeben: Persönliches Video")
- **IA05-09:** KI gibt `source` (Herkunft) und `tags` (beschreibend) separat zurück
- **IA05-10:** DNG-Konvertierung für KI-Analyse funktioniert
- **IA05-11:** Video-Thumbnails (5 Frames) für KI-Analyse
- **IA05-12:** Sehr kleine Bilder (<16px) → übersprungen mit Meldung
- **IA05-13:** DJI-Drohnenfotos → korrekt als personal/Luftaufnahme erkannt
- **IA05-14:** Unscharfes Foto → `quality: blurry`
- **IA05-15:** NSFW-Erkennung: KI gibt `nsfw: true` für nicht-jugendfreie Inhalte zurück
- **IA05-16:** NSFW-Erkennung: `nsfw: false` für normale Bilder (Landschaft, Essen, etc.)

### IA-06: OCR
- **IA06-01:** Screenshot mit Text → `has_text: true`, Text korrekt erkannt
- **IA06-02:** Foto ohne Text (Smart-Modus) → OCR übersprungen (`type=personal, OCR nicht nötig`)
- **IA06-03:** Smart-Modus: Screenshot → OCR ausgeführt
- **IA06-04:** Always-Modus → OCR wird immer ausgeführt (auch für normale Fotos)
- **IA06-05:** OCR im Set ausgeschaltet (`ProcessingSet.ocr_enabled`, kein globales Modul mehr) → IA-06 `status: skipped, reason: OCR im Set ausgeschaltet`

### IA-07: EXIF-Tags schreiben
- **IA07-01:** AI-Tags werden als Keywords geschrieben
- **IA07-02:** AI-Source (Herkunft) wird als Keyword geschrieben
- **IA07-03:** Geocoding-Daten (Land, Stadt etc.) als Keywords

> IA07-04 … IA07-09 beschreiben den früheren festen Ordner-Tag-Schalter. Seit 3.0 sind die
> Ordner-Optionen pro Set, siehe [`docs/IMMICH_ORDNERSTRUKTUR.md`](docs/IMMICH_ORDNERSTRUKTUR.md)
> (Tests: `test_folder_structure.py`).

- **IA07-04:** Ordner-Tags: Einzelwörter + zusammengesetzter Tag (z.B. `Ferien/Mallorca 2025/` → `Ferien`, `Mallorca`, `2025`, `Ferien Mallorca 2025`)
- **IA07-05:** Ordner-Tags: Einfacher Ordner → nur Ordnername als Tag (z.B. `Geburtstag/` → `Geburtstag`)
- **IA07-06:** Ordner-Tags: Tief verschachtelt mit Umlauten (z.B. `Ferien/Nänikon 2026/Tag 3/` → 6 Tags)
- **IA07-07:** Ordner-Tags: Gemischter Inhalt (JPG + MOV + UUID im gleichen Ordner) → alle bekommen gleiche Tags
- **IA07-08:** Ordner-Tags: Immich-Tags werden aus IA-07 Keywords übernommen (identisch zu EXIF-Tags)
- **IA07-09:** Ordner-Tags: Immich-Album wird aus zusammengesetztem Pfad erstellt (z.B. "Ferien Mallorca 2025")
- **IA07-10:** `OCR` Flag bei erkanntem Text (screenshot_test.png)
- **IA07-11:** `blurry` Tag bei schlechter Qualität
- **IA07-12:** Kein mood-Tag (indoor/outdoor) geschrieben
- **IA07-13:** Kein quality-Tag ausser bei blurry
- **IA07-14:** Description aus AI + Geocoding zusammengebaut
- **IA07-15:** OCR-Text in UserComment geschrieben
- **IA07-16:** Dry-Run → Tags berechnet (`keywords_planned`) aber nicht geschrieben
- **IA07-17:** Datei-Hash nach Schreiben neu berechnet
- **IA07-18:** `-m` Flag: DJI DNG "Maker notes" Warning wird ignoriert, Tags trotzdem geschrieben
- **IA07-19:** DNG: Tags korrekt geschrieben (file_size ändert sich)
- **IA07-20:** MP4: Tags korrekt in Video geschrieben
- **IA07-21:** Modul deaktiviert / keine Tags → `status: skipped, reason: no tags to write`
- **IA07-22:** Sidecar-Schreiben ohne pre-delete (Workaround entfernt) — die Race, die den pre-delete nötig machte, ist via atomic claim in `run_pipeline` verhindert (siehe Sektion 13)
- **IA07-23:** Bei einem Retry, der IA-07 erneut ausführen muss, ist ein leftover `.xmp` aus einem früheren Crash kein Problem mehr — der Retry (`reset_job_for_retry`) löscht den entsprechenden step_result-Eintrag, neuer IA-07 schreibt frisch (kein leftover bei normalen Retries, da der Retry bei IA-07-Erfolg den Eintrag in step_result behält und IA-07 daher beim Retry komplett übersprungen wird)

### IA-08: Sortierung
- **IA08-01:** Statische Regeln werden immer zuerst ausgewertet
- **IA08-02:** KI verifies/korrigiert Kategorie gegen DB
- **IA08-03:** Kategorie-Label + Source als EXIF-Keywords geschrieben
- **IA08-04:** Pfad-Template aus library_categories DB geladen
- **IA08-05:** `personliches_foto` → persoenliche_fotos/{YYYY}/{YYYY-MM}/
- **IA08-06:** `screenshot` → screenshots/{YYYY}/
- **IA08-07:** `sourceless_foto` → sourceless/foto/{YYYY}/
- **IA08-08:** `sourceless_video` → sourceless/video/{YYYY}/
- **IA08-09:** `personliches_video` → videos/{YYYY}/{YYYY-MM}/
- **IA08-10:** Sorting Rule media_type=image → Regel wird nur auf Bilder angewendet, Videos übersprungen
- **IA08-11:** Sorting Rule media_type=video → Regel wird nur auf Videos angewendet, Bilder übersprungen
- **IA08-12:** iPhone MOV (make=Apple) → Pre-Classification "Persönliches Video", Kategorie personliches_video
- **IA08-13:** UUID MP4 ohne EXIF → Pre-Classification "Sourceless Video", Kategorie sourceless_video
- **IA08-14:** WhatsApp Video (-WA im Namen) → Kategorie sourceless_video (Regeltest verifiziert)
- **IA08-15:** KI-Prompt enthält korrekte Pre-Classification für Videos (nicht "Persönliches Foto")
- **IA08-16:** KI gibt "Kameravideo" statt "Kamerafoto" als Source zurück bei Videos (Prompt aktualisiert, Beispiele vorhanden)
- **IA08-17:** Unklar (kein EXIF, KI unsicher) → Status "review", Datei in unknown/review/
- **IA08-18:** Immich Upload → Datei hochgeladen, Quelle gelöscht
- **IA08-19:** Immich: Archivierung per Kategorie-Flag `immich_archive` aus DB (verifiziert: screenshot+sourceless archived=True, personal archived=False)
- **IA08-20:** Immich: NSFW-Bild → gesperrter Ordner (`visibility: locked`), nicht archiviert (locked hat Vorrang)
- **IA08-21:** Immich: NSFW-Lock funktioniert im Upload-Pfad (Inbox → Immich)
- **IA08-22:** Immich: NSFW-Lock funktioniert im Replace-Pfad (Polling → Immich)
- **IA08-23:** Namenskollision → automatischer Counter (_1, _2,...)
- **IA08-24:** Dry-Run → Zielpfad berechnet, nicht verschoben
- **IA08-25:** Leere Quellordner aufgeräumt (wenn folder_tags aktiv)
- **IA08-26:** EXIF-Datum korrekt verwendet (nicht Datei-Modifikationszeit)
- **IA08-27:** ISO 8601 Datumsformate mit Timezone/Mikrosekunden korrekt geparst
- **IA08-28:** DNG nach korrektem Jahresordner sortiert
- **IA08-29:** Video nach korrektem Jahresordner sortiert
- **IA08-30:** `os.path.exists`-Check vor Immich-Upload **entfernt** (war Workaround für Race, die jetzt via atomic claim verhindert wird) — wenn die Quelldatei wirklich fehlt (z.B. User löscht manuell), wird der Fehler aus `upload_asset` direkt durchgereicht
- **IA08-31:** `os.path.exists`-Check vor Library-Move **entfernt** (gleicher Grund) — Fehler aus `safe_move` werden direkt durchgereicht
- **IA08-32:** Schutz vor Half-Copied Files liegt jetzt ausschliesslich beim Filewatcher (`_is_file_stable`, siehe Sektion 4) und beim atomic claim (verhindert dass zwei Pipeline-Instanzen denselben Pfad gleichzeitig anfassen)

### IA-09: Benachrichtigung
- **IA09-01:** Fehler vorhanden → E-Mail gesendet
- **IA09-02:** Kein Fehler → keine E-Mail
- **IA09-03:** Modul `smtp` deaktiviert → IA-09 `status: skipped, reason: module disabled`

### IA-10: Cleanup
- **IA10-01:** Temp JPEG aus IA-04 gelöscht (DNG-Konvertierung + Video-Thumbnails)
- **IA10-02:** Keine temp Dateien → nichts zu tun

### IA-11: SQLite Log
- **IA11-01:** Zusammenfassung korrekt (Typ, Tags, Ort, Ziel)
- **IA11-02:** Log-Eintrag in system_log Tabelle erstellt

## 2. Pipeline-Fehlerbehandlung

- **PE-01:** Nicht-kritischer Step (IA-02–06) fehlgeschlagen → übersprungen, Pipeline läuft weiter
- **PE-02:** Kritischer Step (IA-01, IA-07, IA-08) fehlgeschlagen → Status "error", Finalizer laufen trotzdem
- **PE-03:** Fehler-Datei nach error/ verschoben mit.log Datei (Traceback, Debug-Key, Zeitpunkt)
- **PE-04:** Voller Traceback in error_message, step_result und System-Log
- **PE-05:** Retry: fehlgeschlagener Job kann erneut verarbeitet werden (POST /api/job/{key}/retry)
- **PE-06:** Job Delete (POST /api/job/{key}/delete): eigene Exemplare über fileops in den Papierkorb (30 Tage), Immich-Assets bleiben in Immich, `original_path` wird nie angefasst; die Zeile bleibt mit Status `deleted` (Protokoll behält seinen Job, R-26). Job `queued`/`processing` → abgelehnt (JSON: 409)
- **PE-07:** Duplikat erkannt → Pipeline stoppt nach IA-02, Finalizer laufen
- **PE-08:** Korruptes Video → Warnungen, E-Mail-Benachrichtigung, kein Crash
- **PE-09:** Job in "processing" nach Crash → beim Start wieder eingereiht (`recovery.requeue_interrupted_jobs`), max. 3 Versuche, danach Status "error" (`MAX_RESUME_RETRIES = 3`, retry_count in DB)
- **PE-10:** Retry-Counter wird bei jedem Neustart-Versuch hochgezählt und geloggt
- **PE-11:** **Atomic Claim**: `run_pipeline` weigert sich, einen Job zu verarbeiten, der nicht im Status `queued` ist — verhindert Doppel-Ausführung
- **PE-12:** **Atomic Claim**: 10 parallele `run_pipeline(same_id)`-Aufrufe → 9 brechen mit Log-Eintrag `already claimed by another caller — skipping` ab
- **PE-13:** **Atomic Claim**: `run_pipeline` auf Job mit Status `done`/`processing`/`error` → No-op, keine Status-Änderung
- **PE-14:** **Startup-Resume**: Resume setzt Status auf `queued` bevor `run_pipeline` aufgerufen wird, damit der atomare Claim greift
- **PE-15:** **Retry** (`reset_job_for_retry`): Atomarer Claim `error → processing` (transienter Lock-State während Cleanup), dann `queued` für den Worker
- **PE-16:** **Retry**: 5 parallele `reset_job_for_retry(same_id)`-Aufrufe → exakt 1× True, 4× False (Doppelklick-/Multi-Tab-Schutz)
- **PE-17:** **Retry** parallel zu Worker-`run_pipeline` → genau ein Lauf, kein stale step_result, IA-01 wird tatsächlich frisch ausgeführt

## 3. Web Interface

### Dashboard
- **WEB-01:** Statistiken korrekt (Total, Done, Errors, Queue, Duplicates, Review)
- **WEB-02:** Modul-Status mit Health-Checks (KI, Geocoding, SMTP, Filewatcher, Immich mit Version; gelb bei ungetesteter Hauptversion)
- **WEB-03:** Letzte Verarbeitungen mit Auto-Refresh

### Einstellungen
- **WEB-04:** Module einzeln aktivieren/deaktivieren
- **WEB-05:** KI-Backend URL, Modell, API-Key konfigurierbar
- **WEB-06:** AI System-Prompt editierbar (Default-Fallback)
- **WEB-07:** Geocoding Provider (Nominatim/Photon/Google) + URL
- **WEB-08:** Verarbeitungs-Sets: anlegen, duplizieren, löschen; Bearbeiten im Set-Editor (Popup, `routers/processing_sets.py`, siehe 12g)
- **WEB-09:** Pro Set: Verzeichnisse (Pfad, Label, Aktiv), Ordner-Optionen, Tag-Gruppen, Probelauf, OCR, Schreibmodus, Ziel (Ablage oder Immich), Immich Auto-Tagging — nicht mehr pro Verzeichnis
- **WEB-10:** Immich URL + API-Key und Zugänge (`/settings/immich-accesses`); Auto-Tagging (Poll) pro Set
- **WEB-11:** Ziel-Ablagen (library_categories): Key, Label, Pfad-Template, Immich-Archiv, Position (8 Kategorien verifiziert)
- **WEB-12:** Sorting Rules: Medientyp-Filter (Alle/Bilder/Videos) in UI und Logik (8 Regeln mit media_type verifiziert)
- **WEB-13:** pHash-Schwellwert konfigurierbar
- **WEB-14:** OCR an/aus und Modus (Smart/Alle) pro Set
- **WEB-15:** Filewatcher Schedule (Kontinuierlich/Zeitfenster/Geplant/Manuell)
- **WEB-16:** Sprache (DE/EN) und Theme (Dark/Light)
- **WEB-17:** API-Keys verschlüsselt gespeichert

### Duplikat-Review
- **WEB-18:** Gruppen transitive zusammengeführt (Union-Find)
- **WEB-19:** Dateien nebeneinander mit Thumbnail, EXIF, Keywords
- **WEB-20:** Lightbox: Klick auf Thumbnail öffnet Originalbild als Overlay
- **WEB-21:** Lightbox: RAW/DNG zeigt PreviewImage (ExifTool oder Immich Preview)
- **WEB-22:** Lightbox: ESC oder Klick schliesst Overlay
- **WEB-23:** EXIF-Daten für Immich-Assets via Immich API geholt
- **WEB-24:** "Dieses behalten" Button auf allen Gruppenmitgliedern (nicht nur lokale)
- **WEB-25:** "Dieses behalten" auf ein Duplikat → `prepare_job_for_reprocess`: IA-03 … IA-06 vom Analyse-Spender übernommen (kein neuer KI-Lauf, WEB-48), IA-02 als `skipped` injiziert, IA-07 schreibt neu, IA-08 legt ab. Auf ein Original (`done`/`review`) → Tags, Ordner, Alben, Beschreibung direkt in Immich (`_apply_merge_in_immich`), kein neuer Lauf
- **WEB-26:** "Dieses behalten" bei Immich-Gruppe → Tags + Upload zu Immich (US-5, US-6)
- **WEB-27:** "Dieses behalten" bei lokaler Gruppe → Tags + lokale Ablage
- **WEB-28:** Badge (ORIGINAL/EXAKT) ist klickbarer Link (Immich → öffnet Immich, lokal → Download)
- **WEB-29:** Batch-Clean Quality → exakte + pHash-100% Duplikate, qualitätsbasiert (bester Score bleibt)
- **WEB-30:** Immich-Duplikate: Thumbnail aus Immich, "In Immich ansehen"
- **WEB-31:** Immich-Delete funktioniert korrekt (httpx DELETE mit request body)
- **WEB-32:** Keep/Delete mit JPG+DNG Paar funktioniert korrekt
- **WEB-33b:** ⭐ Beste-Qualität-Badge auf dem Member mit dem höchsten Quality-Score
- **WEB-34b:** ORIGINAL-Badge = ältester Job (niedrigste ID), nicht DB-Status
- **WEB-35b:** Pagination mit Seitenzahlen + Dropdown statt Lazy-Loading
- **WEB-36b:** Buttons: Re-Evaluate Qualität / Batch-Clean (diese Seite) / Batch-Clean Alle; je Gruppe „Alle löschen“ (`/api/duplicates/delete-group`, seit 3.8.3, US-36)
- **WEB-36c:** Kacheln: Dauer und Bildrate bei Videos direkt sichtbar, „Weitere Angaben“ zugeklappt und in der ganzen Gruppe gemeinsam geöffnet, abweichende Werte hervorgehoben, gleiche Zeilen auf gleicher Höhe (`test_dup_page_errors.py` I, US-44)
- **WEB-37b:** Batch-Clean merged Metadaten (GPS, Datum, Keywords, Description) von schlechteren
- **WEB-38b:** Batch-Clean promoted Duplikate: Analyse-Steps kopiert, reprocess + IA-07/08
- **WEB-39b:** "Dieses behalten" merged Metadaten, bevor die Spender in den Papierkorb gehen
- **WEB-40b:** "Dieses behalten" injiziert IA-02=skipped (kein Re-Duplicate)
- **WEB-41b:** pHash vergleicht nur innerhalb Medientyp (Bilder vs Bilder, Videos vs Videos)
- **WEB-42b:** Quality-Score: Format > Dateigrösse(log) > Pixel > Metadaten > Original-Bias
- **WEB-43:** "Dieses behalten" bei Shared-Asset-Gruppe (2 Jobs, gleiche immich_asset_id) → Asset bleibt in Immich erhalten, kein Datenverlust
- **WEB-44:** Batch-Clean bei Shared-Asset-Gruppe → Asset bleibt in Immich erhalten, kein Datenverlust
- **WEB-45:** "Dieses behalten" bei Gruppe mit unterschiedlichen immich_asset_ids → nur Donor-Asset geht in den Immich-Papierkorb, Kept-Asset bleibt
- **WEB-46:** "Dieses behalten" auf Immich-Duplicate (status=duplicate, hat immich_asset_id) → Asset-ID wird an kept Job transferiert
- **WEB-47:** Batch-Clean: Donor-Hashes (file_hash, phash) werden gelöscht → kein falscher Match bei zukünftigen Imports
- **WEB-48:** _resolve_duplicate_group: Analysis-Kopie (IA-03..06) vom Original → kein unnötiger AI-Re-Run

### Review (Manuelle Klassifikation)
- **WEB-33:** Alle Jobs mit Status "review" angezeigt
- **WEB-34:** Thumbnail (lokal oder Immich)
- **WEB-35:** AI-Beschreibung, Tags, Metadaten angezeigt
- **WEB-36:** Dateigrösse angezeigt (Immich API Fallback wenn lokal nicht verfügbar)
- **WEB-37:** Datum angezeigt mit Fallback auf FileModifyDate bzw. job.created_at
- **WEB-38:** Bildabmessungen (Auflösung) angezeigt
- **WEB-39:** Metadatenfelder bedingt (Datum/Kamera nur wenn vorhanden)
- **WEB-40:** Kategorie-Buttons dynamisch aus DB geladen
- **WEB-41:** Löschen-Button entfernt Review-Datei
- **WEB-42:** Lokal: Datei in richtigen Zielordner verschoben (Review → Photo)
- **WEB-43:** Batch: "Alle → Sourceless" funktioniert (beide lokale und Immich-Items)

### Log Viewer
- **WEB-44:** System-Log mit Level-Filter (Info/Warning/Error)
- **WEB-45:** System-Log Detail mit vollem Traceback
- **WEB-46:** Verarbeitungs-Log mit Status-Filter
- **WEB-47:** Verarbeitungs-Log zeigt Dauer an
- **WEB-48:** Suche nach Dateiname und Debug-Key
- **WEB-49:** Pagination funktioniert
- **WEB-50:** Job-Detail: alle Step-Results, Pfade, Timestamps, Hashes
- **WEB-51:** Job-Detail: voller Traceback bei Fehlern
- **WEB-52:** Job-Detail: Immich-Thumbnail bei Immich-Assets
- **WEB-53:** Job-Detail: Lightbox — Klick auf Thumbnail öffnet Originalbild
- **WEB-54:** Job-Detail: Zurück-Button geht zu Verarbeitungs-Log
- **WEB-55:** Job löschen und Retry funktioniert (API-Endpunkte getestet)
- **WEB-56:** Preview-Badge bei Dry-Run-Jobs angezeigt

## 4. Filewatcher-Stabilität

- **FW-01:** Halbkopierte Datei (Kopiervorgang läuft) → wird nicht sofort verarbeitet
- **FW-02:** Nach 2s Wartezeit: Dateigrösse wird erneut geprüft
- **FW-03:** Dateigrösse stabil → Verarbeitung startet
- **FW-04:** Dateigrösse geändert → erneute Wartezeit
- **FW-05:** Leere Datei (0 Bytes) → wird als "unstable" übersprungen (current_size > 0 Check)
- **FW-06:** `_is_file_stable` ist nach Entfernung der IA-07/IA-08-Workarounds der **einzige** Schutz vor Half-Copied Files in der Pipeline — bestätigt durch Filewatcher-Tests, kein Workaround mehr in den Pipeline-Steps nötig
- **FW-07:** Nicht unterstütztes Format (.txt) → wird vom Filewatcher ignoriert
- **FW-08:** Bereits verarbeitete Datei erneut in Inbox → wird erneut verarbeitet, IA-02 erkennt Duplikat (MA-2026-0056/0057)
- **FW-09:** Datei liegt nach Verarbeitung noch in Inbox (Move fehlgeschlagen) → wird erneut verarbeitet
- **FW-10:** Dry-Run-Jobs werden in done_hashes berücksichtigt (Datei bleibt absichtlich in Inbox)
- **FW-11:** Immich-Assets werden in done_hashes berücksichtigt
- **FW-12:** Gelöschtes Ziel → Datei wird erneut verarbeitet (Target-Existenz geprüft)
- **FW-13:** Keine Datei bleibt dauerhaft unbeachtet in der Inbox liegen (ausser Dry-Run)
- **FW-14:** Docker-Logging: Alle Filewatcher-Aktionen in stdout sichtbar
- **FW-15:** Unterordner in Inbox → Dateien werden rekursiv gefunden und verarbeitet

## 5. Immich-Integration

- **IM-01:** Upload: Datei wird hochgeladen, Asset-ID gespeichert
- **IM-02:** Upload: Album aus Ordner-Tags erstellt (Ferien/Spanien → "Ferien Spanien")
- **IM-03:** Upload: Screenshots werden archiviert (`immich_archived: true`)
- **IM-04:** Duplikat-Erkennung über Immich-Assets hinweg
- **IM-05:** Immich nicht erreichbar → Fehler geloggt, Status error, E-Mail gesendet
- **IM-06:** DNG nach Immich hochgeladen (25MB RAW)
- **IM-07:** MP4 nach Immich hochgeladen (304MB Video)
- **IM-08:** JPG nach Immich hochgeladen (mit GPS/Tags)
- **IM-09:** Immich: Alle Tags korrekt zugewiesen (auch bereits existierende Tags, HTTP 400 Handling)
- **IM-10:** Cross-Mode Duplikat: Dateiablage → Immich erkannt
- **IM-11:** Poller überspringt MAs eigene Uploads: Immich 3.x über das Register (`file_copies`/`asset_refs`), eine offene Upload-Absicht und das Upload-Metadatum `mediaassistant` (`inputs/immich.py`); Immich 2.x zusätzlich über `deviceId == "MediaAssistant"` (US-4)
- **IM-12:** Poller: fremde Assets (z. B. Handy-Upload) werden eingereiht und verarbeitet (US-3)
- **IM-13:** Poller + Inbox Race-Condition: Datei wird aus Inbox hochgeladen, Poller läuft gleichzeitig → kein Phantom-Duplikat
- **IM-14:** Shared-Asset Duplikat: Inbox-Job und Poller-Job referenzieren dieselbe immich_asset_id → Keep/Batch-Clean löscht Asset NICHT aus Immich
- **IM-15:** Nach Keep auf Shared-Asset: Asset existiert noch in Immich (API-Verify)

## 6. Dateiformate

- **FMT-01:** JPG/JPEG — Verarbeitung + KI + Tags schreiben
- **FMT-02:** PNG — Verarbeitung + KI + Tags schreiben (test_landscape.png → internet_image/sourceless)
- **FMT-03:** HEIC — Konvertierung + KI + Tags schreiben
- **FMT-04:** WebP — Verarbeitung + KI (test_image.webp → internet_image/sourceless)
- **FMT-05:** GIF — erstes Bild über Pillow als temp JPEG für die KI (`test_ia04_convert.py`)
- **FMT-06:** TIFF — Verarbeitung + KI + Tags schreiben (test_image.tiff → internet_image/sourceless)
- **FMT-07:** DNG — PreviewImage für KI + pHash, Tags schreiben, grosse Dateien (25–97MB)
- **FMT-08:** MP4 — Video erkannt, ffprobe-Metadaten, Thumbnails, KI, Tags schreiben, korrekt sortiert
- **FMT-09:** MOV — Video erkannt, ffprobe, 5 Thumbnails, KI, Tags, korrekt sortiert
- **FMT-10:** Nicht unterstütztes Format (.txt) → vom Filewatcher ignoriert (SUPPORTED_EXTENSIONS Filter)
- **FMT-11:** Weitere Videos (`.mts`, `.m2ts`, `.wmv`, `.webm`, Liste `inputs/common.py` `VIDEO_EXTENSIONS`) — eingelesen, ffprobe, Bilder für die KI, Video-pHash; nicht beschreibbar: Sidecar bzw. Tags über die Immich-API, Datei unverändert (US-41, `test_ffmpeg_input.py` F1)

## 7. Edge Cases

- **EDGE-01:** Leere Datei (0 Bytes) → Filewatcher überspringt als "unstable"
- **EDGE-02:** Sehr grosse Datei (>100 MB) → Verarbeitung funktioniert (97MB DNG, 304MB MP4)
- **EDGE-03:** Dateiname mit Sonderzeichen/Umlauten → korrekt verarbeitet
- **EDGE-04:** Dateiname mit Leerzeichen und Klammern → korrekt verarbeitet (` (2).JPG`)
- **EDGE-05:** Gleichzeitige Verarbeitung mehrerer Dateien → kein Datenverlust (Batch 4+ Dateien)
- **EDGE-06:** Verschlüsselte Config-Werte → korrekt entschlüsselt
- **EDGE-07:** Ungültiges JSON in Config-Wert → kein Crash, Rohwert zurückgegeben (getestet: "not valid json {" → Rohstring)
- **EDGE-08:** Korruptes Video (moov atom fehlt) → Fehler gefangen, E-Mail gesendet, kein Crash
- **EDGE-09:** Sehr kleine Bilder (<16px) → KI-Analyse übersprungen
- **EDGE-10:** Unscharfes Foto → KI erkennt `quality: blurry`, Tag geschrieben
- **EDGE-11:** Namenskollision → Counter _1, _2 angehängt (screenshot_test → screenshot_test_1)
- **EDGE-12:** Dateien in Unterordnern → rekursiv erkannt und verarbeitet
- **EDGE-13:** UUID-Dateiname (WhatsApp-Format) ohne EXIF + keine KI → Status "review"

## 8. Security

- **SEC-01:** Path Traversal: EXIF country `../../etc` → sanitisiert zu `__etc`, bleibt in Bibliothek
- **SEC-02:** Path Traversal: `file_operations.validate_target_path` blockiert `/library/../etc` mit ValueError
- **SEC-03:** Path Traversal: Normaler EXIF-Wert wird durchgelassen
- **SEC-04:** Immich Filename: `../../etc/passwd` → `os.path.basename` → `passwd`
- **SEC-05:** Immich Filename: Leerer Name → Fallback auf `asset_id.jpg`
- **SEC-06:** Dateigrössenlimit: `MAX_FILE_SIZE = 10 GB` korrekt gesetzt
- **SEC-07:** Dateigrössenlimit: Datei > 10 GB wird im Filewatcher übersprungen (nicht testbar ohne 10GB Datei)

## 9. Performance

- **PERF-01:** DB-Indexes: 7/7 Indexes auf jobs + system_logs erstellt
- **PERF-02:** Dashboard: 1 GROUP BY Query statt 6 COUNT Queries
- **PERF-03:** Dashboard JSON-Endpoint Antwortzeit: **7ms** (< 100ms Limit)
- **PERF-04:** Duplikat pHash: Batched Query (BATCH_SIZE=5000, nur leichte Spalten)
- **PERF-05:** safe_move: Datei wird nur 1× gelesen — 100KB Random-Daten Integrität verifiziert
- **PERF-06:** Immich Upload: Streaming von Disk (kein `f.read`)
- **PERF-07:** Log-Rotation: `LOG_RETENTION_DAYS = 90`, stündliche Prüfung
- **PERF-08:** Temp-Cleanup: `shutil.rmtree` bei fehlgeschlagenen Immich-Downloads
- **PERF-09:** Docker: Memory-Limit 2 GB und CPU-Limit 2.0 aktiv (cgroup verifiziert)

## 10. Nicht getestet (erfordern spezifische Infrastruktur)

- **NT-01:** Photon-Provider (erfordert Photon-Server)
- **NT-02:** CR2/NEF/ARW Formate (keine Testdateien vorhanden)
- ~~**NT-03:** Immich Polling~~ — getestet: US-3 (Handy-Upload über die API simuliert), US-4, `test_sets_e2e.py` S-US12
- ~~**NT-04:** Immich Replace~~ — getestet: US-16 (Variante „Datei ersetzen“), `test_fileops_immich.py`
- **NT-05:** Container-Neustart während Verarbeitung (risikobehaftet)
- **NT-06:** HEIC Lightbox (erfordert Browser-Test)
- **NT-07:** ffprobe nicht verfügbar (fest im Container installiert)
- **NT-08:** Video < 1s Thumbnail (Seek-Position > Videolänge, bekanntes Limit)

## 12. Exotische Tests

> Testlauf: ** — 2026-04-02**, Container 0.5 CPU / 512MB RAM (Synology-Simulation)

### Format/Extension-Mismatch

- **EX-01:** JPG mit.png Extension → IA-01 erkennt `file_type=JPEG`, IA-07 überspringt mit "format mismatch" statt Crash
- **EX-02:** PNG mit.jpg Extension → IA-07 überspringt mit "format mismatch"
- **EX-03:** MP4 als.mov umbenannt → Pipeline verarbeitet korrekt (ffprobe erkennt Format)
- **EX-04:** Zufällige Binärdaten als.jpg → IA-01 Fehler "konnte Datei nicht lesen", kein Crash

### Extreme Dateinamen

- **EX-05:** 200+ Zeichen Dateiname → korrekt verarbeitet
- **EX-06:** Emoji im Dateinamen (🏔️_Berge_🌅.jpg) → korrekt verarbeitet, Immich-Upload OK
- **EX-07:** Chinesisch/Japanisch (测试照片_テスト.jpg) → korrekt verarbeitet, Immich-Upload OK
- **EX-08:** Nur Punkte (`...jpg`) → korrekt ignoriert (kein Extension-Match)
- **EX-09:** Leerzeichen-Name (`.jpg`) → korrekt verarbeitet
- **EX-10:** Doppelte Extension (`photo.jpg.jpg`) → korrekt verarbeitet
- **EX-11:** Uppercase Extension (`PHOTO.JPEG`) → `.lower` normalisiert korrekt

### Extreme Bilddimensionen

- **EX-12:** 1x1 Pixel Bild → pHash berechnet, korrekt verarbeitet
- **EX-13:** 10000x100 Panorama → korrekt verarbeitet
- **EX-14:** 16x16 Pixel (an KI-Schwelle) → korrekt verarbeitet
- **EX-15:** 15x15 Pixel (unter KI-Schwelle) → KI übersprungen "Bild zu klein"
- **EX-16:** Solid Black / Solid White → pHash `0000...` / `8000...`, korrekt verarbeitet

### EXIF Edge Cases

- **EX-17:** Zukunftsdatum (2030-01-01) → Datum korrekt gelesen, Sortierung in 2030/
- **EX-18:** Sehr altes Datum (1900-01-01) → korrekt verarbeitet
- **EX-19:** GPS Longitude=0 (Greenwich-Meridian) → Geocoding korrekt "Vereinigtes Königreich / Groß-London"
- **EX-20:** GPS Latitude=0 (Äquator) → gps=true, Geocoding ausgeführt
- **EX-21:** Ungültige GPS (999,999) → "skipped, invalid GPS coordinates" (Validierung in hinzugefügt)
- **EX-22:** GPS Null Island (0,0) → Geocoding wird ausgeführt
- **EX-23:** 10KB EXIF Description → ExifTool verarbeitet ohne Probleme
- **EX-24:** XSS in EXIF Keywords (`<script>alert(1)</script>`) → wird nicht in KI-Tags übernommen

### Synology-spezifisch

- **EX-25:** `@eaDir` Verzeichnis → korrekt ignoriert (`_SKIP_DIRS` in `inputs/common.py`)
- **EX-26:** `.DS_Store` Datei → ignoriert (keine unterstützte Extension)
- **EX-27:** `Thumbs.db` Datei → ignoriert (keine unterstützte Extension)
- **EX-28:** Versteckte Datei (`.hidden_photo.jpg`) → wird verarbeitet (korrekt, versteckte Dateien mit gültiger Extension sind gültige Eingaben)

### Stress / Concurrent

- **EX-29:** 10 Dateien gleichzeitig → alle korrekt verarbeitet, sequentielle Abarbeitung
- **EX-30:** Gleiche Datei 5x mit verschiedenen Namen → 1 done + 4 SHA256-Duplikate
- **EX-31:** Datei vor Filewatcher-Pickup gelöscht → kein Crash, kein Job erstellt
- **EX-32:** 15 Dateien in Queue auf langsamem System → alle verarbeitet, kein OOM
- **EX-33:** Derselbe `job_id` wird nicht von zwei Pipeline-Instanzen gleichzeitig verarbeitet (siehe Sektion 13: Race-Condition-Tests 5–8 in `test_duplicate_fix.py`)

### Grosse Dateien auf langsamem System

- **EX-34:** 97MB DNG → korrekt verarbeitet, Memory ~260MB
- **EX-35:** 273MB MP4 Video → korrekt verarbeitet, Memory unter 260MB
- **EX-36:** 8MB PNG → korrekt verarbeitet

### API Edge Cases

- **EX-37:** Ungültiger Job-Key für Retry → `{"status":"error","message":"Job nicht gefunden"}`
- **EX-38:** Nicht-existenter Job löschen → Redirect ohne Fehlerseite
- **EX-39:** Dashboard mit 0 Jobs → korrekte Antwort, alle Werte 0

### Settings Security

- **EX-40:** Partieller POST ohne `_form_token` → abgelehnt mit "invalid_form" Fehler
- **EX-41:** Vollständiger POST mit `_form_token` → akzeptiert
- **EX-42:** XSS-Payload in Textfeldern → HTML-escaped gespeichert (`&lt;script&gt;`)
- **EX-43:** Module-Checkboxen nur aktualisiert wenn `_form_token` vorhanden

### Bekannte Einschränkungen (Verhalten muss so bleiben)

Dokumentierte Limitations — der Test prüft, dass die Pipeline
genau dieses Verhalten zeigt (nicht crasht, dokumentierte
Fehlermeldung produziert, oder Datei wie spezifiziert ignoriert).

- **LIM-01:** ~~GIF-Konvertierung — `convert` (ImageMagick) nicht im Container~~ — seit 3.0.1 behoben: IA-04 wandelt GIF (erstes Bild) und den HEIC-Ausweichweg über Pillow um (`test_ia04_convert.py`)
- **LIM-02:** Video < 1s — Thumbnail-Extraktion scheitert (Seek-Position > Videolänge)
- **LIM-03:** Leere Ordner — Werden nur aufgeräumt wenn `folder_tags` aktiv ist
- **LIM-04:** SMTP leerer Wert — JSON-encoded leerer String `""` wird nicht als "nicht konfiguriert" erkannt
- **LIM-05:** `...jpg` Dateiname — `os.path.splitext("...jpg")` gibt keine Extension → still ignoriert
- **LIM-06:** Max-Retry — beim Start zählt `recovery.requeue_interrupted_jobs` die Neustarts (`MAX_RESUME_RETRIES = 3`); im laufenden Betrieb gibt der Hänger-Wächter (`worker.recover_stale_jobs`) einen Job nach `STALE_MAX_RETRIES = 3` Zeitüberschreitungen auf
- **LIM-07:** Externe Datei-Race — Wenn ein **externer** Prozess eine Inbox-Datei mid-pipeline löscht/ersetzt (z.B. iCloud re-sync), wird der entsprechende ExifTool/upload_asset/safe_move-Fehler direkt durchgereicht — der atomic claim schützt nur vor *internen* Doppel-Verarbeitungen, nicht vor externen Filesystem-Eingriffen

## 12b. Folder-Tags & Album-Propagation (FTAG)

> Testet die Weitergabe von Inbox-Ordnerstruktur als Album-Name durch
> die Pipeline — insbesondere bei Duplikaten, wo die Datei aus dem Inbox
> verschoben wird und der Pfad nicht mehr verfügbar ist.
>
> **Stand 3.0:** Die Einträge beschreiben den alten Code (`_extract_folder_tags`,
> `_get_folder_album_names`), den `folder_path.py` ersetzt. Die Ordner-Optionen sind pro
> Set, siehe [`docs/IMMICH_ORDNERSTRUKTUR.md`](docs/IMMICH_ORDNERSTRUKTUR.md).

- **FTAG-01:** `_extract_folder_tags` extrahiert Ordner-Parts + kombinierten Tag aus Inbox-Subfolder-Pfad
- **FTAG-02:** `_extract_folder_tags` bei flachem Inbox (keine Subfolder) → leere Liste
- **FTAG-03:** `_extract_folder_tags` bei einzelner Ordner-Ebene → nur Ordnername
- **FTAG-04:** `_handle_duplicate` gibt `list[str]` zurück (folder_tags)
- **FTAG-05:** `_get_folder_album_names` extrahiert Album-Name aus Inbox-Pfad (path-basiert)
- **FTAG-06:** `_get_folder_album_names` fällt auf IA-02 folder_tags zurück wenn Datei in `/reprocess/` liegt
- **FTAG-07:** `_get_folder_album_names` bei flachem Inbox → `None`
- **FTAG-08:** `_build_member` enthält `folder_tags` und `folder_album` Keys
- **FTAG-09:** folder_tags preserved bei "Kein Duplikat" (IA-02 skip mit folder_tags)
- **FTAG-10:** folder_tags preserved bei leerem IA-02 (kein folder_tags Key)
- **FTAG-11:** folder_tags Merge bei "Behalten" — Donor-Tags werden dedupliziert übernommen
- **FTAG-12:** folder_tags Merge — doppelte Einträge (z.B. "Mallorca") werden nicht verdoppelt
- **FTAG-13:** folder_tags Merge — neue Tags aus zweitem Donor hinzugefügt
- **FTAG-14:** folder_tags Merge — Ergebnis zurück in IA-02 persistiert
- **FTAG-15:** ENTFERNT (quality_swap entfernt in v2.30.0)
- **FTAG-16:** Template `_dup_group.html` zeigt folder_album Badge mit CSS-Klasse `.match-folder-album`
- **FTAG-17:** CSS enthält `.match-folder-album` Styling
- **FTAG-18:** `de.json` enthält `folder_album_title` Übersetzung
- **FTAG-19:** `en.json` enthält `folder_album_title` Übersetzung
- **FTAG-20:** E2E Keep: Keywords vom Original-Donor in Kept-Job gemerged (echte Dateien)
- **FTAG-21:** E2E Keep: folder_tags erhalten wenn Kept-Job sie schon hat
- **FTAG-22:** E2E Keep: folder_tags überlebt IA-02 skip overwrite
- **FTAG-23:** E2E Keep: skip overwrite folder_tags Werte korrekt
- **FTAG-24:** E2E Keep: IA-08 `_get_folder_album_names` Album aus IA-02 Fallback (Datei in /reprocess/)
- **FTAG-25:** E2E Keep: Album = korrekt kombinierter Tag ("Ferien Mallorca")
- **FTAG-26:** E2E "Kein Duplikat": folder_tags ins skip_result kopiert
- **FTAG-27:** E2E "Kein Duplikat": `prepare_job_for_reprocess` setzt status=queued
- **FTAG-28:** E2E "Kein Duplikat": IA-02 injected mit folder_tags
- **FTAG-29:** E2E "Kein Duplikat": IA-01 beibehalten (keep_steps)
- **FTAG-30:** E2E "Kein Duplikat": IA-08 Album aus IA-02 Fallback
- **FTAG-31:** E2E `_build_member`: folder_tags Key existiert in Member-Dict
- **FTAG-32:** E2E `_build_member`: folder_album Key existiert in Member-Dict
- **FTAG-33:** E2E `_build_member`: folder_album ist String (auch wenn leer)

### v2.29.5 Daten-Merge bei Duplikat-Auflösung (FTAG-34+)

> **Stand 3.0:** Die Auflösung beansprucht alle Mitglieder (`resolving`), prüft das behaltene
> Exemplar und legt erst dann die Exemplare der Spender über fileops in den Papierkorb (Set bzw.
> Immich); die Spender bleiben als Zeile mit Status `deleted`. Ordner werden als rohe Pfade
> zusammengeführt (IA-02 `donor_folder_paths`), Tags und Alben daraus bestimmt das Set des
> behaltenen Jobs (siehe [`docs/IMMICH_ORDNERSTRUKTUR.md`](docs/IMMICH_ORDNERSTRUKTUR.md)).

- **FTAG-34:** Keep this (already done): Donor-Alben via `get_asset_albums()` abgefragt, bevor der Donor in den Papierkorb geht
- **FTAG-35:** Keep this (already done): Donor-Alben via `add_asset_to_albums()` auf Kept-Asset zugewiesen
- **FTAG-36:** Keep this (already done): neue Tags via `tag_asset()` auf Kept-Asset geschrieben
- **FTAG-37:** Keep this (already done): Description via `update_asset_description()` übernommen (wenn Kept leer)
- **FTAG-38:** Keep this (reprocess): `own_album` in IA-02 gespeichert (vor Merge)
- **FTAG-39:** Keep this (reprocess): `donor_albums` in IA-02 gespeichert
- **FTAG-40:** Keep this (reprocess): `_get_folder_album_names` gibt own_album + donor_albums zurück
- **FTAG-41:** Keep this (reprocess): own_album überlebt `prepare_job_for_reprocess`
- **FTAG-42:** Donor ohne Immich-Asset: Album aus `folder_tags[-1]` abgeleitet
- **FTAG-43:** Donor ohne Immich + ohne folder_tags: Album aus IA-08 `immich_albums_added`
- **FTAG-44:** Donor ohne Immich + ohne folder_tags + ohne IA-08: Album aus Inbox-Pfad extrahiert
- **FTAG-45:** Album-Namen fliessen in `keywords_written` (IA-07)
- **FTAG-46:** Album-Wörter fliessen einzeln in `kept_folder_tags` (z.B. "Eis" + "Kalt" aus "Eis Kalt")
- **FTAG-47:** Batch-Clean Quality: gleiche Merge-Logik wie Keep this
- **FTAG-48:** Batch-Clean Quality (already done): Tags + Alben + Description direkt via API
- **FTAG-49:** Mehrere Donors: Alben aller Donors gesammelt (dedupliziert)
- **FTAG-50:** Mehrere Donors: Keywords aller Donors gemerged (Union)

## 12c. v2.29 Stress & Edge-Cases (STRESS)

> Stress-Tests und Edge-Cases die reguläre Tests nicht abdecken.
> Test-Skript: `backend/test_v29_stress.py`.

- **STRESS-01:** resolve_filename_conflict: nicht-existierend → original
- **STRESS-02:** resolve_filename_conflict: existierend → _1
- **STRESS-03:** resolve_filename_conflict: _1 belegt → _2
- **STRESS-04:** resolve_filename_conflict: separator '+' → +1
- **STRESS-05:** resolve_filename_conflict: ohne Extension
- **STRESS-06:** safe_remove: None → False
- **STRESS-07:** safe_remove: leer → False
- **STRESS-08:** safe_remove: nicht-existent → False
- **STRESS-09:** safe_remove: existierend → True
- **STRESS-10:** safe_remove: nochmal → False (weg)
- **STRESS-11:** sha256: gleiche Datei → gleicher Hash
- **STRESS-12:** sha256: andere Datei → anderer Hash
- **STRESS-13:** Thumbnail-Generierung JPEG nach Refactoring
- **STRESS-14:** resolve_filepath: original_path existiert
- **STRESS-15:** resolve_filepath: target_path bevorzugt
- **STRESS-16:** resolve_filepath: nicht-existent → original_path
- **STRESS-17:** Web-Endpoint /version erreichbar
- **STRESS-18:** Web-Endpoint /api/health erreichbar
- **STRESS-19:** Web-Endpoint /login erreichbar
- **STRESS-20:** Folder-Tags: Umlaute (Höhlen, Übersee)
- **STRESS-21:** Folder-Tags: Leerzeichen im Ordnernamen
- **STRESS-22:** Folder-Tags: Emoji
- **STRESS-23:** 5 Dateien parallel: alle verarbeitet
- **STRESS-24:** 5 Dateien parallel: kein Error
- **STRESS-25:** Keep ohne Datei: prepare → False
- **STRESS-26:** Keep ohne Datei: Status nicht queued
- **STRESS-27:** Immich check_connection
- **STRESS-28:** Immich get_asset_albums ungültige ID → leer
- **STRESS-29:** Immich asset_exists ungültige ID → False
- **STRESS-30:** sanitize_path_component: path traversal
- **STRESS-31:** sanitize_path_component: slashes
- **STRESS-32:** sanitize_path_component: leer → unknown
- **STRESS-33:** sanitize_path_component: normal
- **STRESS-34:** validate_target_path: path escape → ValueError
- **STRESS-35:** parse_date: EXIF-Format
- **STRESS-36:** parse_date: ISO-Format
- **STRESS-37:** parse_date: mit Timezone
- **STRESS-38:** parse_date: mit Z
- **STRESS-39:** parse_date: mit Subsekunden
- **STRESS-40:** parse_date: leer → None
- **STRESS-41:** parse_date: Müll → None

## 12d. Datei-Verlust-Prävention (NFL)

> **Kritisch:** Keine Datei darf durch eine User-Interaktion verloren gehen.
> Jeder Test verifiziert nach der Aktion dass die Datei entweder lokal
> oder in Immich existiert.
> Test-Skript: `backend/test_no_file_loss.py`.

- **NFL-D1a:** Keep this → Kept-Datei reachable nach prepare (disk)
- **NFL-D1b:** Keep this → Kept-Datei reachable nach Pipeline (Immich)
- **NFL-D1c:** Keep this → Original-Datei unberührt
- **NFL-D3a:** Not-a-duplicate → prepare ok
- **NFL-D3b:** Not-a-duplicate → Datei reachable nach prepare (disk)
- **NFL-D3c:** Not-a-duplicate → Datei reachable nach Pipeline (Immich)
- **NFL-A1a:** Retry error job → reset ok
- **NFL-A1b:** Retry error job → Datei reachable nach Reset
- **NFL-A2a:** Retry ohne Datei → Status nicht queued
- **NFL-A2b:** Retry ohne Datei → Error-Message vorhanden
- **NFL-P1a:** Pipeline mit beliebiger Datei → Datei reachable
- **NFL-P1b:** Pipeline → Status done/review/duplicate (nicht error)
- **NFL-P3a:** 10 Dateien parallel → alle verarbeitet
- **NFL-P3b:** 10 Dateien parallel → KEINE Datei verloren
- **NFL-P4a:** Datei verschwindet → Status = error
- **NFL-P4b:** Datei verschwindet → Error-Message vorhanden
- **NFL-I1a:** Immich-Upload → Asset existiert / Datei reachable
- **NFL-I2a:** Retry mit Datei nur in Immich → Asset existiert vor Retry
- **NFL-I2b:** Retry mit Datei nur in Immich → Datei reachable nach Retry
- **NFL-I2c:** Retry mit Datei nur in Immich → Immich-Asset noch da

## 12e. Werkzeuge — Tag-Pflege (TOOL)

> **Kritisch:** Kein Bild darf ein Schlagwort verlieren, das es behalten
> soll, und keine Änderung darf ohne bestätigte Vorschau passieren.
> Getestet gegen eine echte Immich-Instanz und echte XMP-Dateien —
> Zählungen und Blätterlogik lassen sich mit Attrappen nicht prüfen.

Die Werkzeuge im Register „Werkzeuge“ (`/tools`) und ihre Tests:

| Werkzeug | Code | Test |
|---|---|---|
| Tag-Aufräumen (Löschen nach Muster) | `routers/tools.py` `/tools/tags/*` | **kein automatisiertes Skript** — Handarbeit (TOOL-S/R/C/P unten, Issue #44) |
| Schreibweisen zusammenführen | `routers/tools.py` `/tools/merge/*`, `tag_spelling.py` | `test_tag_merge.py` K (Schlüssel, Reparatur-Regeln), S (Vorschau, Umlaut-Fälle durch die KI, Reparatur, Übersetzung), A (Ausführen, gemerkte Ausnahmen), R (Routen ohne Vorschau), L (Sprache der Inhalte), P (flache Ortsnamen in den Ortsbaum, pro Bild nach dem Ort im Job), D (schon gelöschtes Tag, verspätete Antwort); US-33, US-35, US-46 |
| Falsche Orte korrigieren | `routers/tools.py` `/tools/places/*`, `place_tags.py` | `test_place_tags.py` K (Regeln), V (Vorschau), A (Korrigieren), X (Abbruch, verspätete Antwort, Ablehnungen); US-46 |
| Leere Tags löschen | `routers/tools.py` `/tools/empty/*`, `tag_groups_migration.empty_tags` | `test_tag_merge.py` E |
| Tags in Gruppen umstellen | `routers/tools.py` `/tools/groups/*`, `tag_groups_migration.py` | `test_tag_groups.py` m, US-22 |
| Papierkorb (Wiederherstellen) | `routers/history.py` `/tools/papierkorb` | `test_history_view.py` |
| Bestandsprüfung | `routers/history.py` `/tools/bestand` | `test_history_view.py` |
| Alte Ablage aufräumen | `routers/archive.py` `/tools/ablage`, `archive_check.py`, `archive_known.py` | `test_archive.py` P C D G F X T, US-43, US-49 |

**Löschen nach Muster**

- **TOOL-S1:** Suche liefert Trefferzahl, Schlagwortliste und Beispiel-Dateien
- **TOOL-S2:** Immich-Hälfte zählt je Tag die **echte** Bildzahl (nicht die Seitengrösse)
- **TOOL-S3:** Vorschau zeigt Kaskaden-Kollateral (Kind-Tags von `parentId`)
- **TOOL-R1:** Entfernen ohne vorherige Vorschau → HTTP 409
- **TOOL-R2:** Muster nach der Vorschau geändert → HTTP 409
- **TOOL-R3:** Schalter nach der Vorschau geändert → HTTP 409
- **TOOL-R4:** Sidecars: Schlagwort ist nach dem Lauf aus der XMP verschwunden
- **TOOL-R5:** Sidecars: übrige Schlagwörter der Datei unverändert
- **TOOL-R6:** Immich: Tag mit >1000 Zuordnungen wird **vollständig** geleert
- **TOOL-R7:** Per-Asset-Modus entfernt die Zuordnung, Tag bleibt bestehen
- **TOOL-R8:** Per-Asset + „Tag danach löschen" entfernt auch das leere Tag
- **TOOL-C1:** Abbrechen während des Laufs stoppt die nächste Schleife
- **TOOL-C2:** Abgebrochener Lauf meldet `cancelled` und Teilzahlen
- **TOOL-P1:** Seite verlassen und zurückkehren → laufender Auftrag wird weiter angezeigt
- **TOOL-P2:** Nach Abschluss zeigt die Seite das Ergebnis des letzten Laufs

**Schreibweisen zusammenführen**

- **TOOL-M1:** `Strand|strand|STRAND` bilden eine Gruppe
- **TOOL-M2:** `Zürich|Zurich|Zuerich` bilden eine Gruppe (beide Normalformen)
- **TOOL-M3:** `Europapark|Europa Park|Europa-Park` bilden eine Gruppe
- **TOOL-M4:** `Haus`/`Maus` und `Hund`/`Hunde` bleiben **getrennt**
- **TOOL-M5:** Griechische und arabische Namen fallen nicht zusammen
- **TOOL-M6:** Gewinner = meiste Bilder + Dateien; bei Gleichstand der längere Name
- **TOOL-M7:** Nach dem Lauf trägt der Gewinner die **Vereinigung** aller Bilder
- **TOOL-M8:** Verlierer-Tags sind danach in Immich weg
- **TOOL-M9:** Sidecars: Verlierer-Schreibweise ist durch die Gewinner-Schreibweise ersetzt
- **TOOL-M10:** Datei, die schon beide Schreibweisen trug, hat danach **genau eine** (keine Dublette)
- **TOOL-M11:** Ausführen ohne Vorschau → HTTP 409
- **TOOL-M12:** Schalter nach der Vorschau geändert → HTTP 409

**Kaputte Umlaute**

- **TOOL-D1:** `?berschwemmungen` wird `Überschwemmungen` zugeordnet
- **TOOL-D2:** `K?se` wird `Käse` zugeordnet
- **TOOL-D3:** Kaputte Schreibweise gewinnt nie, auch mit mehr Bildern
- **TOOL-D4:** `M?ller` bei `Müller` **und** `Moller` → Entscheidung nach Grösse, nicht Alphabet
- **TOOL-D5:** Kaputter Name verbindet nie zwei gesunde Namen miteinander
- **TOOL-D6:** `?????` (mehr als zwei kaputte Stellen) bleibt unangetastet
- **TOOL-D7:** Kaputter Name ohne Partner bleibt unangetastet

## 12f. Diagnose-API (DIAG)

> Nur lesend. Kein Aufruf darf etwas verändern, kein Geheimnis austreten.

- **DIAG-A1:** Ohne Token → HTTP 404 (nicht 401 — der Endpunkt verrät sich nicht)
- **DIAG-A2:** Mit falschem Token → HTTP 404
- **DIAG-A3:** Mit ausgeschaltetem Token → HTTP 404
- **DIAG-A4:** Mit gültigem Token → HTTP 200 und vollständiger Report
- **DIAG-A5:** Mehrere Token gleichzeitig gültig
- **DIAG-S1:** Kein Geheimnis im Report — nur `set` / `unset` / `undecryptable`
- **DIAG-S2:** Kein Aufruf schreibt Logs oder Cache (`record=False`)
- **DIAG-R1:** `?logs=N` begrenzt die Zeilenzahl, Obergrenze greift
- **DIAG-R2:** `?level=ERROR` filtert nach Stufe
- **DIAG-R3:** `?job=MA-…` liefert die Historie eines Jobs
- **DIAG-R4:** Report enthält Version, Pipeline-Zustand, Modul-Zustände, Einstellungen, Job-Zahlen, Immich- und KI-Probe (mit `ai.set_aside`: von der Ausfallsicherung beiseitegestellte Backends), Inboxen, `maintenance` (laufende bzw. letzte Wartung oder Werkzeug), `archive` (Zusammenfassung „Alte Ablage“), `process` (CPU, Speicher, Threads, Anfragen der letzten Minuten)
- **DIAG-R5:** `?task=<name>` liefert die gespeicherten Ergebnisse einer Wartung bzw. eines Werkzeugs (auch `?task=archive`); `?status=<status>&since=<ISO-Datum>` die Jobs eines Status seit einem Datum (`test_maintenance_results.py`)
- **DIAG-R6:** `?profile=<Sekunden>` (höchstens 30) misst CPU pro Thread, Stacks und SQL-Anweisungen; nur eine Messung gleichzeitig (`test_idle_load.py` D)
- **DIAG-R7:** Kein Aufruf startet Prüfen oder Löschen der alten Ablage; deren Routen sind mit dem Token allein nicht erreichbar (`test_archive.py` G)

## 12g. Verarbeitungs-Sets (SET)

> Umbau, ausgeliefert mit v3.0.0. Migration: `backend/test_sets_migration.py`.
> End-to-End: `backend/test_sets_e2e.py`. API/Oberfläche: Einstellungen.

**Migration**

- **SET-M1:** Neuinstallation → genau ein Set „Standard" mit Standard-Kategorien und -Regeln, `INBOX_PATH` gehört dazu
- **SET-M2:** Live-DB-Kopie → ein Set, Zeitplan/Basis-Pfad/OCR/Poll-Cursor übernommen, kein Job ohne Set
- **SET-M3:** Mehrere Verzeichnisse mit unterschiedlichen Schaltern → ein Set je Gruppe, Jobs im Set ihres Verzeichnisses
- **SET-M4:** Benannter Immich-Zugang mit Poll → eigenes Set, seine Jobs dort
- **SET-M5:** Erstes Verzeichnis im Probelauf + Poll → Poll bekommt eigenes Set (Poll-Jobs liefen nie als Probelauf)
- **SET-M6:** Ordner-Tags = Verzeichnis-Schalter **und** altes Modul; OCR = altes Modul
- **SET-M7:** Schreibmodus und Google-JSON aus der alten Config — bei frischer Migration **und** bei schon migrierter DB (Spalten nachträglich)
- **SET-M8:** Zweiter Start ändert nichts
- **SET-M9:** Kategorie-Tabelle hat danach UNIQUE(set_id, key), nicht mehr UNIQUE(key)

**Verarbeitung**

- **SET-P1:** Zwei Sets, gleiche Datei-Art, unterschiedliche Regeln → jede Datei nach den Regeln ihres Sets
- **SET-P2:** Fehler- und Duplikat-Ordner unter dem Basis-Pfad des Sets
- **SET-P3:** OCR aus im Set → IA-06 übersprungen; Schreibmodus/Google-JSON des Sets wirken in IA-07/IA-01
- **SET-P4:** Inbox-Scan reiht mit den Einstellungen des Sets ein, nicht doppelt beim nächsten Scan
- **SET-P5:** Immich-Poll reiht ein (`immich-pending:`), lädt nicht herunter; Worker lädt beim Start
- **SET-P6:** Gleicher Inhalt für denselben Zugang → `skipped`
- **SET-P7:** Neustart während eines Immich-Jobs → neu eingereiht, Original erneut geladen
- **SET-P8:** Retry-Knopf und Duplikat-Review reihen nur ein; nur der Worker startet die Pipeline

**Oberfläche / API**

- **SET-U1:** Einstellungsseite rendert Set-Liste, Zugangs-Liste, Token-Liste, Popups, Schnellmenü
- **SET-U2:** Unverändert speichern ändert nichts
- **SET-U3:** Regel auf fehlende Kategorie / ungültiges Muster / Verzeichnis eines anderen Sets → abgelehnt, nichts geändert
- **SET-U4:** Neues Set (Standardvorgaben oder Kopie), Duplizieren (ohne Verzeichnisse), Löschen (nicht das letzte, nicht mit Warteschlange)
- **SET-U5:** Immich-Zugang global/benannt anlegen; Löschen gesperrt, solange ein Set ihn nutzt
- **SET-U6:** Schnellmenü schaltet Sprache und Theme ohne Speichern; „Alles speichern" überschreibt sie nicht
- **SET-U7:** Einrichtungs-Assistent nach der Einrichtung gesperrt (alle POST-Schritte)

## 13. Race-Condition-Tests

> Code-Pfad-Tests gegen die `run_pipeline`/Retry-Race-
> Conditions. Ausführung siehe `TESTRESULTS.md`. Test-Skript:
> `backend/test_duplicate_fix.py`.

### Tests

#### RACE-01: `_handle_duplicate` Cleanup-Fehler abgefangen (Fix #38)
| Assertion |
| --- |
| `_handle_duplicate` wirft keine Exception bei Cleanup-Fehler |
| `job.status == "duplicate"` (auch nach Cleanup-Fehler) |
| `job.target_path` korrekt gesetzt |
| Original-Datei in `error/duplicates/` verschoben |

#### RACE-02: Pipeline-Fallback erkennt `job.status == "duplicate"` (Fix #38)
| Assertion |
| --- |
| `job.status == "duplicate"` |
| `job.status != "error"` |
| IA-02 result enthält `note: detected but cleanup failed` |
| IA-08 wurde NICHT ausgeführt (Pipeline brach korrekt nach IA-02 ab) |

#### RACE-03: Normaler Duplikat-Flow ohne Fehler
| Assertion |
| --- |
| `job.status == "duplicate"` |
| `IA-02.match_type == "exact"` |
| IA-08 wurde NICHT ausgeführt |
| Datei aus Original-Ort verschoben |

#### RACE-04: Nicht-Duplikat läuft normal weiter bis IA-08
| Assertion |
| --- |
| `job.status != "duplicate"` |
| `IA-02.status != "duplicate"` |
| Pipeline lief über IA-02 hinaus weiter (IA-03+) |

#### RACE-05: Atomic claim blockiert 10 parallele `run_pipeline`-Aufrufe
**Setup:** Job in `queued` Status, dann `asyncio.gather(*[run_pipeline(jid) for _ in range(10)])`.

| Assertion | Erwartet |
| --- | --- |
| 9/10 Aufrufer blockiert mit `already claimed`-Log | 9 |
| `step_result` enthält IA-01 (genau eine Ausführung) | True |
| `system_logs`-Einträge `Error at IA-01` für diesen Job | 1 |

**Beweis ohne den Fix:** vor dem Fix wären die step_results von 10 parallelen Runs überlagert worden, mehrere Tag-Counts in `system_logs` aufgetreten, und das `error_message`-Feld hätte einen Traceback aus einem RUN, während `step_result` Daten aus einem anderen RUN enthielt.

#### RACE-06: `run_pipeline` auf nicht-queued Job ist No-op
**Setup:** Job in Status `done`, dann `await run_pipeline(jid)`.

| Assertion | Erwartet |
| --- | --- |
| Status unverändert (`done`) | done |
| Kein step_result hinzugefügt | leer |

**Bedeutung:** Jobs, die bereits abgeschlossen sind, werden niemals versehentlich neu verarbeitet — auch nicht durch falsche API-Calls oder Race-bedingte Doppel-Aufrufe.

#### RACE-07: Retry parallel zu 5× `run_pipeline`
**Setup:** Job in `error`, dann `asyncio.gather(reset_job_for_retry(jid), run_pipeline(jid)*5)`; steht der Job danach noch auf `queued`, folgt ein `run_pipeline` wie vom Worker. (Bis 3.11.2 über `retry_job`, das Reset und Lauf verband; ausserhalb der Tests rief es niemand mehr auf, es ist entfernt.)

| Assertion | Erwartet |
| --- | --- |
| Retry angenommen | True |
| keine Ausnahme in den parallelen Aufrufen | — |
| IA-01 wurde frisch ausgeführt (kein stale `reason: stale`) | reason enthält "ExifTool" |
| genau ein Lauf (1 Fehler in IA-01, ≤ 1 „processed“, ≤ 1 Verschieben nach `reprocess/`) | ✓ |

**Beweis für den Fix-Wert:** Vor v2.28.3 konnte ein Worker zwischen den zwei Commits des Retry reinrutschen, der mit dem alten `step_result` (`{IA-01: {status: error, reason: stale}}`) gestartet ist und IA-01 übersprungen hat.

#### RACE-08: 5 parallele Retries (Doppelklick-Schutz)
**Setup:** Job in `error`, dann `asyncio.gather(*[reset_job_for_retry(jid) for _ in range(5)])`.

| Assertion | Erwartet |
| --- | --- |
| Retry angenommen genau 1× | 1 |
| Retry abgelehnt 4× | 4 |

**Bedeutung:** Schutz gegen Doppelklick im UI, mehrere Browser-Tabs, oder API-Spam. Nur der erste Aufrufer flippt den Status atomar von `error` zu `processing`.

#### RACE-09: Retry darf nicht zirkulär als Duplikat enden (v2.28.43)
**Setup:** Job A (done, file_hash=X), Job B (duplicate von A, file_hash=X). Nuclear-Retry von A → IA-02 sucht nach file_hash=X.

| Assertion | Erwartet |
| --- | --- |
| IA-02 returned `status != "duplicate"` | `ok` oder `skipped` |
| job_a.status bleibt `processing` (wird nicht auf `duplicate` geflippt) | `processing` |

**Beweis:** Vor v2.28.43 hat IA-02 `duplicate`-Status-Jobs als Match akzeptiert → A wurde als Duplikat seines eigenen Duplikats B markiert (Live: MA-2026-28103).

#### RACE-10: ENTFERNT (quality_swap entfernt in v2.30.0)

IA-02 macht keinen quality_swap mehr. Duplikate werden immer in den
Duplikat-Ordner verschoben. Die Qualitäts-Auswahl passiert im UI
(Badge) und beim Batch-Clean (automatische Auswahl der besten Datei).

## 14. Test-Matrix — Vollständige Coverage-Karte

> Coverage-Karte aller Code-Pfade, die einen Job in die Warteschlange
> bringen oder `prepare_job_for_reprocess` auslösen — von der ersten
> Erkennung einer neuen Datei (Inbox-Scan, Immich-Poller) bis zum
> manuellen Retry, Neu ausführen und Duplikat-Review. Pro Szenario:
> Eingangs-Bedingungen, erwartetes Verhalten, automatisierter Test (oder
> explizit markierte Lücke).
>
> Diese Matrix ist eine **strukturelle Ergänzung** zu den älteren
> Sektionen 1–13: wo die Sektionen 1–12 die Tests **per Pipeline-Step**
> auflisten, kartografiert Sektion 14 die Tests **per Code-Pfad** durch
> die Pipeline-Entry-Points. Beide Sichten sind komplementär. Die
> E2E-User-Stories (Abschnitt 15) gehen quer durch alle Entry-Points.
>
> **Test-Skripte** (vollständige Liste unter „Wie ausführen“):
> - [`backend/test_e2e_user_stories.py`](backend/test_e2e_user_stories.py)
> — E2E-User-Stories, Release-Gate (`US-…`)
> - [`backend/test_retry_file_lifecycle.py`](backend/test_retry_file_lifecycle.py)
> — Retry/Reprocess-Lifecycle gegen echtes Immich (sidecar+direct,
> immich+file-storage, error+warning, missing-file)
> - [`backend/test_duplicate_fix.py`](backend/test_duplicate_fix.py)
> — Duplikat-Fix #38 + Race-Conditions für `run_pipeline`/`reset_job_for_retry`
> - [`backend/test_immich_dedup.py`](backend/test_immich_dedup.py)
> — Duplikat-Auflösung gegen echtes Immich (D6 … D14)
> - [`backend/test_sets_e2e.py`](backend/test_sets_e2e.py)
> — Verarbeitungs-Sets (Checks `S-…`)
> - [`backend/test_testplan_final.py`](backend/test_testplan_final.py)
> — TESTPLAN.md Sektion 1-12 (Formate, Web, Filewatcher, Security,
> Performance, Edge Cases, Stress)

### Achsen

| Achse | Werte | Bedeutung |
|---|---|---|
| **Entry-Point** | Inbox-Scan / Immich-Poller / Startup-Resume / Retry / Retry-All / CSV-Retry / Duplikat „Behalten“ bzw. Batch-Clean / „Kein Duplikat“ / Neu ausführen / `move_file=False` | wer den Job einreiht bzw. `prepare_job_for_reprocess` auslöst (Tabelle unten) |
| **Storage** | Immich / File-Storage | Ziel des Sets (`ProcessingSet.target_mode`, im Job `use_immich`) → IA-08-Branch |
| **Write-Mode** | direct / sidecar | `ProcessingSet.metadata_write_mode` → EXIF-in-Datei vs `.xmp`-Sidecar |
| **Source** | Inbox / Immich-Poller | `source_label`, prägt `original_path`-Prefix (`immich-pending:<id>` bis zum Download) |
| **File-Type** | image (JPG/PNG/HEIC/GIF/WebP/RAW) / video (MP4/MOV/MKV/MTS/…) | beeinflusst IA-04 (Convert/Frame-Extract), IA-06 (OCR), IA-07 (beschreibbar oder Sidecar/API), IA-08 (Kategorie photo vs video) |
| **EXIF-Status** | mit EXIF / ohne EXIF / korrupt | beeinflusst IA-01-Erfolg, IA-08-Default-Kategorie |
| **GPS-Status** | mit GPS / ohne GPS | beeinflusst IA-03-Geocoding, Album-Tags, Pfad-Templates |
| **Pre-Retry-Status** (nur Retry-Pfad) | done+Warnungen / error / duplicate | aus welchem Job-Zustand kommt der Retry |
| **Pre-Retry-File-Location** (nur Retry-Pfad) | inbox / library / library/error / library/duplicates / `/tmp/ma_immich_*` / nowhere | wo liegt die Datei beim Retry-Klick |
| **immich_asset_id gesetzt** | yes / no | beeinflusst IA-08-Branch (Asset aktualisieren bzw. ersetzen vs. hochladen) und IA-10-Cleanup |
| **Sorting Rule** | match / kein match / "skip"-Rule | IA-08 entscheidet Kategorie statisch vor KI-Override; „skip“ schon nach IA-01 (`executor._early_skip`) |
| **dry_run** | on / off | Probelauf des Sets: IA-08 macht Move/Upload oder nur Report |
| **Module aktiviert** | global: ki_analyse, ki_analyse_2, geocoding, duplikat_erkennung, smtp, filewatcher, immich; pro Set: OCR, Ordner-Optionen, Tag-Gruppen | überspringt einzelne Steps |

### Entry-Points im Code

Alle Entry-Points setzen den Job nur auf `queued`. Die Pipeline startet
ausschliesslich der Worker (`worker.pipeline_worker` → `_run_job` →
`run_pipeline`); er lädt das Original eines Immich-Jobs erst beim Start
(`worker.fetch_immich_source`). Der Taktgeber `filewatcher.start_filewatcher`
ruft die Eingänge der aktiven Sets auf und verarbeitet selbst nichts.

| # | Entry | Code | Auslöser |
|---|---|---|---|
| 1 | Inbox-Scan | `inputs/inbox.py` `scan_set` → `inputs/common.py` `create_job_safe` | neue Datei in einem Verzeichnis eines aktiven Sets (Zeitplan des Sets) |
| 2 | Immich-Poller (Auto-Tagging) | `inputs/immich.py` `poll_set` → `create_job_safe` mit `original_path = immich-pending:<id>`, kein Download | neues Asset in Immich; Set mit `immich_input` und `immich_poll` an, Modul `immich` an |
| 3 | Startup-Resume | `recovery.requeue_interrupted_jobs` (`processing` → `queued`, max. `MAX_RESUME_RETRIES = 3`); davor `recovery.reconcile_file_operations` | Start der App: Jobs in `status='processing'` vom Vorlauf |
| 4 | Retry pro Job | `POST /api/job/{key}/retry` (`retry_job_endpoint`) → `pipeline.reset_job_for_retry` (atomar `error → processing → queued`) | Knopf „Retry“ pro Job |
| 5 | Retry-All | `POST /api/jobs/retry-all-errors` / `retry-all-warnings` → `reset_job_for_retry` je Job, nacheinander im Hintergrund (`_bulk_reset_errors_in_background`) | Knöpfe „Alle Fehler retry“ / „Alle Warnungen retry“ (Verarbeitungs-Log) |
| 6 | CSV-Retry | `inputs/csv_retry.py` `scan_csv_retry` → `reset_job_for_retry` je eindeutigem Treffer | CSV mit `filename`-Spalte in `/app/data/csv-retry/` |
| 7 | Duplikat „Behalten“ / Batch-Clean | `POST /api/duplicates/keep` (`keep_file`), `POST /api/duplicates/batch-clean-quality` → `_resolve_duplicate_group` → `prepare_job_for_reprocess` für ein behaltenes Duplikat | Duplikat-Seite |
| 8 | „Kein Duplikat“ | `POST /api/duplicates/not-duplicate` (`not_duplicate`) → `_take_out_of_group` → `prepare_job_for_reprocess` | Duplikat-Seite |
| 9 | Neu ausführen | `POST /api/reruns` → `reruns.create`; `reruns.feeder` → `pipeline/rerun.py` `prepare` (atomar `done\|review → processing → queued`, höchstens die Hälfte der Job-Plätze) | Job-Seite bzw. Auswahl in der Job-Liste |
| 10 | Wartung „hängende behaltene Duplikate“ | `POST /api/jobs/cleanup-stuck-duplicate-winners` → `prepare_job_for_reprocess` (nur mit geprüfter lokaler Kopie) | Wartung |
| 11 | `move_file=False`-Variante | `prepare_job_for_reprocess(..., move_file=False)` | derzeit **keine Aufrufer** im Code (für tag_cleanup vorgesehen, issue #42) |

Kein Pipeline-Lauf, aber Teil der Duplikat-Seite: `POST /api/duplicates/delete-all`
(`delete_duplicate`, ein einzelnes Duplikat, nur API) und
`POST /api/duplicates/delete-group` (`delete_group`, Knopf „Alle löschen“) —
Exemplare in den Papierkorb, Jobs auf `deleted` (US-36, `test_immich_dedup.py` D14).

### Test-Matrix: Normal Pipeline Flows (Entry 1+2+3)

Erste Verarbeitung einer neuen Datei. Status startet `queued`, der Worker startet die Pipeline: IA-01 … IA-11 nach den Abhängigkeiten in `pipeline/registry.py`, IA-03 als Seiten-Task neben IA-04 (`pipeline.parallel_modules`, Standard an). **Glücklicher Pfad und alle Verzweigungen**.

#### N1-Serie: Inbox → Immich

Die häufigste Live-Konstellation. Der Inbox-Scan reiht die Datei ein (Set
mit Ziel Immich), der Worker startet die Pipeline, IA-08 lädt nach Immich
hoch und legt die Inbox-Kopie in den Papierkorb des Sets.

| # | File-Type | EXIF | GPS | Write-Mode | Erwartet | Test-Status |
|---|---|---|---|---|---|---|
| N1.1 | JPG (Kamera, voll) | ✓ | ✓ | direct | done, target=`immich:`, alle Tags+Geo geschrieben | ✅ US-1, `test_testplan_final.py` Sektion 1+6 |
| N1.2 | HEIC (iPhone) | ✓ | ✓ | direct | wie N1.1, plus IA-04 HEIC→JPG-Konvertierung für KI | ✅ `test_testplan_final.py` (wenn `__test_heic.HEIC` verfügbar) |
| N1.3 | HEIC (iPhone) | ✓ | ✓ | sidecar | wie N1.2, aber IA-07 schreibt `.xmp`-Sidecar statt EXIF, IA-08 lädt `.xmp` mit hoch | ⚠️ teilweise: Sidecar-Modus Inbox → Immich in US-41 (Videos); HEIC im Sidecar-Modus nur im Retry-Test |
| N1.4 | PNG (Screenshot) | – | – | direct | done, Kategorie=screenshot, EXIF-leer, ggf. OCR-Tags | ✅ `test_testplan_final.py` Sektion 1+6 |
| N1.5 | GIF | – | – | direct | done, IA-04 macht GIF[0]→JPG für KI | ✅ `test_testplan_final.py`, `test_ia04_convert.py` |
| N1.6 | DNG/RAW (Kamera) | ✓ | ggf | direct | done, IA-04 extrahiert PreviewImage via ExifTool | ✅ `test_testplan_final.py` |
| N1.7 | TIFF | ✓ | ggf | direct | done | ✅ `test_testplan_final.py` |
| N1.8 | WebP | – | – | direct | done | ✅ `test_testplan_final.py` |
| N1.9 | MP4 (Kamera-Video) | ✓ | ✓ | direct | done, Kategorie=`personliches_video`, IA-04 extrahiert N Frames via ffmpeg | ✅ `test_testplan_final.py` |
| N1.10 | MOV (iPhone-Video) | ✓ | ✓ | direct | wie N1.9 | ✅ `test_testplan_final.py` |
| N1.11 | MOV iPhone Live-Photo | ✓ | ✓ | direct | done, IA-04 video-thumbnail wenn aktiviert | ⚠️ **Lücke** (Live-Photo + HEIC-Companion separater Pfad?) |
| N1.12 | JPG ohne EXIF (Messenger-Bild) | – | – | direct | done, Kategorie=`sourceless` (oder `screenshot` je nach KI), `has_exif=false` | ✅ `test_testplan_final.py` |
| N1.13 | UUID-Filename (WhatsApp `[0-9a-f]{8}-...jpg`) | – | – | direct | done, Sorting-Rule für WhatsApp greift falls konfiguriert | ✅ `test_testplan_final.py` Sektion 7 |
| N1.14 | JPG mit EXIF aber ohne GPS | ✓ | – | direct | done, IA-03 geocoding skipped, kein Geo-Album | ⚠️ **Lücke** (nicht explizit isoliert) |
| N1.15 | Korrupte Datei (z.B. 0-Byte) | – | – | direct | status=error, IA-01 ExifTool-Fehler, file → `<Basis-Pfad des Sets>/error/`, `.log` daneben | ✅ `test_duplicate_fix.py` Test 7+8 (indirekt), `test_testplan_final.py` Sektion 2 |
| N1.16 | MTS / M2TS / WMV / WebM | ✓ | ggf | sidecar / direct | eingelesen (das `.THM` daneben nicht), IA-04 Bilder für die KI, Video-pHash; Sidecar-Modus: Sidecar; direkter Modus: Tags und Beschreibung über die Immich-API, Datei unverändert | ✅ US-41 |

#### N2-Serie: Inbox → File-Storage (Set mit Ziel Ablage)

Selbe Inbox-Detection, aber das Set legt in der Ablage ab. IA-08 verschiebt (`fileops.move`) in den Basis-Pfad des Sets nach der Pfad-Vorlage der Kategorie, z. B. `<Basis-Pfad>/photos/<jahr>/<jahr-monat>/`.

| # | File-Type | EXIF | Write-Mode | Erwartet | Test-Status |
|---|---|---|---|---|---|
| N2.1 | JPG | ✓ | direct | done, target=`/library/photos/2024/2024-03/X.jpg` | ✅ US-2 (Schreibmodus des ersten Sets) |
| N2.2 | HEIC | ✓ | sidecar | done, target=`/library/photos/.../X.HEIC` + `X.HEIC.xmp` daneben | ⚠️ teilweise: Sidecar daneben in US-41 (M2TS in die Ablage); HEIC nur als Retry-Variante R4 |
| N2.3 | MP4 | ✓ | direct | done, target=`/library/videos/...` | ⚠️ **Lücke** |
| N2.4 | JPG ohne EXIF | – | direct | done, target=`/library/sourceless/...` | ⚠️ **Lücke** |

#### N3-Serie: Immich-Poller → Pipeline (Entry 2)

Der Poller (`poll_set`, Set mit `immich_poll`) reiht nur ein: Job mit
`source_label='Immich'`, `immich_asset_id=<id>`, `original_path =
immich-pending:<id>`. Der Worker lädt das Original beim Start des Jobs in ein
eigenes Tempdir `/tmp/ma_immich_xxx/` (`worker.fetch_immich_source`); gleicher
Inhalt für denselben Zugang schon verarbeitet → `skipped`.

IA-08 arbeitet auf dem vorhandenen Asset: hält es denselben Inhalt (Sidecar-Modus,
Datei von IA-07 unverändert) → nur Tags, Alben, Beschreibung über die API; sonst
`fileops.replace` — neues Asset, das alte in den Papierkorb von Immich. IA-10
räumt das Tempdir weg.

| # | File-Type | Write-Mode | IA-08-Branch | Erwartet | Test-Status |
|---|---|---|---|---|---|
| N3.1 | JPG | direct | replace | done, neuer asset_id, alter im Papierkorb von Immich, IA-10 räumt `/tmp/ma_immich_xxx/` weg | ✅ US-3 deckt JPG im Schreibmodus des ersten Sets ab (N3.1 oder N3.2); `test_sets_e2e.py` S-US12 |
| N3.2 | JPG | sidecar | tag-only | done, asset_id unverändert, nur Immich-Tags neu, IA-10 räumt Tempdir | siehe N3.1 |
| N3.3 | HEIC | direct | replace | wie N3.1 | ❌ **Lücke** |
| N3.4 | HEIC | sidecar | tag-only | wie N3.2 | ❌ **Lücke** |
| N3.5 | MOV (Video) | direct | replace | done | ❌ **Lücke** |
| N3.6 | eigener Upload von MA | – | – | Poller überspringt ihn (Register, offene Upload-Absicht, Metadatum `mediaassistant`) | ✅ US-4 |
| N3.7 | Neustart während eines Immich-Jobs | – | – | Tempdir weg, Startup-Resume reiht ein, Worker lädt erneut, Job fertig | ✅ `test_sets_e2e.py` S-US13 |

#### N4-Serie: Modul-Variationen (orthogonal)

Pipeline läuft normal, aber einzelne Module bzw. Set-Optionen sind aus.

| # | Modul aus | Effekt | Test-Status |
|---|---|---|---|
| N4.1 | `ki_analyse` | IA-05 skipped, Klassifikation rein über statische Sorting Rules + EXIF | ⚠️ **Lücke** |
| N4.2 | `geocoding` | IA-03 skipped, keine Geo-Tags, kein Geo-Album | ⚠️ **Lücke** |
| N4.3 | `duplikat_erkennung` | IA-02 skipped (`module disabled`), keine Duplikat-Prüfung; der Ordner wird trotzdem festgehalten | ⚠️ **Lücke** |
| N4.4 | OCR im Set aus (`ocr_enabled`) | IA-06 skipped (`OCR im Set ausgeschaltet`) | ⚠️ **Lücke** |
| N4.5 | Ordner-Optionen des Sets aus (`folder_tag_mode = none`, `folder_albums` aus) | keine Ordner-Tags, kein Album aus dem Inbox-Unterordner | ⚠️ **Lücke** (eingeschaltet: US-10, `test_folder_structure.py`) |
| N4.6 | `smtp` | IA-09 skipped (kein Mail-Versand), `sent=false` im step_result | ✅ Default in dev |
| N4.7 | `immich` (komplett aus) | `use_immich=True`-Jobs scheitern oder fallen auf File-Storage zurück | ⚠️ **Lücke** |
| N4.8 | beide AI-Backends aus (`ki_analyse` + `ki_analyse_2`) | IA-05 skipped (`not configured`), kein Auto-Pause | ⚠️ **Lücke** |

#### N5-Serie: Spezielle Outcomes

Pipeline läuft komplett durch, endet aber NICHT in `done`.

| # | Trigger | Erwartetes Ergebnis | Test-Status |
|---|---|---|---|
| N5.1 | IA-02 findet exact-Hash-Duplikat eines schon verarbeiteten Jobs | status=`duplicate`, file → `<Basis-Pfad>/error/duplicates/`, IA-08+IA-09 nicht ausgeführt | ✅ `test_duplicate_fix.py` Tests 1-4 |
| N5.2 | IA-02 findet pHash-similar (nicht exact) | status=`duplicate`, match_type=`similar` | ✅ `test_duplicate_fix.py`, US-11 |
| N5.3 | IA-02 Video-pHash post-IA-04 | status=`duplicate`, IA-02 nachträglich überschrieben | ✅ `test_duplicate_fix.py` |
| N5.4 | KI gibt Kategorie `unknown` zurück (oder keine valide) | status=`review`, file im review-Ordner des Sets | ✅ `test_sets_e2e.py` S-US11c |
| N5.5 | Sorting-Rule mit `target_category="skip"` matched | status=`skipped`, **keine** Datei-Bewegung, Pipeline bricht nach IA-01 ab (`executor._early_skip`) | ✅ `test_sets_e2e.py` S-US11-07/-08 |
| N5.6 | Probelauf (`dry_run`) im Set | status=`done`, IA-08 `dry_run`, KEIN Move, KEIN Upload | ✅ `test_sets_e2e.py` S-SCAN-09/-10 |
| N5.7 | Dienst fehlt (KI-Modell, Immich, Geocoding unbrauchbar): Modul scheitert, `services.down` meldet den Dienst nicht bereit | `pipeline.paused=true` mit Grund, Job geparkt (`queued`, kein Fehler, nichts nach `error/`), Health-Watcher setzt fort | ✅ US-23, US-24, US-25 |
| N5.8 | Laufwerk fehlt (Basis-Pfad bzw. Eingang nicht eingebunden) bzw. Datenbank ausgelastet | wie N5.7, Grund `storage_unreachable` bzw. `database_busy` | ✅ US-26, US-27, US-37 |

#### N6-Serie: Startup-Resume (Entry 3)

Neustart der App mit Jobs in `status='processing'` (z.B. nach Crash).

| # | Vor-Zustand | Erwartet | Test-Status |
|---|---|---|---|
| N6.1 | 1 Job `processing` | nach Restart: status='queued' + retry_count++, Pipeline läuft erneut | ✅ `test_sets_e2e.py` S-US13-05; Absturz in IA-04 samt Wiederaufnahme: US-18 |
| N6.2 | Job mit retry_count=3 | abandoned: status='error', Meldung "Max retries (3) exceeded" | ⚠️ **Lücke** (`recovery.requeue_interrupted_jobs`) |
| N6.3 | mehrere Jobs `processing` parallel | alle eingereiht, der Worker nimmt sie nach seinen Grenzen | ⚠️ **Lücke** |

#### N7-Serie: Concurrency / Race-Conditions

| # | Szenario | Erwartet | Test-Status |
|---|---|---|---|
| N7.1 | 10 Dateien gleichzeitig im Inbox | alle 10 verarbeitet, kein Duplicate-Job, kein Lost-File | ✅ `test_testplan_final.py` Sektion 12 (Stress 10 parallel) |
| N7.2 | derselbe Job von 5 Pipeline-Aufrufern parallel | atomic claim: 1 läuft, 4 returnen None | ✅ `test_duplicate_fix.py` Test 5 (10 callers) |
| N7.3 | Retry (`reset_job_for_retry`) + 5 parallele run_pipeline auf demselben Job | genau ein Lauf | ✅ `test_duplicate_fix.py` Test 7 |
| N7.4 | 5 parallele Retries auf demselben Job | exakt 1 angenommen, 4 abgelehnt | ✅ `test_duplicate_fix.py` Test 8 |
| N7.5 | run_pipeline auf done/processing-Job (Idempotenz-Check) | no-op | ✅ `test_duplicate_fix.py` Test 6 |
| N7.6 | ~~Bulk-Retry-All triggert 30+ parallele Pipeline-Tasks~~ | entfällt: Retry-All reiht nur ein, gleichzeitig laufen höchstens `resources.max_jobs()` Jobs | — |
| N7.7 | Ausführung nach Abhängigkeiten: IA-03 neben IA-04, Betriebsmittel-Grenzen, kein Modul läuft doppelt | Grenzen eingehalten, kein doppelter Lauf | ✅ US-18, US-19, US-20, `test_executor.py` |
| N7.8 | Gleiche bzw. ähnliche Dateien im selben Moment in IA-02, Verschieben dauert | genau eine wird abgelegt, die anderen sind ihre Duplikate, kein Kreis; scheitert das Verschieben, bleibt der Job Original; ein Register-Eintrag für die gemeinsame Datei | ✅ US-48, `test_duplicate_fix.py` Tests 10+11, `test_fileops.py` |

### Test-Matrix: Retry-Job (Entry 4)

Eingangs-Status: `status='error'` ODER `status='done' + error_message='Warnungen in:...'`.

| # | Storage | Write-Mode | Source | Pre-Status | File liegt | immich_asset_id | Erwartet | Test-Status |
|---|---|---|---|---|---|---|---|---|
| R1 | Immich | sidecar | Inbox | done+Warnung | inbox | gesetzt | Datei → reprocess, IA-08 cached, target_path bleibt `immich:`, Datei reachable | ✅ `_run_lifecycle_test(mode=sidecar)` |
| R2 | Immich | direct | Inbox | done+Warnung | inbox | gesetzt | wie R1 | ✅ `_run_lifecycle_test(mode=direct)` |
| R3 | File-Storage | direct | Inbox | done+Warnung | library/photos/... | nein | Datei → reprocess → IA-08 re-runs → zurück nach library | ✅ `_run_filestorage_test(mode=direct)` |
| R4 | File-Storage | sidecar | Inbox | done+Warnung | library/photos/... +.xmp | nein | wie R3 +.xmp wandert mit | ✅ `_run_filestorage_test(mode=sidecar)` |
| R5 | Immich | direct | Inbox | error (IA-08) | library/error | nein (IA-08 hat noch nicht hochgeladen) | Datei → reprocess → IA-08 lädt nach Immich, target_path=`immich:`, lokale Kopie in den Papierkorb | ✅ `_run_error_retry_test(scenario_id="R5")` |
| R6 | Immich | sidecar | Inbox | error (IA-08) | library/error | nein | wie R5 | ✅ `_run_error_retry_test(scenario_id="R6")` |
| R7 | Immich | direct | Inbox | error (IA-07) | library/error | nein | Datei → reprocess → IA-07 schreibt EXIF erneut → IA-08 lädt hoch | ⚠️ **Lücke** |
| R8 | Immich | sidecar | Inbox | error (IA-07) | library/error | nein | wie R7, aber IA-07 schreibt `.xmp` neu | ⚠️ **Lücke** |
| R9 | Immich | direct | Inbox | error (IA-01) | original location (z.B. inbox) | nein | Datei → reprocess → IA-01 läuft erneut | ⚠️ **Lücke** (wird teilweise von test_duplicate_fix.py Test 7+8 geprüft) |
| R10 | File-Storage | direct | Inbox | error (IA-08) | library/error | nein | Datei → reprocess → IA-08 verschiebt nach library/photos | ✅ `_run_error_retry_test(scenario_id="R10")` |
| R11 | File-Storage | sidecar | Inbox | error (IA-08) | library/error +.xmp | nein | wie R10,.xmp wandert mit | ✅ `_run_error_retry_test(scenario_id="R11")` |
| R12 | Immich | direct | Immich-Poller | done+Warnung | `/tmp/ma_immich_xxx/` | gesetzt | Datei → reprocess → IA-08 aktualisiert das Asset, IA-10 darf jetzt löschen (poller-temp) | ⚠️ **Lücke** |
| R13 | Immich | sidecar | Immich-Poller | done+Warnung | `/tmp/ma_immich_xxx/` + `.xmp` | gesetzt | wie R12, sidecar im Poller-Tempdir | ⚠️ **Lücke** |
| R14 | Immich | direct | Immich-Poller | error (IA-05) | `/tmp/ma_immich_xxx/` | gesetzt | wie R12 mit Critical-Statt-Warning | ⚠️ **Lücke** |
| R15 | – | – | – | – | nowhere (Datei vor Retry weg, **kein** Immich-Asset) | nein | Retry bricht ab mit `status='error'`, Meldung "Datei nicht auffindbar — Retry abgebrochen" | ✅ `_run_truly_missing_test` |
| R16 | Immich | direct | Inbox | error (IA-01, Datei niemals existiert) | `/tmp/__race_X.jpg` (0-Byte) | nein | atomic claim race: 1 retry winnt, andere blocked | ✅ `test_duplicate_fix.py` Test 7+8 |
| R17 | Immich | sidecar | Inbox | done+Warnung | nowhere lokal (IA-08 hat Inbox-Datei nach Upload weggeräumt — **häufigster Live-Zustand** überhaupt) | gesetzt | Retry lädt Datei aus Immich nach `reprocess/`, Pipeline läuft normal durch. Live-Vorfall MA-2026-28111 vor v2.28.32. | ✅ `_run_immich_only_retry_test` |
| R18 | – | – | Inbox | error | Datei des Fehler-Jobs neu eingelesen | – | neuer Job wird nicht Duplikat des Fehler-Jobs; Retry des Fehler-Jobs nennt den neuen Job | ✅ US-38 |

### Test-Matrix: Retry-All Bulk (Entry 5) und CSV-Retry (Entry 6)

`reset_job_for_retry`, wie der Retry-Knopf. Selbe Logik, nur sequenziell für viele Jobs.

| # | Szenario | Test-Status |
|---|---|---|
| RA1 | Bulk-Retry mehrerer Error-Jobs ohne sofortigen Pipeline-Run (background worker picks up) | ⚠️ **Lücke** — atomar/sequenziell-Verhalten bisher nur über die einzelnen `reset_job_for_retry`-Aufrufe abgedeckt, kein End-to-End-Bulk-Test |
| CSV1 | CSV-Retry: eindeutiger Treffer eingereiht, mehrdeutiger und fehlender gemeldet, CSV nach `done/` | ⚠️ **Lücke** |

### Test-Matrix: Duplikat-Review (Entry 7+8)

`prepare_job_for_reprocess` aus dem Duplikat-Router. Anders als Retry-Job: andere `keep_steps`/`inject_steps`-Parameter. Die Auflösung beansprucht alle Mitglieder (`resolving`), prüft das behaltene Exemplar und legt erst dann die Spender in den Papierkorb (AGENTS.md, „Auflösung einer Gruppe“).

| # | Szenario | Storage | Pre-Status | Test-Status |
|---|---|---|---|---|
| D1 | "Behalten" im Review: behaltenes Duplikat über `reprocess/`, IA-03 … IA-06 vom Analyse-Spender, IA-07/IA-08 neu | Immich | duplicate | ✅ `test_immich_dedup.py` D9, D11 |
| D1b | "Behalten" auf das Original (`done`): Merge direkt in Immich, Spender in den Papierkorb | Immich | done+duplicate | ✅ US-5, US-12 |
| D2 | "Behalten" im Review, File-Storage | File-Storage | duplicate | ⚠️ **Lücke** |
| D3 | "Kein Duplikat": IA-02 wird auf skipped injiziert, IA-01 behalten | Immich | duplicate | ✅ US-8 |
| D4 | "Kein Duplikat", File-Storage | File-Storage | duplicate | ⚠️ **Lücke** |
| D5 | "Kein Duplikat" wenn Datei im library/duplicates/ verschwunden ist | – | duplicate | ⚠️ **Lücke** (sollte jetzt sauber abbrechen analog zu R15) |
| D6 | **Shared-Asset Keep:** 2 Jobs mit gleicher immich_asset_id → Keep löscht Asset NICHT | Immich | done+duplicate | ✅ `test_immich_dedup.py` D6, US-6 (**KRITISCH** — v2.29.7 Datenverlust-Bug) |
| D7 | **Shared-Asset Batch-Clean:** wie D6 aber via Batch-Clean → Asset bleibt | Immich | done+duplicate | ✅ `test_immich_dedup.py` D7 (**KRITISCH**) |
| D8 | **Verschiedene Assets Keep:** 2 Jobs mit verschiedener immich_asset_id → Donor-Asset im Immich-Papierkorb, Kept-Asset bleibt | Immich | done+duplicate | ✅ US-5 |
| D9 | **Asset-ID Transfer:** Kept=duplicate (ohne asset_id), Donor=done (mit asset_id) → best bekommt asset_id | Immich | duplicate | ✅ `test_immich_dedup.py` D9 |
| D10 | **Hash-Clearing:** Nach Keep/Batch-Clean sind file_hash+phash der Donors NULL | – | duplicate | ✅ `test_immich_dedup.py` D10 (in D6) |
| D11 | **Analysis-Kopie:** Kept=duplicate, Donor hat IA-05 → IA-03..06 werden kopiert, kein AI-Re-Run | Immich | duplicate | ✅ `test_immich_dedup.py` D11 |
| D12 | Altbestand-Spender ohne bekannten Hash; fremde Datei am selben Ort bleibt | – | duplicate | ✅ `test_immich_dedup.py` D12 |
| D13 | Gruppen-Art nur aus den Duplikat-Beziehungen, „Automatisch bereinigen“ | Immich | done+duplicate | ✅ `test_immich_dedup.py` D13 |
| D14 | „Alle löschen“ (`delete-group`): geteiltes Asset einmal in den Papierkorb von Immich, Wiederaufnahme nach Absturz | Immich | duplicate | ✅ `test_immich_dedup.py` D14, US-36 |
| D15 | Original ohne Datei: Empfehlung und Bereinigen nur mit Datei | – | error+duplicate | ✅ US-39 |
| D16 | Zwei Spender teilen eine Datei im Duplikat-Ordner → kein Rest ohne Job | – | duplicate | ✅ US-42 |
| D17 | Knöpfe im Hintergrund (`user_actions`): Antwort sofort, eine Aktion nach der anderen, doppelter Klick abgelehnt | – | duplicate | ✅ US-40 |

### Test-Matrix: Neu ausführen (Entry 9)

| # | Szenario | Test-Status |
|---|---|---|
| RR1 | Geocoding neu (Immich): IA-07/IA-08 laufen nach, Tags per API; gleicher Ort → nichts kaskadiert | ✅ US-15 |
| RR2 | Immich-Job ohne lokale Kopie (Arbeitskopie), Variante „Datei ersetzen“ | ✅ US-16 |
| RR3 | Ablage mit Vorlage `{CITY}`: Datei wandert, leerer alter Ordner verschwindet | ✅ US-17 |
| RR4 | Tag-Gruppen nachträglich: IA-07+IA-08 neu (API) | ✅ US-22 |
| RR5 | Vorschau, Kaskade, veraltet, KI nur auf Wunsch, Abbruch, Absturz in der Vorbereitung | ✅ `test_module_rerun.py` |

### Test-Matrix: `move_file=False` (Entry 11)

Code-Pfad existiert, aber **keine Aufrufer** im Repo. Reserviert für tag_cleanup (issue #42).

| # | Szenario | Test-Status |
|---|---|---|
| M1 | In-place reprocess ohne Datei-Move (z.B. nach EXIF-Wipe in target_path) | ⚠️ **Lücke** — kein Test, weil kein Caller |

### Pro-Step Failure-Matrix (orthogonal zu obiger Achse)

Welche Pipeline-Steps können einen Job in `error` oder `done+Warnungen` schicken, und sind die getestet?
Fehlt der Dienst eines Moduls (KI, Geocoding, Immich), ein Laufwerk oder die
Datenbank, ist das nie ein Fehler des Jobs: Auto-Pause, Job geparkt (N5.7, N5.8).

| Step | Kritisch? | Failure-Effekt | Live-relevant | Im Retry-Test getestet |
|---|---|---|---|---|
| IA-01 EXIF | ja | status=error, file → library/error | ja (z.B. korrupte Datei) | indirekt via test_duplicate_fix.py 7+8 |
| IA-02 Duplikate | nein | status=warning ODER status=duplicate (Sonderfall) | ja | Duplikat-Status: nein |
| IA-03 Geocoding | nein | status=warning (oder Auto-Pause, wenn der Dienst nicht bereit ist) | ja | nein |
| IA-04 Convert | nein | status=warning | ja (HEIC→JPG-Konvertierung) | nein |
| IA-05 KI | nein | status=warning (oder Auto-Pause, wenn der Dienst nicht bereit ist) | ja (häufigster Fall: Backend-Aussetzer) | **synthetisches IA-05-warning ist genau die getestete Quelle** für R1–R4 |
| IA-06 OCR | nein | status=warning | selten | nein |
| IA-07 EXIF-Write | ja | status=error, file → library/error | ja (Sidecar-Konflikte, Permissions) | nein (R7/R8 = Lücke) |
| IA-08 Sort/Upload | ja | status=error, file → library/error | ja (Disk voll; Immich nicht erreichbar → Auto-Pause) | ✅ R5, R6, R10, R11 |
| IA-09 Notify | nein (Finalizer) | step_result.status=error, kein Job-Status-Wechsel | ja (SMTP down) | nein (Effekt klein, kein Datei-Verlust-Risiko) |
| IA-10 Cleanup | nein (Finalizer) | step_result.status=error | ja (relevant für diesen Bug!) | ✅ Asserts in R1–R4 prüfen `IA-10.removed` |
| IA-11 SQLite-Log | nein (Finalizer) | step_result.status=error | nein (lokal, kein Datei-Effekt) | nein |

### Modul-Konfigurationen (orthogonal)

| Modul / Einstellung | Werte | Beeinflusst | Im Retry-Test |
|---|---|---|---|
| `ki_analyse`, `ki_analyse_2` | on/off | IA-05 läuft oder skipped (beide aus) | on (Default) |
| `geocoding` | on/off | IA-03 macht echten Nominatim-Call oder skipped | on |
| `duplikat_erkennung` | on/off | IA-02 hash-/phash-Lookup | on |
| `smtp` | on/off | IA-09 Mail-Versand bei Fehler | off (Default in dev) |
| `filewatcher` | on/off | Taktgeber ruft die Eingänge der Sets auf | **temporär off während Test** (verhindert Race) |
| `immich` | on/off | Immich-Auth/Polling überhaupt aktiv | on |
| Set: `ocr_enabled` / `ocr_mode` | an/aus, smart/always | IA-06 | — |
| Set: `folder_tag_mode` / `folder_albums` | none/flat/legacy/nested, an/aus | Ordner-Tags (IA-07), Alben (IA-08) | — |
| Set: `immich_input` / `immich_poll` | an/aus | Immich-Poller als zweite Job-Quelle | aus in dev |
| Set: `metadata_write_mode` | direct/sidecar | IA-07 schreibt in Datei oder als `.xmp` | beide getestet |

### Bereichs-Index

Strukturelle Übersicht über die Sub-Serien dieser Sektion (für Navigation).
Coverage-Stand pro Test-Funktion siehe `TESTRESULTS.md`.

| Bereich | Szenarien | Primäres Test-Skript |
|---|---|---|
| Normal: Inbox → Immich (N1.1–N1.16) | 16 | `test_testplan_final.py`, US-1, US-41 |
| Normal: Inbox → File-Storage (N2.1–N2.4) | 4 | US-2 (N2.1), Rest offen |
| Normal: Immich-Poller → Pipeline (N3.1–N3.7) | 7 | US-3, US-4, `test_sets_e2e.py`; HEIC/MOV offen |
| Normal: Modul-Variationen (N4.1–N4.8) | 8 | (offen außer N4.6 = Default) |
| Normal: Spezielle Outcomes (N5.1–N5.8) | 8 | `test_duplicate_fix.py` (N5.1–N5.3), `test_sets_e2e.py` (N5.4–N5.6), US-23 … US-27, US-37 |
| Normal: Startup-Resume (N6.1–N6.3) | 3 | `test_sets_e2e.py` (N6.1), Rest offen |
| Normal: Concurrency (N7.1–N7.8) | 8 | `test_duplicate_fix.py` Tests 5–8, 10, 11, `test_testplan_final.py` Sektion 12, US-18 … US-20, US-48 |
| Retry-Job, Warnungs-Retry (R1–R4) | 4 | `test_retry_file_lifecycle.py` |
| Retry-Job, Error-Retry (R5–R11) | 7 | `test_retry_file_lifecycle.py` (R5, R6, R10, R11), R7–R9 offen |
| Retry-Job, Immich-Poller-Source (R12–R14) | 3 | (offen) |
| Retry-Job, Negativ-Fall — keine Datei nirgends (R15) | 1 | `test_retry_file_lifecycle.py:_run_truly_missing_test` |
| Retry-Job, Race-Conditions (R16) | 1 | `test_duplicate_fix.py` Tests 7+8 |
| Retry-Job, Immich-only Live-Pfad (R17) | 1 | `test_retry_file_lifecycle.py:_run_immich_only_retry_test` |
| Retry-Job, Datei eines Fehler-Jobs neu eingelesen (R18) | 1 | US-38 |
| Retry-All Bulk, CSV-Retry (RA1, CSV1) | 2 | (offen) |
| Duplikat-Review (D1–D17) | 18 | `test_immich_dedup.py`, US-5, US-6, US-8, US-12, US-36, US-39, US-40, US-42; D2, D4, D5 offen |
| Neu ausführen (RR1–RR5) | 5 | US-15 … US-17, US-22, `test_module_rerun.py` |
| `move_file=False` (M1) | 1 | (kein Caller im Code) |

### Empfohlene nächste Tests

Offene Lücken, priorisiert nach **Daten-Verlust-Risiko** und **Live-Frequenz**:

#### Hohe Priorität (Daten-Verlust möglich)
1. **R12–R14 (Retry eines Poller-Jobs)** — IA-10 darf hier (und nur hier) das Tempdir löschen; der Test muss prüfen, dass es genau dann passiert.
2. **R7/R8 (IA-07-Critical-Error retry)** — testet, dass `_move_to_error` den Move sauber macht und Retry den richtigen Pfad findet.
3. **D4/D5 („Kein Duplikat“ in die Ablage, Datei verschwunden)** — eigener Caller von `prepare_job_for_reprocess`; D5 muss sauber abbrechen wie R15.

#### Mittlere Priorität (Korrektheit)
4. **N1.3 / N2.2 (HEIC im Sidecar-Modus, erster Lauf)** — bisher nur mit Videos (US-41) bzw. im Retry-Test.
5. **N2.3/N2.4 (Video, Datei ohne EXIF in die Ablage)**.
6. **N3.3–N3.5 und der zweite Schreibmodus im Poller** — US-3 läuft nur mit JPG im Schreibmodus des ersten Sets.
7. **D2 („Behalten“ in die Ablage)**.
8. **RA1, CSV1 (Retry-All und CSV-Retry End-to-End)**.

#### Niedrige Priorität (Edge Cases)
9. **N4.1–N4.8 (Modul-Variationen)** — jedes Modul bzw. jede Set-Option einzeln aus.
10. **N6.2/N6.3 (Startup-Resume: Grenze von drei Versuchen, mehrere Jobs)**.
11. **N1.11, N1.14 (Live-Photo, JPG ohne GPS)**.

## 15. E2E-User-Stories (Release-Gate)

> `backend/test_e2e_user_stories.py`: jede Story schickt eine **echte Datei**
> durch den **ganzen Flow** gegen das Dev-System (echtes Immich, echte
> Pipeline, echte DB) und prüft das Endergebnis. Pflicht vor jedem Release,
> alle Stories PASS — ein FAIL blockiert den Release (`AGENTS.md`).
>
> ```bash
> docker exec mediaassistant-dev python /app/test_e2e_user_stories.py            # alle
> docker exec mediaassistant-dev python /app/test_e2e_user_stories.py us41 us42  # einzelne
> ```
>
> Die Reihenfolge im Lauf steht in der Liste `tests = [...]` in `main()`;
> US-24 … US-30 laufen zuletzt. Neue Features oder Live-Bugs bekommen eine
> Story hier und dort.

| Story | Titel | Prüft |
|---|---|---|
| US-1 | Inbox → Immich | Datei in Inbox → Pipeline → Upload zu Immich → Asset existiert, Tags korrekt |
| US-2 | Inbox → Lokale Ablage | Datei in der Ablage, EXIF-Tags geschrieben |
| US-3 | Immich-Poller | Asset in Immich (Handy-Upload simuliert) → eingereiht, Worker lädt das Original → Tags in Immich, Download weggeräumt |
| US-4 | Poller ignoriert eigene Uploads | MA lädt hoch → Poller überspringt (Register, offene Upload-Absicht, Metadatum `mediaassistant`) → kein Duplikat |
| US-5 | Duplikat Keep | Datei 2× eingelesen → Duplikat → „Behalten“ → Spender weg, behaltenes Asset in Immich |
| US-6 | Duplikat Keep, geteiltes Asset | Inbox- und Poller-Job mit gleicher `immich_asset_id` → „Behalten“ → Asset bleibt in Immich |
| US-7 | Batch-Clean | 2 Duplikate → Batch-Clean → bestes bleibt, Spender weg, Asset in Immich OK |
| US-8 | Kein Duplikat | „Kein Duplikat“ → volle Pipeline → Asset und Tags in Immich |
| US-9 | Retry | `reset_job_for_retry` und erneuter Lauf → wieder `done`, Asset in Immich |
| US-10 | Ordner-Tags → Album | Datei in Unterordner → Album in Immich erstellt, Asset zugeordnet |
| US-11 | pHash-Duplikat | gleiches Bild, andere Kompression (anderer SHA256) → als Duplikat erkannt |
| US-12 | Keep mit Ordner-Merge | Duplikate aus zwei Ordnern → „Behalten“ → Ordner-Tags und Alben beider in Immich |
| US-13 | Batch-Clean alle | mehrere Duplikat-Gruppen auf einmal |
| US-14 | Batch-Clean diese Seite | nur die Gruppen der angezeigten Seite |
| US-15 | Neu ausführen: Geocoding (Immich) | Modul einzeln neu → IA-07/IA-08 laufen nach → Tags per API; gleicher Ort → nichts kaskadiert |
| US-16 | Neu ausführen: Immich-Job ohne lokale Kopie | über eine Arbeitskopie; Variante „Datei ersetzen“; Datum bleibt |
| US-17 | Neu ausführen: Ablage mit `{CITY}` | Datei wandert in den neuen Ordner, leerer alter Ordner verschwindet, fremde Dateien bleiben |
| US-18 | IA-03 neben IA-04 | parallel, Absturz in IA-04, Wiederaufnahme |
| US-19 | Grenzen und Durchsatz | KI 1, Nominatim 1/s, 6 Jobs |
| US-20 | Kein doppelter Lauf | kein Modul läuft doppelt |
| US-21 | Tag-Gruppen | Datei in Unterordner mit GPS → fünf Wurzeln als Baum, Inhalts-Tags flach, TagsList in der Datei |
| US-22 | Tag-Gruppen nachträglich | eingeschaltet → IA-07+IA-08 neu (API) → flache MA-Tags weg ausser Inhalts-Tags, Gruppen da, Benutzer-Tag bleibt |
| US-23 | KI-Modell fehlt | Pipeline pausiert mit Grund, Job wartet (kein Fehler, nichts nach `error/`) → Modell zurück → Health-Watcher setzt fort → fertig |
| US-24 | Immich nicht erreichbar | wie US-23 |
| US-25 | Geocoding unbrauchbar | antwortet, aber unbrauchbar → wie US-23 |
| US-26 | Laufwerk der Ablage fehlt | leerer Einhängepunkt → Pipeline pausiert mit Ordner, nichts auf die falsche Platte → zurück → fertig, Ordner markiert |
| US-27 | Laufwerk des Eingangs fehlt | wie US-26 |
| US-28 | Auswahl löschen | Job-Liste, Auswahl bzw. „Alle Treffer“ → Datei im Papierkorb des Sets; laufende, schon gelöschte und Jobs auf fehlendem Laufwerk unberührt; geänderte Trefferzahl → 409 |
| US-29 | Fehler quittieren | Dashboard zählt weniger, Filter „Fehler“ ohne, „Quittiert“ mit ihnen; aufheben; erneut gescheitert → wieder offen |
| US-30 | Sprache der Inhalte | Deutsch (Schweiz): nirgends ß; umgestellt auf Englisch → englische Gruppen, Orte, Satz und KI-Tags; der alte Job gilt als veraltet |
| US-31 | Ein KI-Backend fällt aus | Backend 1 antwortet nicht → Backend 2 übernimmt, Pipeline hält nie an, Log nennt Backend 1 |
| US-32 | Modell, das denkt | Prüfung schaltet das Nachdenken ab (`reasoning_effort: none`) → Foto läuft durch IA-05 |
| US-33 | Ortsname in den Ortsbaum | „Schreibweisen zusammenführen“ → das Bild trägt den Ast, das flache Tag ist weg |
| US-34 | Verwaiste zurückholen | Ziel leer, automatisch verwaist → „Verwaiste aufräumen“ → Job wieder `done`, Ziel nachgetragen |
| US-35 | Kaputte Tags ohne Lösung | eines von Hand berichtigt, beim anderen die Bilder neu getaggt (Auftrag „Neu ausführen“, IA-05) |
| US-36 | Duplikat-Gruppe ganz löschen | „Alle löschen“ → gewachsene Gruppe abgelehnt, sonst alle Jobs `deleted`, Bild im Papierkorb von Immich, Kopien im Papierkorb des Sets |
| US-37 | Datenbank ausgelastet | Schreibsperre während IA-08 (auch nach dessen Intent) bzw. ausserhalb eines Moduls → Job wartet, nichts nach `error/`, danach durch, Datei genau einmal in der Ablage |
| US-38 | Datei eines Fehler-Jobs neu eingelesen | kein Duplikat des Fehler-Jobs; Retry des Fehler-Jobs nennt den neuen Job |
| US-39 | Empfehlung nur mit Datei | Original ohne Datei → Empfehlung und „Automatisch bereinigen“ wählen ein Mitglied mit Datei |
| US-40 | Knöpfe im Hintergrund | sofort beantwortet, „In Bearbeitung“, zweiter Klick abgelehnt (`keep_busy`), Aktionen nacheinander |
| US-41 | Videos ohne Schreibzugriff | `.mts`, `.wmv`, `.webm`, `.m2ts` → eingelesen, KI-Bilder, Tags in Immich (Sidecar bzw. API) bzw. Sidecar in der Ablage, Datei unverändert |
| US-42 | Spender teilen eine Datei | zwei Duplikate teilen sich eine Datei im Duplikat-Ordner → Auflösen lässt keinen Rest ohne Job; Reparatur beim Start |
| US-43 | Alte Ablage | Original eines Bilds in Immich (Sidecar-Modus, unverändert hochgeladen) erkannt und gelöscht; die anderen bleiben (direkter Modus: „Andere Fassung vorhanden“) |
| US-44 | Angaben auf der Duplikat-Seite | Zwei Videos desselben Motivs, eines kürzer, durch die Pipeline → Seite nennt Dauer und Bildrate beider, das längere hervorgehoben, dazu Codec, Bitrate, Ordner |
| US-45 | Immich antwortet beim Upload zu spät | Ersetzen gibt auf → Fehler, Bild trotzdem in Immich → Retry erkennt es an der Prüfsumme, gehört dem Job, altes Bild im Papierkorb; neues Bild: MediaAssistant wartet, einmal übertragen |
| US-46 | Ein Wort, das auch ein Ort ist | „Schreibweisen zusammenführen“ lässt dem Bild von anderswo sein Wort; falscher Ort von 3.11.8 → „Falsche Orte korrigieren“ entfernt ihn und setzt das Wort zurück |
| US-47 | Hängender Job, Datei schon verschoben | Hänger in IA-08 (Immich, Ablage, Retry direkt), IA-10, IA-02 bzw. Video nach IA-04 → zurück in die Warteschlange, läuft zu Ende, nichts doppelt, keine Datei verloren; Datei wirklich weg → Fehler |
| US-48 | Gleiche Dateien gleichzeitig | Drei gleiche Bilder, zwei ähnliche Bilder, zwei ähnliche Videos im selben Moment in der Duplikat-Prüfung, Verschieben verzögert → genau eines abgelegt, die anderen seine Duplikate, eine Gruppe auf der Seite; spätere Kopie → Duplikat des abgelegten; keine Datei verloren |
| US-49 | Alte Ablage: übernehmen | Kleinere Fassung von „Automatisch bereinigen“ weggeräumt, Serienbild derselben Kamera nicht (Seite nennt den Grund); Prüfen nennt je Datei den Grund; Übernehmen kopiert mit Ordnern in den Eingang; das Serienbild wird nicht wieder Duplikat, beide landen in Immich, die nächste Prüfung findet sie; dasselbe Motiv von anderswo bleibt ähnlich |
