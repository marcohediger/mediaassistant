# Funktionskatalog — MediaAssistant Backend

> **Referenzliste der wichtigsten Funktionen.** Vor jeder neuen Funktion
> MUSS dieses Dokument geprüft werden:
> 1. Gibt es die Funktion schon? → **Benutzen, nicht neu schreiben.**
> 2. Gehört sie in ein shared Modul? → **Dort erstellen, hier eintragen.**
> 3. Neue Funktion nötig? → **Prüfen ob sie shared sein soll** — nicht lokal
>    in einem Router/Step.

## Pflicht-Regeln

- **Jede Dateioperation geht durch `fileops.py`** — verschieben, kopieren,
  herunterladen, hochladen, ersetzen, Metadaten schreiben, in den
  Papierkorb legen, wiederherstellen, verwerfen, lokal und in Immich.
  `fileops` schreibt das Protokoll (`file_ops`), führt das Register
  (`file_copies`, `asset_refs`) und legt in den Papierkorb statt zu löschen.
- **Bausteine nur innerhalb von `fileops.py`:** `safe_file.safe_move`,
  `file_operations.safe_remove` / `safe_remove_with_log`,
  `immich_client.upload_asset` / `download_asset` / `delete_asset` /
  `trash_asset` / `restore_asset` / `lock_asset`, `os.remove`,
  `os.rename`, `shutil.move`, `shutil.rmtree`, exiftool
  `-overwrite_original` (ausser im Writer von `fileops.write_metadata`).
  `test_no_direct_file_ops.py` meldet jede andere Verwendung mit
  Datei:Zeile; Ausnahmen nur begründet in dessen `ALLOWLIST`.
- **`jobs.step_result` schreibt nur `runs.py`** (abgeleitete Sicht der
  `module_runs`); `test_no_direct_step_result.py` wacht darüber. Vorlagen
  und Skripte lesen den Status der Module über `job_view.module_blocks()`.
- **Regeln, Kategorien, Basis-Pfad, Ordner-Optionen, OCR und Schreibmodus**
  eines Jobs kommen aus seinem Set (`sets.py`) — nie aus der globalen Config.
- **Kein raw `httpx`-Call an Immich-Endpoints** in Routers/Pipeline — über
  `immich_client.py` (und für Dateien über `fileops.py`).
- **Eingänge, Retry-Knöpfe und Reparaturen setzen einen Job auf `queued`**;
  `run_pipeline` startet nur `worker.py`.
- **Knöpfe mit längerer Arbeit** (Dateien, Immich) laufen über
  `user_actions.start()`; der Request prüft und beansprucht nur.

---

## fileops.py — der Weg für Dateioperationen

> Jede Operation: Zeile `intent` im Protokoll vor der Operation, genau
> einmal `done`, `failed` oder `reconciled`. Nie überschreiben; löschen nur,
> wenn ein anderes, jetzt geprüftes Exemplar desselben Inhalts existiert und
> kein anderer Job darauf verweist.

| Funktion | Signatur | Beschreibung |
|---|---|---|
| `move` | `async (job, src, dst, *, actor, kind=None, expected_sha256=None, sep=…, run_id=None) -> OpResult` | Kopieren, SHA-256 am Ziel prüfen, eintragen, dann Quelle entfernen. Belegter Name → Zähler, gleicher Inhalt → wiederverwendet. |
| `copy` | `async (job, src, dst, *, actor, kind="work", …) -> OpResult` | Kopie, die dem Job gehört; gleiche Namensregeln wie `move`. |
| `download` | `async (job, asset_id, dst_dir, *, actor, filename=None, kind=…, api_key=None, …) -> OpResult` | Immich-Original in eine eigene Arbeitskopie (R-03). |
| `upload` | `async (job, src, *, actor, albums=None, sidecar=None, api_key=None, restore_trashed=…, expected_sha256=None, run_id=None) -> OpResult` | Lokales Exemplar nach Immich, dort prüfen, Asset eintragen. |
| `replace` | `async (job, old, new_src, *, actor, tags=None, description=None, drop_tags=…, albums=None, sidecar=None, api_key=None, …) -> OpResult` | Immich-Asset durch neue Version ersetzen: erst hochladen und prüfen, dann übertragen, altes Asset in den Papierkorb von Immich (S7, R-18). |
| `write_metadata` | `async (job, target, writer, *, actor, expected_sha256=None, run_id=None) -> OpResult` | Inhalt einer Datei absturzsicher ändern: `writer(path)` (z. B. exiftool) arbeitet auf einer privaten Kopie, die atomar getauscht wird (R-10f). |
| `trash` | `async (job, target, *, actor, reason, allow_last_copy=False, expected_sha256=None, run_id=None) -> OpResult` | Lokales Exemplar in den Papierkorb des Sets (`<Basis-Pfad>/.papierkorb/<Datum>/<debug_key>/`). |
| `trash_blockers` | `async (job, target, *, allow_last_copy=False) -> list[str]` | Warum `job` das Exemplar nicht in den Papierkorb legen darf; leer = erlaubt. |
| `trash_asset` | `async (job, target, *, actor, reason, allow_last_copy=False, api_key=None, run_id=None) -> OpResult` | Immich-Asset in den Papierkorb von Immich (`force=false`), Regeln wie `trash`. |
| `restore` | `async (copy_id=None, *, op_id=None, dst_dir=None, actor=…) -> OpResult` | Exemplar aus dem Papierkorb zurück (alter Ort oder freier Name daneben); Immich-Exemplare über `restore_asset`. |
| `restore_asset` | `async (copy_id, *, actor=…, api_key=None) -> OpResult` | Asset aus dem Papierkorb von Immich zurückholen und prüfen. |
| `lock_asset` | `async (job, target, *, actor, api_key=None, run_id=None) -> OpResult` | Asset in den gesperrten Ordner von Immich (NSFW); im Register `locked`, nicht „verloren“. |
| `discard` | `async (job, target, *, actor, reason) -> int` | Abgeleitete Datei endgültig weg, ohne Papierkorb: `temp` immer, `work` nur, wenn ein anderes Exemplar jetzt geprüft ist. |
| `purge_trash` | `async (older_than_days=TRASH_RETENTION_DAYS, *, actor=…, immich=…)` | Lokalen Papierkorb nach 30 Tagen leeren (Zeile `purge`); in Immich nie `force`. |
| `trash_maintenance` | `async (shutdown_event, *, first_delay_s=…, interval_s=…)` | Täglicher Hintergrund-Task: Papierkorb leeren, von Immich geleerte Assets nachtragen, offene Operationen abgleichen. |
| `remove_archive_file` | `async (path, *, size, mtime_ns, sha1, asset_id, actor, reason)` | Datei der alten Ablage endgültig löschen, weil Immich ihren Inhalt hält (`archive_check.py`). |
| `remove_empty_archive_dirs` | `async (dirs, *, stop_at, actor) -> list[str]` | Ordner der alten Ablage, die das Löschen leer gelassen hat. |
| `register_existing` | `async (job, kind, location, sha256=None, size=None, *, verified=…, checksum=None, take_over=…, intake=…)` | Exemplar eintragen, das ohne `fileops` ins System kam (Inbox-Scan, Asset in Immich); auf der Platte ändert sich nichts. |
| `verify` | `async (copy, *, actor=…) -> FileCopy` | Exemplar gegen das Register neu hashen; fehlt es, Zustand `missing`. |
| `copies` | `async (job, states=("present",)) -> list[FileCopy]` | Exemplare, die dem Job gehören. |
| `add_ref` / `drop_ref` | `async (job, kind, location)` | Verweis eines Jobs auf ein Exemplar, das ihm nicht gehört (geteiltes Immich-Asset). |
| `immich_copy` | `async (job, asset_id, *, check=True) -> FileCopy` | Register-Zeile des Immich-Assets eines Jobs (bei Bedarf aus den Job-Feldern eingetragen). |
| `transfer` | `async (target, to_job, *, actor, reason) -> FileCopy` | Besitz eines Exemplars übertragen (Duplikat-Auflösung: behaltener Job übernimmt das Asset eines Spenders). |
| `locked_by_ma` | `async (job_id, asset_id) -> bool` | Hat IA-08 das Asset dieses Jobs in den gesperrten Ordner gelegt? |
| `last_result` | `async (job, ops, *, src=None, since=None) -> str \| None` | Wo die jüngste fertige Operation den Inhalt hingelegt hat, falls noch vorhanden — für einen Schritt, der nach einem Absturz neu läuft (R-10c, R-10e). |
| `taken_from` | `async (job, src, *, since=None) -> Taken \| None` | Welche eigene Operation (`move`, `trash`, `purge`) die Datei von `src` weggeräumt hat; None = nicht MediaAssistant. Trennt „selbst verschoben“ von „Datei fehlt“ (Watchdog, IA-02, IA-08; 3.11.10). |
| `reconcile_open_intents` | `async (*, older_than_s=0.0, job_ids=None, op_ids=None)` | Offene `intent`-Zeilen gegen Platte und Immich abgleichen; löscht nie eine Quelle. |
| `settle_abandoned` | `async (job) -> list[dict]` | Liegen gebliebene offene Operationen eines Jobs abgleichen, bevor er läuft bzw. seine Datei für einen neuen Lauf vorbereitet wird (3.11.2). |
| `prune_empty_dirs` | `async (job, start_dir, stop_at, *, actor) -> list[str]` | Ordner, die ein Verschieben leer gelassen hat, nach oben bis vor `stop_at` entfernen (R-23); `prune_empty_dirs_blocking` ist die blockierende Variante. |
| `OpResult` | Klasse | Ergebnis einer Operation (u. a. `location`, `asset_id`). |
| `FileOpError` / `FileOpRefused` / `FileOpBusy` / `StorageUnavailable` / `FileOpFailed` | Ausnahmen | Basis / Regel verbietet es (nichts angefasst) / andere Operation auf derselben Quelle offen / Laufwerk nicht nutzbar (Pipeline pausiert) / versucht und gescheitert. |

---

## file_operations.py — Hilfsfunktionen rund um Dateien

> Keine destruktiven Operationen mehr ausser den Alt-Primitiven
> `safe_remove` / `safe_remove_with_log` (nur in der `ALLOWLIST` von
> `test_no_direct_file_ops.py`).

| Funktion | Signatur | Beschreibung |
|---|---|---|
| `sha256` | `(path: str) -> str` | SHA-256 Hash (64 KiB Chunks). **Einzige Implementierung.** |
| `resolve_filename_conflict` | `(directory, filename, separator="_") -> str` | Eindeutiger Pfad: hängt `_1`, `+1` etc. an bis frei. |
| `safe_remove` | `(path, *, missing_ok=True) -> bool` | Alt-Primitive: Datei löschen ohne Exception. Nicht neu verwenden. |
| `safe_remove_with_log` | `(path) -> list[str]` | Alt-Primitive: Datei + `.log`-Sidecar löschen. Nicht neu verwenden. |
| `get_duplicate_dir` | `async (job) -> str` | Duplikat-Verzeichnis unter dem Basis-Pfad des Job-Sets (`library.path_duplicate`, Standard `error/duplicates/`), erstellt falls nötig. |
| `resolve_filepath` | `async (job) -> str \| None` | Datei des Jobs zum Anzeigen: zuerst ein vorhandenes eigenes Exemplar aus dem Register, sonst `target_path`, dann `original_path`. |
| `job_copies` | `async (job, *, check=True) -> tuple[list, list[str]]` | Exemplare, die ein Job besitzt oder mitbenutzt, als Register-Zeilen (alte Job-Felder beim ersten Zugriff eingetragen). |
| `job_asset_ids` | `(job) -> list[str]` | Immich-Assets, die die Felder des Jobs nennen (`immich_asset_id`, `immich:<id>`). |
| `present_owners` | `async (locations) -> dict` | {Ort: Job-ID des Besitzers} der vorhandenen Register-Zeilen. |
| `sanitize_path_component` | `(value) -> str` | Gefährliche Zeichen entfernen (Path-Traversal). |
| `validate_target_path` | `(target_dir, base_path) -> str` | Pfad innerhalb base_path erzwingen. |
| `parse_date` | `(date_str) -> datetime \| None` | EXIF-Datum parsen (diverse Formate + Timezone). |

Ordner-Tags und -Alben eines Jobs: `folder_path.folder_options` /
`folder_targets` (siehe unten).

---

## safe_file.py — Baustein von fileops

| Funktion | Signatur | Beschreibung |
|---|---|---|
| `safe_move` | `(src, dst, context="") -> str` | Copy+Hash-Verify+Delete. Wirft `RuntimeError` bei Fehler. **Nur innerhalb von `fileops.py`** — sonst `fileops.move`. |

---

## thumbnail_utils.py — Thumbnail-Erzeugung

> **Pflicht:** Thumbnails und Bild-Konvertierung nur über diese Helper.

| Funktion | Signatur | Beschreibung |
|---|---|---|
| `generate_thumbnail` | `(filepath, max_size=THUMB_SIZE) -> bytes \| None` | JPEG-Thumbnail generieren (HEIC, RAW, Video, PIL-Formate). |
| `heic_to_jpeg` | `(filepath) -> bytes \| None` | HEIC → JPEG via heif-convert. |
| `video_to_jpeg` | `(filepath, max_size=THUMB_SIZE) -> bytes \| None` | Video-Frame via ffmpeg extrahieren (bei 1 s, sonst das erste). |
| `raw_to_jpeg` | `(filepath) -> bytes \| None` | RAW PreviewImage via ExifTool extrahieren. |
| `THUMB_SIZE` | `(400, 400)` | Default Thumbnail-Grösse. |
| `PREVIEW_SIZE` | `(1200, 1200)` | Preview-Grösse. |

---

## immich_client.py — Immich API

> **Pflicht:** Kein raw `httpx`-Call an Immich-Endpoints in Routers/Pipeline.
> Alles über diese Helper. Funktionen, die Dateien oder Assets anlegen,
> löschen oder verschieben, sind **Bausteine von `fileops.py`** (markiert mit
> „nur fileops“).

### Konfiguration

| Funktion | Signatur | Beschreibung |
|---|---|---|
| `get_immich_config` | `async () -> tuple[str, str]` | `(base_url, api_key)` aus Config. |
| `get_user_api_key` | `async (user_id: int) -> str \| None` | Entschlüsselter API-Key eines ImmichUser. |
| `get_immich_web_url` | `async () -> str` | Adresse für Links im Browser („In Immich öffnen“), `immich.public_url` statt der internen `immich.url`. |
| `check_connection` | `async (*, api_key=None) -> tuple[bool, str]` | Verbindungstest. |
| `server_version` | `async () -> Version \| None` | Version des eingestellten Immich; `Version.untested` = Hauptversion neuer als `TESTED_MAJOR`. |
| `_change` | `async (client, url, *, headers, body) -> Response` | Assets ändern: `PATCH`, bei 404/405 `PUT` (Immich vor 3). |

### Upload & Download

| Funktion | Signatur | Beschreibung |
|---|---|---|
| `upload_asset` | `async (file_path, album_names=None, *, sidecar_path=None, api_key=None, checksum=None) -> dict` | Upload + Album-Zuordnung + Sidecar, mit Metadatum `mediaassistant`. `checksum`: bekannter Inhalt wird sofort als `duplicate` beantwortet. `httpx.ReadTimeout` heisst „übertragen, Antwort steht aus“. **Nur fileops** (`fileops.upload`). |
| `download_asset` | `async (asset_id, target_path, *, api_key=None) -> str` | Original auf Disk (Streaming, 1 MB Chunks). **Nur fileops** (`fileops.download`). |
| `get_asset_original` | `async (asset_id, *, api_key=None) -> tuple[bytes, str] \| None` | Original als Bytes + MIME (für HTTP-Proxy). |
| `get_asset_thumbnail` | `async (asset_id, size="thumbnail", *, api_key=None) -> bytes \| None` | Thumbnail-Bytes (`thumbnail` oder `preview`). |
| `get_asset_preview` | `async (asset_id, *, api_key=None)` | Vorschau von Immich (JPEG) mit Content-Type, oder None. |

### Informationen

| Funktion | Signatur | Beschreibung |
|---|---|---|
| `get_asset_info` | `async (asset_id, *, api_key=None) -> dict \| None` | Vollständige Asset-Details (EXIF, Tags). |
| `get_asset_state` | `async (asset_id, *, api_key=None) -> str` | `present`, `trashed` oder `missing` („für diesen Key nicht sichtbar“, auch gesperrte Assets). |
| `asset_exists` | `async (asset_id, *, api_key=None) -> bool` | Existenz-Check (HTTP 200 — auch für ein Asset im Papierkorb). |
| `has_upload_marker` | `async (asset_id, *, api_key=None) -> bool` | Trägt das Asset das Metadatum `mediaassistant` (MAs eigener Upload, Immich 3.x)? |
| `get_asset_albums` | `async (asset_id, *, api_key=None) -> list[str]` | Album-Namen des Assets. |
| `add_asset_to_albums` | `async (asset_id, album_names, *, api_key=None, created=None) -> list[str]` | Asset zu Alben hinzufügen (erstellt falls nötig). Returns Liste der erfolgreich zugewiesenen. |
| `get_recent_assets` | `async (since=None, *, api_key=None) -> list[dict]` | Assets nach Zeitstempel (Poller, `visibility: timeline`). |
| `find_asset_by_checksum` | `async (checksum, *, api_key=None)` | Asset des Kontos mit diesem Inhalt (SHA-1 von Immich). |
| `check_checksums` | `async (checksums, *, api_key=None) -> dict` | Welche Inhalte das Konto hält, auch im Papierkorb (`bulk-upload-check`; alte Ablage). |
| `wait_queues_idle` | `async (queues=…, *, timeout=…, fallback_s=…, api_key=None)` | Warten, bis die Metadaten- und Sidecar-Warteschlangen von Immich leer sind. |

### Modifikation

| Funktion | Signatur | Beschreibung |
|---|---|---|
| `tag_asset` | `async (asset_id, tag_name, *, api_key=None) -> dict` | Flaches Tag hinzufügen (erstellt falls nötig). |
| `untag_asset` | `async (asset_id, tag_name, *, api_key=None) -> dict` | Flaches Tag entfernen. |
| `ensure_tag_path` / `tag_asset_path` / `untag_asset_path` | `async (…path…, *, api_key=None)` | Verschachteltes Tag (`Ordner/…`, Tag-Gruppen) anlegen samt Eltern (`PUT /api/tags`), zuordnen bzw. entfernen — über den vollen Wert. |
| `update_asset_description` | `async (asset_id, description, *, api_key=None) -> dict` | Description setzen. |
| `set_asset_rating` | `async (asset_id, rating, *, api_key=None)` | Bewertung setzen. |
| `archive_asset` | `async (asset_id, *, api_key=None) -> dict` | Archivieren (`visibility: archive`; Legacy-Feld in 3.x wirkungslos). |
| `lock_asset` | `async (asset_id, *, api_key=None) -> dict` | In gesperrten Ordner verschieben. **Nur fileops** (`fileops.lock_asset`). |
| `copy_asset_metadata` | `async (from_id, to_id, *, api_key=None) -> dict` | Alben, Favorit, Shared Links, Stack und Sidecar kopieren. |
| `copy_asset_links` | `async (from_id, to_id, *, sidecar=False, api_key=None)` | `PUT /api/assets/copy` mit ausdrücklichem Sidecar-Schalter (Standard aus, R-18). |
| `trash_asset` | `async (asset_id, *, api_key=None)` | In den Papierkorb von Immich (`force=false`), danach geprüft. **Nur fileops** (`fileops.trash_asset`). |
| `restore_asset` | `async (asset_id, *, api_key=None)` | Aus dem Papierkorb von Immich zurück, danach geprüft. **Nur fileops** (`fileops.restore_asset`). |
| `delete_asset` | `async (asset_id, *, force: bool, api_key=None) -> dict` | Löschen. `force` ist Pflicht, **kein Standardwert**: `True` = endgültig, `False` = Papierkorb. **Nur fileops.** |

### Tags (Server-weit)

> Die `*_assets`-Helper arbeiten auf Tag-Ebene, nicht auf Asset-Ebene.
> `tag_asset`/`untag_asset` bleiben für einzelne Assets.

| Funktion | Signatur | Beschreibung |
|---|---|---|
| `list_tags` | `async (*, api_key=None) -> list[dict]` | Alle Tags des Accounts. Wirft, damit der Aufrufer den Grund melden kann. |
| `count_tag_assets` | `async (tag_id, *, api_key=None) -> int` | Exakte Bildzahl über `POST /search/statistics`. **Nicht** `search/metadata` — dessen `total` beschreibt die Seite, nicht den Treffer. |
| `list_tag_assets` | `async (tag_id, *, api_key=None) -> list[str]` | Alle Asset-IDs eines Tags, blättert bis zum Ende (`nextCursor` **und** `nextPage`). |
| `tag_assets` | `async (tag_id, asset_ids, *, api_key=None) -> None` | Tag an mehrere Assets hängen (`PUT /tags/{id}/assets`). |
| `untag_assets` | `async (tag_id, asset_ids, *, api_key=None) -> None` | Zuordnung lösen, Tag bleibt (`DELETE /tags/{id}/assets`). |
| `delete_tag` | `async (tag_id, *, api_key=None) -> None` | Tag löschen. **Kaskadiert auf Kind-Tags** (`parentId ON DELETE CASCADE`). Ein schon gelöschtes Tag antwortet in Immich 3 mit 400 — dann wird die Tag-Liste geprüft. |

### Fehler & Diagnose

| Funktion | Signatur | Beschreibung |
|---|---|---|
| `fetch_asset_info` | `async (asset_id, *, api_key=None) -> tuple[dict\|None, str]` | Asset-Details **plus** Grund, wenn keine kommen (HTTP-Status mit der Meldung von Immich, Ausnahme, fehlende Konfiguration). |
| `describe_connection_detail` | `(detail, i18n) -> str` | Übersetzt einen Verbindungs-Statuscode in einen lesbaren Satz. |
| `_server_message` | `(resp) -> str` | Fehlertext **nur** aus JSON-Antworten. Verhindert, dass HTML eines Reverse-Proxys als Immich-Meldung durchgeht. |

> **Zwei gemessene Eigenheiten von Immich**, die jeder Aufrufer kennen muss:
> 1. **Der Index hinkt ~2 s nach.** Direkt nach `tag_assets` melden sowohl
>    `count_tag_assets` als auch `list_tag_assets` noch `0`. Wer sofort
>    nachzählt, misst sich selbst — nicht den Server.
> 2. **Gelöschte Tags kommen zurück.** Immich schreibt Tag-Namen in die
>    XMP-Sidecar. Steht der Name dort noch, legt der nächste Einlesevorgang
>    das Tag neu an — mit neuer ID. Tag-Operationen in Immich sind nur
>    dauerhaft, wenn die Sidecar mitgezogen wird.

---

## config.py — ConfigManager

| Methode | Signatur | Beschreibung |
|---|---|---|
| `get` | `async (key, default=None)` | Config-Wert lesen (Cache → DB, auto-Decrypt). |
| `set` | `async (key, value, encrypted=False)` | Config-Wert schreiben. |
| `is_setup_complete` | `async () -> bool` | Ersteinrichtung abgeschlossen? |
| `is_module_enabled` | `async (name) -> bool` | Modul aktiviert? |
| `set_module_enabled` | `async (name, enabled)` | Modul schalten. |
| `seed_from_env` | `async ()` | ENV-Variablen in DB schreiben (nur wenn noch nicht gesetzt). |

---

## system_logger.py — Persistentes Logging

| Funktion | Signatur | Beschreibung |
|---|---|---|
| `log_info` | `async (source, message, detail=None)` | INFO in `system_logs` Tabelle. |
| `log_warning` | `async (source, message, detail=None)` | WARNING. |
| `log_error` | `async (source, message, detail=None)` | ERROR. |

---

## database.py — Datenbank

| Funktion | Signatur | Beschreibung |
|---|---|---|
| `async_session` | Sessionmaker | SQLAlchemy async Session-Factory. |
| `init_db` | `async ()` | Schema + Migrationen + Defaults. |
| `seed_inbox_from_env` | `async ()` | Default-Inbox aus ENV. |

---

## models.py — Datenbank-Modelle

| Klasse | Tabelle | Beschreibung |
|---|---|---|
| `Job` | `jobs` | Pipeline-Job (Status, Pfade, Immich-Asset, Set). AUTOINCREMENT: eine Job-ID wird nie zweimal vergeben (R-26). |
| `Config` | `config` | Key-Value Config (optional verschlüsselt). |
| `Module` | `modules` | Modul-Flags (an/aus). |
| `SystemLog` | `system_logs` | Persistente Log-Einträge. |
| `ProcessingSet` | `processing_sets` | Verarbeitungs-Set: Eingänge, Zeitplan, Ordner-Optionen, Tag-Gruppen, OCR, Schreibmodus, Ziel, Immich Auto-Tagging. |
| `SortingRule` | `sorting_rules` | Sortierregeln eines Sets. |
| `LibraryCategory` | `library_categories` | Kategorien eines Sets (Pfad-Vorlage, Immich-Archiv), eindeutig je `(set_id, key)`. |
| `ImmichUser` | `immich_users` | Immich-Zugänge mit eigenem API-Key (verschlüsselt). |
| `InboxDirectory` | `inbox_directories` | Verzeichnis eines Sets (Pfad, Label, aktiv); gehört genau einem Set. |
| `FileOp` | `file_ops` | Protokoll der Dateioperationen (`intent` → `done`/`failed`/`reconciled`; Trigger verbieten Löschen und Ändern). |
| `FileCopy` | `file_copies` | Register aller Exemplare (Ort, SHA-256, Zustand, zuletzt geprüft). |
| `AssetRef` | `asset_refs` | Jobs, die ein Exemplar mitbenutzen. |
| `ModuleRun` | `module_runs` | Ein Lauf je Modul (nur über `runs.py`). |
| `Rerun` / `RerunItem` | `reruns` / `rerun_items` | Aufträge „Neu ausführen“ und ihre Jobs. |
| `MaintenanceResult` | `maintenance_results` | Letztes Ergebnis je Wartung und Werkzeug (#57), Diagnose `?task=`. |
| `ArchiveFile` | `archive_files` | Datei der alten Ablage und ob Immich ihren Inhalt hält (`archive_check.py`). |

---

## auth.py — Authentifizierung

| Funktion / Klasse | Beschreibung |
|---|---|
| `get_session_secret() -> str` | Session-Secret generieren/laden. |
| `AuthMiddleware` | HTTP-Middleware (`AUTH_MODE` disabled / oidc); notiert jede Anfrage für die Diagnose (`process_stats.note_request`). |

---

## ai_backends.py — KI-Backends (Loadbalancer, Ausfallsicherung)

| Funktion | Signatur | Beschreibung |
|---|---|---|
| `acquire_ai_backend` | `async (exclude=frozenset()) -> contextmanager` | Gibt ein freies Backend (Semaphore-gesteuert), ohne beiseitegestellte; `None`, wenn keins eingeschaltet ist. |
| `chat` | `async (payload, *, timeout, attempts=1, wait=5.0)` | `POST /chat/completions` mit Ausfallsicherung: ein Backend, das nicht antwortet, wird beiseitegestellt, das nächste gefragt; 429 wird abgewartet. |
| `get_total_slots` | `async () -> int` | Verfügbare Slots über alle Backends. |
| `probe` | `async (backend) -> tuple[bool, str]` | Bereit = `/models` antwortet (mit Key) und nennt das Modell. |
| `set_aside` | `() -> list[dict]` | Die gerade beiseitegestellten Backends (Dashboard, Diagnose). |
| `check_model` / `model_caps` / `known_caps` | `async (url, api_key, …)` | Was ein Modell kann (Bild, denkt, Nachdenken abschaltbar), geprüft mit einem Testbild und gemerkt. |
| `auth_headers` / `stored_key` | `(api_key)` / `async (prefix)` | Header mit API-Key; gespeicherter Key von `ai` bzw. `ai2`. |

---

## template_engine.py — Jinja2 Rendering

| Funktion | Signatur | Beschreibung |
|---|---|---|
| `render` | `async (request, template, context=None) -> Response` | Template rendern mit i18n + Theme. |
| `get_ui_settings` | `async () -> dict` | Sprache + Theme aus Config. |

---

## i18n/__init__.py — Internationalisierung

| Funktion | Signatur | Beschreibung |
|---|---|---|
| `load_lang` | `(lang) -> dict` | Sprachdatei laden (cached). |
| `get_text` | `(lang, section, key, default="") -> str` | Einzelnen String übersetzen. |
| `get_section` | `(lang, section) -> dict` | Ganze Sektion. |
| `clear_cache` | `()` | Cache leeren (Dev-Reload). |

---

## version.py

| Name | Beschreibung |
|---|---|
| `VERSION` / `VERSION_DATE` | Version und Datum des Releases. |

---

## main.py — App-Startup

| Funktion | Signatur | Beschreibung |
|---|---|---|
| `lifespan` | `asynccontextmanager` | Startet und beendet die Hintergrund-Tasks: Verarbeitung (Abgleich, Filewatcher), Health-Watcher, Papierkorb (`fileops.trash_maintenance`), Wächter der Event-Loop, Wiederaufnahme der Duplikat-Auflösung; startet `process_stats`. |
| `_supervise` | `async (name, coro)` | Hüllt einen Hintergrund-Task ein und schreibt seinen Tod in die DB. Ohne das stirbt ein Task lautlos: eine Regression liess Filewatcher, Poller und Worker über drei Releases stehen, ohne eine einzige Meldung. **Muss über dem `@asynccontextmanager`-Dekorator stehen**, sonst greift der Dekorator auf `_supervise` statt auf `lifespan`. |
| `_start_processing` | `async (shutdown_event)` | Erst `recovery.reconcile_file_operations()`, dann `start_filewatcher`. |

---

## sets.py — Verarbeitungs-Sets

> **Pflicht:** Regeln, Kategorien, Basis-Pfad, Ordner-Optionen, OCR und
> Schreibmodus eines Jobs kommen aus seinem Set — nie aus der globalen
> Config. Immer über diese Helper.

| Funktion | Signatur | Beschreibung |
|---|---|---|
| `get_set` | `async (session, set_id) -> ProcessingSet \| None` | Set eines Jobs; ohne `set_id` das erste Set. |
| `categories_of` | `async (session, set_id) -> list[LibraryCategory]` | Kategorien eines Sets in ihrer Reihenfolge. |
| `find_category` | `async (session, set_id, *, key=None, label=None)` | Eine Kategorie des Sets nach Schlüssel oder Bezeichnung. |
| `base_path_for` | `async (session, job) -> str` | Basis-Pfad des Job-Sets — auch für `error/` und `error/duplicates/`. |
| `library_roots` | `async () -> list[str]` | Alle Basis-Pfade aller Sets, ohne ineinander liegende (sonst Doppelzählung). |
| `seed_set_defaults` | `(session, set_id, labels=None)` | Standard-Kategorien und -Regeln für ein neues Set (Namen in der Sprache der Inhalte). |
| `copy_set_contents` | `async (session, source_id, target_id)` | Regeln und Kategorien kopieren — in Originalreihenfolge (`ORDER BY id`; der Index auf `(set_id, key)` liefert sonst alphabetisch). |
| `migrate_to_sets` | `async ()` | Einmalige Überführung der globalen Config in Sets, eine Transaktion, Flag `migration.sets_v1`. |

## filewatcher.py — Taktgeber

| Funktion | Signatur | Beschreibung |
|---|---|---|
| `start_filewatcher` | `async (shutdown_event)` | Wiederaufnahme und Einmal-Migrationen (`recovery`), startet Worker und `reruns.feeder`, dann jede Sekunde (`TICK_S`): fällige aktive Sets → Inbox-Scan + Immich-Poll, CSV-Retry. |
| `trigger_manual_scan` | `()` | Lässt alle aktiven Sets sofort laufen, unabhängig von Zeitplan und Intervall. |

## inputs/ — Eingänge (reihen nur ein)

| Funktion | Datei | Beschreibung |
|---|---|---|
| `scan_set` | `inbox.py` | Verzeichnisse eines Sets scannen, neue Dateien mit den Set-Einstellungen einreihen. Fragt die DB nur nach den gefundenen Pfaden; Hash-Cache nach (Grösse, mtime). |
| `poll_set` | `immich.py` | Immich mit dem Zugang des Sets abfragen, Jobs mit `original_path = "immich-pending:<id>"` einreihen. Kein Download. Cursor pro Set, 5 min Überlappung, nach Fehlschlag unverändert. Überspringt MAs eigene Uploads (Register, offene Upload-Absicht, Metadatum `mediaassistant`). |
| `scan_csv_retry` | `csv_retry.py` | Dateinamen aus CSVs in `data/csv-retry/` über `reset_job_for_retry` neu einreihen. |
| `is_within_schedule` | `schedule.py` | `(processing_set) -> bool` — continuous / manual / window / scheduled. |
| `create_job_safe` | `common.py` | Job anlegen mit kollisionsfreiem Debug-Key; `set_id` ist Pflicht. |
| `register_job_source` | `common.py` | Wo der Inhalt eines neuen Jobs liegt, ins Register (`fileops.register_existing`). |
| `needs_immich_download` | `common.py` | Immich-Job, dessen Original fehlt (frisch gepollt oder `/tmp` nach Neustart weg). |
| `scan_directory` / `is_file_stable` | `common.py` | Verzeichnis-Walk ohne Symlinks, Stabilitätsprüfung. |
| `IMAGE_EXTENSIONS` / `VIDEO_EXTENSIONS` / `SUPPORTED_EXTENSIONS` | `common.py` | Die eine Liste der Datei-Typen (Videos inkl. `.mts`, `.m2ts`, `.wmv`, `.webm`). |
| `FFMPEG_VIDEO_INPUT` | `common.py` | ffmpeg/ffprobe nur mit den Demuxern der Video-Container. |

## worker.py — der eine Pipeline-Worker

| Funktion | Signatur | Beschreibung |
|---|---|---|
| `pipeline_worker` | `async (shutdown_event, *, job_ids=None, ignore_pause=False)` | Füllt freie Plätze (`resources.max_jobs()`) mit `queued`-Jobs, Pause, Hänger-Erkennung. Greift laufende Jobs nicht doppelt. Ohne Arbeit fragt er alle `IDLE_POLL_S` (3 s). |
| `fetch_immich_source` | `async (job_id) -> bool` | Lädt das Immich-Original über `fileops.download` in einen `ma_immich_`-Tempordner; gleicher Inhalt schon verarbeitet → `skipped`. |
| `recover_stale_jobs` | `async (running, running_jobs)` | Jobs ohne Heartbeat wieder einreihen (R-11); nach `STALE_MAX_RETRIES` Zeitüberschreitungen Fehler. |
| `_run_job` | `async (job_id, filename, debug_key)` | Download (falls nötig) + `run_pipeline` + Crash-Fallback; parkt den Job bei ausgelasteter Datenbank. |

## recovery.py — einmalig beim Start

| Funktion | Beschreibung |
|---|---|
| `reconcile_file_operations` | Offene Dateioperationen eines Absturzes abgleichen, bevor der Worker startet (`main._start_processing`). |
| `requeue_interrupted_jobs` | `processing` → `queued` (max. `MAX_RESUME_RETRIES = 3` Versuche) — reiht nur ein, verarbeitet nicht. |
| `jobs_alive_elsewhere` | Jobs in `processing`, an denen ein anderer Prozess noch arbeitet (Heartbeat); bleiben unberührt. |
| `recover_immich_error_jobs` | Einmal-Migration: Immich-Fehlerjobs wieder einreihen. |
| `repair_immich_poll_cursor` | Einmal-Migration: Poll-Cursor aller Sets auf den Beginn der Historie. |
| `trash_shared_donor_files` | Einmal-Reparatur (3.10.1): Dateien im Duplikat-Ordner, die nur gelöschte Jobs benutzen → Papierkorb bzw. Spender wieder Fehler. |

## health_watcher.py — Auto-Pause/Resume

| Funktion | Signatur | Beschreibung |
|---|---|---|
| `start_health_watcher` | `async (shutdown_event)` | Background: prüft den Dienst hinter `pipeline.auto_paused_reason` (`services.check`) und setzt fort, sobald er bereit ist. |

## services.py — Dienste der Pipeline (Auto-Pause)

| Funktion | Signatur | Beschreibung |
|---|---|---|
| `down` | `async (resource, exc) -> tuple \| None` | (Grund, Detail), wenn das Scheitern eines Moduls mit diesem Betriebsmittel vom Dienst kommt; `None` = Fehler des Jobs. |
| `check` | `async (reason) -> tuple[bool, str]` | Ist der Dienst hinter einem Grund der Auto-Pause nutzbar? |
| `pause` / `clear` | `async (reason, detail, *, where=…, error=…, tb=…, paths=…)` / `async ()` | Pipeline wegen eines fehlenden Dienstes pausieren (einmal pro Ausfall geloggt) bzw. den Grund vergessen. |
| `paused_for` | `async (resource) -> str \| None` | Der Grund der Auto-Pause, der Module dieses Betriebsmittels anhält; Laufwerk und Datenbank halten jedes Modul an. |
| `db_busy` / `db_detail` | `(exc)` / `(exc, texts)` | Kommt `exc` von einer Datenbank, die keinen Schreibzugriff annahm (ganze Kette)? Detail der Pause. |

## storage.py — Laufwerke der Sets

| Funktion | Signatur | Beschreibung |
|---|---|---|
| `problem` | `async (root, kind) -> Problem \| None` | Warum ein Eingang bzw. Basis-Pfad nicht nutzbar ist (Markierung `.mediaassistant` fehlt, leer gegen das Register, nicht lesbar); ein nutzbarer wird markiert. |
| `down_for_job` | `async (job)` | Erstes nicht nutzbares Laufwerk eines Jobs (Basis-Pfad seines Sets, Ort seiner Datei). |
| `unavailable` | `async (paths)` | Erstes nicht nutzbares Laufwerk unter diesen Pfaden. |
| `check` | `async (i18n) -> tuple[bool, str]` | Prüfung für Health-Watcher und Dashboard. |
| `managed` | `async (path)` | Ordner, in dem MA arbeitet (Eingang, Basis-Pfad, Daten), der `path` enthält oder in ihm liegt; `None` z. B. für die alte Ablage. |
| `adopt` | `async () -> list` | Laufwerke neu markieren, deren Markierung fehlt (Knopf im Dashboard, `POST /api/storage/adopt`). |
| `Checker` | Klasse | Für Wartungs-Scans über viele Jobs: ist das Laufwerk eines Jobs nicht nutzbar? |

## resources.py — Betriebsmittel-Grenzen

| Funktion | Signatur | Beschreibung |
|---|---|---|
| `use` | `async (name, *, priority=…, order=…)` | Eine Einheit von `ai`, `geo`, `immich`, `io` oder `cpu` für den Block halten. |
| `max_jobs` | `async () -> int` | Wie viele Jobs der Worker gleichzeitig laufen lässt (Standard 2 × KI-Slots + 2). |
| `size` / `would_wait` / `snapshot` | | Grösse einer Grenze; müsste eine neue Anfrage warten; Belegung für die Diagnose. |

## user_actions.py — Knöpfe im Hintergrund

| Funktion | Signatur | Beschreibung |
|---|---|---|
| `new` | `(page, action, name, keys=(), *, id=None, lane="files") -> dict` | Aktion beschreiben: Seite, Art, betroffene Debug-Keys, Spur (`files`, `ai`, `archive`). |
| `start` | `(action, work) -> dict` | `work()` im Hintergrund, nach den Aktionen davor in derselben Spur; antwortet sofort. |
| `run` | `async (action, work)` | Dasselbe, aber wartet auf das Ergebnis (Batch-Clean, Wiederaufnahme). |
| `held` | `(keys)` | Wartende oder laufende Aktion auf einem dieser Debug-Keys (Doppelklick abweisen). |
| `status` | `(page, after, key)` | Was läuft und was seit `after` fertig wurde (`GET /api/actions`, Liste „In Bearbeitung“). |
| `answer` / `note` / `told` | | Antwort an den Knopf (JSON für `MA.work.send()`, sonst Redirect mit Meldung). |

## runs.py — Modul-Läufe (einziger Schreiber von `module_runs` und `step_result`)

| Funktion | Signatur | Beschreibung |
|---|---|---|
| `start` / `finish` | `async (session, job, module, *, params, fingerprint, trigger)` / `async (session, job, run, result, *, error)` | Lauf beginnen (Heartbeat) bzw. mit dem Ergebnis schliessen; die Sicht folgt. |
| `enqueue` | `async (session, job, module, *, trigger, params)` | Neuen Lauf einreihen (Neu ausführen, Kaskade). |
| `record` | `async (session, job, module, result, *, trigger, copied_from_run_id, …)` | Ergebnis setzen, ohne das Modul auszuführen (Merge, Wahl des Nutzers). |
| `copy_run` | `async (session, job, source, *, result)` | Lauf eines anderen Jobs übernehmen (Duplikat behalten). |
| `supersede` / `restore` / `apply` | `async (session, job, …)` | Läufe ungültig machen, wiederherstellen bzw. die Sicht an ein Ziel angleichen. |
| `set_values` | `async (session, job, values, *, clear_params, replace)` | Job-Werte (Schlüssel ausserhalb der Module) ändern. |
| `current` / `current_runs` / `all_runs` / `running` | `async (session, job_id, …)` | Aktueller Lauf eines Moduls / je Modul / alle / laufende. |
| `heartbeat` | `async (session, job_id)` | Laufende Läufe als lebendig markieren (R-11). |
| `params_of` / `build_view` / `result_status` | | Laufparameter eines Jobs; `step_result` aus den Läufen bauen; Status eines Ergebnisses. |

## job_view.py — Sicht auf einen Job (nur lesend)

| Funktion | Beschreibung |
|---|---|
| `module_blocks` | Die Module eines Jobs als Blöcke — **einzige Quelle** für Vorlagen und Skripte. |
| `job_runs` | {Job-ID: seine Modul-Läufe}. |
| `status_filter` | Bedingungen des Status-Filters der Job-Liste (inkl. `warning`, `acknowledged`); „Alle Treffer“ nimmt dieselben. |
| `job_ledger` / `job_intake` / `job_copies` / `job_labels` | Protokoll, Eingang, Exemplare, geschriebene Tags und Alben eines Jobs (Job-Seite). |
| `trash_entries` / `trash_counts` | Papierkorb-Ansicht. |
| `copies_to_check` / `open_intent_sources` / `unregistered_files` | Bestandsprüfung. |
| `back_link` / `safe_back` / `job_page_url` | Zurück-Link der Job-Seite (nur eigene Seiten). |

## reruns.py — Aufträge „Neu ausführen“

| Funktion | Beschreibung |
|---|---|
| `create` | `POST /api/reruns`: Auswahl auflösen, ein Eintrag pro geeignetem Job. |
| `feeder` | Hintergrund-Task neben dem Worker: bereitet Einträge vor (`pipeline/rerun.py` `prepare`) und reiht ein, höchstens die Hälfte der Job-Plätze. |
| `describe` / `active` / `cancel` | `GET /api/reruns/{id}`, `GET /api/reruns/active`, `POST /api/reruns/{id}/cancel`. |
| `reset_interrupted` | Beim Start: abgebrochene Vorbereitungen zurück auf `pending`. |

## folder_path.py — Ordnerstruktur → Tags und Alben

| Funktion | Beschreibung |
|---|---|
| `folder_options` | Ordner-Optionen des Job-Sets (`folder_tag_mode` none/flat/legacy/nested, `folder_albums`); nur für Dateien aus einem Verzeichnis. |
| `folder_targets` | Tags und Alben, die die Datei tragen soll — eigener Ordner plus `donor_folder_paths`, dazu `donor_albums`. |
| `folder_path_of` | Roher relativer Ordner eines Jobs (IA-02, sonst Ort der Datei, sonst Protokoll). |
| `relative_folder` / `levels` / `tag_path` / `album_name` | Ordner relativ zum Eingang; bereinigte Ebenen; verschachtelter Tag-Wert; Album-Name. |
| `legacy_tags` / `legacy_album_name` | Das alte Verhalten unverändert (jedes Wort, alle Ebenen). |
| `is_folder_tree` / `is_tag_path` | Ist ein Wert ein verschachteltes Ordner-Tag bzw. ein Pfad, den MA als Baum schreibt? |

## tag_groups.py — Tag-Gruppen

| Funktion | Beschreibung |
|---|---|
| `enabled` | Hat das Set des Jobs Tag-Gruppen an? |
| `grouped_tags` | Alle Tags einer Datei unter den fünf Wurzeln, Inhalts-Tags der KI flach. |
| `content_tags` / `place_path` / `path` / `level` | Flache Inhalts-Tags; Ortspfad (Land/Ort/Quartier); Pfad aus Wurzel und Ebenen; eine Ebene bereinigt. |
| `flat_words` | Flache Stichwörter für `dc:subject` / IPTC. |
| `is_grouped` | Pfad unter einer der Wurzeln (jeder Sprache)? |
| `ROOTS` / `SCHEME` | Wurzeln der Standardsprache; die Namen je Sprache stehen in `content_language.py`. |

## tag_groups_migration.py — Werkzeug „Tags in Gruppen umstellen“

| Funktion | Beschreibung |
|---|---|
| `run` / `preview` | Umstellen (IA-07+IA-08 neu über `reruns.py`), auf den Index warten, leere Tags löschen, berichten / Vorschau. |
| `convert` / `check_and_repair` | Aufträge zu höchstens `BATCH` Jobs; Nachkontrolle der Tags je Asset. |
| `empty_tags` / `delete_empty` | Leere Tags finden (MAs eigene, fremde nur mit Schalter) und löschen, tiefste zuerst (auch Werkzeug „Leere Tags löschen“). |

## tag_spelling.py — Schreibweisen (Werkzeug „Schreibweisen zusammenführen“)

| Funktion | Beschreibung |
|---|---|
| `strict_key` / `loose_key` / `merge_keys` | Gleiche Buchstaben; zusätzlich Umlaut weggelassen; beide Schlüssel. |
| `Grouping` | Gruppen gleicher Buchstaben, zu Familien verbunden, wo nur Umlaute fehlen; kaputte Namen werden angehängt und verbinden nie zwei gesunde. |
| `is_damaged` / `damaged_keys` / `repair_candidates` / `evidence` / `fits` | Kaputte Zeichen (`?`, `�`, höchstens zwei): Kandidaten, Beleg aus Beschreibung und Ort, Prüfung einer Antwort. |
| `same_word` / `ai_repair` / `foreign_batch` / `check_translation` | Fragen an die KI: gleiches Wort trotz Umlaut, Reparatur, Übersetzung in die Sprache der Inhalte und Gegenprobe. |
| `ask_ai` / `ask_ai_text` / `run_limited` | Eine Frage an die KI (JSON bzw. Text); viele Fragen so parallel wie die KI-Slots. |
| `kept_apart` / `remember` | Gemerkte, nicht angehakte Vorschläge. |

## place_tags.py — Aufnahmeort eines Bilds (Werkzeug „Falsche Orte korrigieren“)

| Funktion | Beschreibung |
|---|---|
| `own_places` | Asset-IDs → `Own`: Orte, Namen und normale Wörter eines Bilds aus allen seinen Jobs. Ein Bild ohne Job fehlt. |
| `Own.within` / `Own.contradicts` | Wurde das Bild in diesem Ast aufgenommen / widerspricht sein Ort dem Ast. |
| `scan` / `repair` | Vorschau (eine Zeile pro Ast und Grund) / gewählte Zeilen ausführen: zuerst das Wort, dann der Ort, je `CHUNK` Bilder. |
| `settle` | Nachkontrolle, wenn Immichs Warteschlangen leer sind: gesetzte und entfernte Zuordnungen (auch für `_places_apply`). |

## content_language.py — Sprache der Inhalte

| Funktion | Beschreibung |
|---|---|
| `get` / `current` | Sprache zu einem Code (`en`, `de-CH`) bzw. die eingestellte. |
| `Language` | Gruppen-Namen (`roots`), Kategorien, Ordner-Wurzel, `fix` (z. B. ß → ss), Geocoding-Sprache. |
| `render_prompt` | Platzhalter eines Prompts füllen (`{language}`, Beispiele). |
| `fingerprint_part` | Was der Fingerabdruck eines Moduls von der Sprache zählt (Standardsprache: nichts). |

## archive_check.py — Werkzeug „Alte Ablage aufräumen“

| Funktion | Beschreibung |
|---|---|
| `start_check` / `start_delete` / `cancel` | Prüfen (SHA-1 lesen, Immich über `check_checksums` fragen) bzw. Löschen der Dateien „in Immich“ über `fileops.remove_archive_file`, als Aktion (`user_actions`, Spur `archive`). |
| `resolve_folder` / `folders` / `accounts` | Ordner unter `ARCHIVE_ROOT` prüfen (nie ein Ordner von MA), Unterordner, Immich-Konten. |
| `counts` / `files_page` / `csv_rows` / `status` / `progress` / `last_results` | Ergebnisse für Seite und CSV-Export. |
| `summary` | Für die Diagnose-API: nur lesend, keine Pfade einzelner Dateien. |

## process_stats.py — der Prozess selbst (Diagnose)

| Funktion | Beschreibung |
|---|---|
| `start` | Messfaden starten (einmal pro Prozess, `main.lifespan`). |
| `snapshot` | Speicher, CPU der letzten Stunde, Anfragen der letzten Minuten (Diagnose `process`). |
| `profile` | Wohin die Zeit geht: CPU pro Thread, Stacks, SQL-Anweisungen (`?profile=<Sekunden>`, höchstens 30, eine Messung gleichzeitig). |
| `note_request` / `requests` | Anfragen notieren (aus `AuthMiddleware`) bzw. auflisten. |
| `release_memory` | Nicht mehr gebrauchten Speicher ans System zurückgeben. |

## loop_watchdog.py — Wächter der Event-Loop

| Funktion | Beschreibung |
|---|---|
| `run` | Hintergrund-Task: hängt die Loop länger als `STALL_S` (60 s), landen die Stacks aller Threads (faulthandler) in `data/loop_stalls.log` und im Systemlog. |

## cleanup_broken_sidecars.py — Utility

| Funktion | Signatur | Beschreibung |
|---|---|---|
| `is_broken_sidecar` | `(path) -> tuple[bool, str]` | Prüft ob XMP-Sidecar defekt ist. |
| `walk_and_report` | `(root, do_delete)` | Verzeichnis scannen + defekte löschen. |
| `main` | `() -> int` | CLI Entry-Point. |

---

## Pipeline

### pipeline/__init__.py — Pipeline-Engine

| Funktion | Signatur | Beschreibung |
|---|---|---|
| `run_pipeline` | `async (job_id: int)` | Pipeline für einen Job (atomarer Claim `queued → processing`). Aufgerufen nur vom Worker. |
| `reset_job_for_retry` | `async (job_id, *, actor="user:retry") -> bool` | Job für einen neuen Lauf vorbereiten (eigene Datei suchen, nach `reprocess/`, `queued`); ruft `run_pipeline` nicht. Für Retry-Knopf, Retry-All und CSV-Retry. |
| `park_job` | `async (session, job, reason, rerun)` | Dienst fehlt (Auto-Pause): Job zurück in die Warteschlange, fertige Läufe bleiben. |
| `active_runs` | `() -> dict` | Was in diesem Prozess gerade läuft (Job, Modul, seit wann). |
| `_move_to_error` | `async (job, session)` | Datei eines gescheiterten Laufs nach `<Basis-Pfad des Sets>/error/`, mit Sidecar und `.log`. |

### pipeline/registry.py — das Modul-Register

| Funktion | Beschreibung |
|---|---|
| `SPECS` / `spec` / `ModuleSpec` | Je Modul: Vorgänger, gelesene Felder, Betriebsmittel, braucht Datei, darf parallel (IA-03). **Einzige Quelle** für Reihenfolge und Abhängigkeiten. |
| `edges` / `dependents` / `reachable` | Abhängigkeiten, Abhängige, was ein Neu ausführen erreichen darf. |
| `fingerprint` / `is_stale` / `settings_snapshot` | Fingerabdruck eines Laufs; veraltet; die Einstellungen, von denen er abhängt. |
| `descriptor` | Eintrag von `GET /api/reruns/modules`. |

### pipeline/executor.py — führt die Module eines Jobs aus

| Funktion | Beschreibung |
|---|---|
| `run_main` / `run_finalizers` | Hauptmodule nach dem Register (IA-03 als Seiten-Task neben IA-04, wenn `pipeline.parallel_modules`) bzw. IA-09 … IA-11 (laufen immer). |
| `start_rerun` / `finish_rerun` | Beginn und Ende eines Neu-ausführen-Laufs. |
| `park_reason` / `Park` | Grund der Auto-Pause für ein Betriebsmittel; der Job wartet dann. |
| `_early_skip` | Sortier-Regel „skip“ nach IA-01, vor IA-07. |

### pipeline/rerun.py — Neu ausführen: Vorschau, Kaskade, Vorbereitung

| Funktion | Beschreibung |
|---|---|
| `validate` / `resolve_target` | Gewählte Module und Optionen; Job-IDs der Auswahl. |
| `evaluate` / `plan_job` / `preview` | Plan und Ablehnungsgrund je Job, Vorschau (`POST /api/reruns/preview`). |
| `prepare` | Einen Eintrag vorbereiten: Claim `done\|review → processing`, Datei bereitstellen, Läufe einreihen, `queued`. |
| `job_info` / `stale_modules` | Block „Neu ausführen“ der Job-Seite; veraltete Module je Job. |
| `release_cut_short` / `abort` | Abgebrochene Vorbereitung zurück auf den alten Status; nie `error`. |

### pipeline/reprocess.py — Reprocess-Helper

| Funktion | Signatur | Beschreibung |
|---|---|---|
| `prepare_job_for_reprocess` | `async (session, job, *, keep_steps=None, drop_step_statuses=None, drop_step_codes=None, inject_steps=None, run_params=None, move_file=True, commit=True, actor=…, inject_trigger="rerun", inject_sources=None) -> bool` | Job für einen neuen Lauf vorbereiten (Datei nach `reprocess/`, Step-Reset über `runs.py`). |
| `find_source` / `materialize` | `async (job, known=None)` / `async (job, source, *, actor)` | Wo der Inhalt des Jobs geprüft liegt; ihn über `fileops` nach `REPROCESS_DIR` holen. |
| `follow_duplicate_move` | `async (session, job)` | Vor jedem Lauf: Hat ein abgebrochener Lauf die Datei schon in den Duplikat-Ordner verschoben, zeigt der Job danach dorthin und die Duplikat-Prüfung entscheidet neu (3.11.10). |
| `known_hashes` / `own_copies` / `own_local_copy` | `async (job, …)` | Alle Hashes des Jobs; eigene Exemplare im Register; eigenes lokales, jetzt geprüftes Exemplar. |
| `duplicate_original` / `reread_as` / `missing_source_message` | | Für Retry-Meldungen: Original eines Duplikats, Job, der die Datei neu eingelesen hat, Fehlertext. |
| `run_params` | `(job) -> dict` | Parameter des laufenden Pipeline-Laufs. |
| `_reset_step_results` | `(job, *, keep_steps, ...)` | Step-Results selektiv zurücksetzen. |
| `_is_immich_target` | `(target_path) -> bool` | Prüft `immich:` Prefix. |

### Pipeline Steps (IA-01 bis IA-11)

Jeder Step hat: `async execute(job, session) -> dict`

| Step | Datei | Beschreibung | Zusätzliche Funktionen |
|---|---|---|---|
| IA-01 | `step_ia01_exif.py` | EXIF lesen (ExifTool + ffprobe) | `_run_ffprobe`, `_parse_iso6709`, `_format_duration`, `_find_google_json`, `_read_google_json` |
| IA-02 | `step_ia02_duplicates.py` | Duplikat-Erkennung (SHA256 + pHash) | `execute_video_phash`, `_quality_score`, `_compute_phash`, `_compute_video_phash`, `_phash_from_preview`, `_file_exists`, `_folder_record`, `_handle_duplicate` |
| IA-03 | `step_ia03_geocoding.py` | Geocoding (GPS → Ort) | `_reverse_nominatim`, `_reverse_photon`, `_reverse_google`, `_http_get_with_retry`, `_throttle`, `_cache_key` |
| IA-04 | `step_ia04_convert.py` | Format-Konvertierung (→ temp JPEG; GIF und HEIC-Ausweichweg über Pillow) | `_extract_video_frames`, `_ffmpeg_extract_frame`, `_first_frame_to_jpeg` |
| IA-05 | `step_ia05_ai.py` | KI-Analyse (Tags, Description; Kategorien des Job-Sets) | `_resize_for_ai`, `has_mixed_scripts`, `is_unusable_keyword`, `_scripts_of` |
| IA-06 | `step_ia06_ocr.py` | OCR-Texterkennung (an/aus und Modus pro Set) | — |
| IA-07 | `step_ia07_exif_write.py` | Keywords/Description schreiben (über `fileops.write_metadata`) | `_write_direct`, `_write_sidecar` |
| IA-08 | `step_ia08_sort.py` | Sortierung / Immich-Upload (Regeln, Kategorien, Basis-Pfad des Job-Sets; `_match_sorting_rules(..., *, set_id)` ohne Standardwert) | `_tag_immich_asset`, `_settle_tags`, `_resolve_path`, `_cleanup_empty_dirs`, `_eval_exif_expression`, `_eval_single_condition`, `_match_sorting_rules` |
| IA-09 | `step_ia09_notify.py` | E-Mail-Benachrichtigung | — |
| IA-10 | `step_ia10_cleanup.py` | Temp-Dateien aufräumen | — |
| IA-11 | `step_ia11_log.py` | Job-Abschluss loggen | — |

> **Schlagwort-Filter in IA-05:** `is_unusable_keyword` verwirft ein Wort,
> bevor es gespeichert wird, wenn es leer ist, keinen einzigen Buchstaben
> enthält (`?????`, `---`, reine Zahlen) oder Schriften mischt
> (`Sunset夕日`) — solche Wörter entstehen, wenn das Modell ins Straucheln
> kommt, und sind hinterher in Sidecars **und** Immich zu putzen. Verworfene
> Wörter werden geloggt, nicht stillschweigend geschluckt.

---

## Routers

### routers/api.py — REST API

| Funktion | Beschreibung |
|---|---|
| `health` / `version` | Health-Check, Version. |
| `actions_status` | `GET /api/actions`: Aktionen „In Bearbeitung“ (`user_actions.status`). |
| `retry_job_endpoint` | Einzelnen Job retrien (`reset_job_for_retry`, reiht nur ein). |
| `retry_all_errors_endpoint` | Alle Error-Jobs zurücksetzen (nacheinander im Hintergrund). |
| `retry_all_warnings_endpoint` | Alle Warning-Jobs zurücksetzen. |
| `cleanup_orphans_endpoint` | Verwaiste Jobs markieren bzw. zurückholen. |
| `cleanup_stale_errors_endpoint` / `cleanup_stuck_duplicate_winners_endpoint` / `cleanup_duplicate_errors_endpoint` | Weitere Wartungen; teilen sich den Fortschritts-Slot `_cleanup_progress` (`cleanup_status_endpoint`). |
| `trigger_scan` | Manuellen Scan auslösen. |
| `pause_pipeline_endpoint` / `resume_pipeline_endpoint` / `pipeline_status_endpoint` | Pipeline pausieren, fortsetzen (löscht den Grund einer Auto-Pause), Status. |
| `storage_adopt_endpoint` | Laufwerke neu markieren (`storage.adopt`). |
| `delete_job_endpoint` | Job löschen: eigene Exemplare über `fileops` in den Papierkorb (30 Tage), Immich-Assets bleiben, `original_path` wird nie angefasst. Die Zeile bleibt mit Status `deleted` (R-26); `queued`/`processing` wird abgelehnt. |
| `delete_jobs_endpoint` | Auswahl bzw. „Alle Treffer“ der Job-Liste löschen, im Hintergrund (Fortschritts-Slot); bei „Alle Treffer“ und geänderter Trefferzahl → 409 (`_selection`). |
| `acknowledge_jobs_endpoint` / `acknowledge_job_endpoint` | Fehler quittieren bzw. aufheben. |

### routers/dashboard.py — Dashboard

| Funktion | Beschreibung |
|---|---|
| `dashboard` | Dashboard HTML-Seite. |
| `dashboard_json` | Live-Update JSON. |
| `_get_module_status` | Health-Status aller Module. `record=False` liest nur, ohne Logs/Cache zu schreiben — dafür nutzt es die Diagnose-API. |
| `_get_throughput` | Durchsatz-Statistiken. |
| `_probe_ai_backend` | Gemeinsame Prüfung für beide KI-Backends. Trennt „Backend aus" (ConnectError) von „Backend beschäftigt" (ReadTimeout → gilt weiter als bereit). Timeout aus `ai.timeout`, gedeckelt auf 30 s. |
| `_check_ai_backend` / `_check_ai_backend_2` | Dünne Aufrufer von `_probe_ai_backend`. |
| `_check_geocoding` | Geocoding Connectivity. |
| `_check_smtp` | SMTP Connectivity. |
| `_check_filewatcher` | Inbox-Verzeichnisse prüfen. |
| `_check_immich` | Immich Connectivity. |

### routers/processing_sets.py — Set-Liste und Set-Editor

| Funktion | Beschreibung |
|---|---|
| `summaries` | Eine Zeile pro Set für die Liste in den Einstellungen. |
| `serialize` | Ein Set samt Verzeichnissen, Regeln und Kategorien als JSON. |
| `get_set` / `create_set` / `duplicate_set` / `delete_set` | `GET/POST/DELETE /settings/sets…` |
| `save_set` | `PUT /settings/sets/{id}` — prüft das ganze Set, dann eine Transaktion. Abgelehnt: Regel auf fehlende Kategorie, ungültiges Muster, Verzeichnis eines anderen Sets, feste Kategorie gelöscht u. a. Verzeichnisse, Regeln und Kategorien werden nur hier bearbeitet. |
| `slugify` | Kategorie-Schlüssel aus der Bezeichnung (nur beim Anlegen; danach fest). |

### routers/tools.py — Werkzeuge (Tag-Pflege, `/tools`)

> Alle Tag-Werkzeuge teilen sich den Fortschritts-Slot aus `routers/api.py`
> (`_cleanup_progress`) mit den Wartungen und unterscheiden sich über den
> Task-Namen `sidecar_tags`, `tag_merge`, `tag_places`, `tag_empty` bzw. `tag_groups`.
> Deshalb läuft immer nur einer.

| Funktion | Beschreibung |
|---|---|
| `tools_page` | HTML-Seite des Registers. |
| `scan_sidecar_tags` / `remove_sidecar_tags` | Suchen und Entfernen nach Muster (`/tools/tags/*`). |
| `scan_merge` / `apply_merge` | Suchen und Ausführen des Zusammenführens (`/tools/merge/*`; Logik in `tag_spelling.py`). |
| `scan_places` / `apply_places` | Falsche Orte korrigieren (`/tools/places/*`; Logik in `place_tags.py`). |
| `scan_empty_tags` / `apply_empty_tags` | Leere Tags löschen (`/tools/empty/*`). |
| `scan_tag_groups` / `apply_tag_groups` | Tags in Gruppen umstellen (`/tools/groups/*`, `tag_groups_migration.py`). |
| `cancel_sidecar_tags` | Setzt das Abbruch-Flag; jede Schleife prüft es. |
| `_start` | Gemeinsamer Start: lehnt ab, wenn schon etwas läuft oder der Umfang von der Vorschau abweicht. |

**Sidecar-Helper**

| Funktion | Beschreibung |
|---|---|
| `_read_library_subjects` | Ein exiftool-Lauf über die Library (Stichwörter samt `TagsList`/`HierarchicalSubject`). |
| `_collect` | Treffer-Schlagwort → Anzahl, plus die Dateien, die es tragen. |

**Zusammenführen (Schreibweisen)**

| Funktion | Signatur | Beschreibung |
|---|---|---|
| `_scan_merge` | `async (with_sidecars, with_immich, use_ai, translate, …)` | Vorschau über **beide** Quellen. Die Namensmenge ist die Vereinigung aus Sidecar-Schlagwörtern und Immich-Tags; Gruppen aus `tag_spelling.Grouping`. |
| `_merge_apply` | `async (chosen, fixes=None, retag=None, …)` | Führt die angehakten Vorschläge der Vorschau aus. Sidecars zuerst, Immich danach, dann Nachkontrolle (`_settle_merge`), zuletzt die Orte. |
| `_places_apply` | `async (places, ids, joined)` | Flache Ortsnamen in den Ortsbaum: nur die Bilder, die dort aufgenommen wurden (`place_tags.own_places`), tiefste Äste zuerst. |

> **exiftool-Reihenfolge beim Ersetzen:** `-Subject-=alt … -Subject-=neu
> -Subject+=neu`. Das Entfernen des Gewinners **vor** dem Hinzufügen
> verhindert eine Dublette in Dateien, die schon beide Schreibweisen tragen.

### routers/history.py — Verlauf, Papierkorb, Bestandsprüfung

| Endpunkt | Beschreibung |
|---|---|
| `GET /api/history/job/{debug_key}` | Module, Läufe, Protokoll und Exemplare eines Jobs (über `job_view`), dazu der Block „Neu ausführen“. |
| `GET /api/history/modules` | Modul-Blöcke mehrerer Jobs (Live-Auffrischen des Dashboards). |
| `POST /api/history/copies/{copy_id}/restore` | Exemplar aus dem Papierkorb zurück (`fileops.restore`, im Hintergrund über `user_actions`). |
| `GET /tools/papierkorb`, `GET /api/history/trash` | Papierkorb-Seite und -Liste. |
| `GET /tools/bestand`, `/api/history/inventory/*` | Bestandsprüfung starten, abbrechen, Status. |
| `GET /api/history/overview` | Zahlen für die Seite „Werkzeuge“ (Papierkorb, letzte Bestandsprüfung). |

### routers/reruns.py — `/api/reruns`

| Endpunkt | Beschreibung |
|---|---|
| `GET /modules` | Module, die sich neu ausführen lassen (`registry.descriptor`). |
| `POST /preview` | Vorschau eines Auftrags. |
| `POST ""` | Auftrag anlegen (`reruns.create`). |
| `GET /active`, `GET /{id}`, `POST /{id}/cancel` | Fortschritt, Abbrechen. |

### routers/archive.py — Alte Ablage (`/tools/ablage`)

| Endpunkt | Beschreibung |
|---|---|
| `GET ""` | Seite (hinter der Anmeldung). |
| `GET /api/status`, `/api/folders`, `/api/files`, `GET /export.csv` | Stand, Ordnerwahl, Dateien, CSV-Export. |
| `POST /check`, `POST /delete`, `POST /cancel` | Prüfen, Löschen, Abbrechen (`archive_check`). |

### routers/diagnostics.py — Diagnose-API (nur lesend)

| Funktion | Beschreibung |
|---|---|
| `diagnostics` | Der gesamte Report als JSON (u. a. `maintenance`, `archive`, `process`, `ai.set_aside`). Query: `?logs=N&level=…&job=MA-…`, `?task=<name>`, `?status=<status>&since=<ISO-Datum>`, `?profile=<Sekunden>`. |
| `_authorized` | Bearer-Token gegen die aktiven Token-Hashes (plus `DIAGNOSTICS_TOKEN` aus der Umgebung). **Ohne gültigen Token: 404**, nicht 401 — der Endpunkt verrät seine Existenz nicht. |
| `token_hash` / `_active_hashes` | SHA-256; im Klartext wird ein Token nur einmal bei der Erzeugung angezeigt. |
| `_secret_state` | Gibt für Geheimnisse **nur** `set` / `unset` / `undecryptable` zurück, nie den Wert. |
| `_probe` | Verbindungstest gegen eine URL für den Report. |
| `_int_param` | Query-Parameter mit Default und Obergrenze. |

### routers/duplicates.py — Duplikat-UI

| Funktion | Beschreibung |
|---|---|
| **`_resolve_duplicate_group`** | **Shared Kern-Logik** von „Behalten“ und Batch-Clean: alle Mitglieder beanspruchen (`resolving`), behaltenes Exemplar prüfen, Metadaten-Merge (`_merge`: GPS, Datum, Stichwörter, Ordner, Beschreibung, Alben), Spender über `_retire_donor` in den Papierkorb (geteilte Assets bleiben), Asset-ID-Übertragung, Analyse-Kopie, Endzustand in einem Commit. |
| `_delete_group` | „Alle löschen“: gleiches Beanspruchen ohne behaltenes Mitglied, jedes Mitglied wie ein Spender. |
| `resume_interrupted_resolutions` | Mitglieder, die nach einem Absturz `resolving` blieben, mit ihrem Plan fertig auflösen (Start und Duplikat-Seite). |
| `keep_file` | `POST /api/duplicates/keep` — Gruppe beanspruchen, Rest im Hintergrund (`user_actions`). |
| `batch_clean_quality` | `POST /api/duplicates/batch-clean-quality` — bestes Mitglied je Gruppe, `_resolve_duplicate_group()` pro Gruppe. |
| `not_duplicate` | `POST /api/duplicates/not-duplicate` — aus der Gruppe nehmen, `prepare_job_for_reprocess`. |
| `delete_duplicate` | `POST /api/duplicates/delete-all` — ein einzelnes Duplikat in den Papierkorb (nur API, kein Knopf). |
| `delete_group` | `POST /api/duplicates/delete-group` — Knopf „Alle löschen“; nur die angezeigten Mitglieder. |
| `re_evaluate_quality` | Qualitäts-Neuberechnung. |
| `duplicates_page` | Duplikat-Seite (HTML). |
| `api_duplicate_groups` | Paginierte Gruppen-API. |
| `thumbnail` / `immich_thumbnail` | Thumbnails servieren. |
| `immich_original` / `local_original` | Originalbilder servieren. |
| `_build_member` | Member-Dict für Duplikat-Gruppe bauen. |
| `_build_group_index` / `_build_group_detail` | Gruppen-Index + Detail. |
| `_build_duplicate_groups` | Transitive Gruppen-Zusammenführung. |
| `_get_image_info` / `_get_image_info_batch` | EXIF via ExifTool. |
| `_img_info_from_immich` | EXIF via Immich-API. |
| `_union_find_groups` | Union-Find für transitive Gruppen. |
| `_parse_exiftool_entry` | ExifTool JSON parsen. |

### routers/review.py — Review-UI

| Funktion | Beschreibung |
|---|---|
| `review_page` | Review-Seite (HTML). |
| `review_thumbnail` | Thumbnails servieren. |
| `classify_file` | Datei klassifizieren + verschieben (im Hintergrund, über `fileops`). |
| `classify_all` | Alle als "sourceless" klassifizieren. |
| `delete_file` | Review-Datei löschen (Papierkorb). |
| `_build_review_items` | Review-Items laden. |

### routers/settings.py — Einstellungen

| Funktion | Beschreibung |
|---|---|
| `settings_page` | Einstellungs-Seite. |
| `save_settings` | Allgemeine Settings speichern. |
| `immich_accesses_status` / `add_immich_access` / `update_immich_access` / `delete_immich_access` | Immich-Zugänge (`/settings/immich-accesses`). |
| `test_immich_global` / `test_immich_user` | Verbindungstest des globalen Keys bzw. eines Zugangs. |
| `save_ai_backend` / `delete_ai_backend` / `ai_backends_status` / `list_ai_models` | KI-Backends, Status, Modellliste (Modelle prüfen im Hintergrund, Spur `ai`). |
| `set_appearance` | Sprache und Theme (Schnellmenü). |
| `create_diagnostics_token` / `toggle_diagnostics_token` / `rename_diagnostics_token` / `delete_diagnostics_token` | Token der Diagnose-API. |

Verzeichnisse, Sortier-Regeln und Kategorien gehören zum Set und werden im
Set-Editor bearbeitet (`routers/processing_sets.py`).

### routers/logs.py — Logs

| Funktion | Beschreibung |
|---|---|
| `logs_page` | Job- und System-Logs Seite. |
| `log_detail` / `log_detail_json` | Job-Detail (HTML + JSON). |
| `dryrun_report` | Dry-Run Zusammenfassung. |

### routers/setup.py — Ersteinrichtung

| Funktion | Beschreibung |
|---|---|
| `setup_index` | Setup-Wizard Start. |
| `setup_step` | Einzelner Setup-Schritt. |
| `setup_step1_save` / `setup_step1_test` | KI-Backend Config. |
| `setup_step2_save` | SMTP Config. |
| `setup_step3_save` | Library/Inbox Pfade. |
| `setup_complete` | Setup abschliessen. |

### routers/auth_oidc.py — OIDC Login

| Funktion | Beschreibung |
|---|---|
| `login` | Login-Seite. |
| `sso_redirect` | Weiterleitung zum OIDC-Provider. |
| `callback` | OIDC Callback: löst den Code in einer eigenen Aufgabe ein. |
| `wait` | Warteseite fragt hier nach, ob der SSO-Server geantwortet hat. |
| `_safe_next` | Ziel nach der Anmeldung: nur Seiten der App. |
| `logout` | Session beenden. |

---

## ✅ Redundanzen bereinigt (v2.28.84)

Alle 8 Redundanzen wurden in shared Module konsolidiert (`is_folder_tags_active`
ist seither durch `folder_path.folder_options` ersetzt):

| Funktion | Jetzt in | Benutzt von |
|---|---|---|
| `generate_thumbnail` | `thumbnail_utils.py` | duplicates.py, review.py |
| `heic_to_jpeg` | `thumbnail_utils.py` | duplicates.py, review.py |
| `video_to_jpeg` | `thumbnail_utils.py` | duplicates.py, review.py |
| `raw_to_jpeg` | `thumbnail_utils.py` | duplicates.py |
| `resolve_filepath` | `file_operations.py` | duplicates.py, review.py |
| `sanitize_path_component` | `file_operations.py` | duplicates.py, review.py, step_ia08 |
| `validate_target_path` | `file_operations.py` | duplicates.py, review.py, step_ia08 |
| `parse_date` | `file_operations.py` | step_ia08, review.py |
