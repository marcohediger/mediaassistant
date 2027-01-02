# AGENTS.md — Hinweise für KI-Agenten an MediaAssistant

> Dieses Dokument richtet sich an LLM-Agenten (Claude Code, Codex, Aider,
> usw.), die in diesem Repo Code ändern. Es kondensiert die Konventionen,
> Architektur-Entscheidungen und Stolperfallen, die ein Mensch aus
> Erfahrung kennt — und die ohne diesen Hinweis erst durch Schaden
> gelernt würden.

## TL;DR — Was du wissen musst, bevor du Code anfasst

1. **Tests laufen IMMER auf dem Dev-Container, nicht lokal.**
   `docker exec mediaassistant-dev python /app/test_<name>.py`. Das
   Dev-Setup ist 1:1 identisch zum Live-System (echtes Immich, echtes
   AI-Backend, echtes SQLite, echte Pfade `/inbox`, `/library`,
   `/app/data`). Mocks sind die Ausnahme, nicht die Regel.
2. **Dev-Container nach Tests NICHT stoppen.** Er bleibt laufend.
3. **Bei Feature- oder Bug-Änderungen: Version bumpen, CHANGELOG
   schreiben, committen + pushen + git-tag + GitHub/Gitea-Release
   erstellen.** In genau dieser Reihenfolge, in einem Schub. **Beide
   Remotes** (origin/Gitea + github) bekommen Commit, Tag UND
   Release-Eintrag — sonst bleibt das `Latest`-Badge auf der alten
   Version stehen. Siehe "Release-Workflow" unten.
4. **Vor dem Coden recherchieren und verifizieren.** Lieber 5 Minuten
   Logs/DB lesen als einen Fix raten. Siehe "Vor jedem Fix" unten.
5. **Dev muss alle Live-Szenarien abdecken.** Wenn ein Bug auf live
   gefunden wird, MUSS er auf dev reproduzierbar sein, **bevor** der
   Fix gemacht wird. "Geht nur in production" ist kein gültiger Grund.
6. **Dateioperationen nur über `backend/fileops.py`.** Nie direkt
   `os.remove`, `shutil.move`, `safe_move`, `delete_asset` & Co. Siehe
   "Datensicherheit (ab 3.0)" unten.

## Repo-Layout

```
MediaAssistant/
├── backend/                    # FastAPI app, Pipeline, alles Python
│   ├── main.py                 # App-Startup, FastAPI-Lifespan
│   ├── config.py               # ConfigManager (DB-backed key/value)
│   ├── database.py             # SQLAlchemy async session, pool tuning
│   ├── models.py               # ORM-Definitionen (Job, Config, Module, …)
│   ├── sets.py                 # Verarbeitungs-Sets: Migration, Standardwerte, get_set & Co.
│   ├── filewatcher.py          # Taktgeber: geht über die aktiven Sets, ruft fällige Eingänge auf
│   ├── inputs/                 # Eingänge — reihen NUR ein, verarbeiten nie selbst
│   │   ├── inbox.py            # Verzeichnisse eines Sets scannen (Hash-Cache)
│   │   ├── immich.py           # Immich Auto-Tagging eines Sets (ohne Download)
│   │   ├── csv_retry.py        # CSV-Bulk-Retry
│   │   ├── schedule.py         # Zeitplan eines Sets
│   │   └── common.py           # create_job_safe, scan_directory, IMMICH_PENDING
│   ├── worker.py               # DER Pipeline-Worker — einziger Ort, der run_pipeline startet
│   ├── recovery.py             # Einmaliges beim Start: Wiederaufnahme, Einmal-Migrationen
│   ├── fileops.py              # DER Weg für Dateioperationen: Protokoll, Register, Papierkorb
│   ├── job_view.py             # Sicht auf einen Job (module_blocks, Verlauf, status_filter der Job-Liste) — nur lesend
│   ├── runs.py                 # module_runs: einziger Schreiber, step_result als abgeleitete Sicht
│   ├── reruns.py               # Aufträge „Neu ausführen": anlegen, Feeder, verfolgen, abbrechen
│   ├── resources.py            # Betriebsmittel-Grenzen (ai, geo, immich, io, cpu), max_jobs
│   ├── services.py             # Dienste der Pipeline (KI, Geocoding, Immich, Datenbank): Prüfung, Auto-Pause
│   ├── loop_watchdog.py        # Hängt die Event-Loop > 60 s: Stacks aller Threads (faulthandler) → data/loop_stalls.log → Systemlog, Thread der Loop zuerst
│   ├── process_stats.py        # Für die Diagnose: CPU und Speicher der letzten Stunde, Anfragen der letzten Minuten, ?profile= (Threads, SQL); Speicher zurückgeben im Leerlauf
│   ├── user_actions.py         # Knöpfe mit längerer Arbeit: im Hintergrund, eine Aktion nach der anderen, /api/actions, Liste „In Bearbeitung“
│   ├── storage.py              # Laufwerke der Sets (Eingänge, Basis-Pfade): Markierung .mediaassistant, Prüfung
│   ├── archive_check.py        # Alte Ablage unter /archive: SHA-1 lesen, Immich fragen, löschen was Immich hat (über fileops)
│   ├── archive_known.py        # Warum etwas aus der alten Ablage nicht in Immich ist (Register, Jobs) — nur lesend
│   ├── place_tags.py           # Aufnahmeort eines Bilds aus seinen Jobs; Werkzeug „Falsche Orte korrigieren“ (Vorschau, Reparatur in Immich)
│   ├── tag_spelling.py         # Schreibweisen: Gruppen, Umlaut-Fälle, kaputte Zeichen, Übersetzung in die Sprache der Inhalte (KI)
│   ├── content_language.py     # Sprache der Inhalte (en, de-CH): Gruppen-Namen, Prompt-Platzhalter, Geocoding-Sprache, ß → ss
│   ├── folder_path.py          # Ordnerstruktur → Tags/Alben je nach Set-Optionen
│   ├── safe_file.py            # safe_move(): copy → verify hash → delete (nur noch Baustein von fileops)
│   ├── ai_backends.py          # Loadbalancer, Ausfallsicherung (chat), Modelle prüfen (model_caps) — OpenAI-kompat. Endpunkte
│   ├── immich_client.py        # REST-Client für Immich
│   ├── system_logger.py        # log_info/warning/error → system_logs Tabelle
│   ├── pipeline/               # Die 11 Pipeline-Steps + Helpers
│   │   ├── __init__.py         # run_pipeline, reset_job_for_retry, park_job
│   │   ├── registry.py         # DIE Liste der Module: Reihenfolge, Abhängigkeiten, kritisch, Felder
│   │   ├── executor.py         # führt die Module eines Jobs aus (Pipeline-Lauf und Neu-Ausführen)
│   │   ├── rerun.py            # Neu ausführen: Vorschau, Kaskade, Vorbereitung eines Jobs
│   │   ├── reprocess.py        # _move_file_for_reprocess, prepare_job_for_reprocess
│   │   ├── step_ia01_exif.py   # IA-01 ExifTool
│   │   ├── step_ia02_duplicates.py
│   │   ├── …                   # IA-03..IA-11
│   │   └── step_ia10_cleanup.py
│   ├── routers/                # FastAPI-Endpunkte (UI + API)
│   │   ├── api.py              # /api/health, /api/job/{key}/retry, retry-all, …
│   │   ├── dashboard.py
│   │   ├── duplicates.py       # Duplikat-Review-UI + Endpunkte
│   │   ├── logs.py
│   │   ├── settings.py
│   │   ├── setup.py
│   │   ├── review.py           # "Unknown" review queue
│   │   ├── processing_sets.py  # JSON-API für Set-Liste und Set-Editor (Popup)
│   │   ├── reruns.py           # /api/reruns: Module, Vorschau, Auftrag, Fortschritt, Abbrechen
│   │   ├── tools.py            # Register "Werkzeuge": Tag-Aufräumen, Schreibweisen, leere Tags
│   │   ├── archive.py          # Werkzeug "Alte Ablage aufräumen" (/tools/ablage), nur hinter dem Login
│   │   ├── diagnostics.py      # Nur-lesende Diagnose-API (Token aus Einstellungen)
│   │   └── auth_oidc.py        # SSO-Anmeldung: wartet nie in einem Request auf den SSO-Server (Aufgabe + Warteseite /auth/wait)
│   ├── templates/              # Jinja2 HTML (_icons.html = SVG-Sprite, _status.html = Status-Badge)
│   ├── static/                 # CSS, JS, Logos — css/ui.css = Design-System (siehe docs/DESIGN.md),
│   │                           #   styleguide.html = alle Bausteine zum Anschauen
│   ├── i18n/                   # de.json / en.json
│   ├── version.py              # VERSION-String + DATE
│   ├── test_duplicate_fix.py   # Race-Conditions + Duplikat-Tests
│   ├── test_retry_file_lifecycle.py  # Retry-File-Lifecycle (echtes Immich)
│   ├── test_testplan_final.py  # Testplan-Smoketest (UI-Erreichbarkeit)
│   └── test_support/           # invariants.py: check_no_file_lost, FileGuard, delete_test_jobs; late_immich.py: Immich, das auf Uploads zu spät antwortet
├── data/                       # Mounts ./data → /app/data im Container
│   ├── mediaassistant.db       # Dev-DB (SQLite)
│   └── reprocess/              # Internes Arbeitsverzeichnis für Retry
├── dataLiveSystem/             # KOPIE der Prod-DB für Forensik (gitignored)
├── test_inbox/  / test_library/  # Mounts → /inbox / /library
├── docker-compose.dev.yml      # Entwicklung (uvicorn --reload)
├── docker-compose.yml          # Produktion (NAS)
├── docker-compose.synology.yml # Synology-spezifisch
├── docker-compose.build.yml    # Build-only
├── docker-compose.local.yml    # gitignored — lokale Overrides
├── docs/
│   ├── DESIGN.md               # Design-System: Tokens, Regeln, Bausteine (ui-*) — vor UI-Arbeit lesen
│   ├── UMBAU_MODULE.md         # Umbau "Module & Datensicherheit" (3.0): Grundsätze, Datenmodell, Risiken
│   └── sorting-flow.md
├── CHANGELOG.md                # Pflicht: jedem Release ein Eintrag
├── REQUIREMENTS.md             # Original-Spec, eher historisch
├── TESTPLAN.md                 # WAS getestet wird (Sektionen 1-13 per Step, Sektion 14 Test-Matrix per Code-Pfad)
├── TESTRESULTS.md              # WANN/wie ein Test-Lauf ausging (Tabelle: Funktion × Datum × Ergebnis, nur abstrakte Zahlen)
└── README.md
```

## Architektur in einem Absatz

Alles, was festlegt, *wie* eine Datei verarbeitet wird, gehört zu einem
**Verarbeitungs-Set** (`ProcessingSet`): Eingänge (Verzeichnisse,
Immich Auto-Tagging), Zeitplan, Sortier-Regeln, Kategorien, Ordner-Tags,
OCR, Metadaten-Schreibmodus, Ziel-Ablage. Jeder Job trägt `set_id`;
Pipeline-Steps holen Regeln, Kategorien, Basis-Pfad usw. über
`sets.get_set(session, job.set_id)` — nie aus der globalen Config.
Die App startet diese Hintergrund-Tasks: **Filewatcher** (Taktgeber über
die aktiven Sets; deren Eingänge reihen nur Jobs ein), **Pipeline-Worker**
(der einzige Ort, der `run_pipeline` startet; zieht `queued`-Jobs, bis zu
`resources.max_jobs()` gleichzeitig — Standard 2 × KI-Slots + 2 —, lädt
Immich-Originale erst beim Start eines Jobs), **Rerun-Feeder**
(`reruns.feeder`: bereitet Aufträge „Neu ausführen" vor und reiht sie ein,
höchstens die Hälfte der Plätze), **Health-Watcher** (setzt eine Auto-Pause
fort, sobald der fehlende Dienst — KI, Geocoding, Immich — wieder bereit ist)
und die tägliche
**Papierkorb-Leerung**. `run_pipeline(job_id)` übergibt die Module an
`pipeline/executor.py`: Reihenfolge, Abhängigkeiten und kritische Module
stehen nur in `pipeline/registry.py`; IA-03 läuft als Seiten-Task neben
IA-04 (`pipeline.parallel_modules`); jedes Modul hält nur das
Betriebsmittel, das es gerade braucht (`resources.py`: ai, geo, immich,
io, cpu). Jeder Modul-Lauf ist eine Zeile in `module_runs` (`runs.py`
schreibt als Einziger; `jobs.step_result` ist nur die abgeleitete Sicht
„jüngster gültiger Lauf je Modul"). Failures unter IA-02..IA-06 sind
weich (Warning), IA-01/IA-07/IA-08 sind kritisch (Job → `status='error'`,
Datei wandert nach `<Basis-Pfad des Sets>/error/`). Finalizer IA-09/10/11
laufen IMMER, auch nach Critical-Failure.

**Regel:** Neue Eingänge, Retry-Knöpfe oder Reparaturen setzen einen Job
auf `queued` — sie rufen nie selbst `run_pipeline`. Vor dem Umbau taten
das fünf Stellen, und nur eine hielt die Slot-Grenze.

**Regel (ab 3.9.0):** Ein Knopf, dessen Arbeit Dateien liest, kopiert,
verschiebt oder Immich fragt, arbeitet nicht in seinem Request. Der Request
prüft und beansprucht (atomar, wie bisher), übergibt den Rest an
`user_actions.start()` und antwortet sofort; die Seite holt mit
`MA.work.send()` ab und zeigt die Aktion über `MA.work.watch()` in der Liste
„In Bearbeitung“ (`_work.html`). Die Aktionen einer Spur (`files`, `ai`)
laufen eine nach der anderen. Live am 2026-12-09: neun Video-Gruppen
„Behalten“ liefen in ihren Requests nebeneinander, je 16–91 s; der Reverse
Proxy gab nach 60 s auf, die Seite sah abgestürzt aus. Tests über HTTP
warten mit `test_support/actions.py` (`post_form`, `wait_actions`), Tests im
selben Prozess mit `settle()`.

## Konventionen

### Sprache
- **Code & Code-Kommentare auf Englisch.** Keine Ausnahmen.
- **CHANGELOG, Commit-Messages, User-facing Strings (i18n)** auf Deutsch
  ODER Englisch, je nachdem was im jeweiligen File schon dominiert. Im
  CHANGELOG bisher Deutsch.
- **System-Logs** (`log_info`/`log_warning`/`log_error`) — User-facing,
  also Deutsch.

### Versionierung
- SemVer-ish: `<MAJOR>.<MINOR>.<PATCH>` in `backend/version.py` (bis 2.32.x
  hiess die mittlere Stelle MAJOR; 3.0.0 ist der Umbau „Sets, Design,
  Module & Datensicherheit" mit Datenbank-Migration).
- Grosser Umbau mit Migration oder geändertem Verhalten für Nutzer: MAJOR.
- Bei Bug-Fix oder kleinem Feature: PATCH (letzte Stelle) bumpen.
- Bei größerem Feature: MINOR bumpen.
- Bei jedem Bump: `VERSION_DATE = "YYYY-MM-DD"` mit aktuellem Datum.
- **JEDE Code-Änderung, die User merken könnten, MUSS Version bumpen.**

### CHANGELOG-Format
```markdown
## v2.X.Y — YYYY-MM-DD

### <Kategorie>: <Kurzer Titel>

<Mehrere Absätze: was war kaputt, warum ist der Fix so, was ist
getestet, welche Live-Vorfälle sind dadurch erklärt.>
```

Kategorien (gelegentlich gemischt): `Fix`, `UI`, `Performance`,
`Refactor`, `Test`. Halte den ersten Satz konkret, kein Marketing.
Verweise auf Live-Vorfälle (Job-Debug-Keys wie `MA-2026-15415`) wenn
relevant.

### Tools-Nutzung
- Nutze die Read/Edit/Grep/Glob/Bash-Tools direkt; wenn ein
  spezialisierter dedizierter Tool existiert, **immer** den
  spezialisierten nehmen.
- Bash für Container-Operationen, sqlite-CLI-Aufrufe (via python3),
  und git.

## Dev-Container

Gestartet mit:
```bash
cd /home/marcohediger/claude/MediaAssistant
docker compose -f docker-compose.dev.yml up -d
```

Status prüfen:
```bash
docker ps --format '{{.Names}}\t{{.Status}}'
curl -s http://localhost:8000/api/health
```

Inside-Container shell:
```bash
docker exec -it mediaassistant-dev bash
```

Nach Code-Änderungen muss **NICHT** neu gebaut werden — `uvicorn
--reload` und der Volume-Mount `./backend:/app` führen Hot-Reload aus.
Test-Skripte werden direkt mit `docker exec ... python /app/test_X.py`
ausgeführt; sie öffnen ihre eigene DB-Session.

**WICHTIG: Den Dev-Container nach Tests NICHT stoppen.** Er bleibt
laufend, der nächste Test/Lauf erwartet ihn als ready.

### Dev-Umgebung — verfügbare Services

In der Dev-Umgebung sind neben dem MediaAssistant-Container auch eine
vollständige **Immich-Instanz** und alle Hilfsdienste verfügbar.

> **Hostnamen und Adressen stehen nicht in diesem Repo** (es ist auf GitHub
> öffentlich). Hier stehen Platzhalter — `<dev-host>` (Rechner der
> Dev-Umgebung), `<gitea-host>` (Gitea-Instanz), `<Benutzer>` (Ordner des
> Immich-Benutzers) —, die echten Werte in **`AGENTS.local.md`** im
> Repo-Ordner (gitignoriert, nur lokal). Neue Adressen kommen dorthin, nie
> hierher.

| Container | Zugang | Zweck |
|---|---|---|
| `mediaassistant-dev` | `http://localhost:8000` | MA Dev (hot-reload) |
| `immich_server` | `http://<dev-host>:2283` | Immich API + Web-UI (**v4.0.0** seit 2026-12-19, Postgres 19; hält sich selbst aktuell, siehe „Immich auf Dev aktuell halten“ unten; gemessenes Verhalten in [`docs/IMMICH_3_VERHALTEN.md`](docs/IMMICH_3_VERHALTEN.md)) |
| `immich_machine_learning` | intern | Immich ML |
| `immich_redis` | intern | Redis für Immich |
| `immich_postgres` | intern | PostgreSQL für Immich |

**Immich auf Dev aktuell halten:** `immich/update.sh` (gitignoriert, nur auf
dem Entwicklungsrechner) hebt Dev täglich auf das neueste stabile Release,
gestartet vom systemd-Benutzer-Timer `immich-dev-update` (05:00, nach dem
nächsten Start nachgeholt). Reihenfolge: Datenbank sichern, Images von Postgres
und Valkey mit der `docker-compose.yml` des Releases abgleichen, laden, starten,
warten bis die neue Version antwortet. Es wartet, solange ein Testskript läuft
oder Jobs in Arbeit sind. Eine **neue Hauptversion** oder ein anderes
Datenbank-Image macht es nie von selbst (`WARTET` im Protokoll): erst
Änderungen lesen, dann `immich/update.sh --major`, dann alle Immich-Tests, und
erst wenn sie grün sind `TESTED_MAJOR` in `immich_client.py` anheben (sonst
zeigt MediaAssistant die Version als ungetestet).
- **Vor jedem Testlauf** `tail immich/update.log` lesen: Ist Immich seit dem
  letzten Lauf neuer, gehört die Version in die Spalte von `TESTRESULTS.md`.
- Vorabversionen (`-rc`) kommen nie auf Dev.

**Immich API-Key:** In der MA-Dev-DB verschlüsselt gespeichert
(`config.immich.api_key`). Entschlüsselung:
```python
from cryptography.fernet import Fernet
import sqlite3, json
con = sqlite3.connect('data/mediaassistant.db')
val = con.execute("SELECT value FROM config WHERE key='immich.api_key'").fetchone()[0]
key = open('data/.secret_key', 'rb').read()
api_key = json.loads(Fernet(key).decrypt(val.encode()).decode())
```

**Immich Storage auf dem Host:**
```
Host-Pfad:       /home/marcohediger/claude/MediaAssistant/Bilder/
Im Container:    /data/  (immich_server)
Asset-Pfade:     /data/library/<User>/<Year>/<Year-Month>/<filename>
Sidecar-Pfade:   <asset_path>.xmp (falls vorhanden)
```

Dateien im Immich-Storage gehören `root:root` (Docker). Schreiben
in den Storage geht über `docker cp` oder `docker exec`:
```bash
docker cp /tmp/test.xmp "immich_server:/data/library/<Benutzer>/2026/..."
```

**Immich Jobs API** (getestet April 2026, Immich v2.6.3):
```bash
# Sidecar-Job triggern (Discover + Sync)
PUT /api/jobs/sidecar  {"command": "start"}              # nur neue/geänderte
PUT /api/jobs/sidecar  {"command": "start", "force": true}  # alle neu einlesen
# Metadata-Extraction
PUT /api/jobs/metadataExtraction  {"command": "start"}
```

## Tests

### Bestehende Test-Skripte

| File | Was | Aufruf |
|---|---|---|
| `backend/test_duplicate_fix.py` | 33 Tests: Duplikat-Fix #38 + Race-Conditions + zirkuläre Duplikate, zwölf gleiche Dateien im selben Moment | `docker exec mediaassistant-dev python /app/test_duplicate_fix.py` |
| `backend/test_retry_file_lifecycle.py` | 110 Asserts: kompletter Retry-File-Lifecycle gegen echtes Immich (sidecar+direct, immich+file-storage, error+warning, missing-file, stale-warning, stuck-state) | `docker exec mediaassistant-dev python /app/test_retry_file_lifecycle.py` |
| `backend/test_testplan_final.py` | 51 Prüfungen: API/UI Smoke-Tests | `docker exec mediaassistant-dev python /app/test_testplan_final.py` |
| `backend/test_ai_backends.py` | AI-Backend-Loadbalancer | `docker exec mediaassistant-dev python /app/test_ai_backends.py` |
| `backend/test_startup_imports.py` | Startpfad importierbar, ExifTool ohne CVE-2026-151084, Pakete genau wie in `requirements.txt` (Release-Vorstufe, auch am gebauten Image) | `docker exec mediaassistant-dev python /app/test_startup_imports.py` |
| `backend/test_sets_migration.py` | Migration in Sets auf Kopien (Dev, Live-Kopie, `neu`, `mehrfach:<db>`) | `docker exec mediaassistant-dev python /app/test_sets_migration.py [quelle]` |
| `backend/test_fileops.py` | `fileops` lokal: Protokoll, Register, Papierkorb, nichts überschreiben, gleiche Dateien gleichzeitig an denselben Ort, Abgleich nach Absturz | `docker exec mediaassistant-dev python /app/test_fileops.py` |
| `backend/test_fileops_immich.py` | `fileops` gegen echtes Immich: Upload, Antwort zu spät, geteilte Assets, Papierkorb, Wiederherstellen, Ersetzen, Abgleich, Start-Verdrahtung | `docker exec mediaassistant-dev python /app/test_fileops_immich.py` |
| `backend/test_immich_trash.py` | Immich-3.x-Papierkorb: in den Papierkorb statt löschen, wiederherstellen, Zustand erkennen, Upload einer Datei im Papierkorb | `docker exec mediaassistant-dev python /app/test_immich_trash.py` |
| `backend/test_history_view.py` | `job_view.module_blocks`, Verlauf, Exemplare, `/api/history/*`, Wiederherstellen, Bestandsprüfung, Zurück-Link | `docker exec mediaassistant-dev python /app/test_history_view.py` |
| `backend/test_folder_structure.py` | Ordnerstruktur als Tags und Alben (`folder_path.py`, Optionen pro Set, `docs/IMMICH_ORDNERSTRUKTUR.md`) | `docker exec mediaassistant-dev python /app/test_folder_structure.py` |
| `backend/test_tag_groups.py` | Tag-Gruppen (`tag_groups.py`, fünf Wurzeln `01 Kategorie` … `05 Hinweise`, Inhalts-Tags flach, Jahres-Ebene, Nachkontrolle in IA-08, TagsList, Fingerabdrücke, Neu ausführen hin und zurück, Duplikat-Merge) und das Werkzeug „Tags in Gruppen umstellen" (`tag_groups_migration.py`) gegen echtes Immich; Teile wählbar (`e1` … `e7`, `m`) | `docker exec mediaassistant-dev python /app/test_tag_groups.py` |
| `backend/test_jobs_autoincrement.py` | R-26: Job-IDs werden nie zweimal vergeben (Umbau von `jobs` auf AUTOINCREMENT, optional auf Live-Kopie) | `docker exec mediaassistant-dev python /app/test_jobs_autoincrement.py [kopie.db]` |
| `backend/test_no_direct_file_ops.py` | Wächter: keine destruktive Dateioperation ausserhalb von `fileops.py` (Datei:Zeile, `ALLOWLIST`) | `docker exec mediaassistant-dev python /app/test_no_direct_file_ops.py` |
| `backend/test_no_direct_step_result.py` | Wächter: `jobs.step_result` schreibt nur `runs.py` — meldet jede direkte Zuweisung, `Job(step_result=…)`, `flag_modified`, `.values(step_result=…)` und SQL-Text, Tests eingeschlossen (Datei:Zeile, `ALLOWLIST`) | `docker exec mediaassistant-dev python /app/test_no_direct_step_result.py` |
| `backend/test_data_safety_local.py` | Reproducer der lokalen Datenverlust-Risiken (z. B. R-05, R-10b, ohne Immich), je Risiko ein Abschnitt; Pipeline muss pausiert sein | `docker exec mediaassistant-dev python /app/test_data_safety_local.py [R-05 …]` |
| `backend/test_data_safety_immich.py` | Reproducer der Datenverlust-Risiken mit Immich (z. B. R-10e Absturz im Ersetzen), je Risiko ein Abschnitt; Pipeline muss pausiert sein | `docker exec mediaassistant-dev python /app/test_data_safety_immich.py [R-10e …]` |
| `backend/test_dup_page_errors.py` | Duplikat-Seite und Duplikat-Fehler gegen echtes Immich: Grossansicht HEIC als JPEG (L), Link mit `immich.public_url` (P), Retry-Meldung nennt das Original (M), Wartung „Erledigte Duplikat-Fehler aufräumen" (C), Video-Vorschau (V), Behalten eines Bilds im Immich-Papierkorb (T), „Automatisch bereinigen“ ohne Gruppe (A), Angaben auf den Kacheln samt „Weitere Angaben“ und gemeinsamem Raster (I); Teile wählbar | `docker exec mediaassistant-dev python /app/test_dup_page_errors.py [L P M C V T A I]` |
| `backend/test_module_runs.py` | `module_runs`: Schreiben über `runs.py`, Sicht `step_result`, Trigger, Migration aus `step_result` (optional auf Live-Kopie: Indexe, WAL, Dauer) | `docker exec mediaassistant-dev python /app/test_module_runs.py [kopie.db]` |
| `backend/test_module_rerun.py` | Neu ausführen: Vorschau, Kaskade nach gelesenen Feldern, veraltet, KI nur auf Wunsch, Immich-Modus, Abbruch, Absturz in der Vorbereitung | `docker exec mediaassistant-dev python /app/test_module_rerun.py` |
| `backend/test_executor.py` | Ausführung nach Abhängigkeiten: Register als einzige Quelle, IA-03 als Seiten-Task, Betriebsmittel-Grenzen, Stopp-Regeln | `docker exec mediaassistant-dev python /app/test_executor.py` |
| `backend/test_immich_dedup.py` | Duplikat-Auflösung mit echtem Immich: geteiltes Asset bei Keep, Übertragung, Review-Fälle, Altbestand ohne Hash (D12), Gruppen-Art nur aus den Duplikat-Beziehungen + „Automatisch bereinigen" (D13), ganze Gruppe löschen samt Wiederaufnahme (D14); Teile wählbar | `docker exec mediaassistant-dev python /app/test_immich_dedup.py [D6 … D14]` |
| `backend/test_ia04_convert.py` | IA-04 ohne ImageMagick: GIF (erstes Bild) und HEIC-Ausweichweg über Pillow, mit fehlschlagendem `heif-convert` im `PATH` | `docker exec mediaassistant-dev python /app/test_ia04_convert.py` |
| `backend/test_tag_merge.py` | Werkzeuge „Schreibweisen zusammenführen" (`tag_spelling.py`) und „Leere Tags löschen" gegen echtes Immich und die echte KI: gleiche Buchstaben, Umlaut-Fälle (Bar/Bär getrennt, Gluhwein/Glühwein zusammen), Reparatur aus Beschreibung und durch die KI, Übersetzung in die Sprache der Inhalte, Richtung (→ ✕ ←) und gemerkte Ausnahmen, Umlaut-Ziel nach Anzahl Bilder (Krane/Kräne), Nachkontrolle in Immich, leere Tags samt Altersgrenze und Nachzählen, Sprache der Inhalte (L: ss-Regeln, Deutsch → Englisch), flache Ortsnamen in den Ortsbaum (P: pro Bild nach dem Ort im Job, ein Wort wie „Wald“ bleibt ein Wort, Immich und Sidecars), Löschen eines schon gelöschten Tags (D: Immich 3 antwortet 400, verspätete Antwort beim Zusammenführen); Teile wählbar | `docker exec mediaassistant-dev python /app/test_tag_merge.py [K S A R E L P D]` |
| `backend/test_place_tags.py` | Werkzeug „Falsche Orte korrigieren“ (`place_tags.py`) gegen echtes Immich, über die Routen der Seite: Regeln (K), Vorschau mit Grund und Häkchen (V), Korrigieren samt neuem Einlesen der Sidecar (A), Abbruch, verspätete Antwort und Ablehnungen (X) | `docker exec mediaassistant-dev python /app/test_place_tags.py [K V A X]` |
| `backend/test_content_language.py` | Sprache der Inhalte (`content_language.py`): Sprachtabelle, Prompt-Platzhalter, Fingerabdrücke (Standardsprache ändert nichts), Namen der Gruppen und Ordner, Geocoding gegen echtes Nominatim; Teile wählbar | `docker exec mediaassistant-dev python /app/test_content_language.py [T P F G O]` |
| `backend/test_ai_key.py` | KI-Backends über die OpenAI-Schnittstelle: Ausfallsicherung (Teil F: Wechsel, beiseitegestellt, Rückkehr, kein Wechsel bei 400, beide aus), Modelle prüfen (Teil C: Testbild mit Zahl, Nachdenken abschalten, nur auf Knopfdruck, beim Speichern) und API-Key (Teil K): Modellliste (eingetippter, falscher, gespeicherter Key), Liste der Backends, Dienst-Prüfung der Auto-Pause schicken den Key; Backend im Container, das nur auf seinen Key antwortet; beide Backends werden für den Lauf umgestellt und exakt zurückgesetzt, die Pipeline pausiert | `docker exec mediaassistant-dev python /app/test_ai_key.py [K C F]` |
| `backend/test_maintenance_results.py` | Ergebnisse der Werkzeuge und der Wartung (`maintenance_results`, #57) über die Diagnose-API: begrenzte Listen, Vorschau „Schreibweisen zusammenführen“ über `?task=`, „Verwaiste aufräumen“ mit Grund und `?status=orphan&since=`, nach einem Neustart der App noch da, Zugriff nur mit Token; zu Unrecht Verwaiste (W: leeres Ziel mit Asset, von MA gesperrt, Zurückholen); Teile wählbar | `docker exec mediaassistant-dev python /app/test_maintenance_results.py [B T O R A W]` |
| `backend/test_ffmpeg_input.py` | ffmpeg/ffprobe nur mit den Demuxern der Video-Container (`-format_whitelist`, `inputs/common.py` `FFMPEG_VIDEO_INPUT`): echte Videos aller Container durch IA-01, IA-04 und die Vorschau (F1), DASH-Manifest als `.mp4` erreicht libxml2 nicht (F2, CVE-2026-6653) | `docker exec mediaassistant-dev python /app/test_ffmpeg_input.py [F1 F2]` |
| `backend/test_storage.py` | Fehlendes Laufwerk (`storage.py`): Regeln der Markierung, `fileops` verweigert vor dem Intent, Prüfen markiert nichts als fehlend, Abgleich lässt offen, Watchdog, Parken aus „Review", Retry, Scanner, Pause von Hand, Knopf „neu markieren", Wartung „Verwaiste aufräumen" und „Erledigte Duplikat-Fehler aufräumen" ohne Laufwerk; Teile wählbar | `docker exec mediaassistant-dev python /app/test_storage.py [S1 … S12]` |
| `backend/test_archive.py` | Alte Ablage (`archive_check.py`) gegen echtes Immich: Ordnerwahl und Ablehnungen (ausserhalb, Link nach draussen, Markierung), Prüfen (in Immich, nur im Papierkorb, nicht da, andere Namen, übersprungene Dateien und Ordner, zweite Prüfung ohne Lesen), Löschen (Anzahl geändert, Immich erneut gefragt, geänderte Datei bleibt, Vorschaubilder und leere Ordner, Protokoll und Systemlog je Datei), Diagnose nur lesend, Abbrechen; warum etwas nicht in Immich ist und Übernehmen in den Eingang (T: ein Fall je Grund, Zeilen von 3.11, Ablehnungen, Auswahl, gleicher Inhalt zweimal, geänderte Datei, Abbrechen); Teile wählbar | `docker exec mediaassistant-dev python /app/test_archive.py [P C D G F X T]` |
| `backend/test_idle_load.py` | Last im Leerlauf: Abfragepläne des Dashboards und des Immich-Abrufs (Index statt ganze Job-Tabelle), Abfragen pro Sekunde der laufenden App ohne Arbeit, Diagnose `process` und `?profile=` (nur eine gleichzeitig, ohne Parameter und Job-Namen, Token nötig); Pipeline muss leer sein; Teile wählbar | `docker exec mediaassistant-dev python /app/test_idle_load.py [Q I D]` |
| `backend/test_immich_version.py` | Version von Immich (`immich_client.server_version`): im Status-Menü und in der Diagnose (V), ungetestete Hauptversion gelb, ohne die Pipeline anzuhalten (S), Wechsel einmal im Systemlog (L), Assets ändern mit `PATCH`, sonst `PUT` (P, Stellvertreter für ein Immich ohne den einen oder anderen Weg), echtes Immich (R); Teile wählbar | `docker exec mediaassistant-dev python /app/test_immich_version.py [V S L P R]` |
| `backend/test_loop_watchdog.py` | Wächter der Event-Loop (`loop_watchdog.py`): blockierte Loop → Stacks aller Threads mit der blockierenden Funktion im Systemlog, Abzug eines beim Hängen beendeten Prozesses beim nächsten Start, keine Meldung bei normaler Loop; lesbar wie Live es braucht (W4: Thread der Loop zuerst, wartende Threads gezählt), zweiter Hänger während einer Meldung mit eigenem Abzug (W5), ganzer Abzug über die Diagnose mit `?detail=` (W6), eine Meldung, die auf die Datenbank wartet, ist kein Hänger (W7) | `docker exec mediaassistant-dev python /app/test_loop_watchdog.py` |
| `backend/test_sso_login.py` | SSO-Anmeldung (`routers/auth_oidc.py`) gegen einen SSO-Server als Stellvertreter, der langsam, stumm oder nicht erreichbar ist: Warteseite statt Abbruch nach 5 s, Meldung und Systemlog, Ziel nach der Anmeldung nur innerhalb der App; eigener Port, braucht `AUTH_MODE=oidc` auf Dev nicht | `docker exec mediaassistant-dev python /app/test_sso_login.py` |

### KI für Testläufe: Modell von Live oder externe schnelle KI

Dev hat zwei KI-Backends, eingeschaltet ist immer nur eines:

- **Backend 1:** dasselbe kleine lokale Modell wie Live, auf demselben KI-Server wie Live. Es ist langsam, und ein Testlauf bremst Live.
- **Backend 2:** eine externe, schnelle KI, OpenAI-kompatibel und mit API-Key. Adresse und Anbieter stehen in `AGENTS.local.md`.

Umschalten über die Module `ki_analyse` und `ki_analyse_2` (Einstellungen → KI-Backends, Schalter „Aktiv“). Nie beide gleichzeitig, sonst verteilt der Lastverteiler die Anfragen auf beide Modelle.

- **Im Alltag** (Entwickeln, Zwischenläufe): Backend 2.
- **Vor einem Release** zusätzlich `test_tag_merge.py` und E2E US-30 gegen Backend 1. Dort zählt die Qualität der Antworten des Modells von Live: Die Fehler aus 3.6.0 (unvollständiges JSON, flache Liste statt Paaren, verkehrt beantwortete Prüffrage) machte nur das kleine Modell.
- **Mitten in einem Testlauf** nie umschalten.

### Pflicht-Vorstufe: startet die App überhaupt?

> **Vor allem anderen, und zwar am gebauten Image, nicht nur lokal.**

```bash
docker exec mediaassistant-dev python /app/test_startup_imports.py
docker run --rm --entrypoint python3 ghcr.io/marcohediger/mediaassistant:<VERSION> \
    /app/test_startup_imports.py
```

Das Skript prüft nur, ob sich `version.py`, `main.py`, `pipeline` und
`filewatcher` importieren lassen und Routen registriert werden. Das
klingt nach zu wenig, um ein eigenes Skript zu rechtfertigen — es ist
aber genau die Lücke, durch die zweimal ein kaputtes Release
durchgegangen ist:

- **v2.32.22** ging mit einer leeren `version.py` raus. Der Container
  lief in eine Endlosschleife aus `ImportError`. Ursache war
  `open(v, "w").write(open(v).read()...)` beim Hochzählen der Version:
  Python wertet das äussere `open(v, "w")` zuerst aus, die Datei ist
  gekürzt, bevor gelesen wird. **Nie in einem Ausdruck lesen und
  schreiben** — erst lesen, dann schreiben.
- **v2.32.6 bis v2.32.8** liefen drei Releases lang ohne Filewatcher,
  Poller und Worker, weil eine Ersetzung `_recover_immich_error_jobs`
  gelöscht hatte und `start_filewatcher` einen NameError warf.

In beiden Fällen waren **sämtliche Unit-Tests grün**, weil kein
einziger den Startpfad importiert. Ein Test, der nur `import main`
macht, hätte beide in einer Sekunde gefunden.

### Abhängigkeiten: nur bewusst anheben

`backend/requirements.txt` hält die exakten Versionen **aller** Pakete im
Image fest, auch der indirekten; nur diese Datei installiert das Dockerfile.
`requirements.in` sagt, *was* die App braucht, `requirements.txt`, *welche
Versionen* sie bekommt (bis 3.11.10 hiessen sie `requirements.txt` und
`constraints.txt`).

Ohne feste Versionen zog jeder Build die neuesten Releases. v2.32.24 bekam so
SQLAlchemy 2.1, das `greenlet` nicht mehr mitinstalliert — das Image
startete nicht, obwohl der Code nur im Setup-Router geändert war.

**Upgrade:** Version in `requirements.txt` ändern, Dev-Container neu bauen
(`docker compose -f docker-compose.dev.yml up -d --build`), am gebauten Image
`test_startup_imports.py` (vergleicht die Liste mit dem Installierten) und die
E2E-Suite laufen lassen, dann releasen. Ein neues Paket kommt in beide Dateien,
in `requirements.txt` samt allem, was es mitbringt.

**Sicherheits-Scan auf Gitea.** Ein Ablauf der Gitea-Instanz (`security.yaml`,
liegt nicht in diesem Repo) prüft jeden Push: Geheimnisse, Code, Pakete,
Dockerfile. Funde (⚠️) lassen ihn grün, „NICHT GEPRÜFT“ (❌) macht ihn rot, zum
Beispiel wegen eines Pakets ohne `==`. Nach jedem Release das Protokoll lesen,
neue Paketfunde beheben. Bekannt und geprüft: Formulare ohne CSRF-Token (das
Sitzungs-Cookie ist `SameSite=Lax`), Container als root (Schreibrechte auf den
NAS-Ordnern).

**GitHub-Actions** in `docker-publish.yml` stehen auf einem Commit, die Version
als Kommentar dahinter; beim Anheben beides ändern. Der Build läuft nur auf
GitHub, auf Gitea wird er übersprungen.

**ExifTool** kommt seit 3.11.5 als festes Paket (Debian sid, mit Prüfsumme) ins
Image, nicht aus trixie: CVE-2026-151084. Neuere Version: Datei und SHA-1 unter
`https://snapshot.debian.org/mr/package/libimage-exiftool-perl/<version>/allfiles`,
SHA-256 aus der `Packages`-Datei von Debian, beides im Dockerfile ändern. Hat
trixie selbst ≥ 13.68, kann die Zeile `ADD` weg.

### Pflicht-E2E-Test: Release-Gate

> **Kein Release ohne grünen E2E-Test.** Unit-Tests allein reichen
> NICHT — die gravierendsten Bugs (v2.29.7 Datenverlust, Poller-
> Phantom-Duplikate) entstanden im Zusammenspiel von Features, nie
> in einzelnen Funktionen.

Das Test-Skript `test_e2e_user_stories.py` deckt alle User-Stories
end-to-end ab. Jede Story schickt eine **echte Datei** durch den
**ganzen Flow** gegen das Dev-System (echtes Immich, echte Pipeline,
echte DB) und verifiziert das Endergebnis:

| User-Story | Flow |
|---|---|
| **US-1: Inbox → Immich** | Datei in Inbox → Pipeline → Upload zu Immich → Asset existiert + Tags korrekt |
| **US-2: Inbox → Lokale Ablage** | Datei in Inbox → Pipeline → Datei in Library → EXIF-Tags geschrieben |
| **US-3: Immich-Poller** | Asset in Immich (vom Handy) → Poller erkennt → Pipeline → Tags in Immich |
| **US-4: Poller ignoriert eigene** | MA lädt Datei hoch → Poller überspringt (Register, offene Upload-Absicht oder Metadatum `mediaassistant`; `deviceId` nur noch für Immich 2.x) → kein Duplikat |
| **US-5: Duplikat Keep** | Datei 2× einlesen → Duplikat erkannt → "Behalten" → 1 Asset in Immich, kein Verlust |
| **US-6: Duplikat Keep (Shared-Asset)** | Inbox + Poller = gleiche asset_id → "Behalten" → Asset bleibt in Immich |
| **US-7: Batch-Clean** | 2 Duplikate → Batch-Clean → Best bleibt, Donor weg, Asset in Immich OK |
| **US-8: Kein Duplikat** | "Kein Duplikat" → volle Pipeline → Upload zu Immich → Asset + Tags korrekt |
| **US-9: Retry nach Fehler** | Pipeline-Fehler → Retry → Datei landet korrekt in Immich |
| **US-10: Folder-Tags → Album** | Datei in Subfolder → Album in Immich erstellt → Asset zugeordnet |
| **US-21: Tag-Gruppen** | Datei in Unterordner mit GPS, Set mit Tag-Gruppen → fünf Wurzeln als Baum in Immich, Inhalts-Tags flach, TagsList in der Datei, keine anderen flachen MA-Tags |
| **US-22: Tag-Gruppen nachträglich** | Job ohne Gruppen verarbeitet → eingeschaltet → IA-07+IA-08 neu (API) → flache MA-Tags weg ausser Inhalts-Tags (auch nach Neueinlesen der Sidecar), Gruppen da, Benutzer-Tag bleibt |
| **US-23 … US-25: Dienst fehlt** | KI-Modell fehlt, Immich nicht erreichbar, Geocoding unbrauchbar → Pipeline pausiert mit Grund, Job wartet (kein Fehler, kein Review, Datei bleibt) → Dienst zurück → Health-Watcher setzt fort → Job fertig |
| **US-26 / US-27: Laufwerk fehlt** | Basis-Pfad bzw. Eingang nicht eingebunden (leerer Einhängepunkt) → Pipeline pausiert mit Ordner, Job wartet, nichts auf die falsche Platte → Laufwerk zurück → Health-Watcher setzt fort → Job fertig, Ordner markiert |
| **US-28: Auswahl löschen** | Job-Liste, Auswahl bzw. „Alle Treffer“ über die API der App → fertiger Job gelöscht, Datei im Papierkorb des Sets; Job in Verarbeitung, schon gelöschter und Job auf fehlendem Laufwerk unberührt (Pipeline pausiert); Job-Seite lehnt Löschen auf fehlendem Laufwerk ab; geänderte Trefferzahl → 409 |
| **US-30: Sprache der Inhalte** | Foto aus Gießen mit Deutsch (Schweiz): Ort „Giessen“, nirgends ß; umgestellt auf Englisch, Foto aus Bern: englische Gruppen, Orte, Satz und KI-Tags; der deutsche Job bleibt, gilt als veraltet und steht bei „Tags in Gruppen umstellen“ (echte KI, echtes Nominatim) |
| **US-33: Ortsname in den Ortsbaum** | Pipeline-Foto, das den Namen seines Orts auch flach trägt → „Schreibweisen zusammenführen“ → das Bild trägt den Ast, das flache Tag ist weg |
| **US-34: Verwaiste zurückholen** | Echter Upload, Zustand von Live nachgestellt (Ziel leer, automatisch verwaist) → „Verwaiste aufräumen“ → Job wieder `done`, Ziel nachgetragen |
| **US-35: Kaputte Tags ohne Lösung** | Eines von Hand berichtigt (→), beim anderen die Bilder neu getaggt (↻): Auftrag „Neu ausführen“, Tag nur beim Bild mit Job entfernt, IA-05 neu |
| **US-36: Duplikat-Gruppe ganz löschen** | Drei gleiche Dateien → „Alle löschen“ → gewachsene Gruppe abgelehnt, sonst alle Jobs `deleted`, Bild im Papierkorb von Immich, Kopien im Papierkorb des Sets, Gruppe weg von der Seite |
| **US-37: Datenbank ausgelastet** | Schreibsperre der Datenbank während IA-08, mitten in dessen Dateioperation bzw. ausserhalb eines Moduls (kurze Wartezeit nur im Testprozess) → Job wartet, Lauf unvollendet geschlossen, nichts nach `error/`; danach läuft er durch, die offen gebliebene Operation wird vorher abgeglichen; Prüfung und Auto-Pause mit Health-Watcher |
| **US-38: Datei eines Fehler-Jobs neu eingelesen** | Job auf „Fehler“, Datei noch im Eingang → Scanner liest sie als neuen Job ein, dazu eine bytegleiche Kopie aus einem anderen Ordner → keiner wird Duplikat des Fehler-Jobs, die Kopie läuft durch, die neu eingelesene ist ihr Duplikat; Retry des Fehler-Jobs nennt den neuen Job |
| **US-39: Empfehlung nur mit Datei** | Duplikat-Gruppe, deren Original ein Fehler-Job ohne Datei ist, gleiche Bilddaten → die Seite empfiehlt und „Automatisch bereinigen“ wählt ein Mitglied mit Datei (`_keep_choice`); Behalten legt ab, das Original ohne Datei wird gelöscht |
| **US-40: Knöpfe im Hintergrund** | Zwei Gruppen „Behalten“ und ein Job löschen, wie die Seite sie schickt → sofort beantwortet, die Gruppe steht unter „In Bearbeitung“, zweiter Klick auf sie abgelehnt (`keep_busy`), die drei Aktionen laufen nacheinander (Systemlog), Ergebnis wie bisher |
| **US-41: Videos ohne Schreibzugriff** | Echte `.MTS`, `.wmv`, `.webm`, `.m2ts` aus einem Unterordner → der Eingang nimmt sie (das `.THM` daneben nicht), IA-04 zieht Bilder für die KI, Video-pHash; Sidecar-Modus legt eine Sidecar an, der direkte Modus schickt Tags und Beschreibung über die API → in Immich KI-Tags, Quelle, Ordner-Tag, Album und Beschreibung, Datei unverändert; lokale Ablage mit Sidecar daneben |
| **US-42: Spender teilen eine Datei** | Drei gleiche Dateien gleichen Namens aus drei Ordnern → zwei Duplikate teilen sich eine Datei im Duplikat-Ordner → „Behalten“ bzw. „Alle löschen“: beide Spender gelöscht, die Datei im Papierkorb des Sets, kein Rest ohne Job; Reste des alten Codes → Reparatur beim Start: Original abgelegt → Papierkorb, sonst Spender wieder Fehler, Retry verarbeitet neu |
| **US-43: Alte Ablage** | Zwei Bilder durch die Pipeline nach Immich (Sidecar- und direkter Modus), ihre Originale und ein nie eingelesenes in `/archive` → Prüfen: nur das Original aus dem Sidecar-Modus ist in Immich → Löschen: es ist weg, die anderen bleiben, das Bild in Immich unverändert |
| **US-44: Angaben auf der Duplikat-Seite** | Zwei Videos desselben Motivs, eines kürzer, durch die Pipeline → das zweite ist ähnliches Duplikat → die Seite nennt Dauer und Bildrate beider, das längere hervorgehoben, dazu Codec, Bitrate und Ordner |
| **US-45: Antwort von Immich zu spät** | Behaltenes Duplikat ersetzt ein Bild, Immich antwortet erst nach dem Schreiben, MediaAssistant gibt auf → Job auf Fehler, das Bild liegt trotzdem in Immich → Retry: an der Prüfsumme erkannt, gehört dem Job, das alte im Papierkorb; neues Bild: MediaAssistant wartet, Job fertig, einmal übertragen |
| **US-46: Ein Wort, das auch ein Ort ist** | Zwei Fotos durch die Pipeline: eines mit KI-Tag „Wald“ von anderswo, eines aus dem Ort dieses Namens → „Schreibweisen zusammenführen“ lässt dem ersten sein Wort; der Zustand von 3.11.8 nachgestellt → „Falsche Orte korrigieren“ nimmt den falschen Ort weg, setzt das Wort zurück, auch nach neuem Einlesen der Sidecar |
| **US-47: Hängender Job, Datei schon verschoben** | Foto bzw. Video durch die Pipeline, die in IA-08 (Immich, Ablage, Retry im direkten Modus), IA-10 bzw. nach dem Verschieben in den Duplikat-Ordner hängen bleibt → der Watchdog stellt den Job zurück statt auf Fehler, er läuft zu Ende: ein Bild in Immich, Tags und Album da, Duplikat einmal im Duplikat-Ordner; Datei wirklich weg → Fehler wie bisher |
| **US-48: Gleiche Dateien gleichzeitig** | Drei gleiche Bilder aus drei Ordnern, zwei ähnliche Bilder bzw. zwei ähnliche Videos im selben Moment durch IA-02, das Verschieben dauert → genau eines wird abgelegt, die anderen sind seine Duplikate (nie im Kreis), eine Gruppe auf der Duplikat-Seite; eine spätere Kopie findet das abgelegte |
| **US-49: Alte Ablage, übernehmen** | Kleinere Fassung und Serienbild (7 s später) durch die Pipeline → „Automatisch bereinigen“ nimmt nur die kleinere Fassung → Prüfen nennt je Datei den Grund → Übernehmen in den Eingang → Serienbild nicht wieder Duplikat, beide in Immich, die nächste Prüfung findet sie |
| **US-32: Modell, das denkt** | Backend mit denkendem Modell gespeichert → Prüfung schaltet das Nachdenken ab (`reasoning_effort: none`) → Foto läuft durch IA-05 |
| **US-31: Ein KI-Backend fällt aus** | Backend 1 antwortet nicht, Backend 2 ist das eingestellte → Foto läuft durch, IA-05 von Backend 2, Pipeline hält nie an, Log nennt Backend 1 |
| **US-29: Fehler quittieren** | Auswahl bzw. „Alle Treffer“ quittiert → Dashboard zählt weniger, Filter „Fehler“ ohne, „Quittiert“ mit ihnen, Job sonst unverändert; aufheben (Leiste, Job-Seite); Retry scheitert erneut → wieder offen |
| **US-11 … US-14: pHash, Keep, Batch-Clean** | pHash-Duplikat (andere Kompression), Keep mit Ordner-/Stichwort-Merge, Batch-Clean alle bzw. diese Seite |
| **US-15: Geocoding neu (Immich)** | Modul einzeln neu → IA-07/IA-08 laufen nach → Tags in Immich per API aktualisiert; gleicher Ort → nichts kaskadiert |
| **US-16: Immich-Job ohne lokale Kopie** | Handy-Upload neu ausführen über eine Arbeitskopie; Variante „Datei ersetzen"; Datum bleibt (Datei-Zeit aus Immich) |
| **US-17: Ablage, Vorlage mit {CITY}** | Geocoding neu → Datei wandert in den neuen Ordner, leerer alter Ordner verschwindet, fremde Dateien bleiben |
| **US-18 … US-20: Ausführung nach Abhängigkeiten** | IA-03 neben IA-04 inkl. Absturz und Wiederaufnahme, Betriebsmittel-Grenzen und Durchsatz, kein Modul läuft doppelt |

**Pflicht vor jedem Release:**
```bash
docker exec mediaassistant-dev python /app/test_e2e_user_stories.py
```
Alle Stories müssen PASS sein. Ein FAIL blockiert den Release.

**Pflicht bei neuen Features/Bugfixes:**
- Wenn ein neues Feature eine User-Story betrifft → bestehenden
  E2E-Test erweitern oder neue Story hinzufügen.
- Wenn ein Bug im Live-System gefunden wird → **zuerst** prüfen
  ob eine E2E-Story diesen Fall abdeckt. Wenn nicht: Story ergänzen
  und sicherstellen dass sie den Bug **rot** zeigt, bevor der Fix
  geschrieben wird.

### Vor einem Bug-Fix: Reproducer auf dev bauen

Wenn ein Live-Bug gemeldet wird, ist die Pflicht-Reihenfolge:

1. Live-DB-Kopie nach `dataLiveSystem/mediaassistant.db` ziehen, mit
   sqlite analysieren (`python3 -c "import sqlite3; …"`). Verstehe
   den exakten Job-Verlauf.
2. **Prüfen ob eine E2E-User-Story den Fall abdeckt.** Wenn nicht:
   Story ergänzen die den Bug rot macht.
3. Reproducer auf dev schreiben, der den Bug rot macht. Ohne Reproducer
   kein Fix. Ohne rotem Reproducer kein Fix.
4. Code fixen, bis der Reproducer grün ist.
5. **E2E-Test + alle bestehenden Tests laufen lassen** — keine
   Regressionen erlaubt.
6. Erst dann Version bumpen + commit + push.

Siehe auch [`TESTPLAN.md` Sektion 14](TESTPLAN.md#14-test-matrix--vollständige-coverage-karte)
für die vollständig kartografierte Test-Matrix aller Pipeline-
Entry-Points (Filewatcher, Immich-Poller, Retry, Duplikat-Review)
mit explizit markierten Lücken.

Konkrete **Lauf-Resultate** (Datum × Test-Funktion × Pass/Fail) leben
in [`TESTRESULTS.md`](TESTRESULTS.md). Nach jedem vollständigen
Test-Lauf eine neue Spalte am rechten Ende einfügen. **Nur abstrakte
Zahlen** — keine personenbezogenen Daten, keine echten Datei-Inhalte.

### Test-Schreibung — Konventionen

- **Kein pytest.** Tests sind eigenständige `async def main()`-Skripte
  mit eigenem `report(name, ok, detail)`-Helper. Stil siehe
  `test_duplicate_fix.py` oder `test_retry_file_lifecycle.py`.
- **E2E first, Unit second.** Jeder neue Code-Pfad braucht zuerst
  eine E2E-User-Story die den vollen Flow testet. Unit-Tests sind
  Ergänzung, nicht Ersatz.
- **Test-Design vom Live-System her.** Bevor ein Test geschrieben
  wird: Live-DB abfragen, welche Daten-Konstellationen es wirklich
  gibt. Daraus Test-Szenarien ableiten — nicht aus dem Code.
- **Echte Datei-Operationen, echte HTTP-Calls, echte DB.** Mocks nur
  wenn ein Service real nicht erreichbar ist (z.B. SMTP).
- **Cleanup im finally-Block.** Tests müssen idempotent sein und nach
  einem Lauf den DB- und Disk-Zustand zurücklassen, wie sie ihn
  vorgefunden haben. Insbesondere: Immich-Assets, die vom Test
  hochgeladen wurden, via `delete_asset()` wieder löschen.
- **Test-Daten unter Pfaden, die der Filewatcher NICHT scannt** (z.B.
  `/app/data/__source_X.HEIC`), sonst Race mit Pipeline-Worker.
- Bei Tests, die den Filewatcher provozieren würden, das Modul
  temporär deaktivieren (`Module.enabled=False`) und am Ende
  restaurieren.

## Datensicherheit (ab 3.0)

Kurzfassung. Grundsätze, Datenmodell und die Risiken R-01 … R-26 stehen in
[`docs/UMBAU_MODULE.md`](docs/UMBAU_MODULE.md).

- **Jede Dateioperation geht durch `backend/fileops.py`** — verschieben,
  kopieren, herunterladen, hochladen, ersetzen, Metadaten schreiben,
  löschen, lokal und in Immich. `test_no_direct_file_ops.py` meldet jede
  direkte Verwendung von `os.remove`, `shutil.move`, `safe_move`,
  `delete_asset`, `download_asset` & Co. mit Datei:Zeile; Ausnahmen nur
  begründet in dessen `ALLOWLIST`.
- **Protokoll, Register, Verweise.** `file_ops` ist das Protokoll: eine
  Zeile `intent` vor der Operation, genau einmal `done`, `failed` oder
  `reconciled`; Trigger verbieten Löschen und Ändern. `file_copies` ist das
  Register aller Exemplare (Ort, SHA-256, Zustand, zuletzt geprüft) —
  Löschentscheide lesen nur das Register, nie `original_path`.
  `asset_refs` hält Jobs, die ein Exemplar mitbenutzen; ein geteiltes Asset
  wird nie weggeräumt.
- **Papierkorb statt löschen.** Lokal
  `<Basis-Pfad des Sets>/.papierkorb/<Datum>/<debug_key>/<Datei>`, nach 30
  Tagen von der täglichen `trash_maintenance` geleert (Zeile `purge` im
  Protokoll). In Immich der Papierkorb von Immich (`force=false`), nie
  `force=True`. Weg darf ein Exemplar nur, wenn ein anderes, jetzt
  geprüftes desselben Inhalts existiert und kein anderer Job darauf verweist.
- **Abgleich beim Start.** `recovery.reconcile_file_operations()` gleicht
  offene `intent`-Zeilen gegen Platte und Immich ab, bevor der Worker
  startet; erst danach werden unterbrochene Jobs eingereiht. **Und vor jedem
  Lauf eines Jobs** (`fileops.settle_abandoned`, ab 3.11.2, auch vor
  `prepare_job_for_reprocess`): Ein Modul, das an einer blockierten Datenbank
  scheitert, lässt seine Operation genauso offen wie ein Absturz, ohne dass
  die App neu startet. Ein Schritt,
  der nach einem Absturz neu läuft, holt sein schon erledigtes Ergebnis über
  `fileops.last_result()` (IA-08 und der Worker-Download nach einem
  abgebrochenen Ersetzen in Immich, R-10e).
- **„Datei fehlt“ erst nach dem Protokoll.** Liegt eine Datei nicht mehr an
  `original_path`, sagt `fileops.taken_from()`, ob MediaAssistant sie selbst
  weggeräumt hat. Dann ist der Job unterbrochen, nicht seine Datei verloren
  (Watchdog, `reprocess.follow_duplicate_move`, IA-08; US-47).
- **Dateien ohne Job** (alte Ablage unter `/archive`, `archive_check.py`)
  löscht nur `fileops.remove_archive_file`: Zeile `purge` mit `src_kind
  archive` und `job_id NULL`, vorher und nachher im Systemlog. Nur solange
  Immich den Inhalt eben bestätigt hat (nicht im Papierkorb) und die Datei
  noch die gelesene ist; nie in einem Ordner von MediaAssistant
  (`storage.managed`) und nie ein Exemplar aus dem Register.
- **Eine Quelle für die Ansicht.** Vorlagen und Skripte lesen den Status
  der Module nur über `job_view.module_blocks()` (direkt oder über
  `routers/history.py`), nie `jobs.step_result` selbst.
- **Test-Helfer in `backend/test_support/invariants.py`:**
  `check_no_file_lost(job_ids, …)` — jeder Job hat noch ein geprüftes,
  verknüpftes Exemplar; `FileGuard` — ausserhalb der eigenen Pfade hat sich
  nichts verändert; `delete_test_jobs(…)` — Aufräumen von Test-Jobs samt
  `file_copies` und `asset_refs` (`file_ops` bleibt).
- **`jobs.step_result` schreibt nur `runs.py`** (abgeleitete Sicht der
  `module_runs`). Tests, die einen Job mit vorbefüllten Ergebnissen
  brauchen, nehmen `test_support/seed.py` `seed_results(session, job,
  zustand)`: Modul-Ergebnisse werden Läufe (Auslöser `migrated`), die
  übrigen Schlüssel Job-Werte. Wie jeder Schreibzugriff von `runs.py` nimmt
  das SQLites Schreibsperre: vor `fileops`, `prepare_job_for_reprocess` & Co.
  committen. `test_no_direct_step_result.py` meldet jede direkte Zuweisung
  mit Datei:Zeile, Tests eingeschlossen.
- **R-26:** `jobs` hat AUTOINCREMENT, eine Job-ID wird nie zweimal vergeben
  — sonst erbte ein neuer Job Register- und Protokollzeilen eines
  gelöschten. Job löschen (Job-Seite, Review, Duplikat-Auflösung) behält
  die Zeile mit Status `deleted`. Tests löschen Jobs nur über
  `delete_test_jobs`. Rest: `debug_key` zählt nach einem Neustart vom
  höchsten vorhandenen Schlüssel weiter.

## Logging-Pflicht: Vor UND Nach jeder destruktiven Aktion

> Jede Operation die Daten verändert oder löscht MUSS **vor** und
> **nach** der Aktion geloggt werden. Wenn der Server zwischen den
> beiden Logs abstürzt, muss aus dem Log ersichtlich sein was
> passiert ist.

**Pattern:**
```python
await log_info("module", f"{key} Aktion wird ausgeführt", f"details...")
try:
    await destructive_action()
    await log_info("module", f"{key} Aktion OK", f"result...")
except Exception as exc:
    await log_info("module", f"{key} Aktion fehlgeschlagen", f"error={exc}")
```

**Gilt für:**
- Immich-Asset löschen (`delete_asset`)
- Immich-Asset hochladen/ersetzen (`upload_asset`, Upload→Copy→Delete)
- Dateien verschieben/löschen (`safe_move`, `safe_remove`)
- Job-Status-Änderungen bei Duplikat-Auflösung (Keep, Batch-Clean)
- Pipeline Duplikat-Erkennung (IA-02 Verschiebung in Duplikat-Ordner)

**Gilt NICHT für:** Reine Lese-Operationen, DB-Queries, Config-Reads.

Seit 3.0 laufen die Datei- und Asset-Operationen oben über `fileops`, das
Absicht und Ergebnis selbst ins Protokoll `file_ops` schreibt. Die Pflicht
bleibt für alles, was der Aufrufer darum herum tut (Status-Änderungen,
Duplikat-Auflösung, Entscheide, *warum* etwas weg darf).

Kein `except: pass` bei destruktiven Aktionen. Fehler müssen geloggt
werden — auch wenn die Aktion optional ist.

---

## Pipeline-Stolperfallen

### `original_path` vs. `target_path`
- `original_path` = wo die Datei AKTUELL liegt (mutiert über die
  Pipeline hinweg, z.B. nach `_move_file_for_reprocess`).
- `target_path` = wo IA-08 sie hingelegt hat. Entweder lokaler
  Library-Pfad ODER `immich:<asset_id>`-Referenz. Wird vom Pipeline-
  Error-Handler `_move_to_error()` auch auf `/library/error/...` gesetzt.
- **Niemals annehmen, dass `target_path` nach einem Retry gleich
  bleibt.** Cf. v2.28.28/29 — drei Bugs auf dieser Achse.

### Atomic Claim Pattern
Vor jeder kritischen Status-Transition (`queued → processing`,
`error → processing`) wird ein atomic SQL `UPDATE … WHERE status=?`
gemacht und `rowcount` geprüft. Genau ein Aufrufer gewinnt. Das
ist die einzige Race-Defense — nicht aushebeln.

### Original und Duplikat: eine Entscheidung (ab 3.11.12)
Ein Job in `processing` darf Original sein. Dass er selbst gerade Duplikat
wird, steht erst nach dem Verschieben in der Datenbank. `_claim_original`
(IA-02) wählt deshalb unter einer Sperre und merkt die Entscheidung im Lauf
(`pipeline.note_duplicate_of`). **Jeder neue Weg, auf dem IA-02 ein Duplikat
erkennt, geht über `_become_duplicate`**, nie direkt über `_handle_duplicate`.

### Finalizer (IA-09/10/11)
Laufen immer, auch nach Critical-Failure. Heißt: dein neuer
Pipeline-Code in IA-10 wird auch bei kaputten Jobs ausgeführt. **Defensiv
programmieren — Cleanup-Code darf nicht selbst crashen, sonst geht
ein folgender Finalizer-Step verloren.**

### Immich-Poller-Tempdirs
Nur Dateien, die der Immich-Poller heruntergeladen hat
(`source_label='Immich'`, `original_path` startet mit
`/tmp/ma_immich_`), dürfen von IA-10 gelöscht werden. Niemals beliebige
Dateien mit `immich_asset_id` als Lösch-Trigger nehmen — das war der
Live-Bug v2.28.28.

### Verschieben nur über `fileops.move`, nie `os.rename`
`fileops.move(job, src, dst, …)` kopiert, prüft den SHA-256 am Ziel, trägt
Ziel und Protokoll ein und entfernt erst dann die Quelle; es überschreibt
nie eine vorhandene Datei. `safe_move` (copy → verify → delete) ist nur
noch ein Baustein darunter. Niemals durch `shutil.move()`, `os.rename`
oder einen direkten `safe_move` ersetzen.

### Pipeline-Auto-Pause: Infrastruktur ist nie Schuld eines Jobs
Fehlt ein Dienst, den die Pipeline braucht (KI-Backend samt eingestelltem
Modell, Geocoding, Immich), hält die ganze Pipeline an — `services.py`.
Scheitert ein Modul mit Dienst-Betriebsmittel (`registry`: ai, geo, immich)
oder der Immich-Download im Worker, fragt `services.down()` die Prüfung des
Dienstes (dieselbe wie die Modul-Karten im Dashboard). Ist der Dienst nicht
bereit: `pipeline.paused` + `auto_paused_reason` / `_detail`, der Lauf des
Moduls wird unvollendet geschlossen, der Job geht zurück in die
Warteschlange — kein Fehler, keine Warnung, nichts nach `error/`. Ist der
Dienst in Ordnung, ist es ein Fehler des Jobs wie bisher. Der
Health-Watcher pollt alle 30 s und setzt fort; Fortsetzen von Hand löscht
den Grund mit. Das Dashboard nennt Dienst und Grund. Eine Pause von Hand
bleibt eine Pause von Hand: `services.pause` setzt dann keinen Grund, der
Watcher hebt sie nie auf.

**Laufwerke (`storage.py`, ab 3.3.0).** Ein nicht eingebundenes Laufwerk ist
im Container ein leerer Einhängepunkt — wer dort schreibt, schreibt auf die
falsche Platte. Jeder Eingang und Basis-Pfad bekommt beim ersten Prüfen die
Datei `.mediaassistant` (Config `storage.marked`); fehlt sie später, ist der
Ordner leer gegen das Register oder nicht lesbar, ist das Grund
`storage_unreachable` (hält jedes Modul an, nicht nur eines Betriebsmittels).
Geprüft wird beim Start jedes Jobs (`run_pipeline`), in `fileops._begin` vor
jedem Intent (`StorageUnavailable`), beim Prüfen eines Exemplars, im
Abgleich, im Stale-Watchdog, beim Retry und im Inbox-Scanner. Ordner unter
`/app/data` werden nie geprüft — dort liegen auch alle Test-Sandboxen; ein
Test, der Laufwerke prüft, legt seine Ordner ausserhalb an (`/var/tmp/…`).
Einen fehlenden Laufwerk-Zustand nie mit „Datei fehlt" verwechseln: kein
Exemplar als `missing`, kein Job als Fehler.

**Datenbank (`services.DATABASE`, ab 3.8.4).** Bekommt SQLite einen
Schreibzugriff nicht innerhalb des `busy_timeout` (600 s) durch („database is
locked“) oder gibt das WAL-Sperrprotokoll auf („locking protocol“), ist die
Platte darunter blockiert — auf Live am 2026-12-05 durch eine grosse Kopie auf
dieselben Platten, 23 Jobs endeten als Fehler. `services.db_busy(exc)` erkennt
das über die ganze Kette (`orig`, `PendingRollbackError`, `__cause__`). Im
Modul: Session zurückrollen, Job neu lesen, Grund `database_busy` (hält jedes
Modul an), Job parkt. Ausserhalb eines Moduls fängt es der Worker
(`_run_job`) ab und parkt den Job über `pipeline.park_job`. Die Prüfung des
Health-Watchers ist ein eigener kleiner Schreibzugriff (höchstens 5 s).

Ein Test, der einen Dienst absichtlich ausfallen lässt, pausiert die ganze
Pipeline — den vorgefundenen Pause-Zustand merken und im finally
wiederherstellen (US-23 … US-27, US-37).

### Dev-Container und gleichzeitige Testläufe

Der Dev-Container lädt bei jeder gespeicherten `.py`-Datei neu, und jeder
Neustart läuft durch `init_db` (ALTER TABLE braucht die Schreibsperre).
Hält ein Testskript zur selben Zeit eine Schreibtransaktion offen und
wartet dabei auf die App oder den Worker, blockieren sich beide, bis
SQLites `busy_timeout` (600 s) abläuft — erlebt beim Sets-Umbau.
**In Tests nie eine DB-Session offen halten, während auf die App oder
den Worker gewartet wird** — erst committen/schliessen.

## Immich-Stolperfallen

Alle an einer laufenden Instanz gemessen, nicht aus der Doku
abgeleitet. Immichs API-Beschreibungen sind hier irreführend.

### Der Index hinkt ~2 s nach

Direkt nach `tag_assets` melden `count_tag_assets` **und**
`list_tag_assets` noch `0`. Wer sofort nachzählt, misst seinen eigenen
Test, nicht den Server:

    t+0s   statistics=0   metadata-Paging=0
    t+2s   statistics=3   metadata-Paging=3

In Tests also warten. In Produktion ist das harmlos, weil dort niemand
im selben Atemzug zuweist und zählt.

### Gelöschte Tags kommen aus der Sidecar zurück

Immich schreibt Tag-Namen in die XMP-Sidecar des Assets. Wird das Tag in
Immich gelöscht, der Name steht aber weiter in der Datei, legt der
nächste Einlesevorgang das Tag **neu an — mit neuer ID**:

    <rdf:li>Teststrand</rdf:li>
    <rdf:li>TESTSTRAND</rdf:li>

Jede Tag-Operation in Immich ist deshalb nur dauerhaft, wenn die Sidecar
mitgezogen wird. Deswegen haben Aufräumen und Zusammenführen beide
Schalter, und deswegen ist die Sidecar-Hälfte voreingestellt an.

### `search/metadata` ignoriert unbekannte Filter

Ein Filter, den Immich nicht kennt (gemessen: `deviceId` in Immich 3.3.5),
wird stillschweigend weggelassen. Die Suche liefert dann die **ganze
Bibliothek**, ohne Fehler. Am 2026-11-03 landeten so auf Dev 50 fremde
Bilder im Papierkorb (wiederhergestellt). **Vor jeder Aktion auf
Suchergebnissen prüfen, ob der Filter gegriffen hat** (Anzahl, Merkmale der
Treffer). Auch `deviceId` und `deviceAssetId` liefert `GET /assets/{id}` in
Immich 3 nicht mehr.

### Tag-Suche: Unterebenen ja, Schnittmenge nein

`list_tag_assets` / `search/metadata` mit einem Tag findet auch die Bilder
seiner Unterebenen („03 Orte/Schweiz“ findet „…/Schweiz/Bern“). Zwei Tags in
**einer** Suche (`tagIds: [a, b]`) liefern dagegen nichts, auch wenn ein Bild
beide trägt — die Schnittmenge selbst aus zwei Listen bilden.

### Ein Tag-Name sagt nicht, ob er ein Ort ist

„Wald“, „Stadt“ und „Zug“ sind Schweizer Orte oder Ortsteile und normale Wörter
der KI. Nie nach dem Namen entscheiden, sondern pro Bild nach dem Ort in seinem
Job (`place_tags.own_places`, IA-03). Ohne Koordinaten bleibt das Wort ein Wort
(v3.11.9: rund 6400 falsche Orte auf Live).

### Unterschiede zwischen Versionen: nach der Antwort richten

Wo Immich je nach Version anders arbeitet, zuerst den neuen Weg versuchen und
bei 404/405 den alten (`immich_client._change`: `PATCH`, sonst `PUT`). Nach der
Versionsnummer (`server_version()`) nur verzweigen, wenn dieselbe Anfrage je
nach Version etwas anderes bewirkt. Das funktioniert auch mit Versionen, die es
noch nicht gibt.

### `search/metadata` zählt die Seite, nicht den Treffer

`total` klingt nach Gesamtzahl, beschreibt aber die zurückgegebene
Seite. Zum Zählen `POST /search/statistics` nehmen:

    search/statistics              -> total = 33   richtig
    search/metadata mit size=1     -> total =  1   falsch

Und beim Blättern **beide** Felder bedienen: `nextCursor` (aktuell) und
`nextPage` (deprecated, aber das einzige, das ältere Instanzen liefern).
Wer nur eines auswertet, bricht nach der ersten Seite ab und meldet
trotzdem Erfolg.

### Ein Upload ohne Antwort ist nicht gescheitert

Immich antwortet erst, wenn die Datei ganz auf seiner Platte liegt (`fsync`).
Bei mehreren GB auf einer ausgelasteten NAS dauert das Minuten. Gibt der Client
vorher auf (`ReadTimeout`), legt Immich das Asset trotzdem an. `fileops` sucht
es deshalb an der Prüfsumme (`_late_upload`), statt einen Fehler zu melden.
Mit dem Header `x-immich-checksum` antwortet Immich auf bekannten Inhalt sofort
mit `duplicate`, ohne die Datei zu schreiben. Für Tests:
`test_support/late_immich.py`.

### Ein gelöschtes Tag ist 400, nicht 404

Immich 3 beantwortet `DELETE /api/tags/<id>` für ein Tag, das es nicht mehr
gibt, mit **400** „Not found or no tag.delete access“ (ebenso `GET`). Ein
Schlüssel ohne Recht bekommt **403** „Missing required permission“. Ein
grosses Tag zu löschen dauert auf Live länger als 30 s. Der zweite Versuch
nach der Zeitüberschreitung findet das Tag dann nicht mehr (v3.8.2).
`delete_tag` prüft bei 400 deshalb die Liste der Tags.

## Vor jedem Fix

Mantra:
1. **Was sagt die DB?** `python3 -c "import sqlite3; …"` auf
   `dataLiveSystem/mediaassistant.db` (für Live-Bugs) oder
   `data/mediaassistant.db` (für Dev). Suche relevante Job-Rows
   und ihren `step_result`.
2. **Was sagen die system_logs?** `SELECT … FROM system_logs WHERE
   message LIKE '%MA-2026-XXXX%'`. Zeitlinie rekonstruieren.
3. **Welcher Code-Pfad genau?** Nicht raten — `Read` und `Grep`
   bis du den exakten Branch siehst.
4. **Reproducer schreiben** — siehe oben.
5. **Erst dann fix.**

## Release-Workflow

1. `backend/version.py`: `VERSION` und `VERSION_DATE` bumpen.
2. `CHANGELOG.md`: neuen Eintrag oben einfügen, Format siehe oben.
3. **Wenn ein vollständiger Test-Lauf gemacht wurde:** neue Spalte in
   `TESTRESULTS.md` einfügen (Datum, Release, Commit, pro Test-Skript
   Pass/Fail-Counts). **Nur abstrakte Zahlen — keine personenbezogenen
   Daten, keine echten Datei-Inhalte, keine Mail-Adressen, Hostnames,
   IP-Adressen, GPS-Koordinaten oder Immich-Asset-IDs.**
4. Nur die geänderten Files stagen (kein `git add -A`!).
5. Commit-Message als HEREDOC, signiert mit
   `Co-Authored-By: Claude Opus 5 <noreply@anthropic.com>`
   wenn der Code per AI-Agent kam.
6. **Beide Remotes pushen** — origin (Gitea) UND github:
   ```bash
   git push origin master
   git push github master
   ```
7. **Tag erstellen + auf BEIDE Remotes pushen**:
   ```bash
   git tag -a v2.X.Y -m "kurze Release-Notes hier"
   git push origin v2.X.Y
   git push github v2.X.Y
   ```
   Der GitHub-Action `docker-publish.yml` baut bei jedem `v*`-Tag-Push
   automatisch das Docker-Image und published es als `:2.X.Y` UND
   `:latest` auf `ghcr.io/marcohediger/mediaassistant`. Ohne Tag passiert
   nichts — git-Push allein reicht nicht.

   **Spiegel in die Gitea-Registry.** Ein zweiter Job (`mirror-to-gitea`)
   kopiert das fertige Image nach `<gitea-host>/mediaassistant/mediaassistant`
   — kein zweiter Build, identischer Digest. Er läuft nur, wenn in den
   GitHub-Repo-Einstellungen gesetzt ist:

   | Art | Name | Inhalt |
   |---|---|---|
   | Variable | `GITEA_REGISTRY` | Hostname der Gitea-Instanz (steht bewusst **nicht** in der Datei) |
   | Variable | `GITEA_REGISTRY_USER` | Gitea-Benutzer, z. B. `AI-DEV` |
   | Secret | `GITEA_REGISTRY_TOKEN` | Gitea-Token mit `write:package` |

   Fehlt `GITEA_REGISTRY`, wird der Job übersprungen; der Haupt-Build ist
   davon nie betroffen. **Manueller Ersatz**, falls der Automat nicht
   konfiguriert ist (Token aus `git remote get-url origin`):
   ```bash
   docker buildx imagetools create \
     --tag <gitea-host>/mediaassistant/mediaassistant:2.X.Y \
     --tag <gitea-host>/mediaassistant/mediaassistant:latest \
     ghcr.io/marcohediger/mediaassistant:2.X.Y
   ```
   Die Gitea-Pakete sind **privat** (Organisation ist privat). Wer von dort
   zieht, braucht einmalig `docker login <gitea-host>` mit einem Token, der
   `read:package` darf.
8. **GitHub Release UND Gitea Release erstellen** (Pflicht — sonst bleibt
   das `Latest`-Badge auf der alten Version stehen). Ein Tag-Push allein
   reicht nicht; Releases sind eine separate API-Resource.

   GitHub über `gh` (auf dem Entwicklungsrechner angemeldet, `gh auth
   status`; der `github`-Remote ist ein SSH-Deploy-Key und darf keine
   Releases anlegen). Nie einen Token in die Befehlszeile oder den Chat:
   ```bash
   gh release create v2.X.Y -R marcohediger/mediaassistant \
     --title v2.X.Y --notes-file <changelog-auszug.md> --latest
   ```

   Gitea via API (Credentials aus `git remote get-url origin`):
   ```bash
   CREDS=$(git remote get-url origin | sed -n 's|.*://\([^@]*\)@.*|\1|p')
   curl -X POST https://<gitea-host>/api/v1/repos/MediaAssistant/ma-core/releases \
     -u "$CREDS" -H "Content-Type: application/json" \
     -d '{"tag_name":"v2.X.Y","name":"v2.X.Y","body":"<changelog-text>",
          "draft":false,"prerelease":false}'
   ```

   Tipp: lass dir vom CHANGELOG.md per Python den passenden Body
   extrahieren statt manuell zu kopieren. Dann sind beide Releases
   konsistent mit dem CHANGELOG.

9. **Niemals** `--no-verify`, `--force`, `--amend` ohne explizite
   User-Erlaubnis. Niemals interaktive git-Modi (`-i`).

## Was NICHT tun

- ❌ Tests mit Mocks schreiben, wenn dev real verfügbar ist.
- ❌ Fix vor Reproducer.
- ❌ Aggressive Fallbacks/Validierungen für Zustände, die nicht
  passieren können. Nur an System-Grenzen validieren (User-Input,
  externe APIs).
- ❌ Hilfsfunktionen für einmalige Operationen.
- ❌ Backwards-Compat-Shims für Code, den du sowieso ändern darfst.
- ❌ Force-push, --amend (außer auf User-Wunsch), --no-verify.
- ❌ Den Dev-Container nach Tests stoppen.
- ❌ Code-Kommentare auf Deutsch.
- ❌ Speculative Features ("falls der User später X braucht").
- ❌ User-facing Strings hardcoden — `i18n/de.json` + `i18n/en.json`
  ergänzen.

## Wichtige Live-Vorfälle als Referenz

| Job | Was war | Fix-Version |
|---|---|---|
| `MA-2026-28123` (IMG_3140.HEIC) | Retry hat die Datei via IA-10-Cleanup gelöscht | v2.28.28 |
| `MA-2026-15415`, `-23077`, `-22930` | Endlos-Retry-Loop nach verschwundener Inbox-Datei | v2.28.28 |
| `MA-2026-X` (file-storage) | Retry strandete Datei in `reprocess/`, kam nie zurück nach `library/` | v2.28.29 |
| Bulk-Retry exhausted DB-Pool (33 parallele tasks → pool=15) | Pool-Tuning auf 20/40, sequentiell statt parallel | v2.28.7 |
| Race: 5 Aufrufer von `run_pipeline` | atomic claim via `UPDATE … WHERE status='queued'` | v2.28.2 |
| Folge-TOCTOU bei `retry_job` zwei Commits | transienter Lock-State `error → processing → queued` | v2.28.3 |
| `MA-2026-28103` (IMG_2499.HEIC) | Zirkuläre Duplikat-Erkennung: Retry wurde Duplikat seines eigenen Duplikats | v2.28.43 |
| `MA-2026-0209` | "Dieses behalten" → IA-02 flaggte Job sofort wieder als Duplikat | v2.28.61 |
| 6554 defekte Sidecars | v2.28.13-Bug: ExifTool `.tmp` Extension → binäre Bild-Kopien statt XMP | Ext. Tool `ma-sidecar-repair` |
| Immich + Geocoding melden beide 403 | Geocoding: fehlender User-Agent an Nominatim (echter Bug). Immich: **kein** MA-Bug — der Reverse Proxy blockte den Container, Fix war `immich.url` auf `http://immich_server:2283`. Ein 403 mit HTML-Body kommt nicht von Immich. | v2.32.1 / v2.32.10 |
| Filewatcher, Poller und Worker standen still | Slice-Ersetzung löschte `_recover_immich_error_jobs`; `start_filewatcher` warf NameError. Drei Releases lang **keine einzige Meldung** — gefunden über die Diagnose-API. Seither hüllt `_supervise` jeden Task ein. | v2.32.9 |
| 4 Wochen Immich-Uploads nie verarbeitet | `immich.last_poll` wurde auch nach einem gescheiterten Abruf weitergestellt und übersprang genau diese Assets. Aufgeholt per Cursor-Rückdrehung über die ganze Historie. | v2.32.4 |
| 52 dauerhaft blockierte Jobs | Hingen an einem alten Immich-Fehler und wurden nie erneut versucht. | v2.32.4 |
| Fremdes Immich-Asset hätte gelöscht werden können | `safe_upload_asset` rief bei einem Duplikat `delete_asset(force=True)` auf die **bestehende** Asset-ID. Seither wird `status` gelesen und `orphan_id` nur bei `status != "duplicate"` gesetzt. | v2.32.5 |
| Tag-Entfernung meldete Erfolg, war aber unvollständig | `list_tag_assets` folgte nur `nextCursor`; ältere Instanzen liefern nur `nextPage`. Es wurden je Tag nur die ersten 1000 Zuordnungen entfernt. | v2.32.16 |
| `MA-2026-72262` … `-72292` | Grosse Kopie in den Eingang auf denselben Platten: Schreibzugriffe der Datenbank warteten über 10 min, 23 Jobs endeten als Fehler („database is locked“, „locking protocol“) | v3.8.4 |
| `MA-2026-72281` (CIMG7177.JPG) und 9 weitere | Datei eines Fehler-Jobs neu eingelesen; IA-02 prüfte beim Original nur „liegt an seinem Pfad eine Datei“ — die des neuen Jobs. Neuer Job wurde Duplikat seiner eigenen Datei, Retry des alten Jobs fand nichts | v3.8.5 |
| `MA-2026-93489` (WP_20150129_002.jpg) | Datenbank blockiert mitten im Ersetzen in Immich: Job geparkt, aber die Operation blieb im Protokoll offen — jeder weitere Lauf und Retry scheiterte an „bereits eine Operation offen“, bis die App neu startete | v3.11.2 |
| `MA-2026-95430` (Video, 4,7 GB) | Immich antwortet erst, wenn die Datei auf der Platte liegt; MediaAssistant gab nach 120 s auf, Immich legte sie trotzdem an, jeder Retry lief in dieselbe Grenze | v3.11.6 |
| SSO-Anmeldung führt zurück auf die Anmeldeseite | SSO-Server auf demselben ausgelasteten NAS, Antwort nach 33 bis über 90 s; MediaAssistant gab nach 5 s auf (Standard von httpx) und sagte nichts | v3.11.8 |
| `MA-2026-4005`, `-53750` und rund 6400 Zuordnungen | „Schreibweisen zusammenführen“ hielt ein normales Tag für einen Ort, sobald genau ein Ort gleich hiess („Wald“, „Stadt“); der Vorschlag war angehakt | v3.11.9 |
| `MA-2026-111051`, `-111053`, `-111323`, `-111330` | NAS ausgelastet, Schritte über 15 min: Der Watchdog prüfte nur, ob die Datei an `original_path` liegt, und meldete Jobs als Fehler, deren Datei MediaAssistant selbst schon nach Immich, in den Papierkorb oder in den Duplikat-Ordner verschoben hatte | v3.11.10 |
| `MA-2026-125015` / `-125016` und fünf weitere Paare | Gleiche Dateien gleichzeitig in IA-02: jede nahm die andere als Original, solange deren Datei noch auf dem Weg in den Duplikat-Ordner war; keine wurde abgelegt | v3.11.12 |
| 30 Bilder eines Ordners der alten Ablage, 146 insgesamt | „Automatisch bereinigen“ hielt Serienbilder derselben Kamera (pHash-Abstand 0) für Fassungen desselben Bilds und behielt nur eines; die Prüfung der alten Ablage sagte nur „Nicht in Immich“ | v3.12.0 |
| `MA-2026-92394` / `-92401` und 70 weitere | Zwei Spender teilten sich eine Datei im Duplikat-Ordner (gleicher Name, gleicher Inhalt, zusammengelegt); beim Auflösen hielten sie sich gegenseitig die Datei, beide Jobs gelöscht, die Datei blieb ohne Job liegen | v3.10.1 |

Weitere Details siehe `CHANGELOG.md`.

## Duplikat-System (seit v2.28.44, Auflösung ab 3.0)

### Quality-Score (`_quality_score()` in `step_ia02_duplicates.py`)
Vergleichbarer Tuple-Score für Duplikat-Paare:
```
(format_score, file_size_log, pixel_count, metadata_score, -job_id)
```
- **Format:** RAW(5) > HEIC(4) > TIFF(3) > JPEG(2) > PNG/WebP(1)
- **Dateigrösse:** log2-skaliert (~7% Toleranz), grösser = besser
- **Pixel:** width × height
- **Metadaten:** GPS(+2), EXIF(+1), Datum(+1), Kamera(+1), Keywords(+1-5), Description(+2)
- **Job-ID:** negativ → älterer Job (Original) gewinnt bei Gleichstand

### Batch-Clean Quality (`POST /api/duplicates/batch-clean-quality`)
- Verarbeitet exakte SHA256-, RAW+JPG- und pHash-0-Treffer
- Behält pro Gruppe den besten Quality-Score
- Merged Metadaten (GPS, Datum, Keywords, Description, Ordner, Alben) von schlechteren
- Lässt Gruppen aus, in denen dieselbe Kamera zwei Bilder zu verschiedenen Zeiten
  aufgenommen hat (`series_review`, ab 3.12.0), auch bei pHash-Abstand 0: Es sind
  eigene Bilder einer Serie, keine Fassungen desselben Bilds
- Gleicher Kern wie "Dieses behalten": `_resolve_duplicate_group` (siehe unten)

### Auflösung einer Gruppe (ab 3.0: beanspruchen, prüfen, Papierkorb)

`routers/duplicates.py` `_resolve_duplicate_group` — für "Dieses
behalten" und Batch-Clean gleich, in fester Reihenfolge (R-04, R-09, R-10a):

1. **Beanspruchen:** alle Mitglieder atomar von ihrem gesehenen Status auf
   `resolving` (`UPDATE … WHERE status = gesehen`), der Plan steht in
   `step_result['resolving']`. Ist ein Mitglied `queued`, `processing` oder
   schon `resolving`, wird nichts angefasst. Der Start wird geloggt, bevor
   sich etwas ändert.
2. **Prüfen:** Das behaltene Exemplar muss jetzt verifizierbar sein
   (Register, sonst die alten Felder beim ersten Zugriff registriert).
   Fehlt es, wird nichts gelöscht und der Anspruch zurückgegeben.
3. **Spender in den Papierkorb:** ihre eigenen Exemplare über `fileops`
   (Set-Papierkorb bzw. Immich-Papierkorb), Sidecar mit; ein Asset, das der
   behaltene Job oder ein Job ausserhalb der Gruppe nutzt, bleibt.
4. **Behaltener Job:** ein behaltenes Duplikat kommt über
   `prepare_job_for_reprocess` nach `reprocess/` und in die Warteschlange
   (IA-03 … IA-06 vom Analyse-Spender übernommen, IA-02 als `skipped`
   injiziert, IA-07 schreibt neu, IA-08 legt ab). Ein behaltenes Original
   (`done`/`review`) bekommt Tags, Ordner, Alben und — nur wo der Nutzer
   keine eigene geschrieben hat — die Beschreibung direkt in Immich
   (`_apply_merge_in_immich`).
5. **Endzustand in einem Commit:** Spender bekommen Status `deleted`
   (`error_message` "Duplicate deleted (…). Kept: …", `file_hash`, `phash`,
   `immich_asset_id`, `target_path` geleert); die Zeile bleibt (R-26). Ein
   Spender, dessen Exemplar `fileops` nicht wegräumen konnte, behält seinen
   Status.

Stürzt die App dazwischen ab, bleiben die Mitglieder `resolving` mit ihrem
Plan; `resume_interrupted_resolutions()` (Start und Duplikat-Seite) führt
ihn erneut aus — jeder Schritt darf zweimal laufen.

**Ganze Gruppe löschen** (`_delete_group`, Knopf „Alle löschen“, ab 3.8.3):
gleiches Beanspruchen ohne behaltenes Mitglied, Plan mit `action: "delete"`,
jedes Mitglied wie ein Spender über `_retire_donor`. Die Seite schickt die
angezeigten Mitglieder mit; weicht die Gruppe davon ab, wird nichts gelöscht.

### Vollständiger Daten-Merge (`_merge`)

Beim Auflösen werden GPS, Datum, Stichwörter, Beschreibung, Ordner und
Alben aller Spender auf den behaltenen Job übertragen.

**IA-02 step_result Felder:**
- `folder_path` — roher relativer Inbox-Ordner des behaltenen Jobs
- `donor_folder_paths` — rohe relative Ordner der Spender. Ordner werden
  als Pfade zusammengeführt, nicht als fertige Tags; was daraus wird
  (Tags, Alben), entscheidet das Set des behaltenen Jobs beim Schreiben
  (`folder_path.folder_targets()`). Die Ordner-Optionen sind pro Set,
  siehe [`docs/IMMICH_ORDNERSTRUKTUR.md`](docs/IMMICH_ORDNERSTRUKTUR.md).
- `donor_albums` — Alben der Spender-Assets (Alben des Nutzers, kommen
  unabhängig von den Ordner-Optionen mit)
- `folder_tags`, `own_album` — nur noch von Jobs aus der Zeit vor
  `folder_path`

**Spender-Alben, Fallback-Kette:**
1. `get_asset_albums()` — Spender hat ein Immich-Asset
2. `IA-08.immich_albums_added` — Spender lief durch die Pipeline
3. `folder_tags[-1]` — alter Spender ohne `folder_path`, nur wenn das Set
   Ordner-Alben will

Was übernommen wurde, steht in `step_result['dup_merge']` (R-20).

### CSV-Retry Input (`/app/data/csv-retry/`)
- CSV mit `filename`-Spalte → Filewatcher erkennt → passende Jobs auf `queued`
- Verarbeitete CSVs werden nach `csv-retry/done/` verschoben
- Generischer Bulk-Retry-Mechanismus (nicht nur für Ghost-Tags)

### Externe Tools
| Tool | Repo | Zweck |
|---|---|---|
| `ma-sidecar-repair` | [GitHub](https://github.com/marcohediger/ma-sidecar-repair) / Gitea `MediaAssistant/ma-tools-sidecar-repair` | Defekte XMP-Sidecars reparieren (v2.28.13-Bug) |
| `ma-ghost-tag-detect` | [GitHub](https://github.com/marcohediger/ma-ghost-tag-detect) / Gitea `MediaAssistant/ma-tools-ghost-tag-detect` | Ghost-Tags erkennen → CSV für csv-retry |

### Immich Sidecar-Sync (getestet April 2026, Immich v2.6.3)
| Richtung | Verhalten |
|---|---|
| .xmp → Immich DB (Force Sync) | **ERSETZEND** — Tags aus .xmp ersetzen DB-Tags |
| Immich DB → .xmp (SidecarWrite) | Nur Description, NICHT dc:subject (Tags) |
| Unveränderte .xmp + Sync | Übersprungen (mtime-Check) |
