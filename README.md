<picture>
  <source media="(prefers-color-scheme: dark)" srcset="logos/mediaassistant_logo_dark.svg">
  <img alt="MediaAssistant" src="logos/mediaassistant_logo_light.svg" height="64">
</picture>

Drop your photos and videos into a folder. MediaAssistant takes care of the rest: metadata extraction, AI-powered tagging, duplicate detection, geocoding, and automatic sorting into your library or Immich.

![Dashboard](docs/screenshots/dashboard.png)

<sub>All screenshots come from a demo instance with synthetic pictures.</sub>

## What it does

- **Processing sets** — Any number of independent setups, each with its own inputs, schedule, rules, folder tags, OCR, metadata mode and target storage
- **Automatic processing** — New files are detected and run through an 11-step pipeline
- **AI-powered tagging** — Every photo and video gets descriptive keywords, a category, and a description
- **Duplicate detection** — SHA256 (exact) and perceptual hash (similar) matching across images and videos
- **Geocoding** — GPS coordinates are resolved to place names and written as EXIF keywords
- **Immich integration** — Upload to Immich with albums from folder structure, or auto-tag mobile uploads
- **OCR** — Text recognition for screenshots and documents
- **Sorting** — Configurable rules and AI-verified classification sort files into the right folders
- **Tag tools** — Bulk-remove junk keywords and merge spelling variants across sidecars and Immich
- **Diagnostics API** — Read-only JSON view of modules, settings, jobs, and logs behind its own tokens

## Pipeline

```
Inbox  →  EXIF  →  Duplicates  →  Geocoding  →  Convert  →  AI  →  OCR  →  Tags  →  Sort  →  Notify  →  Library
```

| Step | Name | What it does |
|------|------|-------------|
| IA-01 | Read EXIF | Extract metadata via ExifTool; videos via ffprobe (GPS, date, duration, resolution, codec) |
| IA-02 | Duplicates | SHA256 + pHash matching. Duplicates go to a review folder. Videos use averaged frame hashes |
| IA-03 | Geocoding | GPS coordinates to place names (country, city, suburb) via Nominatim, Photon, or Google |
| IA-04 | Convert | HEIC/DNG/RAW/GIF to temp JPEG for AI; video frame extraction via ffmpeg |
| IA-05 | AI Analysis | Vision AI classifies type, source, tags, description. Categories from database |
| IA-06 | OCR | Text recognition for screenshots and documents |
| IA-07 | Write Tags | AI tags, geocoding, folder tags, description written to EXIF (direct or sidecar mode) |
| IA-08 | Sort | Static rules + AI verification. Move to library or upload to Immich with albums |
| IA-09 | Notify | Email on errors (SMTP) |
| IA-10 | Cleanup | Remove temporary files |
| IA-11 | Log | Processing summary to database |

## Highlights

### Job Detail — Every Module at a Glance
![Job detail](docs/screenshots/job.png)

One block per module, green when it did its job. Open a step to see its result, rerun single modules, and follow every file operation in the timeline.

In the processing log, tick jobs (or every match of the filter) to rerun modules, to delete them — their files go to the set's trash for 30 days, Immich assets stay — or to acknowledge errors: an acknowledged error leaves the dashboard and the "Error" filter and is listed under "Acknowledged" until the job fails again.

### Review — Manual Classification
![Review](docs/screenshots/review.png)

Files the AI is uncertain about land in the review queue. Classify them manually with one click.

### Settings — Processing Sets
![Processing sets](docs/screenshots/processing-sets.png)

Any number of sets, each with its own inputs, schedule, sorting rules, folder tags, OCR mode, metadata mode and target storage.

### Settings — Sorting Rules
![Sorting rules](docs/screenshots/sorting-rules.png)

Flexible rules based on filename, regex, EXIF expressions, or file extension. First match wins. AI verifies all files.

### Settings — Target Storage
![Target storage](docs/screenshots/target-storage.png)

Library folder or Immich upload. Configurable structure with placeholders ({YYYY}, {COUNTRY}, {CAMERA}, ...), one path per category.

### Duplicate Review — Side-by-Side Comparison
![Duplicate review](docs/screenshots/duplicates.png)

Compare duplicates with thumbnails, metadata, and quality scores at a glance. Keep the best file, clean up groups automatically, or mark false positives. Removed files go to the trash, never straight to deletion.

### Tools — Trash, Inventory Check, Tag Cleanup
![Tools](docs/screenshots/tools.png)

Restore files from the trash, check that every copy is still there and unchanged, remove or merge keywords across sidecars and Immich, and clean up an old picture archive that is already in Immich.

### Authentication — SSO Login
Secure access via OIDC/OAuth2. Works with Authentik, Keycloak, Authelia, or any compatible provider — one click to sign in.

## Quick Start

```bash
mkdir mediaassistant && cd mediaassistant
curl -O https://raw.githubusercontent.com/marcohediger/mediaassistant/master/docker-compose.yml
curl -O https://raw.githubusercontent.com/marcohediger/mediaassistant/master/.env.example
cp .env.example .env
```

Edit `.env`:

```env
# AI Backend (LM Studio, Ollama, etc.)
AI_BACKEND_URL=http://<ai-host>:1234/v1
AI_MODEL=qwen/qwen3-vl-4b

# Paths
INBOX_PATH=/volume1/inbox
LIBRARY_PATH=/volume1/library

# Timezone
TZ=Europe/Zurich
```

Start:

```bash
docker compose up -d
```

Web interface: **http://localhost:8000**

The image is published to `ghcr.io/marcohediger/mediaassistant` (`:latest`
and one tag per version). Every release is also mirrored, digest-identical,
to a self-hosted Gitea registry; if you run your own, the workflow's
`mirror-to-gitea` job does the same for you once `GITEA_REGISTRY`,
`GITEA_REGISTRY_USER` and `GITEA_REGISTRY_TOKEN` are set on the repository.

On first start, a setup wizard guides you through the configuration.

## Processing Sets

Everything that decides *how* a file is processed belongs to a **processing
set** — and you can have as many as you like. Each set bundles:

| Area | Per set |
|---|---|
| Inputs | Any number of inbox directories and/or Immich auto-tagging with its own access |
| Schedule | Continuous, time window, scheduled or manual, with its own interval |
| Sorting rules | Its own rule list |
| Folder tags | None, flat, nested or legacy, plus one album per folder; optionally all tags in tag groups |
| OCR | On or off, and the mode (screenshots/documents only, or every image) |
| Metadata | Write directly into the file or into an XMP sidecar; read Google Takeout JSON |
| Target storage | Library folder or upload to Immich, its own base path and categories |

AI backends, geocoding, duplicate detection, video thumbnails, the Immich
server and its accesses, SMTP and diagnostics stay global. Duplicates are
detected across all sets. A directory belongs to exactly one set.

In **Settings → Processing sets** each set is one row with the essentials;
the pencil opens it in a popup with one tab per area. Saving validates the
whole set first and then writes it in one transaction — a rule pointing to a
category the set does not have, an invalid pattern, or a directory already
owned by another set is rejected and nothing changes.

**Upgrading changes nothing.** On the first start after the update the
existing configuration becomes a set called "Standard" that behaves exactly
as before; directories with different switches are split into separate sets,
and every named Immich user that was polled gets a set of its own.

### How files move through the system

```
 Set A ─┬─ directories ──┐
        └─ Immich poll ──┤                     ┌────────────────┐
 Set B ─── directories ──┼──► enqueue only ──► │ jobs (queued)  │ ──► one worker ──► pipeline
 CSV retry ──────────────┤                     └────────────────┘     (slots, pause,
 Retry / duplicate UI ───┘                                             hang detection)
```

Inputs only put jobs into the queue; the worker is the only place that runs
the pipeline, so slot limits, pause and hang detection apply to every job.
Immich originals are downloaded when the worker starts the job — a restart in
between simply downloads again.

## Immich Integration

MediaAssistant works bidirectionally with Immich:

**Inbox to Immich** — Chosen per processing set (target storage). Files are analyzed, tagged, and uploaded unchanged, with tags and albums from the folder structure if the set wants them. After the upload is verified, the inbox original goes to the set's trash.

**Immich to Pipeline** — Enable polling to auto-process new mobile uploads. Tags, descriptions, and geocoding are added. Assets uploaded by MediaAssistant are automatically skipped (no double processing).

**Archiving** — Categories like screenshots or sourceless images are automatically archived in Immich (hidden from timeline). NSFW content is moved to the locked folder.

## Duplicate Review

Duplicates are detected automatically and placed in a review queue:

- Side-by-side comparison with thumbnails, EXIF data, keywords, and quality scores; videos show duration and frame rate. **More details** opens codec, bit rate, lens, software, coordinates, folder and import time for all files of the group; values that differ stand out, and every row sits at the same height in all tiles
- **Keep this** — a kept duplicate is filed again with the analysis of the group (no second AI run); a kept original gets the merged data directly in Immich. The other members go to the trash.
- **Clean up automatically** — keeps the best file per group (only members that still have a file), in the background
- **Not a duplicate** — re-processes the file through the full pipeline
- **Delete all** — sends every member of the group to the trash, refused if the group changed meanwhile
- GPS, date, keywords, description, folders and albums of all members are merged into the kept one
- Buttons answer at once; the work runs in the background and is listed under "In progress"

## Tag Tools

The **Tools** tab cleans up keywords that have accumulated over time — in the
XMP sidecars, in Immich, or in both. Nothing is ever changed without a preview
first, and every run can be cancelled while it is going.

### Removing keywords by pattern

Search by regular expression and see exactly what matches before deleting:

| Preset | Pattern | Finds |
|---|---|---|
| Dates | `^\d{4}-\d{2}-\d{2}$` | `2024-08-17` |
| Years | `^\d{4}$` | `2024` |
| Numeric | `^(\d+\|\d{4}-\d{2}-\d{2}\|\d{2}\.\d{2}\.\d{4})$` | `7.1`, `2024`, `17.08.2024` |
| No letters | `^[\W\d_]+$` | `?????`, `---` |
| Mixed scripts | see preset | `Sunset夕日` |

Two switches decide where the removal happens, plus a sub-switch for Immich:

- **Sidecars** — the keyword is stripped from the XMP files in your library
- **Immich** — the tag is deleted server-side
- **Per asset** (sub-switch) — removes the assignment from every asset
  individually instead of deleting the tag, optionally deleting the emptied
  tag afterwards

### Merging spelling variants

Finds tags that mean the same thing but were written differently, and merges
them onto one spelling. Every proposal has a tick box: you decide, and the tool
remembers a proposal you leave unticked, so it comes back unticked next time.

```
Strand | strand | STRAND        →  Strand          same letters: ticked
Fußspuren | Fussspuren          →  Fussspuren      same letters, Swiss spelling wins: ticked
Fußball (alone)                 →  Fussball        Swiss spelling: ticked
Gluhwein | Glühwein             →  Glühwein        umlaut dropped: the AI decides
Bar | Bär                       →  stays apart     umlaut dropped: the AI decides
```

**Same letters** — case, spacing, hyphens, `ä`/`ae`, `ß`/`ss`, accents of other
languages — are proposed ticked. The spelling with the most photos wins; on a
tie, the longer one. With German (Switzerland) as the language of the content
the `ss` spelling always wins, and a name with `ß` alone is renamed. The others
are moved onto it and only then deleted, so no photo loses a tag.

**A dropped umlaut** (German only) can be the same word or another one (`Bar` is not `Bär`).
The AI gets both words and the description and place of three photos of each,
and answers "same" or "different" with a reason. Only "same" is ticked, and
then the spelling with the umlaut is the target.

**Broken characters are repaired.** A tag like `H?hlenpfad` lost its ö to a
broken encoding. With an intact spelling in the library, it joins it. Without
one, the candidates are searched in the descriptions and places of its photos
(`M?nchen` → `München` when the photos were taken in München), and only then is the
AI asked. Its answer must fit the pattern, and every `?` must become a special
letter: a broken encoding never eats a plain `o`, so `Hohlenpfad` is rejected.
A `?` that belongs there (`WasIstDas?`) is recognised and left alone.

**Tags in another language** get their word in the language of the content
from the AI (English → German, or German → English), checked with a second,
narrower question. A proposal is ticked only if that tag exists already and
means exactly the same (`Green Background` → `Grüner Hintergrund`); one that
would create a new tag waits for you.

After merging in Immich, the tool waits until Immich has processed its
sidecars and looks again: Immich 3.x sometimes puts an old spelling back or
drops a new assignment right after a tag change, and those are repaired.

> **Run both halves.** Merging in Immich alone does not hold: the old spelling
> stays in the XMP sidecar and Immich re-creates it as a new tag on the next
> re-index. Both switches are on by default for that reason.

**A flat place name goes into the places tree** (`Bern` → `03 Orte/Schweiz/Bern`),
decided per photo: only photos taken there, by the coordinates their job read.
`Wald` and `Stadt` are Swiss places and everyday words; on a photo taken
elsewhere, or without coordinates, the word stays a normal tag.

### Correcting wrong places

Up to 3.11.8 the merge went by the name alone and moved such words into the
places tree. This tool finds the photos whose coordinates contradict a place
tag, shows them per place with the reason and examples, takes the wrong place
off and sets the word as a normal tag again. The right place stays.

### Deleting empty tags

Lists the tags in Immich no photo carries any more (photos in the trash and
hidden ones count), and deletes them after a preview. By default only tags
MediaAssistant wrote itself; foreign ones on request — photos in Immich's
locked folder are invisible to the API, so a tag only they carry looks empty.
A parent goes only after its children, tags younger than an hour are left
alone, and each tag is counted again right before it is deleted.

## Old Archive

Once an old picture folder has gone through MediaAssistant into Immich, its
originals still take up space on the NAS. **Tools → Clean up old archive**
compares such a folder with Immich and deletes what Immich holds with exactly
the same content — read on the NAS itself, not over the network.

Mount the folder into the container as `/archive`, writable:

```yaml
    volumes:
      - /volume1/path/to/old/archive:/archive
```

- **Check** reads every picture and video below the chosen folder and computes
  its SHA-1, the checksum Immich keeps of every original, then asks Immich
  (`bulk-upload-check`) whether the account holds that content. The result per
  file: *in Immich*, *only in Immich's trash*, *not in Immich*, *not readable*.
  What Immich does not hold is looked up in MediaAssistant's own records:
  *similar shot* (a picture of its own, set aside as a duplicate of one that
  looks almost the same), *there in another version* (larger or smaller, or
  with tags written into the file), *still in progress*. The list names the
  picture that was kept, with a link.
  The name does not matter: two different pictures called `IMG_0001.JPG` are
  never confused, a copy under another name is found. Other files, empty and
  system files, links, Synology folders (`@eaDir`, `#recycle`, …) and folders
  MediaAssistant works in (marked `.mediaassistant`) are left out. A file
  checked before and unchanged (size, modification time) is not read again.
- **Delete** removes only the files *in Immich*, in packages of 500. Right
  before each package every file must still be the one that was read, and
  Immich is asked again — a file gone from Immich or only in its trash stays.
  Synology thumbnails of a deleted file go with it; folders left empty are
  removed on request. Every file is in the file-operations ledger and the
  system log. Deleting is permanent: a container bypasses the Synology
  recycle bin, so there should be a backup of Immich.

- **Take into the inbox** copies what is missing, all files with one result or
  the selected ones, with their folders into an inbox, where they are processed
  like any other file. They stay in the archive until a new check finds them in
  Immich. A similar shot or another version taken over this way is not set
  aside as similar again; exact duplicates still are.

This works because MediaAssistant uploads the files unchanged in sidecar mode
(tags and description go into a `.xmp` or through the API). In direct mode it
writes into the file before uploading, so the original has another checksum
and is reported *there in another version* — it stays.

Checking, deleting and taking over start only on the page, behind the login. The
diagnostics API only reads: the summary in its report, the stored results
(with folder names) under `?task=archive`.

## Diagnostics API

A read-only JSON endpoint for looking into a running instance without shell
access. Tokens are generated in **Settings**, several can exist side by side,
and each one can be switched off without deleting it.

```bash
curl -H "Authorization: Bearer $TOKEN" https://your-host/api/diagnostics
curl -H "Authorization: Bearer $TOKEN" "https://your-host/api/diagnostics?logs=200&level=ERROR"
curl -H "Authorization: Bearer $TOKEN" "https://your-host/api/diagnostics?job=MA-2026-12345"
curl -H "Authorization: Bearer $TOKEN" "https://your-host/api/diagnostics?job=App%20hing&detail=8000"
```

Log details are cut to 600 characters; `?detail=<n>` (up to 8000) returns
more, e.g. the stack dump the app writes when its event loop hangs.

The path is `/api/diagnostics`. Only that prefix is exempt from the login
middleware — `/diagnostics` is redirected to the login page and never
reaches the token check.

The report covers the version, pipeline state, every module's health, the
settings, job counts, the Immich and AI connectivity probes, the inbox
directories, the most recent log entries, the maintenance task running now,
and the summary of the old-archive check. `immich.version` is the version the
connected Immich reports; the status menu shows it too and turns yellow when its
major version has not been tested with this MediaAssistant yet. `?task=<name>` returns the stored
results of a tool or maintenance task, `?status=<status>&since=<date>` the
jobs of one status changed since a date.

`process` tells what the app itself costs: CPU over the last minute to hour
(in percent of one core), memory, threads, and which pages were requested in
the last five minutes — an open dashboard shows up there. For a closer look,
`?profile=<seconds>` (at most 30) samples where the time goes: CPU per thread,
the code the threads were in, and the SQL statements by total time, without
their parameters.

```bash
curl -H "Authorization: Bearer $TOKEN" "https://your-host/api/diagnostics?profile=15"
```

Nothing can be changed through it, and no secret is ever returned — an API key
or password shows up only as `set`, `unset`, or `undecryptable`. Without a
valid token the endpoint answers `404`, so it does not advertise its own
existence.

## Folder Tags

Each processing set decides what the subdirectories below its inbox become
(details and reasons in [`docs/IMMICH_ORDNERSTRUKTUR.md`](docs/IMMICH_ORDNERSTRUKTUR.md)):

```
/inbox/vacation/italy/photo.jpg
  flat     → Keywords: vacation, italy
  nested   → one tag in a tree: Folders/vacation/italy
  legacy   → as before 3.0: words split, e.g. for migrated sets
  albums   → Immich album "vacation italy" (a switch of its own)
```

Technical levels (month and day folders, dates like `2019-07`, `DCIM`, camera
folders like `100APPLE`, Google Takeout's "Photos from 2019") are left out, at
most four levels are kept. With tag groups on, the folder tags go under the
album root of the group tree and pure year folders are left out as well.

## Sorting Rules

Every processing set has its own rules, evaluated before AI classification:

| Condition | Example |
|-----------|---------|
| Filename contains | `-WA` (WhatsApp) |
| Filename pattern | `^IMG_\d+` (regex) |
| EXIF expression | `make != "" & date != ""` |
| File extension | `.png` |

Each rule maps to a category of its set (or skips the file) and has a media type filter (All / Images / Videos). First match wins.

## Library Structure

Each processing set has its own base path and categories; target paths use placeholders:

```
/library/
├── photos/{YYYY}/{YYYY-MM}/          ← personal photos
├── videos/{YYYY}/{YYYY-MM}/          ← personal videos
├── sourceless/foto/{YYYY}/           ← memes, forwarded images
├── screenshots/{YYYY}/               ← screenshots
└── error/duplicates/                 ← detected duplicates
```

## Supported Formats

**Images:** JPG, JPEG, PNG, HEIC, HEIF, TIFF, WebP, GIF, BMP, DNG, CR2, NEF, ARW

**Videos:** MP4, MOV, AVI, MKV, M4V, 3GP, MPG, MPEG, VOB, ASF, MTS, M2TS, WMV, WebM

Into the file itself MediaAssistant writes metadata only for JPG, PNG, TIFF,
WebP, HEIC, DNG, MP4 and MOV. In sidecar mode every other format gets an XMP
sidecar like these; in direct mode an Immich job gets its tags and
description through the Immich API, a file in the local library stays
without them.

## Architecture

- **Backend:** Python 3.12, FastAPI, SQLAlchemy (async), aiosqlite
- **Database:** SQLite with WAL mode
- **Container:** Docker with ExifTool, FFmpeg, libheif (GIF and HEIC fallback via Pillow/pillow-heif)
- **AI:** Any OpenAI-compatible Vision API (LM Studio, Ollama, etc.)
- **Geocoding:** Nominatim, Photon, or Google Maps
- **i18n:** German and English
- **Language of the content** (Settings): English or German (Switzerland, never `ß`) for the AI's tags and descriptions, place names, tag group names and default categories — independent of the interface language. A change applies to what is processed from then on; the affected modules then count as outdated.
- **Theme:** Dark and Light mode

## Authentication (SSO)

OIDC/OAuth2 authentication via Authentik, Keycloak, Authelia, or any OIDC-compliant provider.

```yaml
environment:
  - AUTH_MODE=oidc
  - OIDC_ISSUER=https://auth.example.com/application/o/mediaassistant/
  - OIDC_CLIENT_ID=mediaassistant
  - OIDC_CLIENT_SECRET=your-secret-here
```

Set `AUTH_MODE=disabled` (default) for no authentication.

If the provider is slow, the browser shows a waiting page for up to three
minutes. If signing in fails, the login page names the reason and the system
log has the details.

## Environment Variables

Settings are imported into the database on first start. After that, use the web interface.

Variables that describe processing — `FILEWATCHER_INTERVAL`,
`FILEWATCHER_SCHEDULE_MODE`, `OCR_MODE`, `METADATA_WRITE_MODE`,
`METADATA_GOOGLE_JSON`, `LIBRARY_BASE_PATH` — only take effect on the very
first start, when they flow into the "Standard" processing set. Change them
per set in the settings afterwards; `LIBRARY_BASE_PATH` additionally serves
as the default base path for new sets.

| Variable | Description |
|----------|-------------|
| `AI_BACKEND_URL` | AI backend URL |
| `AI_MODEL` | AI model name |
| `AI_API_KEY` | AI backend API key (if required) |
| `IMMICH_URL` | Immich server URL |
| `IMMICH_API_KEY` | Immich API key |
| `GEO_PROVIDER` / `GEO_URL` / `GEO_API_KEY` | Geocoding: nominatim / photon / google, its address, the key for Google |
| `DIAGNOSTICS_TOKEN` | A token for the diagnostics API in addition to those generated in Settings |
| `SMTP_SERVER` / `SMTP_PORT` / `SMTP_USER` / `SMTP_PASSWORD` | Email notifications |
| `LIBRARY_BASE_PATH` | Library base path |
| `INBOX_PATH` | Default inbox path |
| `UI_LANGUAGE` | de / en |
| `UI_THEME` | dark / light |

## Safe File Operations

Every file operation — move, copy, download, upload, replace, write metadata,
delete — goes through one module that writes its intent to a ledger before it
touches anything and its outcome afterwards. A move copies, checks the SHA-256
at the destination, and only then removes the source; nothing is ever
overwritten. Deleting means the trash: the set's own trash folder (emptied
after 30 days) or Immich's trash. A copy goes only while another, just
verified copy of the same content exists. Operations a crash or a blocked
database left open are reconciled against disk and Immich before anything
runs again.

A missing service or drive is never blamed on a file. If the AI backend,
geocoding or Immich is not usable, or an inbox or library drive is not
mounted, the pipeline pauses itself, the dashboard says why, and the
affected files wait in the queue until it is back. To tell a drive that is
not mounted from an empty folder (inside a container both look the same),
MediaAssistant puts a small `.mediaassistant` file into every inbox and
library folder it works in, as Immich does with `.immich`. Please leave it
there. If you move a library to a new disk on purpose, the dashboard offers
to mark the folder again.

## Encrypted Configuration

API keys and passwords are encrypted with Fernet (AES-128-CBC) in the database.

## Companion Tools

| Tool | Purpose |
|------|---------|
| [ma-sidecar-repair](https://github.com/marcohediger/ma-sidecar-repair) | Repair broken XMP sidecars |
| [ma-ghost-tag-detect](https://github.com/marcohediger/ma-ghost-tag-detect) | Find hallucinated AI tags |

## License

Private project by Marco Hediger.
