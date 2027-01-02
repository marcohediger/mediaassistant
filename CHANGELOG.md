# Changelog

## v3.12.0 — 2027-01-02

### UI: „Alte Ablage aufräumen“ sagt, warum etwas fehlt, und übernimmt es in den Eingang

Bisher hiess es nur „Nicht in Immich“. Auf Live waren das im ersten geprüften
Ordner 30 Bilder, und alle waren längst aufgenommen: MediaAssistant hatte sie
als ähnlich aussortiert und ein anderes Bild behalten. Einfach noch einmal in
den Eingang kopiert, wären sie wieder als Duplikat geendet.

- **Der Grund steht dabei:** Die Prüfung schlägt jede fehlende Datei in den
  eigenen Aufzeichnungen nach und unterscheidet „Nicht in Immich“ (noch nicht
  aufgenommen), „Ähnliche Aufnahme“ (eigenes Bild derselben Kamera, als
  Duplikat aussortiert), „Andere Fassung vorhanden“ (dasselbe Bild ist in einer
  anderen Datei da) und „Noch in Arbeit“. Die Liste nennt das behaltene Bild
  mit Link, den Zeitabstand oder beide Grössen.
- **In den Eingang übernehmen:** Alle Dateien mit einem dieser Ergebnisse oder
  die ausgewählten. Sie werden mit ihren Ordnern kopiert und normal
  verarbeitet. In der alten Ablage bleiben sie, bis eine neue Prüfung sie in
  Immich findet. Gleicher Inhalt geht nur einmal mit, und was seit der Prüfung
  geändert wurde, bleibt liegen.
- **Nicht noch einmal aussortiert:** Wer eine ähnliche Aufnahme oder andere
  Fassung übernimmt, will sie behalten. Für genau diesen Inhalt überspringt die
  Duplikat-Prüfung den Vergleich nach Ähnlichkeit. Gleiche Dateien erkennt sie
  weiterhin.
- **Frühere Prüfungen:** Die Seite weist darauf hin, wenn der Grund noch fehlt.
  Eine neue Prüfung liest dann nur die fehlenden Dateien noch einmal.

### Fix: „Automatisch bereinigen“ räumte eigene Aufnahmen einer Serie weg

Zwei Bilder derselben Kamera, Sekunden bis Minuten nacheinander aufgenommen,
können denselben Bild-Fingerabdruck haben. „Automatisch bereinigen“ behielt
davon nur eines. Auf Live traf das 146 Bilder. Was davon noch in der alten
Ablage liegt, lässt sich mit dem neuen Knopf zurückholen.

- Hat dieselbe Kamera zwei Bilder einer Gruppe zu verschiedenen Zeiten
  aufgenommen, lässt „Automatisch bereinigen“ die Gruppe aus. Auf der
  Duplikat-Seite steht dort „Eigene Aufnahmen · selbst prüfen“.
- Kleinere Fassungen desselben Bilds räumt es weiterhin auf.

### Fix: „Schreibweisen zusammenführen“ verlor Übersetzungen eines ganzen Pakets

Die KI bekommt die Tags als nummerierte Liste, 40 auf einmal. Manche Modelle
schreiben die Nummer in die Antwort mit, also „32. Beach“ statt „Beach“.
MediaAssistant erkannte dann keinen einzigen Namen wieder und verwarf das Paket,
ohne es zu melden. Aufgefallen beim Testen mit `qwen3.5-9b`.

- Die Nummer gehört nicht mehr zum Namen. Tags, die selbst mit einer Nummer
  beginnen, bleiben ganz.
- Enthält eine Antwort keinen Namen der Liste, fragt MediaAssistant noch einmal in
  kleineren Paketen und zählt mit, was ohne Antwort bleibt.

**Noch offen:** Braucht ein langsames Modell für ein Paket länger als das
Zeitlimit der KI (120 s), bricht das Übersetzen ab und die KI gilt als nicht
erreichbar. Es fehlen dann Vorschläge, zusammengeführt wird nichts Falsches. Das
war schon vorher so und wird in der nächsten Version behoben.

Nebenbei behoben: `/api/duplicates/groups` antwortete mit einem Fehler 500. Die
Seite selbst benutzt diese Schnittstelle nicht.

Neue E2E-Story **US-49**, dazu Teil T in `test_archive.py` mit einem Fall je Grund
und drei Prüfungen in `test_tag_merge.py` mit der aufgezeichneten Antwort.

## v3.11.12 — 2027-01-01

### Fix: Gleiche Dateien, gleichzeitig verarbeitet, galten als Duplikat voneinander

Liefen zwei gleiche oder sehr ähnliche Dateien im selben Moment durch die
Duplikat-Prüfung, hielt jede die andere für das Original. Beide landeten im
Duplikat-Ordner, und keine wurde abgelegt (`MA-2026-125015` / `-125016`). Das
passierte, weil ein Job erst als Duplikat galt, wenn seine Datei fertig
verschoben war, auf einem ausgelasteten NAS nach bis zu 20 Sekunden. Auf Live
waren es seit Oktober sechs Paare. Verloren ging nichts, alle sechs sind auf
der Duplikat-Seite aufgelöst.

- **Eine bleibt immer übrig:** Wer sich für ein Original entscheidet, ist ab
  diesem Moment selbst keines mehr. Die andere Datei läuft normal weiter und
  wird abgelegt. Das gilt für gleiche Dateien, ähnliche Bilder, JPG+RAW-Paare
  und Videos, und auch bei mehr als zwei auf einmal.
- **Verschieben gescheitert:** Dann bleibt der Job ein Original, und andere
  Dateien werden weiter mit ihm verglichen.
- **Gleicher Name im Duplikat-Ordner:** Kamen mehrere gleiche Dateien mit
  demselben Namen im selben Moment dort an, konnte der Eintrag im Register
  scheitern, nachdem die Datei schon verschoben war. Der Job hätte mit einem
  Fehler geendet. Beim Testen gefunden, auf Live nicht vorgekommen.

Neue E2E-Story **US-48**, dazu je ein Test für zwölf gleiche Dateien auf einmal und
für den Eintrag im Register, alle vor der Behebung rot.

## v3.11.11 — 2026-12-27

### Fix: Der Sicherheits-Scan auf Gitea konnte die Pakete nicht prüfen

Seit dem 25.12. prüft Gitea jeden Push auf Sicherheitslücken und meldete jedes
Mal einen Fehlschlag. `requirements.txt` nannte nur Mindestversionen, die echten
Versionen standen in `constraints.txt`. Der Scan prüfte deshalb Versionen, die
gar nicht im Image sind (Pillow 10.0 statt 13.0.0), meldete 77 Lücken und das
Ergebnis „nicht geprüft“.

- **Feste Versionen:** `requirements.txt` enthält jetzt alle 40 Pakete mit
  fester Version, auch die indirekten. Was die App braucht, steht in
  `requirements.in`, `constraints.txt` entfällt. Übrig bleibt eine Meldung
  mittlerer Stufe zu Pillow (CVE-2026-137940), für die es noch keine korrigierte
  Version gibt. Sie betrifft `ImageMath`, das MediaAssistant nicht benutzt.
- **joserfc 1.8.0** (vorher 1.7.5) behebt CVE-2026-119284: Eine übergrosse
  Antwort bei der SSO-Anmeldung belegte unnötig Speicher.
- **Build auf GitHub:** Die verwendeten Bausteine sind auf einen festen Stand
  gesetzt statt auf eine Marke wie `v4`, die sich verschieben lässt.
- **Build auf Gitea:** Dort wird der Docker-Build übersprungen. Er schlug bei
  jeder Version fehl, weil dem Runner Docker fehlt; das Image kommt von GitHub.
- **Startpfad-Test:** `test_startup_imports.py` vergleicht die Liste mit dem, was
  im Image installiert ist, und lehnt ein Paket ohne feste Version ab.

An der Verarbeitung ändert sich nichts.

## v3.11.10 — 2026-12-26

### Fix: „Quelldatei nicht mehr vorhanden“, obwohl MediaAssistant die Datei selbst verschoben hatte

Am 24.12. war das NAS auf Live so ausgelastet, dass einzelne Schritte über
15 Minuten dauerten. MediaAssistant hielt die Jobs für hängend und schaute nur
noch, ob die Datei am alten Ort liegt. Dort war sie nicht mehr: Sie lag schon in
Immich und im Papierkorb oder im Duplikat-Ordner. Vier Jobs endeten so als
Fehler (`MA-2026-111051`, `-111053`, `-111323`, `-111330`). Verloren ging nichts.

- **Der Job macht weiter:** Steht im Protokoll, dass MediaAssistant die Datei
  selbst weggeräumt hat, kommt der Job zurück in die Warteschlange und läuft an
  der Stelle weiter. In Immich entsteht nichts doppelt.
- **Duplikate:** Bricht ein Lauf ab, nachdem die Datei schon im Duplikat-Ordner
  liegt, findet der nächste Lauf sie dort und entscheidet neu. Das galt bisher
  auch nach einem Neustart nicht, der Job endete als Fehler. Dasselbe gilt für
  Videos, die erst über ihre Bilder als Duplikat erkannt werden.
- **Retry im direkten Modus:** Hatte sich die Datei nicht geändert und brach der
  Lauf nach dem Entfernen der Arbeitskopie ab, scheiterte der nächste Versuch.
- **Datei wirklich weg:** Dann bleibt es beim Fehler wie bisher.

Die vier Jobs auf Live holt „Wiederholen“ zurück. Neue E2E-Story **US-47** mit
allen Fällen, vor der Behebung rot.

## v3.11.9 — 2026-12-26

### Fix: „Schreibweisen zusammenführen“ hielt normale Wörter für Orte

Auf Live trug ein Bild neben seinem richtigen Ort noch einen zweiten, falschen.
Die KI hatte das Wort „Stadt“ als normales Tag vergeben. Das Werkzeug fand im
Ortsbaum einen Ortsteil, der gleich heisst, und verschob das Tag dorthin. Der
Vorschlag war angehakt, weil nur ein Ort so hiess. In demselben Lauf wurde aus
„Wald“ bei 4595 Bildern „03 Orte/Schweiz/Wald“, insgesamt waren es rund 6400
falsche Zuordnungen.

- **Pro Bild statt nach dem Namen:** In einen Ort wandern nur noch die Bilder,
  die dort aufgenommen wurden, so wie es die Koordinaten im Job sagen. Bilder von
  anderswo, ohne Koordinaten oder ohne Job behalten das normale Tag.
- **Mehrere Orte gleichen Namens:** Jedes Bild kommt an den, an dem es
  aufgenommen wurde. Bisher blieb so ein Vorschlag auf ✕.
- **Das normale Tag** wird erst gelöscht, wenn es kein Bild mehr trägt.
- **Sidecars:** Eine Datei verliert den flachen Ortsnamen nur, wenn derselbe Ort
  (oder ein genauerer) schon in ihrem Ortsbaum steht.

### Neu: Falsche Orte korrigieren

Neues Werkzeug für Bilder, die der Fehler schon getroffen hat. Es vergleicht die
Orts-Tags in Immich mit dem Aufnahmeort im Job, nimmt den falschen Ort weg und
setzt das Wort wieder als normales Tag. Der richtige Ort bleibt.

- **Vorschau:** eine Zeile pro Ort und Grund, mit Anzahl und Beispielen. Angehakt
  ist, was die Koordinaten belegen. Bilder ohne Koordinaten sind nur angehakt,
  wenn das Wort sonst überwiegend ein normales Wort ist. Bilder ohne Job nie.
- **Heisst der richtige Ort selbst so** (die Stadt Bern bei einem Bild aus dem
  Kanton Bern), wird nur der falsche Ort entfernt.
- **Sicher bei einem Abbruch:** Zuerst kommt das Wort zurück, dann geht der Ort,
  je 50 Bilder. Die nächste Suche findet den Rest.
- **Nachkontrolle:** Immich verliert manchmal eine Zuordnung, wenn zwei kurz
  nacheinander kommen. Das Werkzeug schaut nach, bis alle stimmen, höchstens
  zehnmal, und meldet, wenn es nicht gelingt.
- Geändert werden nur Tags in Immich, keine Dateien und keine Jobs. Sidecars in
  einer lokalen Ablage, in die der alte Lauf einen falschen Ort geschrieben hat,
  korrigiert das Werkzeug nicht. Auf Live hatte er keine geändert.

Getestet: `test_tag_merge.py` Teil P mit den Fällen von Live (vor der Korrektur
bestanden 9 von 19 Prüfungen, jetzt alle), das neue `test_place_tags.py` (36
Prüfungen gegen echtes Immich, samt Abbruch und verspäteter Antwort) und E2E
**US-46** mit echten Fotos durch die Pipeline.

## v3.11.8 — 2026-12-25

### Fix: SSO-Anmeldung kam nicht weiter, wenn der SSO-Server langsam ist

Auf Live führte die Anmeldung nach dem SSO-Server ohne Meldung zurück auf die
Anmeldeseite. Der SSO-Server läuft dort auf demselben NAS wie die Pipeline.
Während sie grosse Videos kopierte, brauchte er 33 bis über 90 s für eine
Antwort. MediaAssistant wartete auf die Bestätigung der Anmeldung nur 5 s (der
Standard der HTTP-Bibliothek), gab auf und schrieb den Grund nur ins Protokoll
des Containers.

- **Warten:** MediaAssistant gibt dem SSO-Server jetzt bis zu 3 Minuten. Der
  Browser zeigt solange „Warte auf die Antwort des SSO-Servers“ und geht von
  selbst weiter. Keine Anfrage hängt länger als 3 s, der Reverse Proxy (Grenze
  60 s) bricht also nichts ab.
- **Meldung:** Klappt es nicht, nennt die Anmeldeseite den Grund: nicht
  rechtzeitig geantwortet, nicht erreichbar, fehlgeschlagen oder Anmeldung nicht
  mehr gültig (zum Beispiel in einem zweiten Tab neu begonnen). Die ersten drei
  stehen auch im Systemlog, höchstens einmal pro Minute.
- **Nicht erreichbarer SSO-Server** nach einem Neustart: Meldung statt
  Serverfehler (HTTP 500).

Beim Nachstellen kamen zwei weitere Fehler zum Vorschein, beide behoben:

- Nach der Anmeldung ging von der gewünschten Adresse alles ab dem zweiten
  Parameter verloren (`/logs?status=error&page=2` → `/logs?status=error`).
- Das Ziel nach der Anmeldung durfte auf eine fremde Seite zeigen. Ein
  präparierter Link hätte nach einer echten Anmeldung dorthin geführt. Erlaubt
  sind jetzt nur noch Seiten von MediaAssistant.

Getestet mit dem neuen `test_sso_login.py`: ein SSO-Server als Stellvertreter
mit echtem HTTP und signierten Antworten, der sich verzögern lässt. Vor der
Korrektur bestanden 8 von 21 Prüfungen, jetzt alle.

## v3.11.7 — 2026-12-19

### Immich 4 getestet

Immich 4.0.0 ist seit dem 2026-12-18 erschienen. Seither zeigte MediaAssistant
es im Status-Menü gelb als „noch nicht getestet“ an. Jetzt läuft Dev mit
4.0.0, und alle Tests sind dagegen grün. Getestet ist MediaAssistant damit bis
Immich 4.

Verglichen wurden die API-Beschreibungen von 3.4.3 und 4.0.0 für jeden
Endpunkt, den MediaAssistant benutzt. Was Immich 4 ändert, trifft
MediaAssistant nicht:

- `PUT` zum Ändern von Assets und Tags ist nicht mehr beschrieben, nur noch
  `PATCH`. MediaAssistant nimmt seit 3.11.5 `PATCH`. `PUT` antwortet auf 4.0.0
  übrigens weiterhin.
- Die Suche liefert kein `total` mehr. MediaAssistant zählt über eine eigene
  Abfrage (`search/statistics`), die es weiterhin gibt. Blättern mit `page`
  geht noch: Der Immich-Abruf holt auf Dev alle 648 Bilder, keines doppelt.
- Anfragen müssen JSON sein (ausser beim Hochladen). Das war bei
  MediaAssistant schon so.
- Die Felder `deviceId` und `deviceAssetId` sind endgültig weg. Der Upload
  schickt sie für Immich 2 noch mit, Immich 4 nimmt ihn trotzdem an.
- Das Datum beim Hochladen braucht Sekunden. MediaAssistant schickt sie immer.

Postgres 19 empfiehlt Immich 4, verlangt es aber nicht. Für MediaAssistant ist
das gleich, es spricht nur mit der Schnittstelle von Immich.

Auf Live lief das Update schon: Immich war dabei einige Minuten nicht
erreichbar. Die Pipeline hielt wie vorgesehen an und lief danach mit 4.0.0
von selbst weiter, ohne Fehler.

### Test

Alle Testskripte gegen Immich 4.0.0, der End-to-End-Test mit 348 von 348
Prüfungen. Danach Dev auf Postgres 19 umgestellt und die Tests mit Immich
nochmals laufen lassen, ebenfalls grün.

## v3.11.6 — 2026-12-17

### Fix: Grosse Videos scheiterten beim Upload nach Immich, auch bei jedem Retry

MA-2026-95430, ein Video von 4,7 GB, endete zweimal mit „Error at IA-08:
ReadTimeout“. Immich schreibt eine hochgeladene Datei zuerst vollständig auf
die Platte und antwortet erst dann. Auf einer ausgelasteten NAS dauert das bei
dieser Grösse mehrere Minuten; MediaAssistant wartete 120 Sekunden.

Nachgemessen auf Dev: Gibt der Client auf, legt Immich das Bild trotzdem
vollständig an. MediaAssistant wusste davon nichts, meldete einen Fehler und
schickte bei jedem Retry wieder die ganze Datei, in dieselbe Grenze. In Immich
lagen dann das alte und das neue Video nebeneinander. Das Protokoll von Live
bestätigt es: Der dritte Versuch bekam seine Antwort knapp rechtzeitig, und sie
lautete „Inhalt war schon in Immich“.

Jetzt:

- **Warten statt aufgeben.** Kommt nach der Übertragung keine Antwort, sucht
  MediaAssistant das Bild an seiner Prüfsumme in Immich, bis es da ist:
  höchstens 10 Minuten, dazu die Zeit für die Grösse der Datei (4,7 GB: rund 48
  Minuten). Im Systemlog steht „Immich speichert die Datei noch“.
- **Nichts doppelt schreiben.** Jeder Upload nennt Immich vorab die Prüfsumme
  (`x-immich-checksum`). Kennt Immich den Inhalt schon, antwortet es sofort und
  schreibt die Datei nicht noch einmal.
- **Der Retry holt den früheren Versuch ein.** Ein Bild, das ein
  aufgegebener Upload desselben Jobs hinterlassen hat, gehört wieder dem Job.
  Beim Ersetzen kommt danach wie vorgesehen das alte in den Papierkorb von
  Immich. Ein Bild, das jemand anderes hochgeladen hat, wird weiterhin nur
  mitbenutzt.
- **Verständliche Meldung**, falls das Bild auch dann nicht ankommt.

Bei viel Betrieb auf der NAS traf dasselbe auch gewöhnliche Fotos (fünf im
Dezember).

### Test

US-45 stellt den Ablauf nach: ein behaltenes Duplikat ersetzt ein Bild, Immich
antwortet zu spät, danach Retry (vorher rot). Fünf Prüfungen mehr in
`test_fileops_immich.py`, darunter eine Datei, die nie ankommt, und ein fremdes
Bild mit gleichem Inhalt. `test_support/late_immich.py` gibt alles an das echte
Immich weiter und hält nur die Antwort auf Uploads zurück.

## v3.11.5 — 2026-12-17

### Sicherheit: ExifTool 13.68 (CVE-2026-151084)

ExifTool 13.20 bis 13.67 führt Perl-Code aus, der in den Metadaten eines
Bildes steht, sobald Tags kopiert werden. Das Image enthielt 13.25 aus Debian
trixie. Betroffen war MediaAssistant beim Anlegen einer Sidecar
(`exiftool -o datei.xmp bild.jpg`, IA-07): Dieser Aufruf kopiert die Tags des
Bildes und läuft durch die verwundbare Funktion, nachgeprüft mit einer
harmlosen Ablaufverfolgung. Lesen und direktes Schreiben laufen nicht
hindurch. Gefährlich war nur ein präpariertes Bild im Eingang oder in Immich.

Debian liefert für trixie noch keine Korrektur, ein neuer Build allein hätte
nichts geändert. Das Dockerfile installiert jetzt das Paket 13.68 aus Debian
sid aus dem dauerhaften Archiv, mit fester Prüfsumme.
`test_startup_imports.py` lehnt ein Image mit einer betroffenen Version ab.

**Immich hat dieselbe Lücke**, behoben in Immich 3.4.3.

### UI: Version von Immich sichtbar, Hinweis bei ungetesteter Hauptversion

MediaAssistant prüfte bisher nur, ob Immich erreichbar ist und der Schlüssel
stimmt. Jetzt steht die Version im Status-Menü („Verbunden · 3.4.3“) und in
der Diagnose (`immich.version`). Ist die Hauptversion neuer als die getestete,
wird der Punkt gelb: „mit MediaAssistant noch nicht getestet“. Die
Verarbeitung läuft weiter; Nebenversionen lösen keinen Hinweis aus.

Wechselt die Version, steht das einmal im Systemlog
(„Immich-Version: 3.4.2 → 3.4.3“). So lässt sich erkennen, ob ein Problem mit
einem Update von Immich angefangen hat.

Am Handy war das Status-Menü links abgeschnitten, der farbige Punkt fehlte
ganz. Es bleibt jetzt im Bild.

### Immich: Assets mit PATCH ändern

Beschreibung, Bewertung, Archivieren und Sperren schickte MediaAssistant mit
`PUT`. Immich nimmt dafür seit 3.0 `PATCH` und entfernt `PUT` in Version 5.
MediaAssistant nimmt jetzt `PATCH`; kennt ein älteres Immich den Weg nicht
(404), geht dasselbe als `PUT`. Entschieden wird nach der Antwort, nicht nach
der Versionsnummer.

### Test

`test_immich_version.py` (26 Prüfungen, vorher 6 von 8 rot) mit echtem Immich
und mit Stellvertretern für Immich 2, 4 und 5. Der volle Testlauf lief gegen
Immich 3.4.3, zuerst mit 3.11.4, dann mit 3.11.5.

## v3.11.4 — 2026-12-17

### UI: Duplikat-Seite nennt die Dauer von Videos und weitere Angaben

Zwei Videos gleichen Namens, gleicher Auflösung und gleichen Motivs
(MA-2026-32464 / -93639, 2,8 und 6,2 MB): Ob eines gekürzt ist, liess sich auf
der Seite nicht sehen. Jetzt steht bei Videos direkt auf jeder Kachel die
**Dauer** mit der Bildrate („12.9 s · 30 fps“). Unterscheiden sich die Dauern
um eine Sekunde oder mehr, ist die längere hervorgehoben.

Unter **„Weitere Angaben“** (zugeklappt) stehen für alle Dateitypen, soweit
bekannt: Codec, Bitrate, Objektiv, Software, Koordinaten, Ordner im Eingang,
Eingang und wann die Datei eingelesen wurde. Ein Klick öffnet sie in allen
Kacheln der Gruppe. Werte, die sich unterscheiden, sind fett, gleiche bleiben
grau.

Die Angaben kommen zuerst aus dem, was MediaAssistant beim Einlesen gemessen
hat (an der Live-Kopie bei 99 % der 14'800 Videos vorhanden), sonst aus der
Datei oder von Immich. Eine Datei wird dafür nicht zusätzlich gelesen.

### UI: alle Abschnitte der Kacheln auf gleicher Höhe

Hatte eine Datei mehr Tags, eine Beschreibung oder mehr Metadaten als die
andere, verschoben sich die Zeilen darunter und lagen nicht mehr
nebeneinander. Die Kacheln einer Gruppe teilen sich jetzt ein Raster: Jede
Angabe, die Tags, die Beschreibung, der Pfad und die Knöpfe beginnen in allen
Kacheln auf gleicher Höhe. Im Browser nachgemessen, auf- und zugeklappt, am
Desktop und am Handy, mit zwei und mit fünf ungleichen Dateien.

### Fix: Kopfzeile am Handy, Datum „0000-00-00“

- Am Handy lief die Kopfzeile einer Gruppe mit mehreren Markierungen über den
  Rand, „Alle löschen“ war abgeschnitten. Sie bricht jetzt um.
- Ein Video ohne Aufnahmedatum zeigte „0000-00-00 00:00“, jetzt „—“.

### Test

`test_dup_page_errors.py` Teil I (14 Prüfungen) an der Seite, die der Browser
bekommt, und E2E US-44: zwei echte Videos desselben Motivs mit verschiedener
Länge durch die ganze Pipeline.

## v3.11.3 — 2026-12-13

### Fix: Wächter meldete falsche Hänger, solange die Datenbank wartet

Live am 2026-12-13 zwischen 19:00 und 19:20, während die Synology Daten
kopierte: sechs Meldungen „App hing“ mit 115, 117, 295, 378, 342 und 94 s,
fast alle „kein Abzug geschrieben“. Die Dauern entsprechen den Abständen
zwischen den Meldungen. Der Wächter schrieb seine Meldung selbst ins
Systemlog und wartete dabei, bis die Datenbank den Schreibzugriff annahm. Bei
überlasteten Platten dauerte das Minuten, und genau diese Wartezeit hielt er
danach für den nächsten Hänger. Den Abzug hatte er für die Dauer der Meldung
abgeschaltet, daher „kein Abzug“. Auf Dev nachgestellt: ein echter Hänger von
1,5 s, danach eine Kette von „App hing 3 s“, je so lang wie das Schreiben der
vorigen Meldung. Die Event-Loop selbst lief dabei.

Jetzt läuft die Meldung als eigene Aufgabe, der Herzschlag des Wächters wartet
nie auf die Datenbank. Gemeldet wird nur, wenn die Loop wirklich steht.

### Diagnose: lesbarer Abzug, wenn die App hängt

Live am 2026-12-12 hing die App dreimal (67, 134 und 93 s), während das NAS
überlastet war. Der Wächter der Event-Loop (seit 3.8.6) hatte jedes Mal die
Stacks aller Threads ins Systemlog geschrieben, die Ursache liess sich daraus
trotzdem nicht ablesen:

- Der Abzug begann mit einem Dutzend wartender Datenbank-Threads, die
  Diagnose-API zeigte nur die ersten 600 Zeichen davon.
- Welcher Thread die Event-Loop war, stand nirgends.
- Beim zweiten Hänger fehlte der Abzug ganz: Der Wächter schaltete ihn ab,
  während er den ersten meldete, und genau dann hing die Loop wieder.

Jetzt:
- Die Abzugsdatei nennt in ihrer ersten Zeile den Thread der Event-Loop, auch
  für einen Abzug, der erst nach einem Neustart gemeldet wird.
- Die Meldung zeigt zuerst die Stellen, an denen dieser Thread stand
  (innerste zuerst), dann andere Threads, die arbeiten. Wartende Threads
  werden nur gezählt. Der rohe Abzug folgt, soweit Platz ist.
- Der Abzug bleibt scharf, während ein Hänger gemeldet wird. Die Meldung läuft
  als eigene Aufgabe, so zählt auch eine Datenbank, die auf ihre Platten
  wartet, nicht selbst als Hänger.
- Die Diagnose-API liefert mit `?detail=<Zeichen>` (bis 8000) längere Details,
  z. B. `?job=App%20hing&detail=8000`.

Die Ursache der Hänger ist damit noch nicht behoben. Der nächste Hänger nennt
die Stelle (KNOWN_RISKS S-13).

### Aufgeräumt: `pipeline.retry_job` entfernt

Es setzte einen Job zurück und startete die Pipeline selbst, gegen die Regel,
dass nur der Worker sie startet. Ausserhalb der Tests rief es niemand mehr
auf; der Retry-Knopf nimmt `reset_job_for_retry`. Die beiden Race-Tests in
`test_duplicate_fix.py` prüfen jetzt genau diesen Weg.

### Test

`test_loop_watchdog.py`: vier neue Teile (W4–W7). Vor der Korrektur waren 6
Prüfungen rot, darunter der fehlende zweite Abzug und die falschen Hänger
während einer langsamen Meldung, beide wie auf Live.

## v3.11.2 — 2026-12-13

### Fix: „bereits eine Operation offen“ nach einer blockierten Datenbank

Live, MA-2026-93489 (`WP_20150129_002.jpg`): „Automatisch bereinigen“ behielt
das Bild und wollte es in Immich ersetzen. Mitten im Ersetzen nahm die
Datenbank keinen Schreibzugriff an (das NAS war ausgelastet). Der Job wurde
richtig geparkt, die Pipeline pausierte mit „Datenbank ausgelastet“.

Die angefangene Operation stand aber weiter als offen im Protokoll der
Dateioperationen. Als die Pipeline weiterlief, scheiterte der Job dreimal an
„Für … ist bereits eine Operation offen“: beim Fortsetzen, bei „Alle Fehler
wiederholen“ und beim Retry. Auch nach `error/` liess er sich deshalb nicht
verschieben. Verloren ging nichts: Die Datei lag in `reprocess/`, das alte Bild
war unverändert in Immich. Erst der Neustart beim Update glich die Operation
ab, danach lief der Job durch.

Offene Operationen wurden bisher nur beim Start der App und einmal täglich
abgeglichen. Das deckt einen Absturz ab, aber nicht ein Modul, das in der
laufenden App an einer blockierten Datenbank scheitert. Jetzt gleicht die App
die liegen gebliebenen Operationen eines Jobs ab, bevor er läuft und bevor
seine Datei für einen neuen Lauf vorbereitet wird (Retry, „Behalten“, „Neu
ausführen“). Es ist derselbe Abgleich gegen Platte und Immich wie beim Start,
er löscht nichts:

- Eine Operation eines Modul-Laufs wird sofort abgeglichen. Läuft kein Modul
  des Jobs, kann sie nur ein Rest sein.
- Eine Operation ohne Modul-Lauf (Vorbereitung eines Retry, Verschieben nach
  `error/`) erst nach 60 Sekunden, damit eine Aktion, die noch an den Dateien
  arbeitet, nicht gestört wird.

### Test

E2E US-37 erweitert (Teil E, 4 Prüfungen): Die Datenbank wird gesperrt, nachdem
IA-08 seine Operation ins Protokoll geschrieben hat. Der Job wartet, die
Operation steht offen, danach läuft er durch und die Datei liegt genau einmal
in der Ablage. Vor der Korrektur endete er wie auf Live als Fehler.
`test_fileops.py`: 5 neue Prüfungen zum Abgleich vor dem nächsten Lauf.

## v3.11.1 — 2026-12-13

### Performance: weniger Last, wenn nichts zu tun ist

Auf Live zeigte der Container am 2026-12-13 mit leerer Warteschlange rund ein
Drittel einer CPU und 1,16 GB Speicher. Drei Ursachen, alle wachsen mit der
Zahl der Jobs (Live: 90'000) oder mit der Laufzeit:

- **Dashboard.** Jedes offene Dashboard fragt alle 5 Sekunden die Kennzahlen
  ab. Der Durchsatz (letzte 5 Minuten, Stunde, 24 Stunden) ging dafür dreimal
  durch alle fertigen Jobs, weil ein Index auf `completed_at` fehlte. Jetzt ist
  es eine Abfrage über den neuen Index. An einer Kopie der Live-Datenbank:
  146 ms → 0,01 ms pro Abruf. Die Liste „Zuletzt“ lädt beim Auffrischen nur
  noch die sechs Spalten, die sie zeigt, nicht mehr die Modul-Ergebnisse von
  20 Jobs.
- **Immich-Abruf.** Die Frage „kennen wir dieses Asset schon“ ging jede Minute
  durch die ganze Job-Tabelle, sobald in Immich etwas neu war (kein Index auf
  `immich_asset_id`): 51 ms → 0,07 ms.
- **Leerlauf.** Worker, Taktgeber und „Neu ausführen“ stellten zusammen rund
  7 Datenbank-Abfragen pro Sekunde, auch wenn nichts anlag. Jetzt:
  - Der Worker sieht ohne laufende Jobs alle 3 Sekunden nach statt jede
    Sekunde, mit einer Abfrage statt dreien. Während Jobs laufen, bleibt es
    bei einer Sekunde. Ein neuer Job startet damit spätestens nach 3 Sekunden.
  - Der Taktgeber liest die aktiven Sets alle 5 Sekunden neu statt jede
    Sekunde. Eine manuell ausgelöste Suche liest sie sofort.
  - „Neu ausführen“ sieht ohne offenen Auftrag alle 5 Sekunden nach, mit einer
    Abfrage statt vieren. Ein Auftrag, der in der App angelegt wird, weckt es
    sofort.

  Auf Dev: 7,1 → 1,1 Abfragen pro Sekunde, 3 % → 0,6 % eines Kerns.
- **Speicher.** Python und die C-Bibliothek behalten Speicher, den die Arbeit
  einmal gebraucht hat (Bilder, Video-Bilder). Ist die Warteschlange leer, gibt
  der Worker ihn jetzt ans System zurück. Auf Dev nach 43 grossen Dateien:
  548 MB → 164 MB (Leerlauf vorher 112 MB).

Die beiden Indexe legt der erste Start von 3.11.1 an. An der Live-Kopie
dauerte das 0,14 Sekunden.

### Diagnose: was der Prozess tut

Bisher liess sich von aussen nicht sehen, womit die App beschäftigt ist. Die
Diagnose-API zeigt jetzt unter `process`:

- CPU der letzten Minute, 5, 15 und 60 Minuten (in Prozent eines Kerns)
- Speicher jetzt, Minimum und Maximum der letzten Stunde, Spitzenwert
- wann der Worker zuletzt Speicher zurückgegeben hat und wie viel
- welche Seiten in den letzten 5 Minuten abgerufen wurden (ein offenes
  Dashboard fällt dort auf), ohne Namen einzelner Jobs

Mit `?profile=<Sekunden>` (höchstens 30) nimmt sie eine Stichprobe: CPU je
Thread, die Stellen im Code, an denen die Threads standen, und die
SQL-Anweisungen nach Gesamtzeit, ohne ihre Parameter. Alles nur lesend.

### Test

`test_idle_load.py` (neu, 23 Prüfungen): Abfragepläne des Dashboards und des
Immich-Abrufs, Abfragen pro Sekunde der laufenden App im Leerlauf, Diagnose
`process` und `?profile=`, Start eines neuen Jobs innerhalb von 5 Sekunden,
Speicher wird nach der Arbeit zurückgegeben. Vor der Korrektur waren 7
Prüfungen rot.

## v3.11.0 — 2026-12-12

### Feature: Werkzeug „Alte Ablage aufräumen“

Ist eine alte Bilderablage durch MediaAssistant nach Immich gegangen, liegen
ihre Originale weiter auf dem NAS. Das Windows-Werkzeug MA-InImmich sucht die
heraus, die Immich schon hat. Es muss dafür jede Datei ganz lesen und war über
das Netz zu langsam: 8 Videos (3,7 GB) dauerten 5 Minuten, etwa 12 MB/s.

Das neue Werkzeug unter Werkzeuge → „Alte Ablage aufräumen“ macht dasselbe im
Container, direkt auf dem NAS. Der Ordner der alten Ablage wird als `/archive`
eingebunden (mit Schreibrecht). In `docker-compose.yml` und
`docker-compose.synology.yml` steht dafür eine auskommentierte Zeile.

- **Prüfen** liest jedes Bild und Video unter dem gewählten Ordner, berechnet
  die SHA-1 und fragt Immich (`bulk-upload-check`), ob das Konto diesen Inhalt
  hat. Ergebnis je Datei: in Immich, nur im Papierkorb von Immich, nicht in
  Immich oder nicht lesbar. Der Name spielt keine Rolle. Ausgelassen werden
  andere Dateitypen, leere Dateien, System-Dateien, Links, Synology-Ordner
  (`@eaDir`, `#recycle` …) und jeder Ordner von MediaAssistant: Eingänge,
  Ablage, Daten, auch wenn er nur seine Markierung `.mediaassistant` trägt oder
  ein zweites Mal eingebunden ist. Eine schon geprüfte, unveränderte Datei
  (gleiche Grösse und Änderungszeit) wird nicht noch einmal gelesen. Eine
  abgebrochene Prüfung geht deshalb beim nächsten Mal schnell weiter.
- **Löschen** nimmt nur die Dateien „In Immich“, in Paketen zu 500. Vor jedem
  Paket muss jede Datei noch die gelesene sein, und Immich wird erneut gefragt.
  Eine Datei, die Immich nicht mehr hat oder nur noch im Papierkorb, bleibt.
  Die Synology-Vorschaubilder einer gelöschten Datei gehen mit, leer gewordene
  Ordner auf Wunsch auch. Gelöscht wird endgültig: Was ein Container löscht,
  landet nicht im Papierkorb der Synology.
- Jede gelöschte Datei steht im Protokoll der Dateioperationen (`purge`, Art
  `archive`, ohne Job) und vorher und nachher im Systemlog. Ebenso Start und
  Ende jeder Prüfung und jedes Pakets.
- Prüfen und Löschen laufen im Hintergrund in einer eigenen Spur, mit Fortschritt,
  Restzeit und Abbrechen. Die Duplikat-Seite und die anderen Werkzeuge bleiben
  frei. Die Liste der Dateien lässt sich filtern und als CSV herunterladen.
  Ein Link zeigt das Bild in Immich.
- Starten lässt sich beides nur auf der Seite, hinter dem Login. Die
  Diagnose-API zeigt nur die Zusammenfassung (`archive`, ausführlich unter
  `?task=archive`) und hat keinen Weg zum Löschen.

Das funktioniert, weil MediaAssistant im Sidecar-Modus (Live) die Dateien
unverändert hochlädt. Im direkten Modus schreibt es vor dem Hochladen in die
Datei. Das Original hat dann eine andere Prüfsumme, gilt als „Nicht in Immich“
und bleibt liegen.

### Test

`test_archive.py` (neu, 49 Prüfungen gegen das echte Dev-Immich) und E2E
US-43: zwei Bilder durch die Pipeline nach Immich, im Sidecar- und im direkten
Modus, ihre Originale und ein nie eingelesenes Bild in der alten Ablage. Nur
das Original aus dem Sidecar-Modus wird gefunden und gelöscht, das Bild in
Immich bleibt unverändert.

## v3.10.1 — 2026-12-11

### Fix: Duplikat-Auflösung liess Dateien ohne Job im Duplikat-Ordner liegen

Gleiche Dateien mit gleichem Namen aus zwei Ordnern (z. B.
`SD-Karte/00002.MTS` und `Ferien/…/Videos/00002.MTS`) landen im Duplikat-Ordner
als eine einzige Datei. `fileops` legt keine zweite an („derselbe Inhalt lag
bereits dort“), der zweite Job verweist auf die Datei des ersten. Beim Auflösen
der Gruppe wurden die Spender nacheinander weggeräumt:
- Der erste durfte die Datei nicht in den Papierkorb legen, weil der zweite
  darauf verwies („Löschen verweigert … wird verwendet von“).
- Der zweite liess sie liegen, weil sie dem ersten gehörte.

Danach waren beide Jobs gelöscht. Die Datei lag samt `.log` ohne Job in
`error/duplicates/`. Auf Live geschah das seit dem 2026-11-02 71-mal: 50-mal am
2026-12-09 und 21-mal am 2026-12-11, z. B. MA-2026-92394/-92401. Verloren ging
nichts, das behaltene Bild war jeweils geprüft vorhanden.

Jetzt löst ein Spender vor dem Papierkorb die Verweise der anderen Spender
derselben Gruppe auf seine Datei, wie es für Immich-Assets schon war.
Verweise des behaltenen Jobs und von Jobs ausserhalb der Gruppe halten die
Datei weiterhin. Das gilt für „Behalten“, „Automatisch bereinigen“ und „Alle
löschen“. Bei „Alle löschen“ meldete die Seite bisher „bleibt (wird verwendet
von …)“.

### Reparatur beim Start: Reste prüfen und wegräumen

Beim ersten Start von 3.10.1 läuft einmal eine Reparatur
(`migration.shared_donor_files`). Sie erfasst jede lokale Datei in einem
Duplikat-Ordner, die einem gelöschten Job gehört und auf die nur gelöschte
Jobs verweisen. Vorher gleicht sie ab, ob das in der Auflösung behaltene
Original („Kept: …“ beim Spender) abgelegt ist:
- **Original fertig oder in Review, ein Exemplar davon jetzt geprüft:** Die
  Datei ist nur eine übrig gebliebene Kopie. Sie kommt mit `.xmp` und `.log`
  in den Papierkorb des Sets.
- **Gruppe mit „Alle löschen“ aufgelöst:** ebenfalls in den Papierkorb, so
  wollte es der Benutzer.
- **Original nicht abgelegt oder nicht prüfbar:** Der Job des Spenders
  erscheint wieder als Fehler. Die Meldung nennt das Original und den Ort der
  Datei. In der Fehlerliste entscheidet man dann: Retry verarbeitet die Datei
  neu, Löschen legt sie in den Papierkorb.

Ist Immich nicht erreichbar oder fehlt ein Laufwerk, wird nichts entschieden.
Die Reparatur läuft dann beim nächsten Start noch einmal. Das Systemlog (Quelle
`recovery`) nennt, wie viele Dateien in den Papierkorb kamen und welche Jobs
wieder Fehler sind.

### Test: US-42

Neue E2E-Story US-42 mit drei gleichen Dateien aus drei Ordnern gegen das
Dev-Immich. Zwei werden Duplikate und teilen sich eine Datei. Geprüft wird
„Behalten“ des Originals und „Alle löschen“: Vor dem Fix waren 4 von 9
Prüfungen rot, die Datei blieb liegen. Ein dritter Teil stellt einen Rest des
alten Codes nach. Ist das Original abgelegt, landet die Datei im Papierkorb.
Liegt das Original nicht mehr in Immich, wird der Spender wieder ein Fehler, und
Retry lädt die Datei neu nach Immich.

## v3.10.0 — 2026-12-11

### Feature: Videos aus Camcordern und ältere Videoformate (.mts, .m2ts, .wmv, .webm)

Beim Einlesen eines alten Bilderordners blieben auf Live 77 `.mts`-, 21
`.wmv`- und ein `.webm`-Video liegen (Liste von MA-Restdateien, 2026-12-11).
Immich nimmt alle drei Typen, MediaAssistant las sie nicht ein. Jetzt nehmen der Eingang und
Immich Auto-Tagging auch `.mts`, `.m2ts`, `.wmv` und `.webm`.

Die Videotypen standen bisher in fünf Listen, und jede war anders. IA-02 und
IA-04 kannten weder `.mpg` noch `.mpeg`, `.vob` oder `.asf`. Solche Videos
bekamen keine Bilder für die KI („Format .mpg nicht konvertierbar,
KI-Analyse übersprungen“) und keinen Video-pHash für die Duplikat-Erkennung.
Jetzt gibt es eine Liste in `inputs/common.py`. IA-01, IA-02, IA-04, die
Vorschau und die Job-Seite lesen sie alle.

### Fix: Tags und Beschreibung auch für Dateien, in die ExifTool nicht schreibt

In AVI, MTS, M2TS, WMV, WebM, MKV und MPG schreibt ExifTool nicht, ebenso in
GIF, BMP und RAW. IA-07 übersprang solche Dateien, auch im Sidecar-Modus. In
Immich kamen dann nur die Kategorie und der Ordner an. Live MA-2026-77065
(eine AVI): Die KI fand „Persönliches Video“, die Quelle „Kamerafoto“ und fünf
Tags. Immich bekam nur `01 Kategorie/Persönliches Video` und den Ordner-Tag,
ohne Quelle, Tags der KI, Ort und Beschreibung.

Jetzt gilt:
- **Sidecar-Modus:** Jedes Format bekommt seine Sidecar. Sie lässt die Datei
  unverändert, das Format spielt keine Rolle.
- **Direkter Modus mit Immich als Ziel:** Tags und Beschreibung gehen über die
  API, wie beim Neu ausführen im API-Modus (`write_mode: immich_api`). Die
  Datei bleibt unverändert.
- **Direkter Modus mit lokaler Ablage:** wie bisher übersprungen, denn die
  Datei kann die Tags nicht aufnehmen.

Schon verarbeitete Videos dieser Typen bekommen ihre Tags mit „Neu ausführen“
von IA-07 (IA-08 folgt). Bei `.mpg`, `.vob` und `.asf` gehören auch IA-04 und
IA-05 mit KI dazu.

### Test: US-41

Neue E2E-Story US-41: echte `.MTS`-, `.wmv`-, `.webm`- und `.m2ts`-Videos aus
einem Unterordner gegen das Dev-Immich, in Sets mit Sidecar-Modus, direktem
Modus und lokaler Ablage. Geprüft wird:
- Der Eingang nimmt die Videos, das `.THM` daneben nicht.
- IA-04 zieht Bilder für die KI, IA-02 berechnet den Video-pHash.
- In Immich stehen KI-Tags, Quelle, Ordner-Tag, Album und Beschreibung, die
  Datei ist unverändert.
- In der lokalen Ablage liegt die Sidecar neben dem Video.

Mit dem Code von 3.9.1 sind 12 von 16 Prüfungen rot, dann bricht der Lauf ab.
Mit 3.10.0 sind alle 25 grün.

`test_data_safety_immich.py` R-10a (Absturz in der Duplikat-Auflösung) löste
seit 3.9.0 keinen Absturz mehr aus: Der Test ersetzte
`_resolve_duplicate_group`, „Behalten“ ruft aber seither `_claim_keep` und
im Hintergrund `_finish_keep` auf. Dazu holte `settle()` den nachgestellten
Absturz der Hintergrund-Aktion nur ab, statt ihn weiterzugeben. Jetzt stürzt
der Test in `_finish_keep` ab und gibt den Absturz weiter. R-10a ist wieder
auswertbar und grün.

## v3.9.1 — 2026-12-09

### UI: „Automatisch bereinigen“ verschwindet nicht mehr

Auf Live waren nach dem Bereinigen noch 51 Duplikat-Gruppen übrig, alle
ähnliche Bilder oder Videos. Die darf „Automatisch bereinigen“ nicht anfassen,
weil man sie selbst vergleichen muss. Die Seite blendete den Knopf dann ganz
aus, und oben rechts stand nur noch „…“. Das sah aus, als fehle ein Knopf.

Jetzt bleibt der Knopf stehen, solange es Gruppen gibt. Lässt sich keine
automatisch bereinigen, sagt das sein Menü: „Übrig sind ähnliche Bilder und
Videos. Bitte selbst vergleichen und eine Datei behalten.“ Beide Einträge sind
dann aus. Ohne Gruppen gibt es den Knopf weiterhin nicht. Neu im
Design-System: `ui-menu-note`, ein Satz im Menü.

Reproducer `test_dup_page_errors.py` Teil A: Seite mit 51 Gruppen und keiner
zum Bereinigen. Vor dem Fix fehlte der Knopf, jetzt sind Knopf und Hinweis da
und beide Einträge aus. Mit Gruppen zum Bereinigen gibt es keinen Hinweis.

## v3.9.0 — 2026-12-09

### UI: Knöpfe mit längerer Arbeit laufen im Hintergrund

Auf Live hat „Behalten“ bei 9 Video-Gruppen am 2026-12-09 zwischen 16 und
91 Sekunden gedauert, die Gruppen waren innerhalb einer Minute angeklickt. Die
Arbeit lief im Request des Knopfs, alle 9 nebeneinander: das Video prüfen,
nach `reprocess/` kopieren, den Spender in den Papierkorb legen. Daneben liefen
6 Jobs in der Verarbeitung, alle auf denselben Platten und derselben
Datenbank. Selbst eine winzige `.log`-Datei zu löschen dauerte 2 bis 18
Sekunden. Der Reverse Proxy gab nach 60 Sekunden auf, und die Seite sah aus,
als sei die App abgestürzt. Sie lief aber weiter, und alle 9 Gruppen wurden
fertig.

Jetzt prüft und reserviert der Knopf nur noch, was er braucht, und antwortet
sofort. Die Arbeit läuft im Hintergrund, eine Aktion nach der anderen
(`user_actions.py`). Die Seite zeigt sie in der Liste „In Bearbeitung“ mit
„läuft“ oder „wartet, 2. in der Reihe“. Die angeklickte Gruppe bleibt
gedimmt stehen, mit dem Abzeichen „Läuft im Hintergrund …“, bis sie fertig
ist, und verschwindet dann ohne Neuladen der Seite. Was abgelehnt wurde oder
nicht ganz klappte, steht darüber als Hinweis. Ein zweiter Klick auf eine
Gruppe oder Datei, an der gerade gearbeitet wird, wird abgelehnt.

Umgebaut sind alle Knöpfe, die bisher im Request mit Dateien oder Immich
arbeiteten:
- Duplikate: „Behalten“, „Kein Duplikat“, „Alle löschen“, Duplikat löschen
  (nur API). „Automatisch bereinigen“ reiht sich in dieselbe Warteschlange
  ein.
- Review: einordnen, löschen, „Alle als Sourceless ablegen“ (mit Fortschritt
  „3 von 9“).
- Job-Seite: Retry (Datei suchen, prüfen und kopieren bzw. aus Immich laden)
  und Löschen. Ein fehlendes Laufwerk oder ein Job in Verarbeitung wird
  weiterhin sofort gemeldet.
- Verlauf: Exemplar wiederherstellen.
- Einstellungen: „Modelle prüfen“, in einer eigenen Warteschlange, damit es
  nicht auf Dateiaktionen wartet.

Eine Duplikat-Auflösung, die ein Neustart unterbrochen hat, steht als
„unterbrochen, wird fortgesetzt“ in der Liste. Sie wird 10 Minuten nach dem
Start fortgesetzt, ohne dass jemand die Seite öffnen muss.

Die Duplikat-Seite lädt zudem schneller: Die 10 Gruppen einer Seite werden
gleichzeitig gelesen, und jede Datei wird nur noch einmal nachgeschlagen statt
zweimal. Auf Dev ging eine volle Seite von 4,5 auf 2,9 Sekunden zurück.

E2E US-40: zwei Gruppen „Behalten“ und ein Job löschen, wie die Seite sie
schickt. Alle drei werden sofort beantwortet, die Gruppe steht unter „In
Bearbeitung“, und ein zweiter Klick auf sie wird abgelehnt. Laut Systemlog
laufen die drei nacheinander, und das Ergebnis ist dasselbe wie bisher. Die
übrigen Tests warten jetzt auf das Ende der Aktion (`test_support/actions.py`).

### Test: R-04b erwartet die Wahl aus 3.8.7

`test_data_safety_immich` R-04b ging davon aus, dass „Automatisch bereinigen“
die HEIC-Fassung ohne Datei behält und deshalb nichts löscht. Seit 3.8.7 wählt
es ein Mitglied mit Datei (`_keep_choice`), hier das Original in Immich, und
legt die Variante mit pHash 0 in den Papierkorb des Sets. Der Test prüft jetzt
genau das: Behalten wird eine geprüfte Kopie, B ohne Datei wird nicht
eingereiht, und die Variante liegt wiederherstellbar im Papierkorb.

## v3.8.7 — 2026-12-09

### Fix: Die Duplikat-Seite empfiehlt nur eine Datei, die es gibt

Bei den 10 Gruppen, die 3.8.5 auf Live hinterlassen hat (z. B. CIMG7177.JPG:
`MA-2026-72281` mit `-76543` und `-77146`), war der Fehler-Job ohne Datei
„Empfohlen“. Die Seite zeigte ihn als „Nicht gefunden“, setzte aber den Stern
und den blauen Knopf „Behalten“ auf ihn. Die Empfehlung geht nach Qualität,
und alle drei hatten dieselben Bilddaten aus dem ersten Lauf. Bei Gleichstand
gewinnt der älteste Job, hier also der ohne Datei. „Automatisch bereinigen“
wählte genauso und übersprang die Gruppe dann jedes Mal, weil die gewählte
Datei fehlte.

Jetzt kommen für die Empfehlung und für „Automatisch bereinigen“ nur
Mitglieder mit Datei in Frage, lokal oder in Immich (`_keep_choice`). Gibt es
keines, bleibt es wie bisher. Das Original ohne Datei behält sein Abzeichen
„Original“.

Für Live: Die 10 Gruppen lassen sich jetzt mit „Behalten“ beim empfohlenen
Mitglied oder mit „Automatisch bereinigen“ auflösen. Das Original ohne Datei
wird dabei gelöscht.

Reproducer E2E US-39: Gruppe mit einem Fehler-Job ohne Datei als Original und
zwei Kopien mit gleichen Bilddaten. Vor dem Fix rot wie auf Live, empfohlen
war das Original ohne Datei. Danach grün: Die Seite empfiehlt eine Kopie,
„Automatisch bereinigen“ wählt dieselbe, und Behalten legt sie ab und löscht
das Original ohne Datei, ohne dass eine Datei verloren geht.

## v3.8.6 — 2026-12-09

### Diagnose: Wächter für eine hängende App

Auf Live schrieb die App am 2026-12-09 ab 10:13 Uhr vier Minuten lang keine
einzige Zeile mehr, auch nicht den minütlichen Immich-Abruf. Um 10:17 endete
der Prozess mit Exit-Code 0, Docker startete ihn neu. Es war kein
Speicher-Kill (`OOMKilled: false`), und niemand hatte den Container von Hand
neu gestartet. Die Platten waren zu der Zeit sehr langsam: Ein Drohnen-Video
wurde kopiert, ein JPG zu verschieben dauerte 45 Sekunden. Wo die App hing,
stand nirgends.

Jetzt meldet sich die Event-Loop alle 5 Sekunden beim `faulthandler` von
Python. Kommt sie 60 Sekunden lang nicht dazu, schreibt dessen eigener
C-Thread die Stacks aller Threads in `data/loop_stalls.log`, und wiederholt
das jede Minute, solange sie hängt. Das funktioniert auch, wenn ein C-Aufruf
den Interpreter blockiert oder die Ausgabe ins Docker-Log steht. Läuft die
Loop wieder, kommt „App hing … s (Event-Loop blockiert)“ mit den Stacks ins
Systemlog. Endet der Prozess während des Hängens, kommt die Meldung beim
nächsten Start („App hing vor dem letzten Neustart“). Beim nächsten Hänger
steht also im Log, in welchem Aufruf die App stand.

Getestet mit `test_loop_watchdog.py` (echter `faulthandler`, echtes
Systemlog): blockierte Loop mit Name der blockierenden Funktion, Abzug eines
beim Hängen beendeten Prozesses beim nächsten Start, keine Meldung bei
normaler Loop.

## v3.8.5 — 2026-12-09

### Fix: Eine neu eingelesene Datei ist kein Duplikat ihres alten Fehler-Jobs

Auf Live liessen sich 10 Jobs der grossen Kopie vom 2026-12-05
(`MA-2026-72268` … `-72291`, Fotos und AVI-Videos) nicht erneut versuchen:
„Datei nicht auffindbar — Kein geprüftes Exemplar dieses Jobs gefunden
(weder lokal noch in Immich)“. Die Dateien waren nicht verloren. Sie lagen
bytegleich in `error/duplicates/`, bei neueren Jobs.

So kam es dazu: Die Jobs waren bei der Überlastung abgestürzt (vor 3.8.4 als
Fehler), die Datei blieb im Eingang. Der Scanner liest eine Datei im Eingang,
deren Job auf „Fehler“ steht, als neuen Job ein. Der neue Job übernimmt dabei
im Register den Platz der Datei. IA-02 prüfte beim Original aber nur, ob an
seinem Pfad eine Datei liegt. Das war die Datei des neuen Jobs selbst. So
wurde der neue Job zum exakten Duplikat des Fehler-Jobs, und seine Datei kam
nach `error/duplicates/`. Dasselbe geschah einer bytegleichen Kopie aus einem
anderen Ordner. Der Fehler-Job hatte keine Datei mehr, jeder Retry scheiterte.

Jetzt zählt ein Original nur, wenn das Register den Platz seiner Datei keinem
anderen Job gibt, mit dem es ihn nicht teilt. Das gilt für exakte Treffer,
RAW+JPG-Paare und ähnliche Bilder. Erkannt wird weiterhin nach Inhalt
(SHA-256, pHash), nie nach dem Dateinamen. Ein Retry, dessen Datei inzwischen
ein anderer Job eingelesen hat, nennt diesen Job: „Die Datei wurde als MA-…
neu eingelesen und gehört jetzt diesem Job — nichts verloren, dieser Job kann
gelöscht werden.“

Für Live: Auf der Duplikat-Seite bei diesen Gruppen den neueren Job von Hand
„Behalten“, danach die 10 Fehler-Jobs löschen.

Reproducer E2E US-38: ein Job auf „Fehler“ mit der Datei noch im Eingang, der
Scanner liest sie neu ein, dazu eine bytegleiche Kopie aus einem anderen
Ordner. Vor dem Fix rot wie auf Live, beide neuen Jobs Duplikate des
Fehler-Jobs. Danach grün: Die Kopie läuft durch, die neu eingelesene Datei
ist ihr Duplikat, keine Datei verloren, und der Retry nennt den neuen Job.

## v3.8.4 — 2026-12-05

### Fix: Eine ausgelastete Datenbank macht keine Jobs mehr zu Fehlern

Auf Live endeten am 2026-12-05 zwischen 12:30 und 17:00 Uhr 23 Jobs als
Fehler (`MA-2026-72262` … `-72292`), mit „database is locked“, „locking
protocol“ oder „Pipeline-Crash“. Eine grosse Kopie in den Eingang lastete
dieselben Platten aus, auf denen die Datenbank liegt. Ein Schreibzugriff
wartete länger als die zehn Minuten, die SQLite wartet, und scheiterte dann.
Die Pipeline behandelte das als Fehler des Jobs. Bei IA-07 und IA-08 kam die
Datei nach `error/`, ausserhalb eines Moduls blieb sie liegen und der Job
wurde als „Pipeline-Crash“ markiert. Die Dateien liegen in `error/` bzw.
noch im Eingang.

Eine Datenbank, die keinen Schreibzugriff mehr annimmt, ist jetzt ein Problem
der Infrastruktur wie ein fehlender Dienst. Die Pipeline hält an, das
Dashboard nennt „Datenbank“ als Grund. Der Job geht zurück in die
Warteschlange, kein Fehler, nichts nach `error/`. Der Health-Watcher prüft
alle 30 Sekunden mit einem eigenen kleinen Schreibzugriff, ob die Datenbank
wieder schreibt (höchstens 5 Sekunden), und setzt dann fort. Weil während der
Pause keine neuen Jobs starten, entlastet das auch die Platten. Das gilt im
Modul (alle Module, auch beim Neu ausführen) und für einen Absturz ausserhalb
eines Moduls.

Für Live: Die 23 Jobs nach dem Update erneut versuchen, am besten, wenn die
Kopie fertig ist. Der Neustart durch das Update gleicht vorher offene
Dateioperationen ab.

Reproducer E2E US-37 gegen die echte Datenbank: Die Schreibsperre wird
während IA-08 von einer zweiten Verbindung gehalten, die Wartezeit ist nur im
Testprozess auf 2 Sekunden verkürzt. Gleich wie auf Live: SQLite meldet
„database is locked“. Vor dem Fix rot: Job „error“, Datei in `error/`,
„Pipeline-Crash“. Danach grün: Job wartet, Lauf unvollendet geschlossen,
danach fertig. Dazu kommen die Prüfung der Datenbank sowie Auto-Pause und
Fortsetzen durch den Health-Watcher.

## v3.8.3 — 2026-12-05

### UI: Eine Duplikat-Gruppe ganz löschen

Bisher blieb bei jeder Duplikat-Gruppe eine Datei übrig: „Behalten“ und
„Automatisch bereinigen“ wählen immer eine aus. Sind alle Dateien einer
Gruppe unerwünscht, musste man eine behalten und sie danach auf ihrer
Job-Seite löschen. Jetzt hat jede Gruppe im Kopf den Knopf „Alle löschen“.

Alle Dateien der Gruppe kommen in den Papierkorb: lokale Dateien in den
Papierkorb des Sets, das Bild in Immich in den Papierkorb von Immich, nie
endgültig. Die Jobs bleiben mit Status `deleted` erhalten. Ein Bild, das ein
Job ausserhalb der Gruppe verwendet, bleibt, und die Meldung nennt diesen
Job. Hat die Gruppe inzwischen eine Datei mehr als auf der Seite angezeigt,
wird nichts gelöscht. Die Rückfrage kommt immer, auch wenn die Rückfragen
der Duplikat-Seite in den Einstellungen ausgeschaltet sind.

Das Löschen beansprucht die Gruppe wie „Behalten“ (Status `resolving`, Plan
im Job). Stürzt die App mittendrin ab, führt der nächste Start das Löschen
zu Ende.

Getestet: E2E US-36 (drei gleiche Dateien, Gruppe gewachsen → abgelehnt,
alle drei gelöscht, Bild im Papierkorb von Immich, Kopien im Papierkorb des
Sets, Gruppe weg von der Seite) und `test_immich_dedup.py D14` gegen echtes
Immich (geteiltes Asset nur einmal in den Papierkorb, Asset eines Jobs
ausserhalb bleibt, Wiederaufnahme nach einem Absturz).

## v3.8.2 — 2026-11-03

### Fix: Ein Tag, das Immich schon gelöscht hat, gilt als gelöscht

Auf Live meldete „Schreibweisen zusammenführen“ 15 von 1836 Tags als „nicht
zusammengeführt“, alle mit „HTTP 400 — Not found or no tag.delete access“.
In Wahrheit waren sie zusammengeführt. Die Bilder hingen schon am Ziel, und
Immich hatte das Tag gelöscht, antwortete bei grossen Tags aber erst nach
mehr als 30 Sekunden. Der zweite Versuch fand das Tag nicht mehr. Für ein
Tag, das es nicht mehr gibt, antwortet Immich 3 mit 400, nicht mit 404 wie
bisher angenommen. Weil diese Tags als Fehlschlag galten, liess die
Nachkontrolle sie aus.

Jetzt gilt ein Tag, das Immich nicht mehr kennt, als gelöscht: Bei einer
400 schaut MediaAssistant in der Liste der Tags nach. Ein fehlendes Recht
bleibt ein Fehler, Immich meldet es mit 403. Das Löschen wartet bis zu
120 statt 30 Sekunden auf die Antwort. Das gilt für jedes Löschen eines
Tags: Zusammenführen, Nachkontrolle, Neu taggen, Tag-Aufräumen und leere
Tags.

Für Live heisst das: Die 15 Tags sind zusammengeführt. Hat Immich bei
einem davon die alte Schreibweise aus der Sidecar zurückgeholt, schlägt die
nächste Suche sie wieder vor.

Reproducer `test_tag_merge.py D` gegen echtes Immich: ein schon gelöschtes
Tag löschen, ein Schlüssel ohne Recht zum Löschen (bleibt Fehler, Tag
bleibt), Zusammenführen mit verspäteter Antwort beim Löschen. Vor dem Fix
rot mit genau der Meldung von Live, danach grün.

## v3.8.1 — 2026-11-03

### Fix: Werkzeuge verlieren eine lange Aufgabe nicht mehr aus den Augen

Auf Live brach die Anzeige von „Schreibweisen suchen“ mitten in der Suche ab
mit „SyntaxError: Unexpected token '<', "<!DOCTYPE "… is not valid JSON“.
Die Suche lief auf dem Server weiter, nur die Seite fragte nicht mehr nach.
Die Seite fragt jede Sekunde nach dem Stand der Aufgabe. Kam dabei ein
einziges Mal HTML statt JSON zurück, gab sie auf. Das passiert, wenn der
Reverse Proxy kurz eine Fehlerseite liefert oder wenn die Anmeldung während
einer langen Suche abläuft.

Jetzt versucht jedes Werkzeug der Seite (Tag-Aufräumen, Schreibweisen
zusammenführen, leere Tags, Tags in Gruppen umstellen) nach einem
Fehlschlag eine Minute lang alle 3 Sekunden weiter und zeigt „Verbindung
unterbrochen, versuche erneut …“. Erst danach meldet es, dass die Aufgabe
auf dem Server weiterläuft und ein Neuladen der Seite sie wieder zeigt. Die
Wartungsseite war schon fehlertolerant.

Geprüft im Browser (Playwright gegen Dev): zwei Fehlerseiten des Proxys,
dann die echte Antwort, und das Ergebnis erscheint; bei dauerhaftem Ausfall
erscheint nach 20 Versuchen der Hinweis zum Neuladen.

## v3.8.0 — 2026-11-03

### Fix: „Verwaiste aufräumen“ markierte Jobs, deren Inhalt in Immich noch da ist

Auf Live hat der Lauf vom 2026-11-02 4600 Jobs als verwaist markiert. Die
Auswertung über die Diagnose-API (neu in 3.7.0):

- **Rund 3500 sind Spender aus der Duplikat-Auflösung vom April.** Ihre eigene Datei wurde damals entfernt, der Inhalt liegt im Original in Immich. Sie bleiben verwaist, verloren ist nichts.
- **Rund 800 (Stichprobe 12 von 40 `no path`) waren normale Uploads nach Immich mit leerer Spalte `target_path`.** Die Prüfung schaute nur auf diese Spalte und übersah die Asset-ID des Jobs.
- **20 der 62 `immich asset gone` hatte MediaAssistant wegen NSFW selbst in den gesperrten Ordner gelegt.** Ein API-Key sieht solche Assets nicht, Immich antwortet wie bei einem gelöschten. `fileops` kannte den Fall schon (Sperrmarke von IA-08), „Verwaiste aufräumen“ fragte bei Jobs ohne Registereintrag aber nur `asset_exists`. Das wertete jede Antwort ausser 200 als „weg“, auch ein 401.

Jetzt:
- Bei leerem `target_path` wird die Asset-ID geprüft.
- Den Zustand eines Assets liefert `get_asset_state`. Eine Antwort ohne Zustand (401, 5xx, Zeitüberschreitung) entscheidet nichts.
- Ein Asset, das IA-08 gesperrt hat, gilt als vorhanden (`fileops.locked_by_ma`).
- **Schon verwaiste Jobs werden erneut geprüft.** Ist ihr Inhalt da, bekommen sie ihren früheren Status zurück. Der steht in der Meldung „Auto-orphaned from …“. Ein leeres Ziel wird nachgetragen, die Meldung gelöscht.
- Ergebnis, Systemlog und Wartungsseite nennen, wie viele zurückkamen.

Auf Live holt ein Klick auf „Verwaiste aufräumen“ (mit Immich) die falsch markierten zurück. Assets, die du selbst gesperrt hast, kann ein API-Key nicht von gelöschten unterscheiden. Ihre Jobs bleiben verwaist, das ist nur eine Markierung.

Getestet: `test_maintenance_results.py` Teil W (rot vor dem Fix: 2/6, danach 6/6) und E2E **US-34** mit einem echten Upload, dessen Zustand wie auf Live nachgestellt wird.

### Neu: flache Ortsnamen in den Ortsbaum (Schreibweisen zusammenführen)

Auf Live tragen 2632 Bilder ein flaches „Schweiz“ neben „03 Orte/Schweiz/…“.
Die Quellen: alte Schlüsselwörter in den Dateien aus der Zeit vor den
Tag-Gruppen, darunter die kaputt geschriebenen „?sterreich“ und „Z?rich“,
die KI, die den Ort als Inhalts-Tag setzt (etwa jedes 30. Bild), und andere
Programme.

- **Vorschlag:** Ein flaches Tag, dessen Name einem Ort im Ortsbaum entspricht, egal welcher Sprache, wird vorgeschlagen, etwa „Schweiz“ → „03 Orte/Schweiz“. Trägt nur ein Ast den Namen, steht die Zeile auf →. Tragen mehrere ihn, steht sie auf ✕, und die anderen Äste werden genannt.
- **Bilder:** Hat ein Bild den Ort im Baum schon, auch genauer, behält es seinen Ort und verliert nur das flache Tag. Die anderen bekommen den Ast. Tiefere Orte werden zuerst bearbeitet, damit ein Bild nicht zusätzlich den Elternknoten bekommt. Immichs Index hinkt nach, darum merkt sich der Lauf, was er selbst zugewiesen hat.
- **Ketten funktionieren:** „SCHWEIZ“ → „Schweiz“ → „03 Orte/Schweiz“.
- **Sidecars:** Den Pfad bekommen nur Dateien mit Ortsfeld (`TagsList`) und ohne Ort darin. Eine Datei mit genauerem Ort verliert nur das flache Tag. Eine Datei ohne Ortsfeld bleibt unverändert und behält ihren Ort.
- **Keine neuen flachen Orte:** IA-07 lässt bei Tag-Gruppen Inhalts-Tags der KI weg, die einem Ort des eigenen Fotos entsprechen (Land, Stadt, Ortsteil). Die Fingerabdrücke ändern sich dadurch nicht, bestehende Ergebnisse gelten nicht als veraltet.

Gemessen an Immich 3.3.5: Die Suche nach einem Tag findet auch die Bilder seiner Unterebenen. Zwei Tags in einer Suche liefern nichts, die Schnittmenge rechnet MediaAssistant selbst.

Getestet: `test_tag_merge.py` Teil P (12 Prüfungen, Immich und Sidecars), `test_content_language.py` G-07 und E2E **US-33** mit einem echten Pipeline-Foto.

### Neu: kaputte Wörter ohne Lösung — von Hand berichtigen oder Bilder neu taggen

Kaputte Schreibweisen, die weder eine heile Schreibweise noch die Fotos
noch die KI erklären, standen bisher nur als Liste da. Jetzt hat jedes Wort
eine eigene Zeile:

- **→ mit Eingabefeld:** Die eingetippte Schreibweise wird wie eine Reparatur übernommen. Tippen wählt → von selbst.
- **↻ Bilder neu taggen:** Die Jobs der Bilder laufen über „Neu ausführen“ noch einmal ab IA-05 (KI, dann IA-07 und IA-08, Immich-Modus `api`, über die Warteschlange). Das kaputte Tag wird nur bei Bildern entfernt, deren Job der Auftrag angenommen hat, in Immich und in den Sidecars. Neu taggen allein würde es nicht entfernen, es stammt aus alten Dateien und nicht von MediaAssistant. Bilder ohne Job behalten es. Läuft schon ein Sammelauftrag, wird nichts angefasst, und das Ergebnis sagt das.
- **✕:** Nichts geschieht, wie bisher.

Getestet: E2E **US-35**. Ein echtes Foto bekommt zwei kaputte Tags, ein Bild ohne Job eines davon. Das eine wird von Hand berichtigt, beim anderen wird neu getaggt. Geprüft wird: Auftrag angelegt, Tag nur beim Bild mit Job entfernt, IA-05 lief neu.

### UI: Schreibweisen zusammenführen — eine Liste, Richtung statt Häkchen

- **Eine Liste statt fünf Abschnitten,** gruppiert nach Art. Jede Gruppe hat eine Kopfzeile, jede Zeile vorne ein farbiges Symbol: Schreibweise grau, regionale Anpassung (Schweizer Schreibung: ss statt ß) pink, Umlaut violett, kaputtes Zeichen gelb, repariert blau, andere Sprache hellblau, Ort grün, ohne Lösung rot. Eine Legende oben zählt die Arten und springt zur Gruppe.
- **Richtung statt Häkchen:**
  - **→** führt links in rechts zusammen.
  - **←** kehrt um. Das gibt es bei zwei Schreibweisen eines Wortes und bei Übersetzungen in ein bestehendes Tag. Bei einer Übersetzung in ein neues Tag ist ← ausgegraut, mit Erklärung.
  - **✕** führt nicht zusammen. Es ist rot, wenn es gewählt ist, und wird gemerkt wie bisher.
- **Durchgestrichen ist, was wegfällt,** grün, was bleibt. Bisher war das nicht angehakte Tag durchgestrichen, also genau umgekehrt.
- Die Texte sprechen von →, ← und ✕ statt von Häkchen.

### Fix: Umlaut-Fälle — die Schreibweise mit mehr Bildern ist das Ziel

Bisher war die Schreibweise mit Umlaut immer das Ziel, weil die andere als
beschädigt galt. Bei Namen und bei Wörtern mit zwei gültigen Formen stimmt
das nicht. Auf Live: ein Name mit 21 Bildern sollte in seine Schreibweise in
Grossbuchstaben mit Umlaut und 1 Bild aufgehen, „Krane“ (21) in „Kräne“ (1).
Jetzt ist das Ziel die Schreibweise mit mehr Bildern und Sidecars, bei
Gleichstand die mit Umlaut. Bei den vier Umlaut-Fällen von Live, die die KI
als dasselbe Wort erkennt, ergibt das in allen vier die richtige Richtung.
Getestet: `test_tag_merge.py` S-11, rot mit der alten Regel, grün mit der neuen.

### Bekannt: weiterhin #58

Mit dem lokalen Modell von Live (qwen3.5-4b) übersah die Übersetzungssuche
wie in 3.7.0 „Beach → Strand“: `test_tag_merge` 60/63. Mit gemma-4 bei
Infomaniak 63/63, US-30 lokal 10/10.

## v3.7.0 — 2026-11-02

### Neu: Modelle prüfen — nur bildfähige wählbar, Nachdenken automatisch abgeschaltet

Die OpenAI-Schnittstelle nennt in `/models` nur die Namen der Modelle. Ob ein
Modell Bilder versteht oder vor der Antwort „nachdenkt“, sagt sie nicht. Der
Dialog zeigte darum alle Modelle, bei Infomaniak auch die drei
Einbettungsmodelle. Ein denkendes Modell wie Qwen3.8 verbrauchte beim
IA-05-Prompt alle 500 Tokens fürs Nachdenken und lieferte keinen Text.

- **Knopf „Modelle prüfen“** im Dialog des KI-Backends: Jedes Modell bekommt über die Standard-Schnittstelle ein Testbild mit einer zufälligen zweistelligen Zahl und die Frage nach der Zahl. Nichts davon ist anbieterspezifisch.
  - Wer die Zahl nennt, versteht Bilder. Eine Farbe lässt sich raten: Ein bildfähiges Modell nannte ein rotes Quadrat „White“.
  - Ein Modell, das vorher denkt (`reasoning_tokens`), wird ein zweites Mal mit `reasoning_effort: "none"` gefragt. Antwortet es dann ohne Nachdenken, geht der Parameter künftig mit jeder Anfrage an dieses Modell. Sonst ist es für IA-05 ungeeignet.
  - Angeboten werden nur geeignete Modelle. Die anderen stehen mit Grund darunter: erkennt das Testbild nicht, denkt und lässt sich nicht abschalten, lehnt die Anfrage ab, hat nicht geantwortet.
  - Bei Infomaniak dauert die Prüfung aller zehn Modelle 2 Sekunden.
- **Nur auf Knopfdruck:** Ein lokaler Server (LM Studio, Ollama) lädt für die Antwort jedes Modell und könnte das Modell verdrängen, mit dem die Pipeline arbeitet. Darum prüft das Öffnen des Dialogs nichts. Es wendet nur die gespeicherten Ergebnisse an, ungeprüfte Modelle stehen mit „nicht geprüft“ da.
- **Beim Speichern** wird das gewählte Modell geprüft, wenn es noch nicht geprüft ist. Das gilt auch für ein von Hand eingetipptes, damit das Nachdenken von der ersten Anfrage an aus ist.
- **Ergebnis pro Adresse und Modell** in `ai.model_caps`. Ein Modell, das nicht geantwortet hat, wird nicht als „ohne Bilder“ gespeichert.
- **`reasoning_effort` nur, wo nachgewiesen:** Manche Backends lehnen den Parameter bei einem Modell ohne Nachdenken mit 400 ab, darum wird er nie pauschal gesendet.
- **Weggefallen:** Der Sonderweg über LM Studios eigene Schnittstelle (`/api/v0/models`). Die aktuelle LM-Studio-Version bietet sie nicht mehr an, der Dialog zeigte dort ohnehin alle Modelle ungefiltert.
- **Liste der Backends:** Sie meldet ein gespeichertes Modell, das die Prüfung als ungeeignet erkannt hat, mit „Modell ungeeignet“ und Grund.

Gemessen bei Infomaniak, alle zehn Modelle geprüft:
- **Bildfähig:** gemma-4-31B, Mistral-Small-4, Ministral-3, Apertus-v1.5
- **Bildfähig, Nachdenken abgeschaltet:** Qwen3.8-27B, Qwen3.5-397B, Kimi-K2.6
- **Abgelehnt:** die drei Einbettungsmodelle

IA-05 mit Qwen3.8 und abgeschaltetem Nachdenken: 1.1 s statt 18 s ohne Antwort.

Getestet in `test_ai_key.py` Teil C mit Test-Modellen jeder Art (liest die Zahl, blind, Einbettung, denkt und lässt sich abschalten, denkt immer, antwortet nicht). Das Test-Backend „liest“ die Zahl, indem es alle Kandidaten gleich zeichnet und vergleicht. Geprüft werden: Die Liste allein fragt kein Modell, geprüfte Ergebnisse bleiben, das Speichern prüft, und `chat()` schickt `reasoning_effort` nur an das denkende Modell. E2E **US-32**: Ein Backend wird mit einem denkenden Modell gespeichert, die Prüfung schaltet das Nachdenken ab, und ein Foto läuft mit `reasoning_effort: "none"` durch IA-05. US-23, US-30 und US-31 liefen auf Dev mit Qwen3.8 bei Infomaniak, der ganze Testlauf mit gemma-4 (siehe unten).

### Neu: Ausfallsicherung zwischen den KI-Backends

Mit zwei KI-Backends verteilte MediaAssistant die Anfragen nach freien
Plätzen. Antwortete eines nicht, gingen weiter Anfragen daran, das Modul
scheiterte, und die Dienst-Prüfung verlangte, dass *jedes* eingeschaltete
Backend bereit ist. Die ganze Pipeline hielt an, obwohl das andere Backend
bereit war.

- **Wechsel:** IA-05, OCR (IA-06) und die Werkzeuge fragen über eine gemeinsame Funktion (`ai_backends.chat`). Scheitert eine Anfrage, prüft sie das Backend über `/models`. Gescheitert heisst: keine Verbindung, Zeitüberschreitung, HTTP 5xx, ein abgelehnter Key (401/403) oder ein Modell, das fehlt (404).
  - Ist das Backend nicht bereit, wird es beiseitegestellt, und die Anfrage geht sofort an das nächste. Das Systemlog nennt Backend, Adresse und Grund.
  - Ist es bereit, wird es wie bisher bis zu dreimal mit Pause erneut versucht.
  - Eine abgelehnte Anfrage (z. B. 400, Bild zu gross) ist ein Fehler des Jobs, kein Grund zum Wechseln.
- **Zurück:** Ein beiseitegestelltes Backend bekommt keine Anfragen. Nach 60 Sekunden wird es erneut geprüft und nimmt Anfragen an, sobald es bereit ist („KI-Backend 1 wieder bereit“).
- **Dienst-Prüfung (Auto-Pause, Dashboard):** Die KI gilt als bereit, solange ein Backend bereit ist; die Meldung nennt das ausgefallene. Erst wenn keines mehr antwortet, hält die Pipeline an, wie bisher.
- **Diagnose-API:** `ai.set_aside` listet die beiseitegestellten Backends.
- **Ratenbegrenzung (HTTP 429):** Cloud-Anbieter begrenzen die Anfragen pro Minute, Infomaniak auf 50 (`x-ratelimit-limit`). Gemessen im Testlauf: Nach der Übersetzungssuche des Werkzeugs „Schreibweisen zusammenführen“ antwortete Infomaniak mit 429.
  - Bisher wertete IA-05 das als Fehler des Jobs, und die Dienst-Prüfung hielt die Pipeline an.
  - Jetzt wartet `chat()` auf demselben Backend und versucht es erneut (2, 4, 8, 16, 30 s, zusammen gut eine Minute; ein `Retry-After` des Servers gilt vor).
  - Hält die Begrenzung länger an, ist es ein Dienstproblem: IA-05 und OCR pausieren die Pipeline, wie bei einem Ausfall, und der Health-Watcher setzt fort.
  - **Die Grenze wird von vornherein eingehalten.** Warten allein reichte nicht: Die parallelen Fragen des Werkzeugs kamen nach dem Warten alle zugleich wieder und stiessen erneut an die Grenze (gemessen). `chat()` liest die Grenze aus den Antworten (`x-ratelimit-limit`, bei OpenAI `x-ratelimit-limit-requests`) und schickt einem Backend höchstens so viele Anfragen pro Minute. Meldet es `remaining: 0`, wartet `chat()` das Fenster ab.
- **Werkzeug „Schreibweisen zusammenführen“:** Scheiterte die Prüffrage einer Übersetzung, weil die KI nicht verfügbar war (z. B. 429), fiel der Vorschlag still weg. Jetzt meldet die Vorschau das als `ai_error`.
- **Leere Antwort:** Ein Modell, das erst „nachdenkt“, kann alle Tokens dafür verbrauchen und keinen Text liefern (gemessen mit Qwen3.8-27B bei Infomaniak). IA-05 stürzte dann mit `'NoneType' object has no attribute 'strip'` ab. Jetzt ist es ein Fehler des Jobs mit klarer Meldung (`finish_reason`, Hinweis auf ein anderes Modell). OCR liest eine leere Antwort als „kein Text“.

Getestet in `test_ai_key.py` Teil F mit zwei Backends im Container (antwortet, 503, lehnt ab, keine Verbindung, 429): Wechsel, kein zweiter Versuch am ausgefallenen, Dienst-Prüfung, Rückkehr nach der Prüfung, kein Wechsel bei 400, beide aus → nicht bereit, zweimal 429 → gewartet und dieselbe Antwort, dauerhaft 429 → 429 zurück, angekündigte Grenze (3 pro Fenster) nie überschritten. E2E **US-31**: Backend 1 antwortet nicht, Backend 2 ist das eingestellte. Ein Foto läuft durch, IA-05 kommt von Backend 2, die Pipeline hält nie an, das Log nennt Backend 1.

### Fix: KI-Backends mit API-Key (Infomaniak, OpenAI …) gelten nicht mehr als nicht erreichbar

Nur die eigentlichen KI-Anfragen (IA-05, OCR, Werkzeuge) schickten den
API-Key mit. Die Modellliste im Dialog, „Verbindung testen“, die Liste der
Backends, die Modul-Karte im Dashboard und die Diagnose fragten `/models`
ohne Key ab. Ein Backend, das einen verlangt, antwortete dort mit
„HTTP 401“. Aufgefallen beim Einrichten von Infomaniak auf Dev; mit LM Studio,
das keinen Key verlangt, blieb es unbemerkt.

Schlimmer als die Anzeige: Dieselbe Prüfung entscheidet über die Auto-Pause
(`services.py`). Mit einem solchen Backend galt die KI immer als nicht bereit.
Der erste Fehler eines KI-Moduls hätte die Pipeline angehalten, und der
Health-Watcher hätte sie nie fortgesetzt.

- Alle diese Prüfungen schicken jetzt den gespeicherten Key mit (`ai_backends.auth_headers`, `stored_key`).
- Die Modellliste im Dialog nimmt den eingetippten Key, sonst den gespeicherten dieses Backends. Sie wird neu geladen, sobald ein Key eingetippt ist.
- Die Liste ist jetzt ein POST (`/settings/ai-models`), damit ein eingetippter Key nie in einer URL oder einem Zugriffslog steht.
- Toter Code in `settings.js` (alte Modellliste ohne zugehörige Felder) entfernt.

Getestet in `test_ai_key.py` (neu) mit einem Backend im Container, das nur
auf seinen Key antwortet: Modellliste mit eingetipptem, falschem und
gespeichertem Key, Liste der Backends, Dienst-Prüfung, ohne Key 401, der Key
kommt in keiner Antwort zurück. Vor dem Fix 2/7, danach 7/7. Gegen
Infomaniak selbst liefert die Liste die Modelle; fünf davon lesen ein Testbild
richtig.

**E2E US-23** („KI-Modell fehlt“) verstellt jetzt das Modell jedes
eingeschalteten Backends statt fest das von Backend 1 — Dev kann für Tests
eine externe KI als Backend 2 nutzen (siehe AGENTS.md).

### Diagnose: Ergebnisse der Werkzeuge und der Wartung über die Diagnose-API (#57)

Was ein Werkzeug oder eine Wartungsaufgabe gefunden hat, stand bisher nur auf
der offenen Seite und im Speicher der App. Das Systemlog nannte nur Zahlen
(„1679 Vorschläge“, „4600 jobs marked orphan“), nach einem Neustart war das
Ergebnis weg. Von aussen liess sich weder prüfen, ob eine Aufgabe hängt, noch,
was sie vorgeschlagen oder markiert hat.

- **Letztes Ergebnis jeder Aufgabe wird aufbewahrt:** neue Tabelle
  `maintenance_results`, eine Zeile je Aufgabe und Art (z. B.
  `tag_merge:merge_scan` und `tag_merge:merge_apply`), mit Start, Ende,
  Fehler und Ergebnis. Jede Liste ist auf 2000 Einträge begrenzt, die volle
  Länge steht daneben (`items_total`). Die Zeile übersteht einen Neustart.
- **Diagnose-API, nur lesend, mit Token wie bisher:**
  - `maintenance`: die laufende oder letzte Aufgabe mit Phase, Zähler, Start und letzter Bewegung (`moved_at`). So unterscheidet sich eine langsame Aufgabe von einer, die hängt.
  - `?task=<name>`: die gespeicherten Ergebnisse einer Aufgabe. Beim Zusammenführen sind das alle Vorschläge mit Name, Ziel, Art, Häkchen, Grund der KI und Anzahl Fotos und Dateien.
  - `?status=<status>&since=<Datum>&limit=N`: Jobs eines Status, die sich seit dem Datum geändert haben, mit Schlüssel, Meldung, Art des Ziels und Set. Zum Beispiel alle heute als verwaist markierten.
  - Tag-Namen und Pfade sind persönliche Daten und gehen nur an den Inhaber des Tokens.
- **„Verwaiste aufräumen“ sagt, warum:** Ergebnis und Systemlog zählen nach
  Grund (`file gone`, `immich asset gone`, `foreign file at original_path`,
  `no path`), nach vorherigem Status und nach Art des Ziels; die Schlüssel
  der markierten Jobs stehen im Ergebnis. Für schon markierte Jobs steht der
  Grund in deren Meldung und ist über `?status=orphan` lesbar.

Getestet in `test_maintenance_results.py` (neu): Vorschau „Schreibweisen
zusammenführen“ über die App, Ergebnis über `?task=`; „Verwaiste
aufräumen“ an einem Test-Job mit Grund, Status und Ziel, Liste über
`?status=orphan&since=`; beides nach einem Neustart der App noch da; ohne
Token 404, falsches Datum 400.

Offen aus #57: eigene Phasen mit eigenem Zähler und die Laufzeit in der
Anzeige (Punkte 1 und 2) sowie die Ausfälle der KI bei Umlaut-Fällen und
Reparatur.

### UI: Schreibweisen zusammenführen — stehen gelassene Vorschläge neu vorschlagen

Was man in „Schreibweisen zusammenführen“ nicht anhakt, merkt sich das
Werkzeug: Beim nächsten Suchen erscheint der Vorschlag wieder, aber nicht
angehakt, und bei einem Umlaut-Fall fragt die KI nicht noch einmal. Das ist
richtig, wenn man sich entschieden hat — nicht aber, wenn man einen
Vorschlag nur stehen gelassen hat, weil man ohne die Bilder nicht sicher war.

Neu gibt es dafür den Schalter **„Stehen gelassene neu vorschlagen“** (aus
voreingestellt; die Beschreibung nennt, wie viele Vorschläge gemerkt sind).
Mit ihm wird ein früher nicht angehakter Vorschlag wie ein neuer behandelt:
Die KI prüft ihn wieder, angehakt wird nach denselben Regeln wie sonst. Das
Kennzeichen heisst jetzt „früher nicht angehakt“ statt „von dir
ausgenommen“ und steht auch mit Schalter da. Was man danach wieder nicht
anhakt, bleibt gemerkt; was man anhakt, fällt aus der Liste.

Die Rückfrage vor dem Zusammenführen sagte, nicht angehakte würden „beim
nächsten Suchen nicht mehr angehakt“ — das las sich, als verschwänden sie.
Sie sagt jetzt, dass sie wieder erscheinen, nicht angehakt, ausser mit dem
Schalter.

Getestet in `test_tag_merge.py` A-11 … A-13: eine gemerkte gleiche
Schreibweise erscheint ohne Schalter nicht angehakt, mit Schalter angehakt;
beim gemerkten Umlaut-Fall Bar/Bär antwortet mit Schalter die KI wieder.

### Bekannt: kleines Modell übersieht in der Übersetzungssuche Namen (#58)

Mit dem lokalen Modell von Live (qwen3.5-4b) war `test_tag_merge` im Testlauf
für 3.7.0 47/50: In der Übersetzungssuche fehlte „Beach → Strand“. Daraus
folgten die zwei weiteren roten Prüfungen. Dieselbe Gruppe direkt gefragt:
einmal gefunden, einmal nicht. Mittags war der Test mit demselben Code grün,
mit gemma-4 bei Infomaniak 50/50. Es liegt an der Trefferquote des kleinen
Modells, nicht an 3.7.0. Ein übersehener Name steht einfach nicht in der
Vorschau, eine neue Suche kann ihn finden. Verbesserung und Messung in #58.

## v3.6.0 — 2026-11-02

### Neu: Sprache der Inhalte einstellbar — Englisch oder Deutsch (Schweiz) (#56)

Bisher schrieb MediaAssistant alle Inhalte fest auf Deutsch, nur die Oberfläche
liess sich umstellen. Neu gibt es unter Einstellungen „Sprache der Inhalte“ mit
zwei Sprachen: **Deutsch (Schweiz)** (Standard, bestehende Installationen
bleiben dabei) und **Englisch**. Jede Sprache ist ein Eintrag in
`content_language.py`; eine weitere ist später ein neuer Eintrag. Der
Einstellung folgen:

- **KI (IA-05):** Quelle, Tags und Beschreibung entstehen in dieser Sprache.
  - Der Standard-Prompt hat dafür Platzhalter: `{language}` und die Beispiele `{source_examples_images}`, `{source_examples_videos}`, `{scene_examples}`, `{category_examples}`.
  - Ein eigener Prompt folgt der Sprache nur, wenn er die Platzhalter verwendet; sonst bleibt er, wie er ist.
- **Geocoding (IA-03):** Ortsnamen kommen in der Sprache (Nominatim `accept-language`, Photon, Google), und der Zwischenspeicher hält die Sprachen auseinander.
- **Tag-Gruppen und Ordner-Tags:**
  - Wurzeln „01 Kategorie“ … „05 Hinweise“ bzw. „01 Category“ … „05 Notes“
  - Hinweise „unscharf“ / „Text erkannt“ bzw. „blurry“ / „text detected“, auch im flachen Modus (dort stand bisher fest „blurry“ und „OCR“)
  - Ordner-Wurzel „Ordner“ bzw. „Folders“
  - Gruppen und Ordner jeder Sprache gelten als MediaAssistants eigene Tags.
- **Beschreibung (IA-07):** „Aufgenommen in …“ bzw. „Taken in …“.
- **Neue Sets** bekommen die Standard-Kategorien in der Sprache. Bestehende Sets bleiben.
- **OCR (IA-06):** Der Prompt ist jetzt sprachneutral auf Englisch, der Text bleibt im Original. „Smart“ erkennt auch englische Quellen („Receipt“).

**Gespeicherter Prompt ohne Platzhalter.** Dev und Live haben eine ältere Kopie des Standard-Prompts gespeichert (Zeichen für Zeichen der bisherige Standard, „in GERMAN“). Sie bleibt, wie sie ist: Ein Zurücksetzen beim Update hätte alle KI-Ergebnisse als veraltet markiert. Die Einstellungsseite weist darauf hin, und das Prompt-Feld leeren und speichern stellt den Standard mit Platzhaltern her.

**Deutsch (Schweiz) schreibt nie „ß“, immer „ss“.** Das gilt für alles, was
die KI und das Geocoding liefern: Aus „Gießen“ wird „Giessen“. Der Prompt
verlangt es, und was trotzdem mit ß kommt, wird vor dem Speichern und beim
Schreiben umgesetzt. Ältere Ergebnisse erscheinen so ohne ß, sobald IA-07
neu schreibt. Der erkannte Text aus OCR bleibt unverändert.

**Umstellen gilt für das, was ab dann verarbeitet wird.** Was schon in Immich
und in den Dateien steht, bleibt, bis du es neu verarbeitest. Die Sprache
zählt im Fingerabdruck von IA-03, IA-05, IA-07 und (mit Tag-Gruppen) IA-08,
deren bisherige Ergebnisse gelten nach dem Umstellen also als veraltet:
- „Module neu ausführen“ mit „Nur veraltete“ schreibt sie neu.
- „Tags in Gruppen umstellen“ benennt die Gruppen um.
- Für die Standardsprache zählt die Sprache nicht, das Update macht also nichts veraltet.

### Werkzeuge: „Schreibweisen zusammenführen“ übersetzt in die Sprache der Inhalte

- **Übersetzen:** Aus „Englische Tags suchen“ wird „In die Zielsprache übersetzen“. Übersetzt wird jeder Tag in einer anderen Sprache in die Sprache der Inhalte, nicht mehr fest Englisch → Deutsch. Die Häkchen-Regel bleibt: angehakt nur in einen bestehenden Tag mit genau derselben Bedeutung.
- **Trefferquote:** Die KI muss jetzt für jeden Namen einer Gruppe antworten. Bisher nannte sie nur die fremdsprachigen und übersah viele, sobald die meisten einer Gruppe fremd waren: Mit Englisch als Ziel fand sie 17 von rund 35 deutschen Namen, mit der neuen Frage 37 von 40. Die Suche dauert dadurch etwa doppelt so lange.
- **Deutsch (Schweiz):** Die ss-Schreibweise gewinnt immer, auch mit weniger Fotos („Straße“ → „Strasse“). Ein Name nur mit ß wird umbenannt („Fußball“ → „Fussball“, neue Art „Schweizer Schreibung“). Reparaturen kaputter Zeichen enden ohne ß.
- **Englisch:** Fehlende Umlaute werden nicht geprüft (eine deutsche Regel).
- **Prüffrage positiv gestellt:** „Ist A ein deutsches (englisches) Wort?“ statt „in einer anderen Sprache als …?“. Verneint und mit dem langen Sprachnamen samt ß-Regel antwortete das Modell verkehrt: „Beach“ deutsch, „Mahlzeit“ fremd.
- **Ausfälle der KI:** Die KI liess das JSON einer Gruppe ab und zu unvollständig (gemessen: 2 von 12 Gruppen). Bisher fiel die ganze Gruppe dann still weg, und ihre Tags wurden nicht geprüft; so fehlte im Test einmal „Beach“ → „Strand“.
  - Die Paare werden jetzt einzeln gelesen, jedes vollständige zählt.
  - Eine Gruppe ohne brauchbare Antwort wird in zwei Hälften neu gefragt, bis hinunter auf fünf Namen. Dieselbe Frage nochmals bringt bei Temperatur 0 dieselbe Antwort; gemessen: zweimal eine flache Namensliste statt Paaren.
  - Was dann noch fehlt, nennen Vorschau und Systemlog mit Anzahl und Grund (ein Teil von #57).
- **Begründungen der KI** erscheinen in der Sprache der Oberfläche.
- **Lehnwörter:** Die Beispiele für Wörter, die in der Zielsprache ebenso üblich sind, stehen je Sprache in der Tabelle (Deutsch wie bisher: Screenshot, Design, Meme …).

### Tests

- Neues `test_content_language.py` (32 Prüfungen):
  - Sprachtabelle und Prompt ohne offene Platzhalter
  - Fingerabdrücke: Standardsprache ändert nichts, Englisch genau IA-03, IA-05, IA-07 (und IA-08 mit Gruppen)
  - Namen der Gruppen und Ordner
  - Geocoding gegen das echte Nominatim, Gießen in beiden Sprachen
- `test_tag_merge.py` Teil L: ss-Regeln samt Zusammenführen in Immich, Übersetzung Deutsch → Englisch.
- E2E US-30: ein Foto aus Gießen auf Deutsch (Schweiz) ohne ß, dann Englisch mit einem Foto aus Bern. Danach gilt der deutsche Job als veraltet und steht bei „Tags in Gruppen umstellen“.

## v3.5.1 — 2026-11-02

### Fix: Authlib 1.9.2 (CVE-2026-96760 und weitere Hinweise)

Authlib 1.8.0 meldete eine JWS-Nutzlast in JSON-Form als geprüft, ohne die
Signatur anzusehen (CVE-2026-96760, kritisch). Mit derselben Version kamen
weitere Hinweise. Einer betrifft den SSO-Client von MediaAssistant selbst:
Ein ID-Token konnte seine eigene Nonce-Prüfung abschalten
(GHSA-c5mf-xmp2-59rc). Das galt nur für Implicit- und Hybrid-Flow;
MediaAssistant nutzt den Authorization-Code-Flow. 1.9.0 behebt diese
Hinweise, 1.9.2 zusätzlich die ID-JAG-Lücke vom 1. November. Die betrifft
nur Server, ein Scanner hätte 1.9.0 und 1.9.1 aber sofort wieder gemeldet.
`constraints.txt` hält jetzt 1.9.2, `requirements.txt` verlangt mindestens
1.9.2. Die übrigen Versionen bleiben (cryptography 50.0.1, joserfc 1.7.5
erfüllen die Anforderungen).

Getestet mit einem echten OIDC-Anbieter (Dex) und einem Browser, mit 1.8.0
und mit 1.9.2 gleich:
- vor dem Login leitet die API auf `/auth/login` um
- Anmeldung beim Anbieter, Rückkehr über `/auth/callback`
- danach ist die API offen
- ein Callback mit falschem `state` wird abgelehnt

### Fix: ffmpeg liest nur noch Video-Container (libxml2, CVE-2026-6653)

Der Image-Scanner meldet libxml2 als kritisch. Den Fehler (Use-after-free
beim Einlesen einer DTD) behebt Debian 13 nicht, und das Paket muss bleiben,
weil ffmpeg daran hängt. Im Image liest nur ffmpeg XML mit libxml2, im
DASH-Demuxer und zwei verwandten. ffmpeg wählt den Demuxer aber nach dem
Inhalt: Eine präparierte XML-Datei mit dem Namen `urlaub.mp4` in einem
Eingang ging durch libxml2. Das galt für IA-01 (ffprobe), IA-04 (Bilder für
die KI) und die Video-Vorschau, und bekam die Datei ein echtes Video als
Segment, kam sogar ein Bild heraus.

Jetzt bekommen ffmpeg und ffprobe an allen drei Stellen die Liste der
erlaubten Demuxer (`-format_whitelist`): mov (mp4, mov, m4v, 3gp), matroska
(mkv, webm), avi, flv, mpegts (mts, m2ts), mpeg (mpg, vob), mpegvideo und
asf (wmv). Andere Formate werden abgewiesen, bevor ihr Demuxer den Inhalt
liest. Das neue `test_ffmpeg_input.py` erzeugt echte Videos aller dieser
Container und schickt sie durch die drei Stellen, dazu ein DASH-Manifest mit
DTD unter dem Namen `.mp4`; vor dem Fix war das rot. Der Scanner zeigt
libxml2 weiter an, bis Debian einen Fix liefert; der nächste Build nimmt ihn
dann mit (`KNOWN_RISKS.md` S-11).

## v3.5.0 — 2026-11-02

### Job-Liste: Ausgewählte Jobs löschen

Die Auswahlleiste der Job-Liste (Logs → Verarbeitungs-Log) hat neben „Module
neu ausführen …“ den Knopf „Löschen …“. Er löscht die ausgewählten Jobs, oder
mit „Alle … Treffer“ alle Treffer des Filters, so wie „Löschen“ auf der
Job-Seite: Eigene Dateien kommen in den Papierkorb des Sets (30 Tage
wiederherstellbar), Immich-Assets bleiben in Immich, nichts unter
`original_path` wird angefasst, und die Zeile bleibt mit Status „Gelöscht“.
Vorher fragt ein Dialog mit der Anzahl nach. Das Löschen läuft als
Wartungsaufgabe mit Fortschrittsbalken (`POST /api/jobs/delete`, Aufgabe
`delete_jobs`). Am Ende meldet es, was gelöscht und was übersprungen wurde.

Übersprungen werden Jobs, die schon gelöscht sind, Jobs in der
Warteschlange, in Verarbeitung oder mitten in einer Duplikat-Auflösung
(`resolving`), und Jobs, deren Laufwerk fehlt. Bei „Alle Treffer“ schickt
die Seite mit, wie viele Treffer sie gezeigt hat. Trifft der Filter
inzwischen eine andere Zahl, wird nichts gelöscht und die Seite bittet ums
Neuladen. So verschwindet kein Job, den niemand gesehen hat.

### Fix: Löschen auf der Job-Seite bei fehlendem Laufwerk

Fehlte das Laufwerk eines Jobs, setzte „Löschen“ den Job trotzdem auf
„Gelöscht“. Die Datei blieb auf dem Laufwerk liegen und stand im Register
weiter als vorhanden, gehörte aber einem gelöschten Job. Jetzt prüft das
Löschen vorher die Laufwerke, auf denen es arbeitet: eigene Exemplare,
Ablageziel, Papierkorb des Sets. Fehlt eines, wird nichts geändert, die
Seite nennt den Ordner und die Pipeline hält an wie bei jedem fehlenden
Laufwerk. Ausserdem lehnt das Löschen jetzt auch einen Job mitten in einer
Duplikat-Auflösung (`resolving`) ab, nicht nur `queued` und `processing`.
Die neue Story US-28 im E2E-Test zeigte den Fehler vorher rot.

### Fehler quittieren

Ein Fehler, um den sich niemand mehr kümmern muss, lässt sich quittieren:
in der Auswahlleiste der Job-Liste (auch für „Alle Treffer“) und auf der
Job-Seite eines Fehlers. Ein quittierter Fehler zählt nicht mehr in der
Kachel „Fehler“ im Dashboard, erscheint nicht mehr unter den letzten Jobs
dort und nicht mehr im Filter „Fehler“. Er steht unter dem neuen Filter
„Quittiert“, in der Liste mit einem Häkchen neben dem Status-Symbol. Am Job
ändert sich sonst nichts: Status, Meldung und Zeitpunkt bleiben, Dateien
werden nicht angefasst. „Alle Fehler erneut verarbeiten“ lässt quittierte
Fehler aus.

Läuft der Job wieder (Retry, Warteschlange) und scheitert erneut, ist der
Fehler wieder offen. Die Quittung wird beim Beanspruchen des Jobs gelöscht.
Die Quittung lässt sich aufheben: im Filter „Quittiert“ heisst der Knopf
„Quittierung aufheben“, und auf der Job-Seite steht derselbe Knopf.

Technisch: neue Spalte `jobs.error_acknowledged_at` (wird beim Start
angelegt). Die Statusfilter der Job-Liste stehen jetzt an einer Stelle,
`job_view.status_filter`. Diese Stelle nutzen die Liste, „Alle Treffer“ der
Auswahlleiste und „Alle Fehler erneut verarbeiten“. Getestet in der neuen
Story US-29.

## v3.4.1 — 2026-11-02

### Fix: Wartung markiert keine Jobs auf einem fehlenden Laufwerk mehr

Zwei Funktionen im Wartungsmenü der Logs-Seite schlossen aus einer fehlenden
Datei, dass ein Job erledigt ist. Ein Laufwerk, das nicht eingebunden ist,
lässt aber jede Datei darauf fehlen. Beide Fälle haben neue Abschnitte in
`test_storage.py` vorher rot gezeigt:

- **Verwaiste aufräumen** markierte einen fertigen Job als „verwaist“,
  obwohl `fileops` das fehlende Laufwerk schon erkannt und die Pipeline
  angehalten hatte. Danach galt nur noch „Datei am Ziel fehlt“ (S11).
- **Erledigte Duplikat-Fehler aufräumen** markierte einen Fehler-Job als
  gelöscht, dessen eigene Datei im `error/`-Ordner des fehlenden Laufwerks
  lag (S12).

Beide prüfen jetzt vorher die Laufwerke der Datei eines Jobs
(`storage.Checker`; jeder Ordner höchstens alle 30 Sekunden). Ein Job auf
einem fehlenden Laufwerk wird übersprungen beziehungsweise als „nicht
prüfbar“ geführt, mit dem Ordner als Grund. Die Pipeline hält an wie bei
jedem anderen fehlenden Laufwerk. Das Ergebnis von „Verwaiste aufräumen“
nennt, wie viele Jobs übersprungen wurden und welcher Ordner fehlt.
„Veraltete Fehler löschen“ und „Hängende Duplikate bereinigen“ waren sicher:
Dort zählt nur ein geprüft vorhandenes Exemplar, ein fehlendes Laufwerk
führt also zum Überspringen.

### UI: Jeder Eintrag im Wartungsmenü erklärt sich

Die Einträge im Menü der Logs-Seite (Alle Fehler retry, Alle Warnungen retry,
Verwaiste aufräumen, Hängende Duplikate bereinigen, Erledigte Duplikat-Fehler
aufräumen, Veraltete Fehler löschen) haben einen Tooltip mit Beschreibung.
Ein grauer Eintrag sagt dazu, warum: Alle Wartungsaufgaben teilen sich einen
Platz, und gerade läuft eine andere. Läuft „Tags in Gruppen umstellen“ oder
„Leere Tags löschen“, nennt die Fortschrittsanzeige der Logs-Seite die
Aufgabe jetzt mit Namen statt mit ihrem internen Schlüssel.

## v3.4.0 — 2026-11-02

### Werkzeuge: Schreibweisen zusammenführen mit Häkchen, KI und Reparatur

Bisher führte „Zusammenführen" jede gefundene Gruppe zusammen, auch Gruppen,
die über den 200 angezeigten lagen und die niemand gesehen hatte. Weil ein
weggefallener Umlaut als gleiche Schreibweise galt, landete so auch „Bär" in
„Bar". Kaputte Namen ohne heile Entsprechung („H?hlenpfad") blieben liegen.

Jetzt ist jeder Vorschlag ein Häkchen, und zusammengeführt wird nur, was
angehakt ist. Was du nicht anhakst, merkt sich das Werkzeug
(`tools.merge_keep_apart`). Beim nächsten Suchen erscheint es abgewählt mit
„von dir ausgenommen", und die KI wird dafür nicht mehr gefragt. Die Logik
steht in `tag_spelling.py`:

- **Gleiche Buchstaben** (Gross/klein, Leerzeichen, Bindestriche, ä↔ae,
  ß↔ss, Akzente wie é↔e) sind angehakt, wie bisher.
- **Ein weggefallener Umlaut** (Bar/Bär, Zurich/Zürich) ist ein eigener,
  unklarer Fall. Die KI bekommt beide Wörter und Beschreibung und Ort von je
  drei Fotos und antwortet mit „dasselbe" oder „verschieden", samt Grund. Nur
  „dasselbe" ist angehakt, und das Ziel ist dann die Schreibweise mit Umlaut.
- **Kaputte Zeichen ohne heile Entsprechung** werden wiederhergestellt.
  Zuerst wird in Beschreibung und Ort der Fotos nach genau einer passenden
  Schreibweise gesucht, erst dann die KI gefragt. Ihre Antwort zählt nur, wenn
  sie genau ins Muster passt und jedes `?` zu einem Sonderbuchstaben wird.
  Eine Kodierungs-Panne frisst nie ein gewöhnliches `o`, deshalb wird
  „Hohlenpfad" abgelehnt. Ein `?`, das dazugehört („WasIstDas?"), erkennt die
  KI und lässt es stehen. Fehlt der richtige Tag in Immich noch, wird er
  angelegt.
- **Englische Tags:** Die KI nennt in Paketen von 40 Tags das deutsche Wort.
  Eine zweite, engere Frage prüft, ob der Name überhaupt englisch ist und
  genau dasselbe bedeutet. Gemessen mit qwen3.5-4b hielt die erste Frage
  allein auch deutsche Tags für englisch („Mahlzeit → Essen") und übersetzte
  zu breit („Social Media Interface → Benutzeroberfläche"). Angehakt ist ein
  Vorschlag nur, wenn der deutsche Tag schon existiert und genau dasselbe
  bedeutet. Einer, der einen neuen Tag anlegen würde, bleibt abgewählt.

**Nachkontrolle in Immich.** Nach einem Tag-Wechsel schreibt Immich die
Sidecar und liest sie wieder ein. Unter Last setzt es dabei die alte
Schreibweise zurück oder verliert die neue Zuordnung. Das ist im Test
aufgetreten: „seeufer" war nach dem Zusammenführen wieder da. Das Werkzeug
wartet deshalb, bis Immichs Warteschlangen für Metadaten und Sidecars leer
sind, sieht nach und repariert, so wie IA-08 es für seine eigenen Tags tut
(`immich_client.wait_queues_idle`).

Behoben ist dabei auch ein Fall von Datenverlust bei Tags: Gab es die
Ziel-Schreibweise nur in Sidecars und nicht in Immich, wurde der unterlegene
Tag in Immich gelöscht, ohne seine Fotos umzuhängen. Fotos ohne Sidecar
verloren so das Schlagwort. Jetzt wird das Ziel vorher angelegt.

### Werkzeuge: Leere Tags löschen

Neue Karte im Register „Werkzeuge". Sie listet die Tags in Immich, die kein
Foto mehr trägt, und löscht sie nach einer Vorschau. Gezählt wird mit dem Tag
und seinen Unterebenen, Papierkorb und versteckte Fotos eingeschlossen; das
ist dieselbe Zählung, die „Tags in Gruppen umstellen" schon nutzt
(`tag_groups_migration.empty_tags`).

- Gelöscht werden nur Tags, die MediaAssistant selbst geschrieben hat.
  Fremde nur auf Wunsch, denn Fotos im gesperrten Ordner sieht die API nicht,
  und ein Tag, den nur solche Fotos tragen, wirkt leer.
- Ein Eltern-Tag kommt erst nach seinen Kindern dran.
- Tags, die jünger als eine Stunde sind, bleiben unberührt, weil die Pipeline
  einen Tag einen Moment vor der Zuordnung anlegt.
- Vor dem Löschen wird jeder Tag noch einmal gezählt. Hat er seit der
  Vorschau ein Foto bekommen, bleibt er.

Getestet mit dem neuen `test_tag_merge.py` gegen echtes Immich und die echte
KI: Regeln, Vorschau, Zusammenführen samt Sidecar, gemerkte Ausnahme, Routen
und leere Tags.

## v3.3.0 — 2026-10-29

### Pipeline: Fehlt ein Laufwerk, hält sie an — auch dafür ist der Job nicht schuld

Derselbe Grundsatz wie in 3.2.0, jetzt für den Speicher: Ist ein Eingang oder
der Basis-Pfad eines Sets nicht verfügbar, hält die Pipeline an, und der Job
wartet in der Warteschlange.

Im Container zeigt sich ein nicht eingebundenes Laufwerk selten als Fehler.
Der Einhängepunkt bleibt als leerer Ordner stehen. Zwei neue E2E-Stories
haben den Schaden vorher rot gezeigt:

- **Ablage fehlt (US-26):** Die Datei wurde ohne jede Meldung in den leeren
  Einhängepunkt geschrieben, also auf die lokale Platte. Sobald das Laufwerk
  wieder da war, lag sie darunter versteckt, und der Job stand trotzdem auf
  „fertig".
- **Eingang fehlt (US-27):** Der Job wurde zum Fehler: IA-01 meldete „File
  not found", und von Hand musste ein Retry her.

Deshalb legt MediaAssistant jetzt in jeden Eingang und jeden Basis-Pfad, in
dem es arbeitet, eine Datei `.mediaassistant`, wie Immich es mit `.immich`
tut. Welche Ordner es markiert hat, merkt es sich. Unbrauchbar ist ein
Ordner (`storage.py`), wenn

- seine Markierung fehlt oder er ganz fehlt, obwohl er markiert war;
- er leer ist oder fehlt, obwohl das Register dort Dateien kennt. Das fängt
  den Fall ab, dass das Laufwerk schon beim ersten Prüfen nach dem Update
  fehlte; dann wird auch nichts markiert;
- er nicht lesbar ist (E/A-Fehler, keine Antwort innert 15 s) oder
  schreibgeschützt.

Ein Basis-Pfad, den es noch nicht gibt (ein neues Set), ist in Ordnung und
wird markiert, sobald er existiert. Ordner unter `/app/data` werden nie
geprüft: Ohne dieses Laufwerk gibt es auch keine Datenbank.

Geprüft wird an den Stellen, an denen sonst Schaden entstand:

- **beim Start jedes Jobs** (Basis-Pfad und der Ordner, in dem seine Datei
  liegt). Ist einer nicht verfügbar, geht der Job ohne jeden Schritt zurück
  in die Warteschlange.
- **vor jeder Dateioperation in `fileops`**, noch vor dem Eintrag im
  Protokoll. Verschwindet ein Laufwerk mitten im Lauf, wird nichts angefasst
  und der Job parkt.
- **wenn ein Modul scheitert**, etwa an „File not found" in IA-01: Der
  Executor prüft zuerst die Ordner des Jobs, bevor er den Fehler dem Job
  zuschreibt.
- **beim Prüfen eines Exemplars**: Ein fehlendes Laufwerk sagt nichts über
  die Datei, das Exemplar wird nie als „fehlt" markiert.
- **beim Abgleich nach einem Absturz**: Eine offene Operation auf einem
  fehlenden Laufwerk bleibt offen, bis es zurück ist. Vorher wurde sie als
  gescheitert abgeschlossen, und das Exemplar galt als verloren.
- **im Stale-Watchdog**: Statt „Quelldatei nicht mehr vorhanden" kommt der
  Job zurück in die Warteschlange.
- **beim Retry**: Der Job bleibt, wie er ist. Bisher wurde er zum Fehler
  „Datei nicht auffindbar".
- **im Inbox-Scanner**: Ein fehlender Eingang sah aus wie ein leerer
  Eingang. Jetzt hält die Pipeline an, und das Dashboard nennt den Ordner.

Das Dashboard zeigt „Pipeline automatisch angehalten: Speicher nicht bereit"
und den Ordner samt Grund. Der Health-Watcher setzt fort, sobald der Ordner
wieder in Ordnung ist. Fehlt die Markierung absichtlich, etwa nach dem
Umzug auf ein neues Laufwerk, markiert der Knopf „Laufwerk ist richtig, neu
markieren" im Banner die Ordner nach einer Rückfrage neu. Für einen Ordner,
der nicht lesbar ist, tut er das nicht.

### Fix: Eine von Hand gesetzte Pause bleibt bestehen

Lief während einer Pause, die der Nutzer selbst gesetzt hatte, ein Job in
einen Ausfall, wurde daraus eine automatische Pause. Der Health-Watcher hob
sie auf, sobald der Dienst zurück war, mitten in der Wartung des Nutzers.
Jetzt bleibt eine solche Pause eine Pause von Hand. Der Job parkt trotzdem.
Läuft eine Prüfung über viele Dateien auf einem fehlenden Laufwerk, steht
der Hinweis höchstens alle zehn Minuten einmal im Log statt einmal pro Datei.

### Fix: Ein geparkter Job bleibt nicht in „Review" hängen

Setzte IA-08 einen Job auf „Review" (unbekannte Kategorie) und scheiterte
danach an einem fehlenden Dienst, blieb der Job in „Review" stehen, ohne
Ablage. Beim Parken wurde der Status mitgespeichert, und das Zurückstellen
in die Warteschlange griff nicht mehr. Betroffen war auch 3.2.0 bei einem
Immich-Ausfall. Jetzt geht der Job zurück auf `queued`.

### Diagnose

`/api/diagnostics` meldet die markierten Ordner (`storage_marked`), je
Eingang und Basis-Pfad, ob die Markierung da ist, und bei einer Pause
Grund und Ordner.

Getestet mit US-26 und US-27 (vorher 14 von 20 Prüfungen rot, jetzt 20 von
20 grün) und dem neuen `test_storage.py` (31 Prüfungen: Regeln, `fileops`,
Prüfen, Abgleich, Watchdog, Parken aus „Review", Retry, Scanner, Pause von
Hand, Knopf „neu markieren").

## v3.2.0 — 2026-10-29

### Pipeline: Fehlt ein Dienst, hält sie an — der Job ist nie schuld

Grundsatz: Ein Problem der Infrastruktur wird keinem Job angelastet. Fehlt
ein Dienst, den die Pipeline braucht, hält die ganze Pipeline an. Der Job,
der es bemerkt hat, wartet wie alle anderen in der Warteschlange und läuft
weiter, sobald der Dienst wieder bereit ist.

Bisher pausierte die Pipeline nur, wenn das KI-Backend oder der Geocoder gar
nicht antworteten — und auch dann landete der Job, der den Ausfall
bemerkte, als Fehler mit seiner Datei in `error/`. Andere Ausfälle liefen
still durch:

- **KI-Modell fehlt auf dem KI-Server** (umbenannt oder entladen): HTTP 400
  „model not found" galt als Warnung des einzelnen Jobs. Jedes Bild lief
  durch und landete als „Unbekannt / Review" (KNOWN_RISKS S-9, heute in der
  E2E-Suite aufgefallen).
- **Immich nicht erreichbar:** keine Pause; jeder Job mit Ziel Immich wurde
  zum Fehler, seine Datei kam nach `error/`.
- **Geocoder antwortet, aber unbrauchbar** (z. B. HTTP 403 oder 404): jeder
  Job lief mit einer Warnung in IA-03 ohne Orte weiter.
- **OCR bei KI-Ausfall:** IA-06 überging den Ausfall als Warnung.

Jetzt gilt für jedes Modul, das KI, Geocoding oder Immich braucht, und für
den Download aus Immich beim Start eines Jobs: Scheitert es, prüft der
Executor den Dienst (`services.py`) — mit derselben Prüfung, die das
Dashboard für seine Modul-Karten zeigt. Ist der Dienst nicht bereit, hält
die Pipeline mit Grund an; der Lauf des Moduls wird unvollendet geschlossen,
der Job geht zurück in die Warteschlange — kein Fehler, keine Warnung,
nichts nach `error/`. Ist der Dienst in Ordnung, ist es ein Fehler des Jobs
wie bisher. Ein Auftrag „Neu ausführen" wird ebenso zurückgestellt.

Die KI-Prüfung verlangt jetzt auch, dass das eingestellte Modell in
`/models` des Servers steht (für beide KI-Backends); die Modul-Karte zeigt
„Modell … fehlt auf dem Server". Der Health-Watcher setzt die Pipeline fort,
sobald der Dienst wieder bereit ist — neu auch nach einem Immich-Ausfall.

Das Dashboard nennt bei einer automatischen Pause den Dienst und darunter
den Grund, z. B. „Pipeline automatisch angehalten: KI-Backend nicht bereit"
und „Modell … fehlt auf dem Server". Wer eine automatische Pause von Hand fortsetzt,
löscht den Grund mit; vorher parkten die Jobs danach weiter in einer
Schleife, solange der Grund gespeichert blieb.

Getestet mit drei neuen E2E-Stories gegen die echten Dienste (vorher rot,
jetzt grün): US-23 KI-Modell fehlt, US-24 Immich nicht erreichbar, US-25
Geocoder antwortet mit 404 — jeweils Pause mit Grund, Job wartet, Datei
bleibt liegen, nach der Rückkehr des Dienstes setzt der Health-Watcher fort
und der Job wird fertig.

### Refactor: Toter Lösch-Code entfernt

`safe_upload_asset` und `safe_replace_asset` in `immich_client.py` waren die
letzten Stellen, die Assets in Immich endgültig löschten (`force=True`).
Produktiv rief sie seit 3.0 niemand mehr auf — `fileops` lädt über
`upload_asset` hoch und räumt nur in den Papierkorb von Immich. Beide sind
entfernt, samt ihrer Tests. `delete_asset` hat keine Vorgabe mehr für
`force`: wer endgültig löschen will (nur Tests, für die eigenen Test-Assets),
muss es ausschreiben. Der Reproducer R-12c/R-12d beobachtet jetzt den echten
Ersetz-Weg (`fileops.replace`) statt der entfernten Funktion.

## v3.1.3 — 2026-10-29

### UI: OCR im Modus „Smart“ übersprungen ist grün

Mit OCR-Modus „Smart“ liest IA-06 nur Screenshots und Dokumente; bei allen
anderen Bildern lässt es die Texterkennung absichtlich aus. Das Modul hat dann
getan, was das Set verlangt, wurde aber grau als „Übersprungen“ angezeigt.
Die Modul-Leiste hatte deshalb bei fast jedem Foto ein graues Kästchen
zwischen lauter grünen. Auf Live betrifft das rund 53 000 Jobs.

Jetzt zeigt die Ansicht diesen Fall grün als „OK“ mit dem Hinweis „nicht
nötig (Modus Smart)“: in der Modul-Leiste, in den aufgeklappten Zeilen, bei
den früheren Versuchen und in den Schritt-Ergebnissen der Job-Seite, auch
nach dem Live-Update. Erkannt wird der Fall am Grund, den IA-06 schon immer
schreibt; dadurch werden auch alle bestehenden Jobs grün, ohne dass Daten
umgeschrieben werden. Die Pipeline selbst ist unverändert, das Ergebnis
bleibt `skipped`.

Andere Fälle bleiben wie bisher: Ist OCR im Set ausgeschaltet, bleibt das
Modul grau. Ein Fehler der Texterkennung (z. B. Zeitüberschreitung der KI)
bleibt als Warnung mit Grund sichtbar, und ein früherer fehlgeschlagener
Versuch behält seine Farbe in der Liste der Versuche.

Die Schritt-Ergebnisse der Job-Seite berechneten ihre Farbe bisher selbst,
in der Vorlage und im Live-Update. Beide nehmen jetzt dieselbe Regel aus
`job_view.step_status`.

### Doku: Keine Hostnamen und LAN-Adressen mehr im Repo (#47)

`AGENTS.md`, `README.md`, `.env.example`, `KNOWN_RISKS.md`, `TESTPLAN.md` und
`TESTRESULTS.md` nannten den Hostnamen der Gitea-Instanz, LAN-Adressen der
Dev-Umgebung und im Beispielpfad den Namen des Immich-Benutzers. Das
GitHub-Repo ist öffentlich. An ihrer Stelle stehen jetzt Platzhalter
(`<dev-host>`, `<gitea-host>`, `<Benutzer>`, `<ai-host>`); die echten Werte
liegen lokal in `AGENTS.local.md`, das nicht ins Repo kommt (`.gitignore`).
Die Beispiel-Adresse für das KI-Backend in den Einstellungen und im
Einrichtungs-Assistenten heisst jetzt einheitlich `http://ai-server:1234/v1`.

## v3.1.2 — 2026-10-26

### UI: Dateinamen und Pfade kopieren

Lange Dateinamen und Pfade sind auf vielen Seiten mit „…" gekürzt und liessen
sich nur mühsam markieren. Jetzt steht direkt hinter jedem Dateinamen und
jedem Pfad ein kleiner Kopieren-Knopf — auch hinter Immich-Verweisen
(`immich:<id>`, Asset-IDs als Ort): Duplikat-Seite (Gruppentitel, Dateiname
und Pfad jeder Kachel), Review, Job-Seite (Dateiname, Original, Ziel,
Verlauf, Exemplare samt Papierkorb-Ort), Verarbeitungs-Log und Probelauf
(Dateiname, Ziel), Dashboard „Letzte Verarbeitungen", die aufgeklappten
Zeilen (Verlauf, Exemplare), Papierkorb, Bestandsprüfung, Stichproben beim
Tag-Aufräumen und die Liste der Duplikat-Fehler.

Ein Baustein für alle Stellen: Macro `copy_btn` (`templates/_copy.html`),
Klasse `ui-copy`, ein Klick-Handler in `app.js` (`MA.copyButton`,
`MA.copyable` für Zeilen aus Skripten). Der gekürzte Text behält seine
Ellipse, der Knopf macht die Zeile nicht höher. Ein Klick klappt keine Zeile
auf und folgt keinem Link; danach zeigt der Knopf kurz einen Haken und
„Kopiert" (auch für Screenreader). Über HTTPS kopiert die Zwischenablage des
Browsers, über eine einfache http-Adresse im LAN ein Ersatzweg.

Geprüft im Browser: Kopieren über localhost und über die LAN-Adresse (ohne
Zwischenablage-Schnittstelle), Tastatur, aufgeklappte Zeilen, kein seitlicher
Scroll bei 390 px, keine Skriptfehler; hell und dunkel.

### Fix: „Behalten" auf ein Bild im Immich-Papierkorb

Live (MA-2026-71338): Ein Bild wurde in Immich gelöscht und danach auf der
Duplikat-Seite „Behalten" gewählt. Die Ablehnung war richtig — ein Asset im
Papierkorb ist kein geprüftes Exemplar —, die Meldung aber nicht: „Die
behaltene Datei ist nicht auffindbar oder lässt sich nicht prüfen:
92273784-…: trashed".

- Liegt das behaltene Bild im Immich-Papierkorb, sagt die Meldung jetzt das
  und was zu tun ist: „… liegt im Immich-Papierkorb und wurde deshalb nicht
  behalten. Stelle das Bild in Immich wieder her oder behalte ein anderes
  Bild der Gruppe. Es wurde nichts gelöscht." (Code `keep_kept_trashed`).
  Andere Fälle behalten die bisherige Meldung.
- Der Rat funktionierte nicht: Nach dem Wiederherstellen in Immich blieb
  „Behalten" abgelehnt („im Register 'trashed'"), weil ein Asset, das das
  Register schon als gelöscht oder fehlend kannte, nicht erneut in Immich
  nachgesehen wurde. `job_copies` fragt solche Assets jetzt bei jeder
  Prüfung neu ab.

Test: `test_dup_page_errors.py` Abschnitt T (echtes Immich: hochladen, in den
Papierkorb, Behalten → eigener Hinweis, nichts gelöscht; wiederherstellen,
Behalten → Gruppe aufgelöst, Spender im Papierkorb). Vor dem Fix 5 von 6 rot.

## v3.1.1 — 2026-10-26

### Fix: Videos ohne Vorschau auf der Duplikat-Seite

Bei zwei Live-Foto-Videos (MA-2026-70587/-70588, je 2–3 s, HEVC 1920×1440)
zeigte die Duplikat-Seite für beide „Keine Vorschau".

- **Lokales Video:** Das Vorschaubild kam aus Sekunde 1 (`ffmpeg -ss 1`).
  Ein Clip von etwa einer Sekunde hat dort kein Bild, ffmpeg schreibt nichts.
  Jetzt zuerst Sekunde 1, sonst das erste Bild; mehr Zeit für ffmpeg (30 s),
  und ein Fehlschlag steht mit ffmpegs Meldung im Log.
- **Video in Immich:** Für den versteckten Videoteil eines Live-Fotos liefert
  Immich kein Vorschaubild. MediaAssistant holt dann das Video und erzeugt
  das Bild selbst — für die Vorschau und beim Vergrössern.

### Datensicherheit: Videos nur noch bitgleich automatisch bereinigen

Die beiden Clips oben sind keine Duplikate: eine Sekunde nacheinander
aufgenommen, verschieden lang und gross. Die Duplikat-Erkennung vergleicht
bei Videos aber nur ein Standbild, und bei fast gleicher Szene ergibt das
Bildabstand 0 („100 % ähnlich"). „Automatisch bereinigen" hätte einen der
beiden in den Papierkorb gelegt.

Jetzt nimmt „Automatisch bereinigen" eine Gruppe mit Videos nur, wenn die
Dateien bitgleich sind. Andere Video-Gruppen tragen das Merkmal
„Video · selbst prüfen" und werden im Ergebnis als übersprungen gezählt, mit
Grund. Fotos mit Bildabstand 0 bleiben wie bisher automatisch.

Getestet: neuer Teil V in `test_dup_page_errors.py` (kurzes Video lokal,
Video in Immich ohne Immich-Vorschau, Vergrössern, drei Bereinigungs-Fälle);
vor dem Fix 2/6, danach 6/6.

## v3.1.0 — 2026-10-24

### Update-Hinweise

- Nach dem Update ändert sich nichts: „Tags in Gruppen" ist in jedem Set aus.
- Einschalten wirkt auf neue Fotos. Den Bestand stellt das Werkzeug „Tags in
  Gruppen umstellen" um — bewusst starten: gemessen rund 2 s pro Foto (Dev,
  410 Fotos in 13,6 min), bei rund 53 000 Fotos also gut einen Tag. Es lässt
  sich abbrechen und später fortsetzen; es nimmt jedes Mal nur, was noch
  nicht umgestellt ist. Alben bleiben dabei unverändert.
- Tags in Immich nur über das Werkzeug „Tag-Aufräumen" löschen (Immich und
  Sidecars), sonst kommen sie beim nächsten Einlesen aus der Sidecar zurück.

### Feature: Tag-Gruppen pro Verarbeitungs-Set

Neue Set-Option „Tags in Gruppen" (Register „Tags & Ordner", bisher
„Ordnerstruktur"). Standard aus — nach dem Update ändert sich nichts, bis
sie eingeschaltet wird. Eingeschaltet kommt jedes Tag, das MediaAssistant
schreibt, unter eine von fünf festen Wurzeln — nur die Bildinhalt-Tags der
KI bleiben einzelne, flache Tags wie bisher:

| Wurzel | darunter | Beispiel |
|---|---|---|
| `01 Kategorie` | Kategorie nach Sortier-Regeln und KI | `01 Kategorie/Persönliches Foto` |
| `02 Quelle` | Quelle laut KI | `02 Quelle/Kamerafoto` |
| `03 Orte` | Land › Ort › Quartier (ohne Kanton) | `03 Orte/Schweiz/Bern/Länggasse` |
| `04 Album` | Ordnerstruktur (statt „Ordner") | `04 Album/Wandern/Alpstein` |
| `05 Hinweise` | `unscharf`, `Text erkannt` | `05 Hinweise/unscharf` |
| *(ohne Wurzel)* | jedes Bildinhalt-Tag der KI | `Bühne` |

Die zweistelligen Nummern stellen die Gruppen in Immichs Tag-Liste
zuoberst: Immich listet Tags in der Reihenfolge seiner Datenbank
(`ORDER BY value`, Postgres-Sortierung `en_US.utf8`), und die überspringt
Satzzeichen und Symbole (`# + @ _ - .`) — nur eine Ziffer am Anfang kommt
vor den Buchstaben (gemessen; `#…` und `+…` wurden verworfen). Mit Tag-Gruppen beginnt kein Tag, das MediaAssistant schreibt,
mit etwas anderem als einem Buchstaben oder einer Ziffer: führende Zeichen
fallen weg (`@beispielkonto` → `beispielkonto`, `-10%` → `10%`), bei Bildinhalt-Tags
danach Jahres-Regel und Doppelte ohne Gross/klein; dasselbe für die Werte
unter den Gruppen (Kategorie, Quelle, Orte, Ordner-Ebenen). Die Namen stehen an einer Stelle
im Code (`tag_groups.ROOTS`); ein Ergebnis von IA-07 merkt sich, mit
welchen Namen es geschrieben wurde, so lässt sich eine spätere Umbenennung
mit dem Werkzeug unten nachziehen.

- **Kategorie** ist in Datei und Immich dieselbe: IA-07 trifft jetzt
  dieselbe Entscheidung wie IA-08 (`decide_category`: Review-Wahl, Sortier-
  Regeln, EXIF-Standard, KI-Korrektur). Bisher stand in der Datei der
  KI-Typ und in Immich zusätzlich die endgültige Kategorie.
- **Orte:** Land, Ort, Quartier — ohne Kanton/Bundesland (sonst stand
  `Schweiz/Bern/Bern`). Leere Ebenen fallen weg; ohne Ort nur das Land.
- **Album:** die Art der Ordner-Tags bestimmt weiter die Form (verschachtelt
  ein Pfad, pro Ordner je Ebene ein Kind, „bisher" die alten Wörter, keine
  → nichts). Reine Jahres-Ordner fallen weg (`Wandern/Alpstein/2023` →
  `04 Album/Wandern/Alpstein`), ein Name mit Jahr bleibt (`Tessin 2024`).
  „Ordner als Alben" ist unverändert.
- **Kein Tag aus nur einer Jahreszahl:** weder im Album-Baum noch als
  Bildinhalt-Tag (liefert die KI ein Jahr, fällt es weg).
- **Datei/Sidecar:** Pfade und Bildinhalt-Tags in `TagsList` und
  `HierarchicalSubject`, alle Ebenen und Bildinhalt-Tags als einzelne Wörter
  weiter in `dc:subject`/IPTC `Keywords`. MediaAssistants übrige flache
  Wörter (Kategorie, Ort, Ordner, „blurry", „OCR") kommen nicht mehr in
  `TagsList` und werden dort entfernt.
- **Immich:** jeder Pfad über `PUT /api/tags` (Baum mit Eltern), das Asset
  am Blatt; flach nur noch die Bildinhalt-Tags.
- **Neu ausführen:** der Schalter zählt als Eingabe von IA-07 und IA-08
  (nur solange er an ist — Sets ohne Gruppen behalten ihre Fingerabdrücke).
  Ein Neu ausführen von IA-07+IA-08 im Immich-API-Modus ersetzt MAs alte
  flache Tags durch die Gruppen, Bildinhalt-Tags und Tags des Nutzers
  bleiben; Immich schreibt die `TagsList` seiner Sidecar dabei selbst nach
  (gemessen), ein Neueinlesen bringt nichts zurück. In die Gegenrichtung
  genauso. IA-08 vergleicht alte und neue Tags nach dem Wert in Immich
  (`Vaz/Obervaz` = `Vaz - Obervaz`) und erkennt Pfade eines früheren
  Schemas an ihrem Wert am Asset.
- **Nachkontrolle in IA-08:** Hat ein Lauf mit Tag-Gruppen Tags in Immich
  geändert, wartet IA-08 den Sidecar-/Extraktions-Zyklus von Immich ab
  (erster Blick nach 1 s, dann bis zwei Blicke 0,75 s auseinander gleich
  sind, höchstens 8 s) und korrigiert, was Immich zurückgesetzt hat
  (höchstens 3 Runden, mit Protokolleintrag). Ein neuer Upload, bei dem Immich
  die Tags schon aus der `TagsList` der Datei übernommen hat, wartet nicht.
  Gemessen auf Immich 3.3.5: 1,8 s je Job, der Tags geändert hat (Umstellen
  von 418 Jobs: Mittel 1,8 s, höchstens 1,9 s).
- **Duplikat-Zusammenführung** mit Gruppen: von Spendern kommen nur deren
  Bildinhalt-Tags (flach); Ort und Kategorie gehören zur behaltenen Datei.

Getestet: `test_tag_groups.py` (Regeln, TagsList, Fingerabdrücke, sieben
Abläufe gegen das echte Dev-Immich, das Werkzeug), E2E US-21 (fünf Wurzeln
als Baum) und US-22 (nachträglich eingeschaltet, Neu ausführen) — beide
gegen den Stand 3.0.1 rot, mit dem Feature grün.

### Werkzeug: Tags in Gruppen umstellen

Neue Karte auf der Werkzeug-Seite für bestehende Fotos: Vorschau (wie viele
Fotos des Sets noch nicht zur Einstellung passen, oberste Tags in Immich,
leere Tags) → Umstellen (IA-07+IA-08 neu im API-Modus über die bestehende
Maschinerie „Neu ausführen", in Aufträgen zu höchstens 1000 Jobs) → danach
leere Tags löschen. Gelöscht werden nur Tags, die kein Foto mehr trägt —
gezählt über `POST /search/statistics` samt Papierkorb und versteckten
Fotos. Fotos im gesperrten Ordner sieht ein API-Key nicht (gemessen: 401);
deshalb löscht das Werkzeug ohne Zusatzschalter nur MediaAssistants eigene
Tags und nie eines, das MA einem gesperrten Foto gegeben hat; mit dem
Schalter „Auch fremde leere Tags löschen" jedes leere Tag. Ein Eltern-Tag
fällt erst, wenn keines seiner Kinder mehr da ist. Auswahl der Jobs über
die neue Marke `tag_groups` im IA-07-Ergebnis (sie nennt die Wurzeln, mit
denen geschrieben wurde), nicht über „veraltet": Läufe aus der Zeit vor 3.0
haben keinen Fingerabdruck und gelten nie als veraltet. Jobs ohne Set
zählen zum ersten Set.

**Nur Tags.** Die Läufe des Werkzeugs ändern nur Tags (Option `tags_only` von
„Neu ausführen"): keine Ordner-Alben anlegen oder füllen, Beschreibung,
Archiv und Sperre bleiben, wie sie sind — ein Album, aus dem der Nutzer ein
Foto genommen oder das er gelöscht hat, bleibt so. Neue Fotos legen Alben
weiter wie eingestellt an.

**Nachkontrolle.** Immich 3.1 kann nach einer Reihe von Tag-Änderungen einen
veralteten Stand zurückschreiben: jede Änderung stellt ein Sidecar-Schreiben
ein, das die Tags des Assets erst beim Laufen liest und danach entsperrt; die
folgende Metadaten-Extraktion übernimmt die Liste der Sidecar. Gemessen mit
sechs Assets gleichzeitig (je 8 Tags dazu, 8 weg): auf 3.1.0 kamen bei allen
1–4 alte Tags zurück und blieben, auf 3.3.5 (wie Produktion) in drei
Messungen bei 1, 6 und 5 von 6. Beim Umstellen auf Dev (4 Jobs gleichzeitig) traf das
145 von 399 Fotos, beim Umbenennen der Wurzeln danach 7. Das Werkzeug prüft deshalb nach dem Umstellen jedes Foto
(was der letzte Lauf geschrieben hat, muss da sein; was MA früher für den Job
schrieb — über die API oder als Stichwort in die Datei — muss weg; Jobs eines
gemeinsamen Assets zusammen) und korrigiert nach, bis nichts mehr abweicht.
Auf Dev danach: 0 abweichend, auch bei einer zweiten Prüfung. Seit IA-08
selbst nachkontrolliert, fand die Nachkontrolle des Werkzeugs beim Umstellen
auf 3.3.5 (418 Jobs) nur noch 2 Fotos; Alben blieben unverändert (93, keine
Mitgliedschaft geändert).

### Fix: Immich-Tag als fehlgeschlagen gemeldet, obwohl es am Asset hängt

Beim Hochladen liest Immich die `TagsList` der Datei und legt dieselben
Tags im selben Moment an wie MediaAssistants API-Aufruf; einer der beiden
bekommt `HTTP 500 Failed to tag assets`. IA-08 meldete das als Warnung,
obwohl das Tag danach am Asset hing, und führte es nicht in
`immich_tags_written` — ein späteres Neu ausführen hätte es nicht mehr
entfernen können. Jetzt zählt nach der Nachkontrolle, was wirklich am Asset
hängt. Aufgefallen in US-21 (einmal in fünf Läufen).

## v3.0.2 — 2026-10-24

Fünf Meldungen aus dem Live-System (3.0.1), alle rund um die Duplikat-Seite
und alte Duplikat-Fehler. Jede hat einen Reproducer gegen echtes Immich, der
vor dem Fix rot war: der neue Test `test_dup_page_errors.py` und D13 in
`test_immich_dedup.py`.

### Fix: „Automatisch bereinigen" liess identische Gruppen stillschweigend stehen

Nach „Automatisch bereinigen → Nur diese Seite" blieben auf live Gruppen
stehen, z. B. MA-2026-6066 (erledigt, Immich-Asset, früher als beste
Qualität übernommen) mit MA-2026-69653 (exaktes Duplikat in
`error/duplicates/`). Der Lauf um 13:27 bearbeitete 8 Gruppen und liess
diese aus, ohne sie mitzuzählen („0 skipped"); die Seite zeigte sie als
„Ähnlich", obwohl der Spender „Identisch" war.

Ursache: Die Gruppen-Merkmale (`all_exact`, `safe_for_batch`) lasen das
IA-02-Ergebnis **jedes** Mitglieds, auch das des behaltenen Originals. Bei
MA-2026-6066 ist das veraltete Geschichte von vor der Übernahme: „ähnlich"
zu MA-2026-12230, das längst gelöscht ist. Jetzt bestimmen nur die
Duplikat-Beziehungen die Art der Gruppe — das IA-02 der Mitglieder, die
jetzt Duplikat sind; ein erledigtes Mitglied (Bibliothek oder Immich) zählt
als Original. Ein fehlender pHash-Abstand zählt weiterhin nicht als 0 (D9).
Gruppen, die „Automatisch bereinigen" bewusst auslässt (ähnliche Bilder,
Entscheidung des Nutzers), zählen jetzt als übersprungen, mit Grund im
System-Log, statt aus der Zusammenfassung zu verschwinden.

Test D13 in `test_immich_dedup.py` baut die Live-Konstellation nach
(Behaltener mit veraltetem „ähnlich"-IA-02 auf einen gelöschten Job, exakter
Spender) und lässt den echten Bereinigungslauf über eine Seite laufen, die
auf die Gruppen des Tests beschränkt ist: vorher Gruppe „ähnlich", nicht
erfasst, 0 übersprungen; jetzt „identisch", Spender aufgelöst, eine
daneben liegende wirklich ähnliche Gruppe bleibt unberührt und zählt als
übersprungen.

### Fix: Grossansicht zeigte HEIC-Fotos aus Immich nicht an

Auf der Duplikat-Seite (ebenso in Review und auf der Job-Seite) blieb die
Grossansicht für iPhone-Fotos in Immich leer. `/api/original/immich/<asset>`
reichte die Originaldatei durch — für ein iPhone-Foto `image/heic`, das
Chrome und Firefox nicht anzeigen können. Nur RAW-Endungen bekamen bisher
die Vorschau von Immich.

Jetzt entscheidet der Medientyp des Originals (`originalMimeType` aus der
Asset-Info, sonst der Content-Type des Originals): JPEG, PNG, WebP und GIF
kommen weiterhin als Original in voller Auflösung, alles andere (HEIC/HEIF,
TIFF, RAW/DNG, Videos) als Vorschau-JPEG von Immich. Test L-01 … L-05: ein
hochgeladenes HEIC kommt als `image/jpeg` (vorher `image/heic`), ein JPEG
bleibt Byte für Byte das Original.

### Fix: „In Immich öffnen" führte auf live ins Leere

Der Link auf der Duplikat-Seite wurde aus `immich.url` gebaut. Auf live ist
das die Docker-interne Adresse `http://immich_server:2283` — MediaAssistant
braucht sie (siehe v2.32.10), der Browser kennt sie nicht.

Neue Einstellung **„Adresse für Links im Browser"** (`immich.public_url`) im
Abschnitt Immich: Unter dieser Adresse öffnet der Browser Immich. Sie gilt
für jeden Link zu Immich (heute nur die Duplikat-Seite; Job-Seite, Logs und
Review verlinken Immich nicht). Leer heisst wie bisher `immich.url`. Erlaubt
ist eine `http://`- oder `https://`-Adresse mit Hostname, ein Schrägstrich
am Ende fällt weg; das Feld prüft schon im Browser. Die Diagnose-API zeigt
den Wert unter `immich.public_url`. Test P-01 … P-04.

### Fix: Klare Meldung, wenn ein Duplikat ohne eigene Datei nicht neu verarbeitet werden kann

Live MA-2026-56483 (IMG-20190803-WA0011.jpg) stand nach einem Retry auf
„Datei nicht auffindbar — Retry abgebrochen. Kein geprüftes Exemplar dieses
Jobs gefunden (weder lokal noch in Immich)." Das Foto war aber in Immich: als
Asset von MA-2026-8857, das IA-02 als exaktes Original dieses Jobs
festgehalten hatte (alte Daten, beide ohne `file_hash`). Den Retry
abzulehnen ist richtig — ein Job nimmt nie das Exemplar eines anderen
(R-01) —, die Meldung liess aber nach einer verlorenen Datei suchen.

Jetzt prüft der abgelehnte Retry auch das Original, das IA-02 genannt hat,
so wie ein Retry seine eigene Quelle sucht: lokales Exemplar mit geprüftem
Hash oder Immich-Asset vorhanden (nicht im Papierkorb). Hat es ein geprüftes
Exemplar, lautet die Meldung z. B. „Kein eigenes Exemplar. Derselbe Inhalt
liegt als MA-2026-8857 vor (exaktes Duplikat, in Immich) — nichts verloren,
der Job kann gelöscht werden." Bei einem ähnlichen Bild: „Ein ähnliches Bild
liegt als … vor (ähnliches Duplikat, …) — die Datei dieses Jobs selbst
fehlt; vor dem Löschen vergleichen." Ohne geprüftes Original bleibt die
bisherige Meldung. Sie beginnt weiterhin mit „Datei nicht auffindbar", die
Wartung und die Wiederaufnahme beim Start finden sie also wie bisher. Auf
der Job-Seite sind Debug-Keys anderer Jobs in der Meldung jetzt Links (auch
nach der Live-Aktualisierung). Test M-01 … M-07 (M-07: Original mit
nicht prüfbarer lokaler Datei, aber vorhandenem Immich-Asset, wie
MA-2026-8857).

### Wartung: „Erledigte Duplikat-Fehler aufräumen"

Neuer Eintrag im Wartungsmenü der Logs-Seite. Er findet Fehler-Jobs, die
IA-02 als **exaktes** Duplikat festgehalten hat und deren Original jetzt ein
geprüftes Exemplar hat (lokal mit neu berechnetem Hash oder Immich-Asset
vorhanden, nicht im Papierkorb). Zuerst kommt eine Vorschau mit Zahlen und
Liste (Job → Original, wo es liegt); erst die Bestätigung markiert die Jobs
als gelöscht, so wie Löschen auf der Job-Seite seit 3.0: Die Zeile bleibt
mit Verlauf, die Notiz nennt das Original, Verweise des Jobs werden
entfernt. Keine Datei und kein Asset wird angefasst — diese Jobs haben kein
eigenes Exemplar. Vor dem Markieren wird jeder Job nochmals geprüft und
atomar von „Fehler" beansprucht; vorher und nachher steht je ein Eintrag im
System-Log.

Nicht dabei: ähnliche (pHash-)Duplikate — ihre eigene Datei fehlt, das soll
der Nutzer ansehen —, Jobs mit eigenem Exemplar (dort ist Retry der Weg) und
Jobs, deren Original kein geprüftes Exemplar hat. Auf der Live-Kopie vom
September (81 Fehler-Jobs) sind 31 Fehler-Jobs exakte Duplikate, 19
ähnliche, 29 „Datei nicht auffindbar" ohne Duplikat, 2 andere. Endpunkt
`POST /api/jobs/cleanup-duplicate-errors` (`mode` `preview`, oder `apply`
mit den Job-IDs der Vorschau), Fortschritt wie bei den anderen Wartungen
über `/api/jobs/cleanup-status`. Test C-01 … C-14: exaktes Duplikat mit
Original in Immich → aufgeräumt; Original nur im Immich-Papierkorb,
ähnliches Duplikat und Job mit eigener Datei → bleiben; Protokoll
`file_ops` unverändert; ein zweiter Lauf fasst nichts an.

## v3.0.1 — 2026-10-24

### Fix: „Behalten" liess alte Duplikat-Spender ohne Hash stehen

Auf live liessen sich am ersten Tag mit 3.0.0 mehrere Duplikat-Gruppen
nicht vollständig auflösen (MA-2026-1643, -3535, -5763, -6561): „Spender
nicht aufgelöst … Inhalt nicht prüfbar (kein Hash des Jobs bekannt)". Die
Spender blieben samt Immich-Asset als Duplikat stehen.

Ursache: Diese Jobs waren im April hochgeladen worden (eigenes Asset),
standen später ohne `file_hash` auf „Datei nicht auffindbar"; ein Retry
unter 2.x lud das Original aus ihrem Asset herunter, ohne den Hash zu
setzen, und IA-02 legte es unter `error/duplicates/` ab. Die Regel von 3.0
lässt eine Datei nur in den Papierkorb, wenn ihr Inhalt als der des Jobs
geprüft ist — ohne Hash ging das nicht.

Jetzt prüft `job_copies()` eine solche Datei auch gegen die Prüfsumme
(SHA-1) der **eigenen** Immich-Assets des Jobs: passt sie, ist es der
Inhalt des Jobs. Eine fremde Datei am selben Pfad bleibt weiterhin
unberührt (R-01). Neuer Test D12 in `test_immich_dedup.py` (Nachbau des
Live-Falls, vorher rot) mit Gegenprobe D12b (fremde Datei). Die betroffenen
Gruppen auf live lassen sich nach dem Update erneut mit „Behalten"
auflösen.

### Sicherheit: Image-Schwachstellen, ImageMagick entfernt

Ein Scan des 3.0.0-Images (Trivy, Schweregrad hoch und kritisch) fand 301
Funde, davon 7 kritisch. Behoben ist alles, wofür es einen Fix gibt:

- **Pillow 12.3.0 → 13.0.0** (28 Funde, davon 5 kritisch) und **certifi
  2026.7.22 → 2026.10.19** (1 kritisch), in `constraints.txt`.
- **Debian-Sicherheitsupdates** werden beim Bauen eingespielt
  (`apt-get upgrade`), z. B. libbrotli1.
- **ImageMagick entfernt** (5 Pakete, 60 Funde ohne Debian-Fix). Die App
  brauchte es nur an zwei Stellen in IA-04: für das erste Bild eines GIF
  und als Ausweichweg, wenn `heif-convert` eine HEIC-Datei nicht lesen
  kann. Beides macht jetzt Pillow mit pillow-heif. Nebenbei behoben: GIFs
  wurden bisher gar nicht umgewandelt, weil `convert` im Container fehlte
  (TESTPLAN LIM-01).

Danach: 211 Funde, davon 1 kritisch, **keiner mit verfügbarem Fix**. Der
Rest steckt in Debian-Paketen, für die Debian noch keine reparierte Version
hat: ffmpeg und seine Bibliotheken (144, für Videos nötig), util-linux
(36, Basissystem), libxml2 (8, davon der kritische; kommt mit ffmpeg) und
Einzelne wie perl, ncurses, libtiff. Sie verschwinden mit dem nächsten
Build, sobald Debian sie behebt.

Getestet: neuer Test `test_ia04_convert.py` (GIF und HEIC-Ausweichweg ohne
ImageMagick; vorher rot, jetzt grün); gesamtes Release-Gate auf dem neuen
Image.

## v3.0.0 — 2026-10-23

3.0.0 bündelt drei Umbauten: Verarbeitungs-Sets, ein neues Design und den
Umbau „Module & Datensicherheit". Der wichtigste Teil ist der letzte:
Dateien gehen nicht mehr verloren, weil eine Entscheidung auf einem
veralteten Feld beruht.

### Update-Hinweise

- **Datenbank vorher sichern.** Der erste Start baut die Datenbank um
  (Modul-Läufe, Protokoll, Register, Job-IDs). Ein Zurück auf 2.32.x ist
  nicht vorgesehen.
- **Platz und Zeit beim ersten Start**, gemessen an einer Kopie der
  Live-Datenbank (65 982 Jobs): rund 30 Sekunden, rund 760 MB freier
  Platz während des Umbaus. Die Datei wächst von 343 auf 548 MB; die
  temporäre WAL-Datei wird danach auf 0 gekürzt.
- Bestehende Jobs bleiben, wie sie sind: ihre Ergebnisse werden zu
  Modul-Läufen „Aus Altbestand". Ins Register kommen ihre Dateien und
  Assets, sobald sie zum ersten Mal angefasst werden; bis dahin gilt ein
  Asset, auf das mehrere alte Jobs zeigen, als geteilt und wird nie
  weggeräumt.
- Das bisherige Ordner-Tags-Modul wird pro Set zu „Einzelne Tags, Wörter
  getrennt (bisher)" plus „Ordner als Alben" — dasselbe Ergebnis wie
  vorher.

### Datensicherheit: ein Weg für jede Dateioperation, Protokoll, Papierkorb

Die Datenverluste der letzten Monate (v2.28.28, v2.29.8 mit 4890
betroffenen Gruppen, „Dieses behalten" in v2.31.0, v2.32.5) hatten eine
gemeinsame Ursache: Ob eine Datei oder ein Asset weg darf, wurde aus
Feldern wie `original_path`, `target_path` oder `immich_asset_id`
geschlossen, die unterwegs überschrieben werden. Eine Bestandsaufnahme
fand 71 zerstörerische Operationen und 26 Risiken (R-01 … R-26,
`docs/UMBAU_MODULE_INVENTUR.md`). Für jedes gab es zuerst einen Test, der
den Verlust auf dem alten Code zeigte; alle sind jetzt grün.

- **Ein Weg:** Jede Dateioperation — verschieben, kopieren, herunterladen,
  hochladen, ersetzen, Metadaten schreiben, löschen, lokal und in Immich —
  läuft über `fileops.py`. Ein Wächter-Test meldet jede Stelle, die daran
  vorbeigeht.
- **Protokoll:** vor jeder Operation eine Absicht, danach genau ein
  Ergebnis; nachträglich ändern oder löschen verbietet die Datenbank.
  Beim Start werden offene Absichten gegen Platte und Immich abgeglichen,
  bevor ein Job weiterläuft.
- **Register aller Exemplare** mit Ort, Prüfsumme und Zustand. Gelöscht
  wird nur ein Exemplar, das dem Job gehört, das kein anderer Job
  mitbenutzt und von dem ein anderes, gerade geprüftes Exemplar existiert.
- **Papierkorb statt löschen:** lokal unter `<Basis-Pfad des
  Sets>/.papierkorb/<Datum>/<Job>/`, in Immich dessen Papierkorb (nie mehr
  `force=True`). Geleert wird nach 30 Tagen; bis dahin lässt sich alles
  wiederherstellen.
- **Nie überschreiben:** Ein belegter Name bekommt einen Zähler, gleicher
  Inhalt wird geteilt statt kopiert. Metadaten werden an einer privaten
  Kopie geschrieben und atomar ersetzt; eine vorhandene Sidecar des
  Nutzers wird ergänzt statt ersetzt.
- **Duplikat-Auflösung als Plan:** alle Mitglieder werden zuerst
  beansprucht, das behaltene Exemplar geprüft, erst dann gehen Spender in
  den Papierkorb. Ein Absturz mittendrin wird beim Start fortgesetzt.
- **Retry** nimmt nur noch ein eigenes, geprüftes Exemplar oder lädt das
  eigene Asset neu — nie mehr eine fremde Datei, die zufällig am alten
  Pfad liegt.
- Job löschen behält die Zeile als „Gelöscht", damit Protokoll und
  Register verknüpft bleiben; Job-IDs werden nie mehr neu vergeben (R-26:
  SQLite gab die ID des neuesten gelöschten Jobs weiter, der neue Job
  hätte dessen Exemplare geerbt).
- Leere Ordner, die eine Verschiebung in der Bibliothek zurücklässt,
  werden aufgeräumt — nie der Basis-Pfad, ein Eingang, der Papierkorb oder
  ein Ordner mit fremden Dateien.

### Neu: Verlauf pro Datei

Jeder Modul-Lauf ist ein eigener Eintrag (`module_runs`) statt eines
Felds, das der nächste Lauf überschreibt.

- Dashboard und Logs: pro Datei eine Leiste mit einem Block je Modul
  (grün, gelb, rot, grau, blau = läuft, hohl = nicht gelaufen), aufklappbar
  mit Modul-Details, Zeitstrahl der Dateioperationen von „Erfasst" bis
  zum Ablegen, geschriebenen Tags und neu angelegten Alben.
  Aufräum-Operationen sind grau und eingeklappt. Die Benachrichtigung
  (IA-09) erscheint nur, wenn sie etwas verschickt hat.
- Job-Detail: Verlauf aller Versuche, Exemplare mit „Wiederherstellen";
  der Zurück-Link führt auf die aufrufende Seite.
- Werkzeuge: Papierkorb (lokal und Immich, mit Grund und Restzeit) und
  Bestandsprüfung (vergleicht Register und Wirklichkeit, ändert nichts).

### Neu: Module einzeln neu ausführen

Ein Modul lässt sich für eine Datei oder für viele auf einmal neu
ausführen (Job-Detail, Logs, Werkzeuge, pro Set) — etwa „Geocoding neu"
für ein ganzes Set. Was davon abhängt, läuft mit; was sich nicht
geändert hat, nicht.

- Vorschau vor dem Start: welche Module laufen, was sich in Immich und in
  der Bibliothek ändert, wie viele Dateien wandern würden (mit Warnung).
- Immich pro Lauf wählbar: Tags und Beschreibung per API nachführen
  (Standard) oder die Datei ersetzen.
- Die KI läuft nur mit, wenn man es ausdrücklich wählt.
- Module, deren Vorgänger sich seit dem letzten Lauf geändert haben,
  sind als „veraltet" markiert.
- Aufträge mit Fortschritt und Abbrechen; neue Dateien werden dabei nie
  ausgehungert (höchstens die Hälfte der Plätze).

### Performance: Ausführung nach Abhängigkeiten

Statt fester Slots hält jeder Job nur das Betriebsmittel, das sein
aktuelles Modul braucht (KI, Geocoding, Immich, Ablage, CPU). Mehrere
Dateien laufen gleichzeitig (Standard: 2 × KI-Slots + 2), Geocoding läuft
neben der Konvertierung. Gemessen mit 20 Dateien: **30 → 54 Dateien pro
Minute**; die Grenze ist jetzt Nominatim mit einer Anfrage pro Sekunde.
Reihenfolge, Abhängigkeiten und kritische Module stehen an einer
einzigen Stelle (`pipeline/registry.py`).

### Neu: Ordnerstruktur als Tags und Alben (pro Set)

- Ordner als Tags: keine, einzelne Tags pro Ordner, einzelne Tags mit
  getrennten Wörtern (das bisherige Verhalten) oder **verschachtelte
  Tags** (ein Baum unter „Ordner"; ein übergeordnetes Tag zeigt alle
  Bilder darunter).
- Ordner als Alben: ein Album pro Ordner, mit jeder Art Tags kombinierbar.
- Bedeutungslose Ebenen (Monat, Datum, DCIM, Kameraordner, „Photos from
  JJJJ") fallen weg; ein reiner Jahresordner ist bei Tags eine eigene
  Ebene, bei Alben wird er angehängt. Recherche und Messungen:
  `docs/IMMICH_ORDNERSTRUKTUR.md`.

### Fix: Immich 3.x

- **Eigene Uploads wurden nicht mehr erkannt** (R-24): Immich 3.x liefert
  kein `deviceId` mehr, der Poller holte MAs eigene Uploads als neue
  Assets zurück. Jetzt erkennt er sie über das Register, eine offene
  Upload-Absicht und das Metadatum `mediaassistant`.
- **Archivierte und versteckte Assets** (z. B. die Video-Hälften von
  Live-Fotos) wurden mitverarbeitet (R-25); der Poller fragt nur noch die
  Zeitleiste ab.
- Ein heruntergeladenes Original bekommt die Datei-Zeit aus Immich statt
  der Download-Zeit. Bei Fotos ohne EXIF-Datum las IA-01 sonst bei jedem
  Download ein neues Datum.
- Lag der Inhalt eines Uploads schon im Immich-Papierkorb, meldete Immich
  „duplicate" und MA löschte die lokale Quelle — die einzige Kopie ging
  mit dem Papierkorb (R-22). IA-08 stellt das Asset jetzt zuerst wieder
  her; andere Aufrufer brechen ab und lassen die Quelle liegen.

### Neu: Verarbeitungs-Sets

Was bisher global eingestellt war, gehört jetzt zu einem **Set** — und
davon gibt es beliebig viele. Jedes Set bündelt:

| Bereich | im Set |
|---|---|
| Eingänge | beliebig viele Verzeichnisse und/oder Immich Auto-Tagging mit eigenem Zugang |
| Zeitplan | durchgehend, Zeitfenster, geplant oder manuell, eigenes Intervall |
| Sortier-Regeln | eigene Liste |
| Ordnerstruktur | als Tags (vier Arten) und/oder als Alben |
| OCR | an/aus und Modus |
| Metadaten | Schreibmodus (direkt/XMP-Sidecar) und Google-Takeout-JSON |
| Ziel-Ablage | Library-Ordner oder Upload zu Immich, eigener Basis-Pfad, eigene Kategorien |

Global bleiben KI-Backends, Geocoding, Duplikat-Erkennung,
Video-Vorschauen, Immich-Server und -Zugänge, SMTP und Diagnose.

**Nach dem Update ändert sich nichts.** Die bisherige Konfiguration wird
beim ersten Start automatisch zu einem Set „Standard", das sich exakt so
verhält wie vorher. Verzeichnisse mit unterschiedlichen Schaltern
werden auf mehrere Sets verteilt; jeder benannte Immich-Zugang, der
bisher gepollt wurde, bekommt ein eigenes Set. Alle bestehenden Jobs
werden ihrem Set zugeordnet. Die Migration läuft in einer Transaktion
und setzt ihr Erledigt-Flag erst am Schluss — ein Absturz mittendrin
lässt die Datenbank, wie sie war.

Geprüft an einer Kopie der Live-Datenbank mit 65'982 Jobs: ein Set
„Standard", alle 10 Regeln und 8 Kategorien unverändert, Immich-Poll
mit unverändertem Cursor, kein Job ohne Set.

### Einstellungen neu gegliedert

- **Verarbeitungs-Sets** als Liste — eine Zeile pro Set mit den
  wichtigsten Angaben, Bearbeiten im Popup mit einem Reiter je Bereich.
- **Immich-Zugänge** als Liste: „Globaler User" und benannte User, beim
  Anlegen wählbar. Die Liste zeigt live, zu welchem Immich-Konto ein
  Schlüssel gehört und welche Sets ihn verwenden; Löschen ist gesperrt,
  solange ein Set den Zugang braucht.
- **Diagnose-Tokens** als Liste mit Popup zum Anlegen, Umbenennen,
  Ein-/Ausschalten und Löschen.
- **Sprache und Theme** im Schnellmenü oben rechts — umschalten ohne
  Speichern-Knopf.
- Entfallen sind die globalen Abschnitte Eingangsverzeichnisse,
  Filewatcher, Sortier-Regeln, Ziel-Ablage, Ordner-Tags, OCR,
  Metadaten-Schreibmodus und Darstellung samt der Module
  `ordner_tags` und `ocr`. Ihr bisheriger Zustand steckt in den Sets.

Speichern im Set-Editor prüft alles, bevor etwas geschrieben wird, und
schreibt dann in einer Transaktion. Abgelehnt werden unter anderem
Regeln auf Kategorien, die es im Set nicht gibt, ungültige Muster, und
ein Verzeichnis, das schon einem anderen Set gehört — sonst würde eine
Datei doppelt verarbeitet. Ein abgelehntes Speichern ändert nichts.

Kategorie-Schlüssel bleiben nach dem Anlegen fest. Bisher änderte eine
Umbenennung auch den internen Schlüssel, auf den bereits verarbeitete
Jobs verweisen.

### UI: neues Design auf allen Seiten

Ein gemeinsames Design-System (`static/css/ui.css`, beschrieben in
`docs/DESIGN.md`, zu sehen unter `/static/styleguide.html`) für hell und
dunkel; alle Seiten darauf umgebaut: Dashboard, Duplikate, Review, Logs,
Job-Detail, Werkzeuge, Einstellungen, Einrichtungs-Assistent, Login.

- Navigationsleiste: Modul-Status als Menü mit Markierung (grün / gelb /
  rot), Darstellung (Palette) und Einstellungen (Zahnrad) rechts; bricht
  unter 960 px sauber in zwei Zeilen um. Neues Logo („Gipfel-M"),
  Schriftzug als Text statt im Bild.
- Rot nur noch für echte Fehler. Job-Status in Listen als Symbol, der
  Probelauf als Auge daneben.
- Logs: Wartungsaufgaben im Menü rechts der Register; der Dry-Run-Report
  ist das dritte Register „Probelauf"; lange Meldungen klappen auf (ein
  10 000-Zeichen-Eintrag machte die Tabelle 93 000 px breit).
- Duplikate: Vergleichskacheln mit ausgerichteten Fakten, Empfehlung
  hervorgehoben; Review: eine kompakte Zeile pro Datei.
- Bestätigungen als eigenes Popup statt `confirm()`; Menüs per Tastatur
  bedienbar. Ein Anführungszeichen im Dateinamen brach bisher die
  Bestätigung; in den Werkzeugen landeten Tag-Namen ungeprüft als HTML.
- Fortschrittsanzeige der Wartungsaufgaben und Werkzeuge übersetzt:
  der Server schickt einen Phasen-Schlüssel mit Werten, die Seite zeigt
  den Text in der eingestellten Sprache. Bisher sahen deutsche Nutzer
  englische Schlüssel („verifying targets"), englische deutsche Sätze,
  und der Zähler stand doppelt da („Tags löschen (3/12) (3/12)").
- Behoben nebenbei: „Leer lassen = Standard-Prompt" stimmte nicht (ein
  geleertes Prompt-Feld wurde ignoriert); die Bildgrösse für die KI fiel
  beim Speichern auf 1024 zurück, wenn das Verkleinern aus war; der Login
  war immer Deutsch und dunkel.

### Umbau: Eingänge reihen nur ein, ein Worker verarbeitet

Bisher führten fünf Wege in die Pipeline, und nur einer hielt sich an
die Slot-Grenze: der Inbox-Scanner. Immich-Poller, Neustart-
Wiederaufnahme, Retry-Knopf und Duplikat-Review starteten die Pipeline
selbst. Jetzt reihen alle Eingänge nur noch ein; verarbeitet wird
ausschliesslich im Worker — mit Slots, Pause und Hänger-Erkennung für
jeden Job, egal woher er kommt.

`filewatcher.py` (987 Zeilen) ist dafür zerlegt in `inputs/` (Inbox,
Immich, CSV-Retry, Zeitplan, gemeinsame Bausteine), `worker.py` und
`recovery.py`. `filewatcher.py` ist nur noch der Taktgeber über die
aktiven Sets.

### Fix: Immich-Poller blockierte den Inbox-Scan

Der Poller lud jedes neue Asset herunter und verarbeitete es sofort,
eines nach dem anderen, innerhalb der Scan-Schleife. Solange wurde keine
Inbox gescannt (KNOWN_RISKS H-2). Er reiht jetzt nur noch Jobs mit der
Asset-ID ein; der Worker lädt das Original, wenn er den Job startet.

### Fix: Neustart verlor Immich-Dateien

Der Download lag in `/tmp`; ein Neustart des Containers löschte ihn, und
der Job lief auf eine fehlende Datei. Jetzt lädt der Worker ein Original,
das nicht (mehr) auf der Platte liegt, einfach erneut. Die Hänger-
Erkennung behandelt eine fehlende Temp-Datei bei Immich-Jobs als Grund
zum Neuladen statt als Fehler. Der bisherige Inhaltsabgleich per SHA-256
pro Zugang ist erhalten: ein Asset, dessen Bytes schon verarbeitet
wurden, wird übersprungen.

### Fix: Neustart-Wiederaufnahme hielt den Start auf

Unterbrochene Jobs wurden beim Start einzeln zu Ende verarbeitet, bevor
der Worker überhaupt anlief. Sie werden jetzt nur neu eingereiht.

### Performance: Inbox-Scan

- Der Scan fragt nur noch nach den Dateien, die gerade im Verzeichnis
  liegen. Vorher lud er bei jedem Durchlauf alle Jobs, die je aus dem
  Verzeichnis kamen — live rund 60'000 Zeilen pro Minute.
- Dateien, die in der Inbox liegen bleiben (übersprungen, Probelauf),
  werden nicht mehr bei jedem Durchlauf neu gehasht; gleiche Grösse und
  Änderungszeit heisst gleicher Inhalt.

### Fix: IA-08 blockierte die Datenbank bis zu zehn Minuten

Stufte IA-08 eine Datei als „Review" ein, setzte es den Status und
suchte danach die Kategorie heraus. Diese Abfrage schrieb die
Statusänderung automatisch vorab in die Datenbank — die Pipeline hielt
damit die Schreibsperre von SQLite. Der folgende Log-Eintrag läuft in
einer eigenen Verbindung und wartete auf genau diese Sperre: die vollen
600 Sekunden Wartezeit, in denen auch jeder andere Schreiber stillstand.
Danach brach der Job mit `database is locked` ab und die Datei landete
im Fehlerordner.

Betroffen waren der Library-Zweig und das direkte Schreiben in Immich-
Assets; in der Produktion (Sidecar, Upload zu Immich) kam es nicht vor
— 0 solche Jobs in der Live-Datenbank. Mit Library-Sets wäre es aber
die Regel geworden. IA-08 läuft jetzt ohne automatisches Vorabschreiben;
`run_pipeline` übernimmt die Änderungen wie bei jedem Step mit dem
Commit danach. Der Review-Fall läuft in 8 Sekunden durch statt in die
Blockade. Gefunden von der neuen E2E-Suite (`test_sets_e2e.py`).

### Fix: verschachtelte Verzeichnisse in verschiedenen Sets

Der Scanner läuft in alle Unterordner. Lag ein Verzeichnis innerhalb des
Verzeichnisses eines anderen Sets, scannten es beide — welches zuerst
kam, nahm die Datei. Der Set-Editor lehnt das jetzt ab, ebenso
ineinander liegende Verzeichnisse im selben Set; ein nur ähnlich
benannter Nachbar (`/inbox2` neben `/inbox`) bleibt erlaubt.

### Fix: „Alle als sourceless" tat nichts

Der Sammelknopf in der Review-Ansicht schickte den Schlüssel
`sourceless`, den es nie gab. Die Prüfung schlug fehl, und der Knopf
tat seit jeher nichts. Er wird jetzt pro Datei zu `sourceless_foto` oder
`sourceless_video` aufgelöst — im Set der Datei.

### Fix: Wettlauf im Duplikat-Review

„Kein Duplikat" startete die Pipeline als eigenen Task, bevor die
Rückstellung des Jobs committet war. Lief der Task zuerst, sah er den
alten Status, und nichts passierte. Der Job wird jetzt nur eingereiht.
## v2.32.25 — 2026-10-22

### Fix: v2.32.24 startete nicht — Abhängigkeiten festgenagelt

Das Image von v2.32.24 enthielt **SQLAlchemy 2.1.6** statt 2.0.52 und
kam nicht hoch:

    ImportError: The SQLAlchemy asyncio module requires that the Python
    'greenlet' library is installed.

Am Code lag es nicht — v2.32.24 änderte nur den Setup-Router.
`requirements.txt` gab ausschliesslich Untergrenzen vor
(`sqlalchemy>=2.0`), jeder Build zog also die jeweils neuesten
Versionen. SQLAlchemy 2.1 installiert `greenlet` nicht mehr von selbst;
FastAPI sprang im selben Build von 0.141 auf 0.160, ungetestet.

Neu gibt es `backend/constraints.txt` mit den exakten Versionen aller
40 Pakete aus dem erprobten Image v2.32.23; das Dockerfile installiert
mit `-c constraints.txt`. `requirements.txt` verlangt zusätzlich
`sqlalchemy[asyncio]`, damit `greenlet` auch bei einem späteren,
bewussten Upgrade nicht fehlt. Ein Build zieht damit nie mehr
unbemerkt andere Versionen.

Geprüft am lokal gebauten Image: Startpfad 4/4, alle Pakete identisch mit
v2.32.23, die Sperre des Einrichtungs-Assistenten aus v2.32.24 wirkt
(10/10). Aufgefallen ist der Fehler durch den Startpfad-Test am
veröffentlichten Image — dem Release-Gate, das nach v2.32.22 eingeführt
wurde.

**v2.32.24 nicht verwenden.** Diese Version enthält den Sicherheits-Fix
aus v2.32.24 und startet.

## v2.32.24 — 2026-10-22

### Sicherheit: Einrichtungs-Assistent nach der Einrichtung gesperrt

`/setup` ist von der Anmeldung ausgenommen — das muss so sein, der
Assistent läuft, bevor es überhaupt einen Benutzer gibt. Nach
abgeschlossener Einrichtung leiteten aber nur die Seitenaufrufe (GET)
weiter. Die Formular-Schritte (POST) nahmen weiterhin Änderungen an,
**ohne Anmeldung**: KI-Backend-URL und -Schlüssel, SMTP-Einstellungen,
Ablagepfad. Über die KI-Backend-URL hätte sich bestimmen lassen, wohin
MediaAssistant jedes neue Foto zur Analyse schickt.

Der ganze Assistent ist jetzt nach der Einrichtung gesperrt, über eine
Abhängigkeit am Router statt einer Prüfung je Handler — damit ist auch
jeder später hinzugefügte Schritt automatisch geschützt.

Geprüft auf einer Kopie der Live-Datenbank: alle fünf Formular-Schritte
werden nach der Einrichtung abgewiesen, die KI-Backend-URL bleibt
unverändert; eine Neuinstallation durchläuft den Assistenten weiterhin
und ist unmittelbar nach dem Abschluss gesperrt. Gegenprobe mit dem
alten Code: die Schritte nahmen die Änderung an.

**Empfehlung:** prüfen, ob KI-Backend-URL, SMTP-Server und Ablagepfad
noch die erwarteten Werte haben.

Gefunden beim Umbau auf Verarbeitungs-Sets.

## v2.32.23 — 2026-09-02

### Fix: v2.32.22 startete nicht — `version.py` war leer

Der Container von v2.32.22 lief in eine Endlosschleife aus Abstürzen:

    ImportError: cannot import name 'VERSION' from 'version' (/app/version.py)

Die Datei war null Byte gross, im Image wie im Tag. Ursache war der
Einzeiler, mit dem die Versionsnummer hochgezählt wurde:

    open(v, "w").write(open(v).read().replace(alt, neu))

Python wertet das äussere `open(v, "w")` **zuerst** aus. Damit ist die
Datei schon auf null gekürzt, bevor das innere `open(v).read()`
überhaupt läuft — gelesen wird eine leere Datei, geschrieben wird eine
leere Zeichenkette. Der Austausch war nie beteiligt.

Betroffen ist ausschliesslich v2.32.22. v2.32.21 und älter sind heil.

### Neu: `test_startup_imports.py`

Sämtliche Tests liefen grün durch, während das Image nicht startete —
weil kein einziger den Startpfad importiert. Genau das ist im Juni schon
einmal passiert: eine Ersetzung löschte `_recover_immich_error_jobs`,
und Filewatcher, Poller und Worker standen drei Releases lang still.

Das neue Skript prüft nur eines, dafür verlässlich: dass sich
`version.py`, `main.py`, `pipeline` und `filewatcher` importieren
lassen und die App Routen registriert.

    docker exec mediaassistant-dev python /app/test_startup_imports.py

Gegengeprüft mit absichtlich geleerter `version.py`: 0 von 4, Rückgabe­
wert 1. Der Fehler wäre aufgefallen, bevor irgendetwas gebaut wurde.

## v2.32.22 — 2026-09-02

### Fix: zerstörtes `ß` wurde nicht repariert

`Au?en` ist `Außen`, dessen ß eine defekte Zeichenkodierung zerstört
hat. Der Ersatzsatz probierte aber nur einzelne Buchstaben durch, und
damit ging die Rechnung nie auf:

    Au?en   mit ? -> s    ergibt  ausen
    Außen   normalisiert  ergibt  außen  und  aussen

Ein `s` zu wenig, also kein Treffer. `ss` und `ß` gehören jetzt zu den
Ersatzmöglichkeiten. Damit finden sich:

    Au?en    ->  Außen
    Stra?e   ->  Strasse
    Fu?ball  ->  Fußball
    Grö?e    ->  Grösse

Die heile Entsprechung darf dabei selbst geschrieben sein, wie sie will
— `Au?enraum` findet `Aussenraum` genauso wie `Außenraum`.

### Neu: kaputte Schreibweisen ohne Entsprechung werden benannt

Ein kaputter Name wird nur dann berichtigt, wenn es die heile Fassung
irgendwo tatsächlich gibt. Gibt es sie nicht, lässt sich nicht erraten,
was gemeint war — `Au?enbereich` könnte ohne Partner alles Mögliche
sein. Solche Namen blieben bisher stumm liegen: sie tauchten in keiner
Gruppe auf, und die Vorschau erwähnte sie mit keinem Wort.

Die Vorschau führt sie jetzt getrennt auf, mitsamt der Erklärung, warum
sie stehen bleiben. Damit ist entscheidbar, ob man sie von Hand
berichtigt oder mit dem Muster-Werkzeug darüber löscht.

Das gilt auch, wenn es überhaupt keine Gruppe gibt: bisher stand dann
nur „keine unterschiedlichen Schreibweisen gefunden" da — ausgerechnet
die Namen, wegen denen gesucht wurde, fielen unter den Tisch.

### Mehr Partner mit eingeschalteter Sidecar-Hälfte

Gesucht wird in Sidecars und Immich zusammen. Eine heile Schreibweise,
die es nur noch in einer XMP-Datei gibt, zählt als Partner — mit
ausgeschalteter Sidecar-Hälfte bleibt derselbe kaputte Name dagegen
ohne Entsprechung liegen.

## v2.32.21 — 2026-09-02

### Fix: der Hinweistext beschrieb noch den Stand vor den Schaltern

Über den Schaltern stand „Gesucht wird ausschliesslich in Immich" —
geblieben aus der ersten Fassung, bevor das Zusammenführen die Sidecars
mitbekam. Direkt darunter warb ein zweiter Hinweis für genau diese
Sidecar-Hälfte. Der Text widersprach der Bedienoberfläche, an der er
klebte.

### Fix: „ReadTimeout:" und dahinter nichts

`httpx.ReadTimeout` trägt keine Meldung, und die Formatierung setzte
stur `f"{typ}: {meldung}"` zusammen. Ein Lauf mit sieben
fehlgeschlagenen Tags meldete deshalb wörtlich:

    ReadTimeout:

Das ist genau so viel Information wie gar keine Meldung. Leere
Ausnahmen bekommen jetzt einen Satz:

    ReadTimeout: Immich hat nicht rechtzeitig geantwortet
    ConnectTimeout: Immich war nicht erreichbar

### Neu: fehlgeschlagene Schreibweisen werden benannt

Bisher stand nur eine Zahl da. Welche sieben von 786 Tags übrig
geblieben waren, liess sich weder ablesen noch nachschlagen. Jetzt
nennt das Ergebnis die betroffenen Schreibweisen, und jede einzelne geht
mit ihrem Grund ins Protokoll.

Der Hinweis dazu sagt ausdrücklich, was ein Fehlschlag bedeutet: das
Tag steht noch da, es ist nichts verloren gegangen. Ein Abbruch mitten
in einer Gruppe kann kein Bild um sein Schlagwort bringen, weil erst
umgehängt und danach gelöscht wird.

### Neu: eine zweite Chance bei Zeitüberschreitung

Eine einzelne langsame Antwort kostete bisher das ganze Tag. Bei einem
Zeitfehler wird der Aufruf genau einmal wiederholt — nur bei einem
Zeitfehler, ein HTTP 400 wird nicht wiederholt.

Alle drei betroffenen Aufrufe vertragen das, ohne Schaden anzurichten:
ein Asset erneut zu markieren, das das Tag schon trägt, ist wirkungslos,
und `delete_tag` wertet HTTP 404 neu als erledigt statt als Fehler.
Sonst hätte der zweite Versuch ein längst gelöschtes Tag als Fehlschlag
gezählt.

## v2.32.20 — 2026-09-02

### Neu: Schreibweisen zusammenführen

Ein zweiter Abschnitt im Register „Werkzeuge" findet Tags, die dasselbe
meinen, sich aber in Gross-/Kleinschreibung, Umlauten, Bindestrichen oder
Leerzeichen unterscheiden, und führt sie auf eine Schreibweise zusammen.

    Strand | strand | STRAND        ->  Strand
    Zürich | Zurich | Zuerich       ->  Zürich
    Google Fotos | GoogleFotos      ->  Google Fotos
    Fußspuren | Fussspuren          ->  Fußspuren

Es gewinnt die Schreibweise mit den meisten Bildern, bei Gleichstand die
längere — das ist die, die ihre Umlaute und Leerzeichen noch hat. Die
übrigen Tags werden auf sie umgehängt und erst danach gelöscht, damit
kein Bild seinen Tag verliert.

Zusammengeführt wird ausschliesslich, was Zeichen für Zeichen dasselbe
Wort ist. `Haus` und `Maus` oder `Hund` und `Hunde` bleiben getrennt; es
gibt keine Ähnlichkeitssuche, die zwei verschiedene Wörter zusammenzieht.

### Neu: kaputte Umlaute werden repariert

Tags wie `?berschwemmungen` sind `Überschwemmungen`, deren Ü eine defekte
Zeichenkodierung zerstört hat. Welcher Buchstabe es war, steht nicht mehr
in der Zeichenkette, also werden alle plausiblen durchprobiert — passt
eine tatsächlich vorhandene Schreibweise, wird das Tag ihr zugeschlagen:

    ?berschwemmungen  ->  Überschwemmungen
    K?se              ->  Käse

Eine kaputte Schreibweise gewinnt nie, auch wenn sie mehr Bilder hat.
Passt sie auf mehrere Wörter — `M?ller` auf `Müller` wie auf `Moller` —,
entscheidet die Grösse und nicht das Alphabet. Findet sich gar kein
Partner, bleibt das Tag unangetastet, statt geraten zu werden.

### Wichtig: das Zusammenführen fasst beide Seiten an

Der Abschnitt hat dieselben zwei Schalter wie das Aufräumen, und beide
sind voreingestellt an. Der Grund ist gemessen, nicht vermutet: nach
einem Zusammenführen allein in Immich stand die alte Schreibweise
weiterhin in der Sidecar-Datei —

    <rdf:li>Teststrand</rdf:li>
    <rdf:li>TESTSTRAND</rdf:li>

— und tauchte kurz darauf als neues Tag mit neuer ID wieder in Immich
auf. Das ist dasselbe Wiederauftauchen wie beim Löschen. In den Sidecars
wird die alte Schreibweise deshalb durch die neue ersetzt; Dateien, die
schon beide tragen, behalten sie danach genau einmal.

Gesucht wird in beiden Quellen zusammen. Eine Schreibweise, die es nur
noch in einer XMP-Datei gibt und in Immich gar nicht mehr, wird dadurch
mitgefunden — sie ist genau die, die das Tag sonst neu anlegt.

### Vorschau und Abbruch wie gewohnt

Gesucht wird immer zuerst, geändert wird erst auf Knopfdruck. Die
Vorschau zeigt je Schreibweise, wie viele Bilder in Immich und wie viele
Sidecar-Dateien betroffen sind. Wer die Schalter danach umstellt,
verwirft die Vorschau; der Server lehnt eine Ausführung ab, deren Umfang
nicht dem entspricht, was angezeigt wurde. Der Abbrechen-Knopf und die
Wiederaufnahme nach dem Verlassen der Seite gelten auch hier.

## v2.32.19 — 2026-09-02

### Fix: Vorschau zählte jedes Tag mit 1 statt mit seiner echten Bildzahl

`count_tag_assets` fragte `POST /search/metadata` mit `size=1` und las das
Feld `total`. Dessen Beschreibung lautet „Total number of matching
assets" — gemessen an einer echten Instanz beschreibt es aber die
**zurückgegebene Seite**. Ein Tag mit 33 Bildern meldete deshalb `1`.

    search/statistics              -> total = 33   richtig
    search/metadata mit size=1     -> total =  1   falsch
    search/metadata mit size=1000  -> total = 33

Gezählt wird jetzt über `POST /search/statistics`, das genau dafür
gedacht ist. Gegengeprüft an vier echten Tags (33, 60, 92, 9 Bilder):
Zählung und vollständiges Blättern stimmen überein.

Das Entfernen war davon nicht betroffen — es blättert seit v2.32.16
selbst und arbeitete vollständig. Falsch waren allein die Zahlen in der
Vorschau.

### Neu: Abbrechen-Knopf

Ein Lauf über hunderte Tags liess sich bisher nur durch einen Neustart
stoppen. Neben den Aktionsknöpfen erscheint während eines Laufs
**Abbrechen**. Der Abbruch ist kooperativ: Die Schleifen beenden den
Block, in dem sie stecken, und halten dann an — nichts bleibt halb
geschrieben. Das Ergebnis wird trotzdem angezeigt und ausdrücklich als
abgebrochen gekennzeichnet, mit den bis dahin erreichten Zahlen.

### Neu: Voreinstellung „Ohne Buchstaben"

    ^[\W\d_]+$

Trifft alles, was **keinen einzigen Buchstaben** enthält: reine Zahlen,
Versionsfragmente wie `7.2`, einzelne Satzzeichen wie `..`, beide
Datumsformate und die Fragezeichen-Ketten, die entstehen, wenn Text durch
eine Kodierung gepresst wird, die seine Zeichen nicht darstellen kann.

An 27 echten Tag-Namen geprüft: alle 14 unbrauchbaren getroffen, alle 13
sinnvollen verschont — darunter `70 Jahre`, `80er-Jahre-Party`,
`Αγία Μαρίνα`, `مطار دبي` und `白宮`.

### IA-05 verwirft dieselben Fälle an der Quelle

Der Filter aus v2.32.18 prüfte nur auf gemischte Schriften. Er verwirft
jetzt auch Schlagwörter ohne Buchstaben und leere Zeichenketten — dieselbe
Regel wie die neue Voreinstellung, nur bevor etwas geschrieben wird.

## v2.32.18 — 2026-09-01

### Fix: IA-05 verwirft Schlagwörter mit gemischten Schriften

Im Live-Bestand standen Tags wie `Hallen走廊`, `Ski道`, `Sch屬sel` und
`Ρижама` — deutsche Wörter mit einem eingestreuten CJK-Zeichen, oder ein
griechisches Rho mitten im kyrillischen Wort. Keine Zeichensatz-
Verstümmelung: Das mehrsprachige Modell (`qwen3-vl`) setzt gelegentlich
ein fremdes Token mitten ins Wort. Wiederherstellen lässt sich das nicht,
denn `屬` enthält nicht die Zeichen von `lüs` — es ist schlicht ein
anderes Zeichen.

IA-05 prüft die Schlagwörter des Modells jetzt auf Schriftmischung und
verwirft die betroffenen, bevor sie in Sidecar oder Immich landen. Was
verworfen wurde, steht als Warnung im Log — die Entscheidung bleibt
nachvollziehbar.

**Einheitliche Schriften bleiben unangetastet.** Griechische Ortsnamen
(`Δήμος Αλίμου`), arabische Flughäfen (`مطار دبي`) und chinesische
Bezeichnungen (`白宮`) stammen aus dem Geocoding und sind gültig; nur die
Mischung aus zwei Systemen ist das Artefakt.

Verifiziert an 20 echten Beispielen aus dem Live-Bestand: alle acht
gemischten verworfen, alle zwölf einheitlichen behalten — darunter
`Café`, `Île de Ré` und `Zürich`, deren Akzente korrekt als lateinisch
gelten.

### UI: Voreinstellung „Gemischte Schriften"

Für die bereits vorhandenen Tags eine sechste Voreinstellung im
Werkzeuge-Register:

    (?=.*[A-Za-z])(?=.*[\u4e00-\u9fff])|(?=.*[\u0370-\u03ff])(?=.*[\u0400-\u04ff])

Sie trifft dieselben Fälle wie der neue Filter und verschont die
einheitlich fremdsprachigen Tags.

## v2.32.17 — 2026-09-01

### UI: Laufendes Tag-Aufräumen wird beim Zurückkehren wieder angezeigt

Verlässt man die Seite während eines Laufs, lief die Aufgabe im
Hintergrund weiter — die Oberfläche wusste davon aber nichts mehr. Beim
Zurückkehren stand nur „Eine Wartungsaufgabe läuft bereits" neben
gesperrten Knöpfen, ohne Fortschritt und ohne Ergebnis. Die übrigen
Aufräum-Aufgaben können das seit v2.32.0; im Werkzeuge-Register fehlte
es.

Beim Laden der Seite wird jetzt der Status abgefragt:

- **Lauf aktiv** → Knöpfe gesperrt, Fortschrittsanzeige nimmt den Faden
  wieder auf. Läuft eine *andere* Wartungsaufgabe, sagt die Anzeige das
  ausdrücklich, statt einen Fehler zu zeigen.
- **Lauf beendet** → das Ergebnis wird angezeigt. Bei einer Vorschau
  werden zusätzlich Muster und alle vier Schalter auf den Stand
  zurückgesetzt, mit dem sie erzeugt wurde — sonst verweigert der Server
  das anschliessende Entfernen zu Recht, weil die Auswahl nicht mehr zur
  Vorschau passt.

Dafür trägt das Vorschau-Ergebnis nun auch die Stellung des Schalters
„Tag danach löschen"; die übrigen drei waren bereits enthalten.

Verifiziert am laufenden Dienst: `/api/jobs/cleanup-status` liefert
Aufgabentyp, Phase, Muster sowie alle vier Schalterstellungen —
ausreichend, um die Seite vollständig wiederherzustellen.

## v2.32.16 — 2026-09-01

### Fix: Einzelmodus entfernte nur die ersten 1000 Zuordnungen je Tag

Aufgefallen an der Live-Vorschau: Mehrere Tags meldeten exakt `1000`
betroffene Bilder — genau die Seitengrösse. `list_tag_assets` folgte
ausschliesslich `nextCursor`, Immich beantwortet `search/metadata` aber
mit dem älteren `nextPage`. Die Schleife brach damit nach der ersten
Seite ab.

Folge: Ein Lauf hätte bei jedem grossen Tag nur die ersten 1000
Zuordnungen gelöst — und **Erfolg gemeldet**. Beide Felder werden jetzt
ausgewertet, `nextCursor` bevorzugt, `nextPage` als Rückfallebene.

### Fix: Vorschau zeigt die echte Anzahl statt einer Seitengrösse

Die Zahl je Tag stammte aus der Länge der ersten Seite. Die Suchantwort
liefert aber `total`, also die Gesamtzahl — ein Aufruf mit `size=1`
genügt. Die Vorschau lädt dadurch nicht mehr tausende IDs, nur um sie zu
zählen, und zeigt trotzdem den exakten Wert.

### UI: Fortschritt und Protokoll beim Aufräumen

Während des Laufs stand nur `(0/1)` — die Fortschrittswerte stammten aus
der Sidecar-Hälfte und wurden für Immich nie gesetzt. Jetzt nennt die
Anzeige den gerade bearbeiteten Tag samt Position und bisher gelösten
Zuordnungen:

    Zuordnungen entfernen: 2020-06-22 (3/127, 412 erledigt)
    Leere Tags löschen (5/127)

Und das Abschlussprotokoll enthält endlich die Immich-Zahlen. Bisher
nannte es ausschliesslich die Sidecar-Bilanz, sodass nach einem reinen
Immich-Lauf nirgends nachvollziehbar war, ob überhaupt etwas passiert
ist. Neu:

    Tag-Aufräumen: 2350 Zuordnungen und 1 Tags in Immich
    Muster=…, Sidecar-Fehler=0, Immich-Fehler=0

Verifiziert gegen ein Immich-Doppel mit 2350 Bildern an einem Tag:
  Vorschau  -> ein Aufruf mit size=1, Anzeige "2020-06-22 (2350)"
  Blaettern -> drei Seiten (1000 + 1000 + 350) ueber nextPage
  Entfernen -> 12 Bloecke, zusammen 2350 Zuordnungen, danach das Tag
  Protokoll -> Immich-Zahlen im Log

## v2.32.15 — 2026-09-01

### Tag-Aufräumen in Immich: drei Wege statt einem

Bisher gab es nur „Tag löschen", was über den Fremdschlüssel auch alle
Zuordnungen mitnimmt. Zwei verschachtelte Unterschalter unter „Tags in
Immich löschen" erlauben jetzt die feineren Varianten:

  ohne Unterschalter            -> DELETE /api/tags/{id}
  „Nur Zuordnung je Bild"       -> DELETE /api/tags/{id}/assets
  zusätzlich „Tag danach löschen" -> erst die Zuordnungen, dann das Tag

Im Einzelmodus werden für jedes getroffene Tag die betroffenen Bilder
über die Suche ermittelt (blätternd per Cursor) und die Zuordnung in
Blöcken gelöst. Das Tag selbst bleibt bestehen — Immichs eigener
Wartungsjob `tag-cleanup` räumt leere Tags weg, wer das mag.

Beide Unterschalter sind nur bedienbar, wenn die übergeordnete Stufe
aktiv ist, und werden sonst ausgegraut statt stillschweigend ignoriert.

**Die Vorschau wird dadurch aussagekräftiger.** Im Einzelmodus werden die
Asset-IDs ohnehin gebraucht, also zeigt sie pro Tag die Anzahl
betroffener Bilder und darunter die Gesamtsumme — aus „diese Tags" wird
„diese Tags an so vielen Bildern". Die Kaskaden-Warnung entfällt in
diesem Modus, weil ohne Tag-Löschung nichts kaskadieren kann.

Wie die übrigen Schalter gehören auch diese zur **Vorschau**: Wird einer
zwischen Vorschau und Ausführung umgelegt, verweigert der Server den Lauf
(409).

Verifiziert gegen ein Immich-Doppel mit fünf Bildern am Datums-Tag:
  nur Zuordnung          -> UNTAG mit allen 5 IDs, Tag bleibt (0 geloescht)
  Zuordnung + Tag        -> UNTAG, danach DELETE_TAG, in dieser Reihenfolge
  nur Tag loeschen       -> nur DELETE_TAG
  Vorschau im Einzelmodus-> "2020-06-22 (5)"
  Schalter nachtraeglich umgelegt -> 409 abgelehnt

## v2.32.14 — 2026-09-01

### UI: Voreinstellung für rein numerische Tags

Im Live-Bestand tauchten neben Datumsangaben auch Ordnernamen wie `01`
bis `12`, `007`, `112` und blosse Jahreszahlen als Tags auf — Reste
derselben Fehlkonfiguration, die die Datums-Tags erzeugt hat. Die
bisherigen Voreinstellungen trafen davon nur einen Teil.

Neu: **Zahlen und Datumsangaben**

  ^(\d+|\d{4}-\d{2}-\d{2}|\d{2}\.\d{2}\.\d{4})$

Geprüft an 29 echten Tag-Namen aus dem Live-Bestand: Das Muster trifft
23 davon — sämtliche reinen Zahlen und beide Datumsformate — und lässt
genau die sechs stehen, die nach Inhalt aussehen: `-10%`,
`100-Jahr-Jubiläum`, `1950er`, `1980er`, `20 Minuten` und
`24. Dezember 2021`.

Alle fünf Voreinstellungen wurden zusätzlich in der Form geprüft, in der
sie der Browser aus dem Knopf erhält.

## v2.32.13 — 2026-09-01

### UI: Löschknopf benennt, was er tatsächlich anfasst

Seit v2.32.12 sind Sidecars und Immich getrennt schaltbar, die
Schaltfläche hiess aber weiterhin starr „Aus Sidecars entfernen" — auch
bei einem reinen Immich-Lauf, bei dem kein einziger Sidecar angerührt
wird. Die verwirrendste Stelle des ganzen Werkzeugs.

Beschriftung und Rückfrage richten sich jetzt nach den Schaltern:

  nur Sidecars -> "Aus Sidecars entfernen"
  nur Immich   -> "Aus Immich löschen"
  beides       -> "Aus Sidecars und Immich entfernen"

Beim reinen Immich-Lauf steht in der Sicherheitsabfrage nicht mehr die
irreführende Warnung über Sidecar-Dateien ohne Sicherung, sondern der
zutreffende Hinweis: Die Bilder bleiben erhalten, verlieren aber diese
Verschlagwortung.

### UI: Zwei weitere Muster-Voreinstellungen

Im Live-Bestand tauchten neben `2020-06-22` auch `20.11.2018` und blosse
Jahreszahlen auf — Formate, die das Datums-Muster bewusst nicht trifft.
Statt drei Durchgänge gibt es jetzt vier Voreinstellungen:

  Datum JJJJ-MM-TT    ^\d{4}-\d{2}-\d{2}$
  Datum TT.MM.JJJJ    ^\d{2}\.\d{2}\.\d{4}$
  Jahreszahl          ^\d{4}$
  Alle Datumsformate  ^(\d{4}-\d{2}-\d{2}|\d{2}\.\d{2}\.\d{4}|\d{4})$

Geprüft gegen die echten Tag-Namen aus dem Live-Bestand: Das kombinierte
Muster trifft `2019-10-11`, `20.11.2018` und `2020`, lässt aber `1980er`,
`Urlaub` und `Familie` unberührt. Alle vier Ausdrücke wurden zusätzlich
in der Form geprüft, in der sie der Browser aus dem Knopf erhält.

## v2.32.12 — 2026-09-01

### Tag-Aufräumen: Sidecars und Immich getrennt wählbar

v2.32.11 bereinigte ausschliesslich die XMP-Sidecars. Für Bilder, die in
Immich liegen, hilft das nicht: Nach einem erfolgreichen Upload entfernt
IA-08 die lokale Datei, und der Sidecar ist zuvor als `sidecarData` an
Immich übergeben worden — beide liegen danach nur noch in Immichs
Speicher, auf den MediaAssistant keinen Zugriff hat.

Ob Immichs Job „Sidecar Metadaten → Synchronisieren" entfernte
Schlagwörter aus der Datenbank streicht oder nur neue ergänzt, ist nicht
dokumentiert; darauf zu bauen hiesse raten. Das Werkzeug räumt deshalb
selbst auf — und zwar dort, wo man es haben will.

**Zwei unabhängige Schalter** decken alle Fälle ab:

- *In XMP-Sidecars bereinigen* (standardmässig an)
- *Tags in Immich löschen* (standardmässig aus)

Nur Sidecars, nur Immich oder beides; sind beide aus, wird der Lauf
abgewiesen. Ist die Sidecar-Hälfte aus, entfällt der Durchlauf über alle
`.xmp`-Dateien — ein reiner Immich-Lauf ist damit in Sekunden fertig
statt eine grosse Bibliothek zu lesen.

Beide Schalter gehören zur **Vorschau**, nicht bloss zur Ausführung: Wird
einer zwischen Vorschau und Löschen umgelegt, verweigert der Server den
Lauf (HTTP 409). Sonst liesse sich ohne Immich vorschauen, umschalten und
Tags löschen, die nie jemand angezeigt bekam. Im Browser verwirft jede
Änderung an einem Schalter zusätzlich die angezeigte Vorschau.

Sind Immich-Tags einbezogen, zeigt die Vorschau die passenden Tags mit
Namen und der Gesamtzahl. Beim Entfernen werden erst die Sidecars
bereinigt, dann die Tags gelöscht — die Sidecars sind die Quelle, aus der
eine Neuindizierung zurücklesen würde.

**Warnung vor der Kaskade.** `tag.parentId` ist in Immich
`ON DELETE CASCADE`: Löscht man ein Tag, verschwinden alle darunter
liegenden mit, auch solche, die dem Muster nicht entsprechen. Die
Vorschau listet diese Mitbetroffenen in Rot auf, statt sie
stillschweigend zu opfern.

**Immich darf fehlen.** Ist die Instanz nicht erreichbar, nennt die
Vorschau den Grund; eine eingeschaltete Sidecar-Bereinigung läuft
trotzdem.

Verifiziert im Anwendungs-Image gegen eine Testbibliothek und ein
Immich-Doppel mit vier Tags (`2020` → `2020-06-22` → `Urlaub`, dazu
`Familie`):
  beide Schalter aus  -> 400 abgelehnt
  nur Immich          -> Vorschau ohne Sidecar-Teil, 1 Tag; entfernt 0/1
  nur Sidecars        -> Vorschau ohne Immich-Teil, 1 Datei; entfernt 1/0
  Schalter nach der Vorschau umgelegt -> 409 abgelehnt
  Kaskaden-Warnung    -> nennt "Urlaub" als mitbetroffen
  Immich tot          -> Grund in der Vorschau, Sidecars trotzdem sauber
  danach              -> "Urlaub" im Sidecar unverändert vorhanden

## v2.32.11 — 2026-09-01

### Neu: Register „Werkzeuge" mit Tag-Aufräumen in den Sidecars

Nach einem falsch gesetzten Schalter standen datumsförmige Schlagwörter
(`2020-06-22` und Geschwister) in der Bibliothek. In Immich lassen die
sich selbst beseitigen — der eingebaute Job `tag-cleanup` räumt leere
Tags weg, und weil `tag.parentId` in Immichs Schema `ON DELETE CASCADE`
trägt, nimmt das Löschen eines Jahres-Tags alle Datums-Kinder mit.

Was Immich **nicht** anfasst, sind die `.xmp`-Sidecars auf der Platte:
Immich schreibt sie ausschliesslich über seinen Job `SidecarWrite`, nie
nebenbei bei einer Tag-Änderung. Die falschen Schlagwörter überleben dort
also jedes Aufräumen in Immich und kämen bei einer Neuindizierung zurück.

Neues Register **Werkzeuge**, Abschnitt „Tag-Aufräumen in Sidecars".

**Vorschau ist Pflicht, und gelöscht wird genau die Vorschau.** Das
Entfernen führt bewusst *keinen* neuen Durchlauf aus, sondern arbeitet
auf der Datei- und Schlagwortliste, die zuvor angezeigt wurde. Damit kann
nicht passieren, dass ein zwischenzeitlich geändertes Muster etwas
löscht, das nie jemand gesehen hat.

Abgesichert ist das serverseitig, nicht nur im Browser:

- Entfernen ohne vorherige Vorschau -> 409
- Entfernen mit einem Muster, das von der Vorschau abweicht -> 409
- nach dem Entfernen ist die Vorschau verbraucht, der nächste Aufruf -> 409

Im Browser sperrt zusätzlich jede Änderung am Musterfeld den
Entfernen-Knopf und verwirft die angezeigte Vorschau.

**Suchen** liest alle `.xmp` unterhalb des Bibliothekspfads in einem
einzigen exiftool-Durchlauf und zeigt jedes passende Schlagwort mit
seiner Häufigkeit, dazu Beispieldateien. **Entfernen** streicht diese
Schlagwörter aus den betroffenen Sidecars, in Blöcken zu 200 Dateien,
damit der Fortschritt sichtbar bleibt und die Argumentliste begrenzt.

Das Muster ist ein regulärer Ausdruck und wird gegen jedes einzelne
Schlagwort geprüft; zwei Schaltflächen setzen die üblichen Fälle
(`^\d{4}-\d{2}-\d{2}$`, `^\d{4}$`). Ungültige Ausdrücke werden
abgewiesen, statt auf halbem Weg zu scheitern. Beide Läufe teilen sich
den bestehenden Wartungs-Slot samt Sperre und Fortschrittsanzeige.

**Ohne Sicherung:** exiftool arbeitet mit `-overwrite_original`, es
bleiben keine `_original`-Kopien liegen. Entfernt werden ausschliesslich
die passenden Schlagwörter — alle übrigen bleiben unberührt.

Verifiziert im Anwendungs-Image mit echtem exiftool 13.25:
  Entfernen ohne Vorschau        -> 409 abgelehnt
  Vorschau                       -> 1 Datei, Schlagwort 2020-06-22
  Entfernen mit anderem Muster   -> 409 abgelehnt
  Entfernen wie in der Vorschau  -> 1 Sidecar geändert, 0 Fehler
  erneut ohne neue Vorschau      -> 409 abgelehnt
  danach                         -> "Urlaub" und "Familie" unverändert
  GET /tools                     -> 200 mit allen Bedienelementen

Der Fall „exiftool liefert ein einzelnes Schlagwort als Zeichenkette
statt als Liste" ist dabei mit abgedeckt.

## v2.32.10 — 2026-09-01

### Fix: Upload-Aufräumen konnte fremde Assets endgültig löschen

Gefunden bei der Analyse von `MA-2026-69564`, der seit dem 25. Juni bei
jedem Versuch an derselben Stelle scheitert.

`safe_upload_asset` merkt sich die von Immich zurückgegebene Asset-ID als
`orphan_id` und löscht sie, wenn die anschliessende Prüfung fehlschlägt —
mit `force=True`, also **endgültig und am Papierkorb vorbei**. Immich
liefert diese ID aber auch, wenn es die Datei als **Duplikat** erkennt,
und dann gehört sie einem längst vorhandenen Asset, das dieser Upload nie
erzeugt hat.

Bei `MA-2026-69564` ist neunmal nichts passiert, weil Immich das Löschen
mit HTTP 400 verweigerte. Wäre das Asset lesbar gewesen und nur die
Grössenprüfung fehlgeschlagen, hätte MediaAssistant ein fremdes Foto
unwiderruflich gelöscht.

Die Upload-Antwort trägt laut Immich-Spezifikation ein **verpflichtendes**
`status`-Feld mit `created` oder `duplicate` — der Code las bisher nur die
`id`. Jetzt wird `orphan_id` nur noch bei `created` gesetzt: Aufgeräumt
wird ausschliesslich, was dieser Upload selbst angelegt hat.

### Fix: Blockierte Duplikate laufen nicht mehr in die Endlosschleife

Meldet Immich ein Duplikat und gibt das Asset trotzdem nicht heraus, ist
das ein Dauerzustand: Immich blockiert den erneuten Upload einer gelöschten
Datei (immich-app/immich#7032), während das referenzierte Asset für das
Konto unsichtbar bleibt. Kein Wiederholungsversuch kann daran etwas
ändern — `MA-2026-69564` hat es neunmal bewiesen.

Neue Ausnahme `ImmichDuplicateUnavailable` bricht sofort ab statt dreimal
zu versuchen, und die Meldung nennt den Sachverhalt samt Auswegen:
Papierkorb leeren oder Asset wiederherstellen.

### Fix: HTTP-Status des Asset-Abrufs wird nicht mehr verschluckt

`get_asset_info` machte aus 400, 403, 404 und einem Timeout einheitlich
`None`. Genau deshalb war seit Juni nicht feststellbar, was mit der Datei
los ist. Neu liefert `fetch_asset_info` den Grund mit; das Zeitlimit steigt
von 5 auf 15 Sekunden. In der Fehlermeldung steht jetzt
"HTTP 400 — Not found or no asset.read access" statt eines nackten
"not reachable via GET".

### Fix: Ausgelastetes KI-Backend ist kein Ausfall

Der Healthcheck brach nach fest verdrahteten 5 Sekunden ab, während die
Pipeline mit `ai.timeout` bis zu 120 Sekunden wartet. Auf einem geteilten
LM Studio, das für einen anderen Dienst rechnet, kippte das Modul dadurch
im Wechsel auf Fehler und zurück — samt Fehlerzeilen im Log, obwohl nichts
kaputt war.

Das Zeitlimit kommt jetzt aus `ai.timeout`, gedeckelt auf 30 Sekunden, und
die Fälle werden unterschieden: Verbindung abgelehnt heisst weiterhin
Ausfall, ein ausbleibendes Antwortpaket bei stehender Verbindung heisst
"Ausgelastet" und gilt als verbunden. Langsame Antworten melden ihre Dauer
mit. Beide KI-Prüfungen teilen sich dafür eine gemeinsame Funktion statt
zweier identischer Kopien.

Verifiziert gegen Fake-Backends:
  Immich meldet duplicate -> ImmichDuplicateUnavailable, 0 DELETE-Aufrufe
  Immich meldet created   -> 3 Versuche, 3 Aufraeum-DELETEs (wie bisher)
  KI antwortet sofort     -> "Verbunden"
  KI braucht 4 s          -> "Verbunden (langsam, 4s)"
  KI antwortet nie        -> "Ausgelastet", Modul bleibt bereit
  KI nicht erreichbar     -> "Verbindung fehlgeschlagen"

## v2.32.9 — 2026-09-01

### Fix: Filewatcher startete seit v2.32.6 überhaupt nicht mehr

Regression aus v2.32.6, gefunden beim ersten Praxistest der Diagnose-
Schnittstelle. Beim Umbau der Cursor-Reparatur wurde der Quelltext
zwischen `_repair_immich_poll_cursor` und `start_filewatcher` ersetzt —
und dazwischen lag `_recover_immich_error_jobs`. Die Funktion
verschwand, ihr Aufruf blieb stehen.

`start_filewatcher` warf damit bei jedem Start `NameError`, und zwar
**vor** dem Erzeugen des Pipeline-Workers. Betroffen sind v2.32.6,
v2.32.7 und v2.32.8. Die Folge auf dem Live-System: kein Immich-Poll,
kein Inbox-Scan, kein Job wurde verarbeitet. Die Weboberfläche
antwortete normal weiter, der Zustand war von aussen nicht zu sehen.

Die Diagnose lief über die neue Schnittstelle: `last_poll` fünf Stunden
alt, zwei Jobs dauerhaft in `queued`, seit dem Neustart kein einziger
Eintrag von filewatcher, immich_poll oder pipeline — und
`migration.immich_cursor_repair` fehlte, obwohl
`migration.immich_error_recovery` gesetzt war. Der Absturz musste also
genau zwischen den beiden Aufrufen liegen.

### Fix: Ein sterbender Hintergrundprozess bleibt nicht mehr unsichtbar

Der eigentliche Grund, warum das drei Releases lang unbemerkt blieb:
Filewatcher und health_watcher laufen als `asyncio.create_task` ohne
Fehlerbehandlung. Stirbt so ein Task, verschluckt asyncio die Ausnahme
still — im Logtabelle steht nichts, die Oberfläche wirkt gesund, und nur
das Container-Log kennt den Traceback.

Beide laufen jetzt über `_supervise`: Die Ausnahme landet im
Anwendungslog **und** als Fehlereintrag in der Datenbank, damit sie im
Log-Menü und im Diagnosebericht sichtbar ist.

Verifiziert gegen eine Kopie der Live-DB: `start_filewatcher` läuft nach
sechs Sekunden noch, die Cursor-Reparatur wird ausgeführt (`last_poll`
01.09. → 04.04.), und ein absichtlich abstürzender Testtask erzeugt
genau einen Fehlereintrag.

Lehre fürs nächste Mal: Die Migrationen waren einzeln getestet, der
Startpfad selbst nie. Ein Test, der `start_filewatcher` wirklich
startet, hätte den fehlenden Namen sofort gezeigt.

## v2.32.8 — 2026-09-01

### Diagnose-Schnittstelle: ein Abruf statt DB-Kopie und Log-Ausschnitten

Die Fehlersuche des heutigen Tages lief über kopierte 340-MB-Datenbanken
und eingefügte Log-Ausschnitte. Der entscheidende Messwert — dass das
KI-Backend die Verbindung sofort annimmt und dann 9 bis 14 Sekunden
schweigt — liess sich so gar nicht ermitteln, sondern nur von aussen per
`curl`.

`GET /api/diagnostics` liefert jetzt einen **rein lesenden**
Zustandsbericht als JSON:

- Version, Laufzeit, Pipeline-Status samt Auto-Pause-Grund
- Zustand **jedes Moduls**, über dieselben Health-Checks wie das Dashboard
- **Vollständige Einstellungen**, verschlüsselte Werte nur als Zustand
- Jobs nach Status, häufigste Fehlermeldungen mit Zeitraum, die 15 neuesten Jobs
- Logs auf Abruf: `?logs=N` (max. 500), `?level=ERROR`, `?job=MA-2026-XXXXX`
  liefert zusätzlich den vollständigen Datensatz dieses Jobs
- **Zeitmessung gegen beide KI-Backends** — ein Backend, das die Verbindung
  annimmt und dann hängt, sieht in jedem Up/Down-Test gesund aus

**Mehrere Tokens, in den Einstellungen verwaltet.** Neuer Abschnitt
"Diagnose": Token mit Bezeichnung erzeugen, einzeln ein- und ausschalten,
löschen. Das Klartext-Token erscheint genau einmal — im Antwortkörper,
nicht per Redirect, damit es weder in der URL noch in Browserverlauf oder
Zugriffslog landet. Gespeichert wird **nur der SHA-256-Hash**: Eine Kopie
der Datenbank enthält kein verwendbares Token. Ohne aktives Token
antwortet die Route 404 — eine Instanz ohne Zustimmung verrät nicht
einmal, dass es den Pfad gibt. Ein falsches Token liefert dieselbe 404,
und Fehlversuche werden bewusst nicht geloggt, damit ein Scan die
Logtabelle nicht flutet.

Die Route umgeht die OIDC-Sitzung — das ist ihr Zweck, sie muss aus einer
Shell ohne Browser funktionieren — und trägt ihre Prüfung deshalb selbst.
`DIAGNOSTICS_TOKEN` aus der Umgebung gilt weiterhin.

**Wirklich nur lesend.** `_get_module_status` schrieb bisher
Zustandswechsel-Logs und pflegte internen Zustand; ein Diagnose-Abruf
hätte damit beeinflusst, was das Dashboard danach protokolliert. Der neue
Parameter `record=False` schaltet Logs, Zustandsmerker und Cache ab.
Gemessen an einer Kopie der Live-DB verändert ein Abruf ausser dem
Zugriffsvermerk **nichts**: Jobs, Konfiguration und Job-Status bleiben
Bit für Bit gleich.

### Fix: Ein unlesbares Geheimnis legt nicht mehr ganze Seiten lahm

Beim Bauen aufgefallen: Passt `.secret_key` nicht mehr zum gespeicherten
Chiffrat — kopierte Datenbank, neu erzeugter Schlüssel —, warf
`ConfigManager.get` bis in den Request hinein. Ein einziger unlesbarer
Wert riss damit das gesamte Dashboard mit (HTTP 500), weil die
Modulprüfung `immich.api_key` liest.

`get` liefert in diesem Fall jetzt den Default und schreibt eine
Fehlerzeile ins Log. Das betroffene Modul erscheint als
"misconfigured — Fehlend: immich.api_key" statt die Seite zu sprengen,
und der Diagnosebericht benennt solche Werte explizit als
`undecryptable`.

Verifiziert: ohne Token 404, falscher Token 404, deaktiviertes Token 404,
reaktiviert 200, gelöscht 404, zweites Token weiterhin gültig; Parameter
`logs`/`level`/`job` inklusive Deckelung bei 500; Payload gegen
Klartext-Geheimnisse geprüft; Schreibfreiheit gegen eine Live-DB-Kopie
nachgewiesen.

## v2.32.7 — 2026-09-01

### UI: Modellauswahl zeigt nur Modelle, die Bilder verarbeiten können

Der Modellname war ein leeres Textfeld — wer ihn ändern wollte, musste
die exakte ID kennen und fehlerfrei abtippen. Ein Tippfehler fällt erst
auf, wenn die Pipeline am ersten Bild scheitert. Schlimmer: Nichts hielt
davon ab, ein reines Text- oder Embedding-Modell einzutragen, mit dem
IA-05 grundsätzlich nichts anfangen kann.

Neue Route `GET /settings/ai-models` fragt das Backend selbst. Der
OpenAI-kompatible `/models`-Endpunkt liefert nur IDs und keine
Fähigkeiten — LM Studio bedient zusätzlich `/api/v0/models`, wo jeder
Eintrag ein `type` trägt. `vlm` markiert die bildfähigen Modelle, und nur
die kommen in die Liste.

Am produktiven Backend heisst das: **7 von 14** Modellen. Die 5 reinen
Sprachmodelle und 2 Embedding-Modelle verschwinden aus der Auswahl.

Backends ohne diese API fallen auf die einfache Liste zurück, dann aber
sichtbar gekennzeichnet — der Hinweis sagt "Bildfähigkeit nicht
abfragbar" statt einen Filter zu suggerieren, der nie gelaufen ist.

Bewusst ein Eingabefeld mit `<datalist>` statt eines `<select>`: Ist das
Backend gerade nicht erreichbar, bleibt der gespeicherte Wert erhalten und
das Feld normal benutzbar. Ein Auswahlfeld ohne Optionen würde die
Konfiguration beim nächsten Speichern stillschweigend leeren.

Die Liste kommt beim Laden der Seite und erneut, sobald die Backend-URL
geändert wird — die URL aus dem Feld hat Vorrang vor der gespeicherten,
sodass ein neues Backend vor dem Speichern ausprobiert werden kann.

Verifiziert gegen drei Backends:
  LM Studio produktiv      -> 7 bildfaehige Modelle, gefiltert
  nur /v1/models           -> vollstaendige Liste, als ungefiltert markiert
  nicht erreichbar         -> ConnectError im Klartext, Feld bleibt nutzbar

## v2.32.6 — 2026-09-01

### Fix: Poller verlor stillschweigend vier Wochen Uploads

Aus der Live-DB: Der letzte aus Immich eingezogene Job stammt vom
03.08.2026 23:50, der nächste vom 01.09.2026 12:16 — dazwischen vier
Wochen ohne einen einzigen Job, während im Log genau **eine**
Fehlermeldung steht. Alles, was in dieser Zeit hochgeladen wurde, war
nicht etwa verzögert, sondern dauerhaft aus dem Suchfenster gefallen.

Zwei Defekte griffen ineinander:

**Der HTTP-Fehler wurde verschluckt.** `_search_assets_for_type` brach
bei allem ausser 200 mit `break` ab und lieferte eine leere Liste — ohne
Ausnahme. Ein 403 sah für den Poller exakt aus wie "keine neuen Assets".

**Der Cursor lief trotzdem weiter.** Nach jedem Durchgang wurde
`immich.last_poll` unbedingt auf `jetzt − 5 Minuten` gesetzt. Vier Wochen
lang wanderte `createdAfter` also im Minutentakt vorwärts, während nichts
ankam.

Beides ist behoben: Die Suche wirft jetzt bei jedem Nicht-200, und der
Cursor wird nur fortgeschrieben, wenn der Abruf für alle Schlüssel
erfolgreich war. Ein Ausfall kostet damit Verzögerung statt Daten.

**Einmalige Reparatur über die gesamte Historie.** Die Ingest-Historie
enthält mehrere solcher Lücken (14.05.–28.05., 28.05.–25.06.,
03.08.–01.09.), und nichts in den Daten unterscheidet einen Ausfall von
einer ruhigen Woche. Statt zu raten wird der Cursor beim Start einmalig
auf den Tag vor dem allerersten eingezogenen Asset zurückgesetzt, sodass
der Poller die komplette Spanne erneut abgeht.

Das ist bezahlbar, weil das erneute Einlesen nur den Abruf kostet: Dedup
über Asset-ID und SHA-256 verwirft alles bereits Verarbeitete, bevor ein
Job entsteht, und was MediaAssistant selbst zurückgeschrieben hat, filtert
die `deviceId`-Prüfung heraus. Assets, die älter als der erste Ingest
sind, bleiben unangetastet — dieselbe Regel wie bei der Erstaktivierung.

Verifiziert gegen eine Kopie der Live-DB (5431 Immich-Jobs):
  403 vom Server    -> RuntimeError statt leerer Liste
  Poll mit Fehler   -> Cursor unveraendert
  Cursor-Reparatur  -> 01.09. 10:48 UTC zurueck auf 04.04. 09:31 UTC
                       (aeltester Immich-Job: 05.04. 09:31)
  Zweiter Lauf      -> unveraendert

## v2.32.5 — 2026-09-01

### Fix: Immich-Jobs überleben einen Neustart, 52 verlorene Fehlerjobs zurückgeholt

Live-Befund aus der DB-Analyse: `MA-2026-70150` (`IMG_2473.JPG`) wurde
vom Immich-Poller angelegt, das Asset nach `/tmp/ma_immich_*/`
heruntergeladen — und 45 Sekunden später kam ein Redeploy. Der neue
Container hat ein leeres `/tmp`, der Resume-Block in `start_filewatcher`
setzte den Job auf `queued`, und die Pipeline scheiterte an IA-05 und
IA-08 mit `FileNotFoundError`.

**Die Rettungslogik gab es bereits, sie griff nur nicht.**
`_move_file_for_reprocess` lädt ein Asset aus Immich nach, wenn keine
lokale Datei mehr auffindbar ist — leitet die Asset-ID aber
ausschliesslich aus `target_path = immich:<id>` ab. Diese Referenz
schreibt erst IA-08 nach erfolgreichem Upload. Jobs, die vorher
scheitern, kennen ihr Asset nur über `immich_asset_id`, und genau dieses
Feld wurde ignoriert. Fuer Immich-Jobs ist es der einzige Griff, den es
gibt: ihre lokale Kopie liegt in einem Container-Temp-Verzeichnis, das
ein Redeploy wegwirft.

Die Asset-ID kommt jetzt aus beiden Quellen. Schlägt der Download
trotzdem fehl, greift dieselbe Aufräumlogik wie bisher — der Job landet
im selben Zustand, den Aufrufer vor dem Fallback gesehen haben.

**Die Folge war schlimmer als ein Fehlerjob.** Die Dedup des Pollers
zählt jeden Job mit gesetzter `immich_asset_id`, ohne den Status zu
prüfen. Ein solcher Fehlerjob schliesst sein Asset damit dauerhaft von
weiteren Polls aus — das Bild wird nie verarbeitet, ohne dass irgendwo
etwas fehlt.

**Einmalige Wiedervorlage der Altlasten.** Beim Start werden
Fehlerjobs mit `immich_asset_id` und "Datei nicht auffindbar" einmal
über `reset_job_for_retry` neu eingereiht. Das Flag wird nur gesetzt,
wenn der Lauf tatsächlich etwas gerettet hat: nichts gerettet heisst,
dass Immich nicht erreichbar war — also dieselbe Lage, die diese Jobs
erzeugt hat —, und der nächste Start versucht es erneut. Erfolgreiche
Jobs verlassen `error` und werden nicht noch einmal ausgewählt, ein
Wiederholungslauf macht also keine Arbeit doppelt.

Verifiziert gegen eine Kopie der Live-DB (65 982 Jobs, 81 Fehler):
  Start ohne erreichbares Immich -> 81 Fehler, Flag bleibt ungesetzt
  Start mit Immich               -> 29 Fehler, 52 eingereiht, Flag gesetzt
  Weiterer Start                 -> unveraendert

Von den verbleibenden 29 haben 27 nur noch einen Inbox-Pfad und sind
allein über die Datei auf der Disk zu retten; 2 sind gewöhnliche
Fehler (KI-Backend nicht erreichbar, Immich-Upload), die ein normaler
Retry erledigt.

## v2.32.4 — 2026-09-01

### UI/Fix: Verbindungstest ohne Umweg, gespeicherte Schlüssel sichtbar, fremde 403 nicht mehr Immich angelastet

**Der Verbindungstest läuft an Ort und Stelle.** Bisher war ein Test eine
Reise: Key oben eintragen, ganz nach unten scrollen zum Sammel-Speichern,
wieder hoch zum Testen-Knopf, Seitenneuladen, wieder hoch zum Banner, um
das Ergebnis zu lesen. Drei Sprünge für eine Ja/Nein-Auskunft.

Beide Testen-Knöpfe schicken jetzt den **ins Feld getippten** Schlüssel
mit und prüfen nur dann den gespeicherten, wenn das Feld leer ist —
Speichern vor dem Testen entfällt. Die Routen antworten mit JSON statt
mit einem Redirect, und das Ergebnis erscheint direkt neben dem Knopf,
grün oder rot. Kein Seitenneuladen, kein Scrollen, und der getippte Wert
bleibt stehen.

Damit sind `immich_test_ok`, `immich_test_failed`, `iu_test_ok` und
`iu_test_failed` überflüssig und aus beiden i18n-Dateien entfernt.

**Passwortfelder zeigen die Länge des gespeicherten Werts.** Bisher stand
in jedem Key-Feld derselbe feste Placeholder aus acht Punkten — egal ob
ein Schlüssel hinterlegt war oder nicht. Leer und gespeichert sahen
identisch aus, und wer ins Feld klickte, sah den Cursor links stehen und
schloss daraus, nichts sei gespeichert. Jetzt rendert der Placeholder
einen Punkt pro Zeichen des gespeicherten Werts; kein Wert, keine Punkte.

Bewusst weiterhin **Placeholder statt `value`**: Der Schlüssel verlässt
den Server nicht, und ein Speichern mit unberührtem Feld kann den
hinterlegten Wert nicht versehentlich durch Punkte ersetzen. Betroffen
sind alle vier Felder — globaler Immich-Key, Key je Immich-Benutzer,
sowie KI-Backend 1 und 2.

**403 von einem fremden Responder wird nicht mehr als fehlende
Berechtigung ausgegeben.** v2.32.3 hat jeden 403 als "API-Key ohne
Berechtigung «all»" beschriftet. Im Live-Fall kam der 403 aber gar nicht
von Immich, sondern als HTML-Fehlerseite von einem vorgelagerten
Reverse-Proxy, der die Quell-IP des MediaAssistant-Hosts blockte — die
Anfrage erreichte Immich nie. Die Meldung schickte den Benutzer damit
mehrfach auf die falsche Fährte, den API-Key zu wechseln.

Immich antwortet immer mit JSON. `check_connection` prüft deshalb den
Content-Type: kein JSON bedeutet, dass etwas davor geantwortet hat, und
der Status sagt dann nichts über den API-Key aus. Neuer Sentinel
`not_immich` → "Antwort kam nicht von Immich (Proxy oder Firewall)",
inklusive Status und `Server`-Header. `_server_message` liefert nur noch
JSON-Meldungen, statt rohes HTML in die Oberfläche zu kippen.

**Entschlüsselungsfehler zerlegen die Settings-Seite nicht mehr.** Für
die Längenanzeige müssen die Schlüssel entschlüsselt werden. Passt
`.secret_key` nicht zum gespeicherten Chiffrat, warf Fernet bisher bis
in den Request hinein. Solche Werte gelten jetzt als "nicht gespeichert"
— was sie praktisch auch sind.

Verifiziert gegen einen lokalen Fake-Immich über alle vier Fälle:
  HTML 403 -> "Antwort kam nicht von Immich (Proxy oder Firewall) — HTTP 403 (nginx)"
  JSON 403 -> "API-Key ohne Berechtigung «all» — Missing required permission: all"
  JSON 401 -> "Auth fehlgeschlagen — Invalid API key"
  JSON 200 -> "Verbunden"

## v2.32.3 — 2026-09-01

### UI/Fix: Immich-Verbindungstest sagt endlich, warum er scheitert

Live-Diagnose eines 403 gegen Immich 3.1.0 scheiterte daran, dass die
Oberfläche den Grund an drei Stellen verschluckt hat. Der Benutzer
klickte den Testen-Button acht Mal und bekam acht Mal "Verbindung
fehlgeschlagen" — dieselbe Meldung für 401, 403, DNS-Fehler und
Timeout. Der einzige Weg zur Ursache war das Container-Log.

Drei Änderungen:

**Immichs eigene Fehlermeldung wird durchgereicht.** `check_connection`
hängt bei 401/403 die `message` aus der Antwort an den Sentinel
(`permission_denied: Missing required permission: all`). Genau dieser
Text nennt die fehlende Berechtigung und war bisher der einzige Weg,
"falscher Key" von "Key ohne Berechtigung" zu unterscheiden.

**Testen-Button für den globalen API-Key.** Bisher hatten nur die
Einträge unter "Immich-Benutzer" einen Test — der globale Key, mit dem
der Poller und die halbe Pipeline laufen, war nur über das Dashboard
prüfbar. Neue Route `POST /settings/immich/test`.

**Fehlgeschlagene Tests zeigen ein Detail.** `iu_test_failed` hat
`detail` bisher weggeworfen. Beide Test-Routen übersetzen jetzt über
die gemeinsame Funktion `describe_connection_detail`, die auch das
Dashboard nutzt — statt die Sentinel→i18n-Zuordnung zu duplizieren.

Verifiziert gegen einen lokalen Fake-Immich für 403/401/200, jeweils
über alle drei Oberflächen (Dashboard, Global-Test, Benutzer-Test).
Bei 403 steht dort jetzt "API-Key ohne Berechtigung «all» — Missing
required permission: all" statt "HTTP 403" bzw. "Verbindung
fehlgeschlagen".

Hinweis zum Verhalten: Der Test prüft immer den **gespeicherten** Key,
nicht den ins Feld getippten. Erst speichern, dann testen.

## v2.32.2 — 2026-09-01

### Fix: Dashboard meldete Geocoding und Immich fälschlich/unklar als 403

Zwei unabhängige Ursachen, die im Log gleich aussahen ("beide 403").

**Geocoding — echter Bug im Healthcheck.** `_check_geocoding` baute
seinen eigenen `httpx.AsyncClient` ohne Header und lief damit mit dem
Default-User-Agent `python-httpx/x.y` gegen Nominatim. Nominatim
blockt Default-Library-UAs per Usage-Policy mit HTTP 403. Direkter
A/B-Test gegen `nominatim.openstreetmap.org/reverse`:
Default-UA → 403, `MediaAssistant/<version>` → 200. Der Healthcheck
schickt jetzt denselben `USER_AGENT` wie IA-03. Die Pipeline war nie
betroffen — sie hat den Header immer gesetzt. Deshalb zeigte das
Dashboard "Geocoding down", während Geotagging real funktionierte.

**Immich — kein Bug bei uns, aber unbrauchbare Fehlermeldung.**
Die produktive Immich-Instanz läuft inzwischen 3.1.0. Seit Immich
3.0 (PR immich-app/immich#20250) haben Routen ohne explizit gesetzte
Permission eine implizite `all`-Permission; ein API-Key ohne `all`
authentifiziert sich weiterhin sauber (kein 401), wird aber auf jeder
Route mit 403 abgewiesen. Verifiziert: ohne Key → 401, mit
Fantasie-Key → 401, mit dem konfigurierten Key → 403. Der Reverse
Proxy scheidet als Ursache aus (leitet 401 unverändert durch).

`check_connection` unterscheidet 403 jetzt von 401 und liefert
`permission_denied`; Dashboard und i18n zeigen "API-Key ohne
Berechtigung «all»" statt eines nackten "HTTP 403". Behebung
serverseitig: API-Key in Immich mit `all`-Permission neu anlegen und
in den Einstellungen hinterlegen.

## v2.31.4 — 2026-04-20

### Logging-Pflicht: Vor/Nach-Pattern für destruktive Aktionen

Konsequente Umsetzung des in `AGENTS.md:310` dokumentierten Logging-
Patterns für alle destruktiven Aktionen. 14 Stellen in 6 Dateien,
rein additiv, keine Verhaltensänderung. Drei separate Commits
(P0/P1/P2) für isolierte Revertierbarkeit.

**P0 — Zentrale Immich-API-Funktionen** (`backend/immich_client.py`)
- `delete_asset`: `log_info` vor/nach + Fehlerfall
- `archive_asset`: dito (deckt IA-08 + review.py ab)
- `lock_asset`: dito (deckt NSFW-Lock in IA-08)

Ein Log-Punkt pro Funktion deckt alle Call-Sites ab.

**P1 — Pipeline-Steps**
- `step_ia02_duplicates._handle_duplicate`: `safe_move` →
  duplicate-Ordner
- `step_ia07_exif_write._write_sidecar`: atomic `os.replace` für
  XMP-Sidecar
- `step_ia08_sort.execute`: `safe_remove` (overwrite), `safe_move`
  → library, `safe_move` sidecar → library

**P2 — Router + Reprocess**
- `pipeline/reprocess.py`: `os.rename` (Download), `safe_move` src
  → reprocess, `safe_move` sidecar → reprocess
- `routers/review.py::classify_file`: `safe_move` (manuelle Klassifikation)
- `routers/review.py::delete_file`: `safe_remove` (original/target + temp)
- `routers/review.py::classify_all`: `safe_move` (Batch-Klassifikation)

Bei Server-Crash zwischen den beiden Logs ist aus `system_logs`
ersichtlich welche Aktion gerade lief und ob sie noch als "OK"
oder "fehlgeschlagen" markiert wurde.

### Tests

- E2E-Suite zeigt environmental Flakyness (US-3 Immich HTTP 500
  nach mehreren Runs, US-14 Batch-Clean bei kumuliertem Test-State)
  — prä-existent, unabhängig von diesen Änderungen. Log-Additionen
  können Immich-seitige 500er nicht verursachen.

## v2.31.3 — 2026-04-20

### Robustheits-Fixes aus dem Logik-/Architektur-Review

Vier eng umrissene defensive Fixes, alle isoliert testbar — Pipeline-
Kernverhalten unverändert. 64/64 E2E-Tests grün.

**N-6: `_run_job` Exception-Fallback** (`backend/filewatcher.py`)

Pipeline-Crashes außerhalb von `run_pipeline`'s eigener Error-Handling-
Logik ließen den Job bis zur 15-Minuten-Stale-Recovery in `processing`
hängen — Worker-Slot war blockiert, keine Sichtbarkeit im Dashboard.
Neu: der äußere `try/except` in `_run_job` setzt bei unerwarteten
Exceptions `status=error` + `error_message` und loggt via
`log_error`. Traceback wird erfasst.

**N-7: Symlink-Schutz in `_scan_directory`** (`backend/filewatcher.py`)

Der Inbox-Scan folgte Symlinks standardmäßig — ein versehentlicher
Symlink-Loop in der Inbox hätte unendliche Rekursion verursacht.
Neu: `entry.is_symlink()` wird geskippt; `is_file` / `is_dir` /
`stat` laufen alle mit `follow_symlinks=False`.

**H-3: Immich-Poll Overlap-Buffer** (`backend/filewatcher.py`)

`immich.last_poll` wurde auf den aktuellen Zeitpunkt gesetzt — bei
Clock-Skew zwischen MediaAssistant und Immich konnten Assets im
Grenzbereich verloren gehen (genau einmal nie geholt). Neu: Cursor
wird mit 5-Minuten-Rückwärts-Buffer persistiert; die existierende
Deduplikation via `already_by_id` und `processed_hashes_by_user`
macht den Overlap sicher.

**H-8/H-9: `retry_count` Reset** (`backend/pipeline/__init__.py`)

Der Stale-/Resume-Retry-Counter wurde weder bei manuellem Retry
noch bei erfolgreichem Pipeline-Durchlauf zurückgesetzt. Konsequenz:
ein Job der einmal stale war, wurde bei der nächsten Glitche
vorzeitig als "Max retries exceeded" aufgegeben.
Neu: `reset_job_for_retry` setzt `retry_count = 0` (User-Retry heißt
"frisch starten"). Nach `done`/`duplicate`/`review`/`skipped` wird
der Counter ebenfalls auf 0 gesetzt.

### Nicht gefixt, geschlossen als invalid

**N-9 (Orphan-Status "dead")** war ein False-Positive des Reviews —
`status="orphan"` wird aktiv vom Admin-Endpoint `/api/jobs/cleanup-
orphans` gesetzt (`routers/api.py:138`). Kein Dead-Code.

### Tests

- `test_e2e_user_stories.py`: 64/64 PASS — keine Regression durch
  die Fixes.

### Doku

- `KNOWN_RISKS.md` neu: dokumentiert die verbleibenden Review-
  Findings (K-1..K-8, H-1..H-12, Architektur-Schulden A-1..A-10) als
  Orientierung für zukünftige Refactorings.

## v2.31.2 — 2026-04-16

### Fix: Folder-Tags wurden trotz deaktiviertem "Ordner-Tag"-Modul geschrieben

User-Report: trotz ausgeschaltetem `module.ordner_tags` landeten die
Inbox-Subfolder-Namen als EXIF-Keywords und Immich-Tags. Der Pfad
ging über die Duplikat-Detection + Keep-Flow:

1. Datei in z.B. `inbox/Ferien/foto.jpg` kommt rein
2. IA-02 erkennt Duplikat → `_extract_folder_tags()` läuft
   **ungated** → speichert `["Ferien"]` in `step_result['IA-02']`
3. User klickt "Keep This" → Pipeline reprocessed
4. IA-07 path-basierte Extraktion: korrekt gegated → kein Tag ✓
5. IA-07 IA-02-Cache-Read: **ungated** → liest "Ferien" als Keyword ✗
6. IA-08 schreibt Keywords als Immich-Tag

Drei symmetrische Gates eingebaut:

- `step_ia02_duplicates.py:_handle_duplicate`: `_extract_folder_tags()`
  läuft nur wenn `is_folder_tags_active(job)`
- `step_ia07_exif_write.py`: IA-02-Cache-Fallback wird nur gelesen
  wenn `folder_tags_active`
- `routers/duplicates.py:_resolve_duplicate_group`: donor_ft Merge
  und Album-Namen → best_folder_tags Vererbung beide gegated über
  `is_folder_tags_active(best)`

Album-Asset-Zuordnung in Immich (über `get_asset_albums`-Inheritance)
bleibt unabhängig erhalten — bestehende Album-Mitgliedschaften werden
nicht zerstört, nur nicht zusätzlich als EXIF-Keyword/Immich-Tag
dupliziert wenn Modul aus.

### Tests

- `test_no_file_loss.py` neuer Case **F1**: Modul AUS, Datei in
  subfolder, IA-02 detected duplicate (mit pre-existing folder_tags
  im donor's step_result), Keep This → Pipeline → KEIN folder-derived
  Tag in IA-07 keywords_written, KEIN folder-derived Tag in IA-08
  immich_tags_written, KEIN folder-derived Album angelegt.

## v2.31.1 — 2026-04-16

### Fix: Keep-Flow safe_replace auch bei pre-existing asset_id

Folge-Fix zu v2.31.0. Der `_force_reupload`-Sentinel wurde im Keep-
Flow nur gesetzt, wenn `best.immich_asset_id` frisch vom donor geerbt
wurde. Wenn `best.status="duplicate"` aber bereits eine eigene
`immich_asset_id` hatte (z.B. weil der Job vorher mal `done` war und
später durch ein neueres Bild auf `duplicate` zurück-flippte, oder
durch Poller-Registrierung), griff der Sentinel nicht und IA-08 hat
in sidecar mode + retry_count=0 nur API-Tags geschrieben — der
lokale Datei-Inhalt der "kept" Variante landete nie in Immich.
Gleiche Wurzel wie der v2.31.0-Bug, anderer Trigger.

`routers/duplicates.py`: `force_reupload_after_inherit = bool(
best.immich_asset_id)` setzt den Sentinel jetzt unabhängig davon, ob
die ID frisch oder pre-existing ist. safe_replace_asset's
short-circuit (`if old_id == new_id: return`) verhindert
unnötigen Mehraufwand wenn Immich den Upload als Duplikat erkennt
(byte-identischer Inhalt).

### Tests

- `test_no_file_loss.py` neuer Case **K2**: best=duplicate mit
  pre-existing immich_asset_id auf altem Inhalt + lokale Datei
  hat NEUEN Inhalt → Pipeline läuft → asset_id hat sich geändert
  (safe_replace lief), neues Asset matched lokale Datei-Bytes
  (size-check), altes Asset weg.

## v2.31.0 — 2026-04-16

### safe_move-Garantie für Immich (Datenverlust-Fix)

- **Neu: `safe_upload_asset` + `safe_replace_asset` in
  `immich_client.py`.** Beide Wrapper liefern für Immich-Operationen
  die gleiche Garantie wie `safe_move` lokal: eine bekannt-gute Kopie
  wird NIE gelöscht bevor eine neue Kopie verifiziert existiert.
  - `safe_upload_asset`: Upload + GET-Verify (size + base64-SHA1
    checksum gegen Immich's `checksum`-Feld) + 3 Retries mit Backoff
    (5/15/30s). Bei Verify-Fail: orphaner Upload wird gelöscht
    bevor retry — kein Duplikat-Leak in Immich.
  - `safe_replace_asset`: erst safe_upload, dann best-effort
    `copy_asset_metadata` (404 toleriert) + best-effort `delete`
    des alten Assets. **Kein Rollback** des verifizierten neuen
    Assets bei Fehler in Schritt 2/3 — das war der bisherige
    Datenverlust-Pfad.
- **`step_ia08_sort.py`:** beide Upload-Pfade nutzen jetzt die
  safe_*-Wrapper. Der gefährliche Rollback-Block im Replace-Pfad
  (löschte das gerade hochgeladene Asset wenn `copy_asset_metadata`
  mit "Not found" warf) ist entfernt.
- **`routers/duplicates.py` Keep-Flow:** wenn `best.status="duplicate"`
  und ohne eigene `immich_asset_id`, wird das donor-Immich-Asset
  NICHT mehr eager gelöscht. Stattdessen erbt best die donor-id
  und IA-08 macht `safe_replace_asset` (upload neu → copy meta →
  delete alt) atomar.
- **Bei terminalem Fehler** (3x Retry erschöpft) wirft IA-08
  `RuntimeError` → Pipeline markiert `status='error'` → `_move_to_error`
  verschiebt die Datei nach `/library/error/`. Die Datei ist
  garantiert auffindbar, das alte Immich-Asset bleibt als Backup.

### Live-Vorfall der gefixt wurde

**"Bild verloren bei Keep This"** (User-Report 2026-04-16): Original-
Asset war in Immich, neues Bild kam als Duplikat rein, User klickte
"Keep This". Resultat war: nichts in Immich, Retry half nicht.
Wurzel: routers/duplicates.py löschte donor-Asset eager, dann setzte
`best.immich_asset_id = donor_asset_id` (Zombie-Referenz). IA-08
ging in den Replace-Branch, `copy_asset_metadata` warf 404, der
Rollback-Block löschte das gerade hochgeladene neue Asset → Datei
nur noch in `/app/data/reprocess/`. Mit v2.31.0 bleiben Original-
Asset, neue Kopie und lokale Datei während des gesamten Flows
gleichzeitig verifiziert vorhanden, bis die safe_replace-Sequenz
abgeschlossen ist.

### Tests

- `test_no_file_loss.py` erweitert um U1/U2/R1/R2/K1:
  - U1: 3x Verify-Fail → RuntimeError + alle Orphans aufgeräumt
  - U2: Checksum-Mismatch beim 1. Versuch → 2. Versuch erfolgreich
  - R1: copy_metadata 404 → neue Kopie BLEIBT (kein Rollback)
  - R2: 3x Upload-Fail → RuntimeError, alter donor unangetastet
  - K1: Keep-This e2e — donor wird via safe_replace ersetzt, neue
    Kopie verifiziert in Immich, donor weg

## v2.30.4 — 2026-04-15

### UI-Fix: Duplikat-Review Sortierung + Badges

- **Datei im Target (Immich/Library) steht jetzt links.**
  Sortierung: done/review zuerst, dann nach Job-ID.
- **ORIGINAL Badge = Datei die im Target ist** (nicht mehr ältester Job).
- **"Not a duplicate" Button nur bei Duplikaten** (nicht bei der
  Datei die schon verarbeitet ist).

## v2.30.3 — 2026-04-15

### Entfernt

- **merge-metadata Endpunkt + Button entfernt.** Metadata-Merge
  passiert automatisch bei Keep/Batch-Clean. Separater Button war
  redundant. Entfernt: Endpunkt, JS-Funktionen, i18n-Strings,
  Template-Buttons (-244 Zeilen).
- **quality_swap Referenzen aus Doku bereinigt.**

## v2.30.2 — 2026-04-15

### Tests

- **E2E Duplikat-Tests erweitert (US-11 bis US-14):**
  US-11 pHash-Duplikat, US-12 Keep mit Folder-Tags Merge,
  US-13 Batch-Clean Alle, US-14 Batch-Clean Page.
  Total: 61 E2E-Tests. Alle Test-Suites: 284/285 PASS.
- **Test-Runner crasht nicht mehr bei einzelnem Test-Fehler.**

## v2.30.1 — 2026-04-15

### Bereinigung

- **Toter quality_swap Code aus Tests und Doku entfernt.**
  `test_quality_swap_duplicate` (test_duplicate_fix.py),
  `test_user_kept_flag_keep/not_duplicate`, `test_is_user_kept`,
  `test_quality_swap_protection` (test_v29_merge.py) entfernt.
  SHARED_FUNCTIONS.md, TESTPLAN.md, AGENTS.md aktualisiert.

## v2.30.0 — 2026-04-15

### Breaking Change

- **quality_swap komplett entfernt.** IA-02 erkennt Duplikate und
  verschiebt sie in den Duplikat-Ordner. Kein automatischer
  Rollentausch mehr. Der User entscheidet im Duplikat-Review
  (Keep / Batch-Clean) welche Datei behalten wird. Die Qualitäts-
  Bewertung bleibt im UI (Badge) und im Batch-Clean (automatische
  Auswahl der besten Datei).

  Entfernt: `_swap_duplicate()`, `_is_user_kept()`, alle quality_swap
  Aufrufe in IA-02. Entfernt 128 Zeilen fehleranfälligen Code der
  die Ursache war für: Orphan-Assets in Immich, Datenverlust bei
  Keep, Inbox-Dateien die nicht gelöscht wurden, Doppel-Scans im
  Filewatcher.

### Bugfixes (v2.29.8–v2.29.12)

- Fix: Datenverlust bei Duplikat-Auflösung (Shared-Asset-Guard)
- Fix: Poller lädt eigene MA-Uploads nicht mehr herunter (deviceId-Filter)
- Fix: Batch-Clean "database is locked" (Logs nach Commit)
- Fix: Batch-Clean Progressbar mit Background-Task + Auto-Detect
- Fix: Unified `_resolve_duplicate_group()` (keine duplizierte Logik)
- Fix: Vollständiges Logging bei Duplikat-Auflösung

### Tests

- E2E User-Story Release-Gate: 47/47 PASS
- `test_immich_dedup.py`: Shared-Asset, Asset-ID Transfer, Analysis-Kopie

## v2.29.12 — 2026-04-15

### Bugfix

- **Fix: Batch-Clean crashte mit "database is locked".**
  `log_info()` öffnete eine separate DB-Session während die
  Batch-Session einen Write-Lock hatte. Fix: Logs werden gesammelt
  und erst NACH session.commit() geschrieben.

- **Fix: Batch-Clean Progressbar überlebt Page-Reload.**
  Auto-Detect bei Seitenlade prüft ob ein Batch-Clean läuft.

- **uvicorn --reload im Dev-Container eingeschränkt** auf `.py`-Dateien
  (excludes `data/`, `__pycache__/`).

## v2.29.11 — 2026-04-15

### Feature: Batch-Clean Fortschrittsanzeige

- **Progressbar im UI:** Batch-Clean läuft als Background-Task mit
  Live-Fortschritt ("42/2598 Gruppen verarbeitet, 40 behalten,
  2 gelöscht, 0 Fehler"). Kein Browser-Timeout mehr.
- **Poll-Endpoint:** `/api/duplicates/batch-clean-status` liefert
  aktuellen Fortschritt (JSON).
- **Auto-Reload:** Seite wird nach Abschluss automatisch neu geladen.

## v2.29.10 — 2026-04-15

### Stabilität & Logging

- **Batch-Clean in 50er-Batches mit Zwischen-Commits.**
  Verhindert Session-Bloat, Immich-API-Timeouts und HTTP-Timeouts
  bei 2500+ Gruppen. Fehler pro Gruppe gefangen — ein Fehler bricht
  nicht die restlichen Gruppen ab.

- **Vollständiges Logging bei Duplikat-Auflösung.**
  Jede destruktive Aktion (Immich-Asset löschen, Datei löschen,
  Same-Asset-Guard) wird VOR und NACH der Aktion geloggt.
  Bei Server-Absturz ist ersichtlich was passiert ist.

- **AGENTS.md: Logging-Pflicht verankert.**
  Neue Sektion "Logging-Pflicht: Vor UND Nach jeder destruktiven
  Aktion" — gilt für alle zukünftigen Änderungen.

## v2.29.9 — 2026-04-15

### Kritischer Bugfix

- **Fix: quality_swap erzeugt Orphan-Assets in Immich.**
  Wenn ein besseres Duplikat gefunden wurde (pHash-Match, verschiedener
  SHA256), wurde das alte Immich-Asset stehengelassen und ein zweites
  hochgeladen. Resultat: zwei Assets für dasselbe Foto in Immich.
  Beim anschliessenden "Behalten" im Duplikat-Review wurden dann
  beide Assets gelöscht → Datenverlust.
  Fix: `_swap_duplicate` übergibt die `immich_asset_id` an den
  Gewinner-Job. IA-08 macht dann Upload→Copy→Delete (Replace) statt
  eines neuen Uploads. Nur noch ein Asset pro Foto in Immich.

## v2.29.8 — 2026-04-15

### Kritische Bugfixes

- **Fix: Datenverlust bei Duplikat-Auflösung mit Immich (Shared-Asset).**
  Wenn zwei Jobs dieselbe `immich_asset_id` referenzierten (Inbox-Job +
  Poller-Job), löschte `keep_file` das Immich-Asset des Donors — obwohl
  der behaltene Job dasselbe Asset referenzierte. Ergebnis: Datei aus
  Immich verschwunden. Betraf 4890 Asset-Gruppen im Live-System.
  Fix: Same-Asset-Guard prüft vor Löschung ob Donor und Kept dieselbe
  `immich_asset_id` haben.

- **Fix: Immich-Poller lädt eigene Uploads erneut herunter.**
  Der Poller erkannte Assets, die MediaAssistant selbst hochgeladen hatte,
  als "neue" Dateien (Race-Condition zwischen Pipeline-Commit und Poller-
  Snapshot). Fix: Assets mit `deviceId == "MediaAssistant"` werden vom
  Poller übersprungen.

### Refactoring

- **Unified `_resolve_duplicate_group()`**: Die duplizierte Logik aus
  `keep_file` (~300 Zeilen) und `batch_clean_quality` (~340 Zeilen)
  wurde in eine einzige shared Funktion konsolidiert. Behebt dabei
  5 weitere Inkonsistenzen:
  - `batch_clean_quality` löschte `file_hash`/`phash` der Donors nicht (→ falsche Matches)
  - `batch_clean_quality` speicherte `own_album` nicht
  - `keep_file` transferierte keine `immich_asset_id` bei Promote
  - `keep_file` kopierte keine Analysis-Steps (IA-03..06) → unnötige AI-Kosten
  - `keep_file` löschte Immich-Assets ohne Same-Asset-Guard

- **Toter Code entfernt:** `batch_clean` Endpunkt (nicht mehr im UI verlinkt).

### Tests

- Neues Test-Skript `test_immich_dedup.py` (18 Tests):
  D6/D7 Shared-Asset Keep/Batch-Clean, D9 Asset-ID Transfer,
  D11 Analysis-Kopie, IM-11/12 Poller deviceId-Filter.
  Alle gegen echte Dev-Immich-Instanz verifiziert.

## v2.29.7 — 2026-04-14

### Bugfixes

- **Fix: Duplikat-Loop bei Immich-Poller gestoppt (user_kept Flag).**
  Wenn ein Job via "Keep this" oder "Kein Duplikat" behalten wird,
  setzt `keep_file` jetzt `user_kept=True` in IA-02. Die quality_swap-
  Logik prüft dieses Flag — User-Entscheidung hat Vorrang.
- **Fix: Folder-Tags nur aus Pfad extrahieren wenn Feature aktiv war.**
  `_extract_folder_tags(donor)` prüft jetzt `donor.folder_tags` Boolean.
- **Fix: Immich System-Album "Zuletzt" bei Donor-Merge ignoriert.**
  `get_asset_albums()` filtert System-Alben automatisch heraus.

## v2.29.5 — 2026-04-14

### Feature: Vollständiger Daten-Merge bei Duplikat-Auflösung

Beim Auflösen einer Duplikatgruppe (Keep this / Batch-Clean) werden
jetzt **alle Informationen aller aufgelösten Assets** auf das Ziel
übertragen — egal ob Original oder Duplikat behalten wird:

- **Alben:** Donor-Alben aus Immich API, IA-08 oder folder_tags.
  Eigenes Album (`own_album`) + Donor-Alben (`donor_albums`) werden
  beide in IA-02 gespeichert und von IA-08 zugewiesen.
- **Tags/Keywords:** Album-Namen fliessen auch in Keywords, damit
  sie als Immich-Tags und File-Keywords geschrieben werden.
- **Description:** Übernommen wenn Ziel-File keine hat.
- **GPS/Datum:** Wie bisher gemergt.
- **Already-done Pfad:** Tags, Alben und Description werden direkt
  via Immich API angewendet (kein Pipeline-Re-run nötig).

### Technische Details

- `add_asset_to_albums()` in `immich_client.py` (neu)
- `donor_albums` + `own_album` in IA-02 step_result
- `_get_folder_album_names()` kombiniert eigenes + Donor-Alben
- Donor-Folder-Tags: Fallback-Kette IA-02 → Pfad → IA-08 → Immich API

## v2.29.3 — 2026-04-14

### Bugfix

- **Fix: Folder-Tag/Album bei "Keep this" nicht auf Immich angewendet.**
  Wenn das Original bereits "done" war, wurden die gemergten folder_tags
  vom Duplikat zwar in `step_result` gespeichert, aber nie tatsächlich
  als Immich-Album zugewiesen (Pipeline lief nicht nochmal).
  Jetzt werden neue Album-Tags direkt via API angewendet.
  Gleiches Fix auch für Batch-Clean-Quality.
- **Neue Funktion `add_asset_to_albums`** in `immich_client.py` —
  fügt ein bestehendes Asset einem oder mehreren Alben hinzu.

## v2.29.0 — 2026-04-13

### Feature: Folder-Tags → Immich Album + Tags

Dateien aus Inbox-Subfoldern (z.B. `/inbox/Ferien/Mallorca/`) werden
automatisch dem Immich-Album `Ferien Mallorca` zugeordnet. Die Ordner-
Bestandteile werden als Tags geschrieben (`Ferien`, `Mallorca`,
`Ferien Mallorca`).

**Funktioniert auch bei Duplikaten:** Folder-Tags werden in IA-02
gespeichert und überleben Move, Duplicate-Detection, Keep und
"Kein Duplikat". Bei "Behalten" werden folder_tags aller Members
gemerged. Auch in Batch-Clean.

**UI:** Neuer `📁 Album-Name` Badge in der Duplikat-Ansicht.
Zeigt auch Immich-Alben für bereits hochgeladene Assets an
(Fallback: IA-02 → IA-08 → Immich API).

### Bugfixes

- **Fix: "Keep this" löschte Immich-Asset bei identischen Dateien.**
  Donor-Assets werden jetzt mit `force=True` permanent gelöscht
  (nicht in den Papierkorb). Re-Upload bekommt kein "duplicate" mehr.
- **Fix: folder_tags gingen bei "Keep this" verloren.**
  `prepare_job_for_reprocess` löschte alle Steps inkl. IA-02.
  folder_tags werden jetzt vorher gesichert.
- **Fix: Pfad-Müll in Tags** (`app`, `..`, `data`, `reprocess`).
  `..`-Pfad-Filter in IA-02, IA-07 und IA-08.

### Refactoring: Code-Redundanzen eliminiert

Grosses Aufräumen — alle doppelt implementierten Funktionen in
shared Module konsolidiert:

- **`file_operations.py`** (NEU): `sha256`, `resolve_filename_conflict`,
  `safe_remove`, `safe_remove_with_log`, `get_duplicate_dir`,
  `resolve_filepath`, `sanitize_path_component`, `validate_target_path`,
  `parse_date`, `is_folder_tags_active`
- **`thumbnail_utils.py`** (NEU): `generate_thumbnail`, `heic_to_jpeg`,
  `video_to_jpeg`, `raw_to_jpeg`
- **`immich_client.py`**: Neue Helper `get_asset_albums`,
  `get_asset_original`. Alle raw httpx-Calls in Routers durch shared
  Helper ersetzt (inkl. `delete_asset` mit `force=True`).

**Ergebnis:** 0 Redundanzen, 0 raw `os.remove`, 0 raw Immich-Calls
in Routers/Pipeline. Alles über shared Helper.

### Dokumentation

- **`SHARED_FUNCTIONS.md`** (NEU): Kompletter Funktionskatalog aller
  200+ Funktionen mit Signaturen. Pflicht-Referenz vor jeder neuen
  Funktion.
- **`TESTRESULTS.md`**: Aktualisiert mit 6 Test-Suites, 255/256 grün.
- **`TESTPLAN.md`**: FTAG-01..33 (Folder-Tags Tests).

### Tests: 255/256 bestanden

| Suite | Ergebnis |
|---|---|
| test_duplicate_fix.py | 34/34 ✅ |
| test_ai_backends.py | 13/13 ✅ |
| test_testplan_final.py | 63/64 ✅ (1 BLOCK) |
| test_retry_file_lifecycle.py | 110/110 ✅ |
| test_ftag_immich.py (E2E Immich) | 20/20 ✅ |
| test_keep_flow.py | 15/15 ✅ |

## v2.28.51 — 2026-04-09

### Fix: Pagination fuer grosse Duplikat-Mengen (5000+)

Seitenzahlen werden im Backend berechnet (nicht im Template-Loop).
Bei 250 Seiten zeigt die Pagination: [1] [2] ... [123] [124] [125] ... [250]
statt 250 Buttons zu rendern.

## v2.28.50 — 2026-04-09

### Fix: Original-Badge + Stern bei getauschten Duplikaten (#46)

`is_original` wurde aus `step_result['IA-02']['status']` abgeleitet,
nicht aus dem echten Job-Status. Nach einem Quality-Swap hatten beide
Members `step_result.IA-02.status = 'duplicate'` → weder Original-
noch Stern-Badge wurde angezeigt.

**Fix:** `is_original` basiert jetzt auf `job.status != 'duplicate'`
(dem echten DB-Status). Stern-Badge wird auch beim Original angezeigt
(nicht nur bei Duplikaten) — der User soll immer sehen, welches die
beste Qualitaet hat.

## v2.28.49 — 2026-04-09

### UI: Drei Batch-Buttons + seitenweise Bereinigung (#46)

Drei Aktions-Buttons auf der Duplikat-Review-Seite:

1. **Re-Evaluate Qualitaet** — informativ: zaehlt wieviele Gruppen
   ein besseres Duplikat haben (loggt ins System-Log, aendert nichts)
2. **Batch-Clean (diese Seite)** — bereinigt nur die exakten Duplikate
   auf der aktuellen Seite (qualitaetsbasiert)
3. **Batch-Clean Alle** — bereinigt alle exakten Duplikate auf einmal

Alle Buttons sind zweisprachig (de/en) via i18n.

## v2.28.48 — 2026-04-09

### Duplikat-Review: Qualitaets-Badge, Pagination, Medientyp-Filter (#46)

Vier Aenderungen an der Duplikat-Erkennung und -Anzeige:

1. **Qualitaets-Badge im Review-UI:** Das qualitativ beste Mitglied
   einer Duplikat-Gruppe bekommt ein ⭐-Badge ("Beste Qualitaet").
   Das Original-Badge bleibt auf dem zuerst verarbeiteten Bild —
   es werden keine Rollen getauscht.

2. **Batch-Clean ist qualitaetsbasiert:** Der neue Endpoint
   `POST /api/duplicates/batch-clean-quality` behaelt bei jeder
   exakten Duplikat-Gruppe die Datei mit dem besten Quality-Score
   (Format > Pixel > Groesse > Metadaten), unabhaengig davon welche
   als "Original" markiert ist.

3. **Pagination statt Lazy-Loading:** "Weitere Gruppen laden"-Button
   (der nicht funktionierte) durch echte Seitenzahlen ersetzt — gleiche
   Darstellung wie im Job-Log, mit Seitennummern unten.

4. **pHash: Bilder nicht mit Videos vergleichen:** Ein Video-Frame-
   Thumbnail kann zufaellig einen aehnlichen pHash haben wie ein Foto.
   IA-02 vergleicht jetzt nur innerhalb derselben Medientyp-Gruppe
   (Bilder vs. Bilder, Videos vs. Videos).

Tests: 34/34 PASS.

Refs #46

## v2.28.47 — 2026-04-09

### Feature: Batch Re-Evaluate Qualitaet fuer bestehende Duplikate (#46)

Neuer Button "Re-Evaluate Qualitaet" auf der Duplikat-Review-Seite.
Prueft alle bestehenden Duplikat-Paare und tauscht die Rollen, wenn
das Duplikat bessere Qualitaet hat als das aktuelle Original. Nutzt
denselben `_quality_score()` wie IA-02 (Format > Pixel > Groesse >
Metadaten).

Damit koennen Duplikate, die VOR v2.28.44 erkannt wurden (ohne
Qualitaets-Swap), nachtraeglich korrigiert werden. Nach dem
Re-Evaluate zeigt ein anschliessendes Batch-Clean die richtige
(qualitativ bessere) Datei als Original.

Neuer Endpoint: `POST /api/duplicates/re-evaluate-quality`

Dry-Run auf Dev: 55 von 110 Duplikaten wuerden getauscht.

Refs #46

## v2.28.46 — 2026-04-09

### Feature: CSV-Retry Input (#42)

Neuer generischer Bulk-Retry-Mechanismus: CSV-Dateien mit einer
`filename`-Spalte koennen in `/app/data/csv-retry/` abgelegt werden.
Der Filewatcher erkennt sie automatisch und setzt alle passenden Jobs
auf `queued`, sodass der Pipeline-Worker sie erneut verarbeitet.

Mehrere Jobs mit identischem Dateinamen werden alle retried.
Verarbeitete CSVs werden nach `csv-retry/done/` verschoben.

Primaer fuer das Ghost-Tag-Cleanup (#42) gedacht — das externe
Detection-Tool (`ma-ghost-tag-detect`) generiert die CSV —, aber
multifunktional einsetzbar fuer jeden Bulk-Retry-Use-Case.

End-to-End getestet auf Dev: CSV → Filewatcher → reset_job_for_retry
→ Pipeline re-run → CSV nach done/ verschoben.

Refs #42

## v2.28.45 — 2026-04-09

### Feature: Folder-Tags bei Duplikaten erhalten (#46)

Wenn eine Datei aus einem Inbox-Ordner mit `folder_tags=True` importiert
und als Duplikat erkannt wird, gingen die Folder-Tags bisher verloren
(Pipeline stoppt nach IA-02, IA-07/IA-08 laufen nie). Das bestehende
Asset in Immich blieb ohne Album-Zuordnung, obwohl der Ordnername
relevante Informationen enthielt (z.B. "Ferien2024/Spanien").

**Fix:** `_handle_duplicate()` in IA-02 extrahiert jetzt die Folder-Tags
**vor** dem File-Move und speichert sie in `step_result['IA-02']['folder_tags']`.
IA-07 liest diese gespeicherten Tags und fuegt sie zu den Keywords hinzu,
wenn der Duplikat-Job spaeter ueber die Review-UI als Original behalten
und re-processed wird.

## v2.28.44 — 2026-04-09

### Feature: Qualitaetsbasierte Duplikat-Erkennung (#46)

IA-02 bevorzugt bei Duplikaten jetzt die Datei mit der besten Qualitaet
als Original. Wenn ein Duplikat erkannt wird (SHA256-exakt oder pHash-
aehnlich) und die **neue** Datei bessere Qualitaet hat als die
existierende, werden die Rollen getauscht: die existierende wird zum
Duplikat degradiert, die neue laeuft weiter als Original.

Qualitaets-Score (absteigend nach Prioritaet):
1. **Format**: RAW (5) > HEIC (4) > TIFF (3) > JPEG (2) > PNG/WebP (1)
2. **Aufloesung**: width x height (mehr Pixel = besser)
3. **Dateigroesse**: groesser = weniger komprimiert
4. **Metadaten-Reichtum**: EXIF, GPS, Datum, Kamera, Software
   (Tiebreaker bei sonst gleicher Qualitaet)

Die degradierte Datei wird in `/library/error/duplicates/` verschoben
und referenziert den neuen Original-Job in ihrem `step_result['IA-02']`.

Bei Immich-Assets bleibt die Referenz (`immich:<asset_id>`) erhalten;
der Status wird auf `duplicate` gesetzt.

Tests: 34/34 Duplikat-Tests PASS (inkl. Test 10: Quality-Swap).

Refs #46

## v2.28.43 — 2026-04-09

### Fix: Zirkulaere Duplikat-Erkennung bei Retry

Wenn ein Job retried wurde, konnte IA-02 ihn als Duplikat seines
**eigenen** Duplikats markieren. Szenario:

1. Job A verarbeitet `IMG.HEIC` aus der Inbox → Upload nach Immich → done
2. Immich-Poller findet dasselbe Asset → Job B → IA-02 erkennt korrekt:
   "B ist Duplikat von A" → B landet in `/library/error/duplicates/`
3. User retried Job A → Nuclear Retry droppt alle Steps → IA-02 laeuft
   neu → findet Job B (Status `duplicate`, aber Datei existiert unter
   `/library/error/duplicates/`) → markiert A als Duplikat von B

**Problem:** IA-02 hat Jobs mit `status='duplicate'` als gueltige
"Originale" akzeptiert. Ein Duplikat ist per Definition selbst eine
Kopie und darf nie als Referenz fuer eine Duplikat-Erkennung dienen.

**Fix:** `duplicate` aus dem Status-Filter in allen 4 IA-02-Suchqueries
entfernt (SHA256-exakt, RAW+JPG-Paar, pHash exact, pHash near).
Nur `done`, `review`, `processing` und `error` Jobs werden als
potentielle Originale betrachtet.

Live-Vorfall: MA-2026-28103 (IMG_2499.HEIC) — nach Retry als Duplikat
von MA-2026-48417 markiert, obwohl 48417 selbst das Duplikat war.

## v2.28.42 — 2026-04-09

### Fix: Retry im Sidecar-Mode liefert frische XMP nach Immich

Beim Retry eines bereits in Immich vorhandenen Assets hat IA-08 im
Sidecar-Mode bisher den Re-Upload uebersprungen (`step_ia08_sort.py:529`),
weil die Annahme war: "Originaldatei unveraendert, nur API-Tags
aktualisieren." Die API-Tags wurden zwar korrekt gesetzt, aber die
`.xmp`-Sidecar-Datei im Immich-Storage blieb die alte/veraltete Version.

Da MediaAssistant keinen direkten Dateizugriff auf den Immich-Storage
hat und Immichs eigener SidecarWrite-Mechanismus `dc:subject` (Keywords)
nicht zurueckschreibt (nur `digiKam:TagsList`, getestet auf Immich v2.6.3),
gibt es keinen anderen Weg die frische Sidecar nach Immich zu bringen
als ein vollstaendiger Re-Upload.

**Loesung:** Bei einem Retry (`retry_count > 0`) macht IA-08 jetzt auch
im Sidecar-Mode den Upload+Copy+Delete-Workflow — identisch zum
Direct-Mode, aber mit `sidecar_path` im `upload_asset()`-Aufruf:

1. `upload_asset(original_path, sidecar_path=sidecar_path)` → neues
   Asset mit frischer Sidecar
2. `copy_asset_metadata(old, new)` → Albums, Favorites, Faces, Stacks
3. `delete_asset(old)` → altes Asset entfernen

**Konsequenz:** Die Asset-ID aendert sich beim Retry. Shared Links auf
das alte Asset brechen. Fuer einen Retry-Vorgang (Ausnahmefall, nicht
Massenoperation) ist das akzeptabel.

**Erste Verarbeitung** (kein Retry) bleibt unveraendert: Sidecar-Mode
taggt nur via API, kein Re-Upload.

Refs #44

## v2.28.41 — 2026-04-08

### Cleanup-Tool: praezise Container-Brand-Erkennung

`cleanup_broken_sidecars.py` hat den ISO-BMFF-Detection-Pfad
(`head[4:8] == b"ftyp"`) bisher pauschal als "HEIF container"
gemeldet, obwohl genau dieselben Bytes auch fuer MOV, MP4, AVIF
und Co. verwendet werden — der v2.28.13-Bug hat schliesslich auch
HEIC-/MOV-/MP4-Sources zu binaeren `.xmp`-Klonen gemacht.

Der Reason-String unterscheidet die Familien jetzt anhand des
Brand-Codes (Bytes 8..11):

- `heic`/`heix`/`heim`/`heis`/`hevc`/`hevx` → `HEIC binary`
- `mif1`/`msf1` → `HEIF binary`
- `qt  ` → `MOV (QuickTime) binary`
- `mp41`/`mp42`/`mp4 `/`isom`/`iso2`/`iso4`/`iso5`/`dash`/`M4V*`/`f4v ` → `MP4 binary`
- `avif`/`avis` → `AVIF binary`
- alles andere → `ISO-BMFF binary`

**Reine Kosmetik im Reporting** — die Detection-Entscheidung
(`return True` fuer alle ISO-BMFF-Brands) bleibt 1:1 identisch,
keine echten XMP-Dateien werden faelschlich getroffen. Verifiziert
mit 10 Test-Payloads (JPEG, alle ISO-BMFF-Brands, echte XMPs).

## v2.28.40 — 2026-04-08

### Fix: XMP-Sidecars waren seit v2.28.13 binäre JPEG/HEIC-Klone statt Text-XML

User: "@…01bb4f56-…jpg.xmp sind die daten so in ordnung?". Nach
Inspektion: nein — die Datei war 250 KB groß und begann mit
`\xff\xd8\xff\xe0` (JPEG SOI). Eine echte XMP-Sidecar ist Text-XML
(`<?xpacket … <x:xmpmeta …`) und ~2 KB groß.

**Root cause:** v2.28.13 (`19a5f8d`) führte das atomic-write-Pattern
für Sidecars ein:

```python
tmp_sidecar = f"{sidecar_path}.{job.debug_key}.tmp"  # FALSCH
exiftool -o {tmp_sidecar} … {original}
os.replace(tmp_sidecar, sidecar_path)
```

ExifTool entscheidet anhand der **Endung** des `-o`-Targets, was es
schreibt. `.xmp` → Text-XML-Sidecar. **Alles andere** (`.tmp`,
`.tmp.something`, …) → "kopiere die Source-Datei und betten XMP
ein", d.h. ein vollständiger JPEG/HEIC-Klon mit XMP-Block landet
unter dem Tempfile-Namen — wird dann atomic auf `foo.jpg.xmp`
verschoben. So entstanden 27 Monate lang riesige Binärdateien
mit `.xmp`-Endung statt echter Sidecars.

**Fix in `step_ia07_exif_write.py:228`:**

```python
# IMPORTANT: temp file MUST end in `.xmp`
tmp_sidecar = f"{job.original_path}.{job.debug_key}.tmp.xmp"
```

Plus ausführlicher Kommentar warum die Endung kritisch ist.

### Fix: Immich Tag-Asset Race — zweiter PUT verschwindet ~1s später

Beim Stuck-State-Test (`STUCK_STALE_GEO`) blieb der Tag hartnäckig
am Asset, obwohl `untag_asset()` "untagged" zurückgab. Isolierter
Test mit zwei rapid `PUT /api/tags/{id}/assets`-Calls hat die
Ursache identifiziert: Immich verarbeitet die Tag-Association
asynchron und der zweite PUT "isst" den ersten, wenn beide innerhalb
weniger Millisekunden eintreffen.

**Fix in `step_ia08_sort.py:_tag_immich_asset()`:**

1. `IMMICH_TAG_WRITE_DELAY_S = 0.1` Sekunden Pause zwischen
   sequentiellen Tag-Operationen.
2. **Verify-Retry:** nach allen PUTs/DELETEs wird das Asset noch
   einmal via `GET /api/assets/{id}` gelesen. Tags die "gegessen"
   wurden landen erneut im PUT, stale Tags die wieder aufgetaucht
   sind landen erneut im DELETE.

### Tooling: `cleanup_broken_sidecars.py`

Neues Standalone-Cleanup-Script (`backend/cleanup_broken_sidecars.py`)
um die durch den v2.28.13-Bug erzeugten korrupten `.xmp`-Dateien
aufzuspüren und zu löschen. Erkennungs-Heuristik: liest die ersten
32 Bytes jeder `.xmp`-Datei. Echte XMP beginnt mit `<?xpacket`,
`<x:xmpmeta`, `<?xml` oder `<rdf:`. JPEG (`\xff\xd8\xff`), HEIF
(`ftyp` an Offset 4), PNG und andere Binär-Formate werden als
"broken" markiert.

**Usage:**

```bash
# Dry-run (nur reporten)
docker exec mediaassistant-dev python /app/cleanup_broken_sidecars.py /library

# Wirklich löschen
docker exec mediaassistant-dev python /app/cleanup_broken_sidecars.py --delete /library
```

Nach dem Löschen die betroffenen Jobs retryen — IA-07 schreibt
dann eine korrekte Text-XMP.

### Test-Coverage

`test_retry_file_lifecycle.py` hat einen neuen Regression-Guard:
nach jedem Sidecar-Write wird verifiziert, dass die ersten Bytes
XML-Marker enthalten und die Datei <50 KB ist. So bleibt der
v2.28.13-Bug künftig unmöglich.

110/110 Lifecycle-Tests grün, 26/26 Duplicate-Tests grün.

## v2.28.39 — 2026-04-08

### Fix: Retry entfernt jetzt die alten Tags aus Immich bevor neue geschrieben werden

User: "das retry funktioniert jetzt aber es müssen zuerst noch die
alten tags entfernt werden". Stimmt — die `_tag_immich_asset()`
Funktion fügte bisher nur neue Tags **hinzu**, entfernte aber keine
stale Tags, die im vorherigen Lauf geschrieben wurden. Nach einem
Retry landeten die neuen Tags zusätzlich auf dem Asset, die alten
(z.B. `'unknown'` von einem Pre-Classification-Stall) blieben
kleben.

**Fix in drei Teilen:**

1. **`immich_client.untag_asset()`** — neuer Helper der via
   `DELETE /api/tags/{tag_id}/assets` die Tag-Asset-Beziehung
   entfernt. Nicht-existente Tags gelten als No-op.

2. **`pipeline/__init__.py:reset_job_for_retry()`** — vor dem
   Nuclear-Drop des step_result wird die bisherige
   `IA-08.immich_tags_written`-Liste aufgehoben und per
   `inject_steps={"_retry_previous_immich_tags": [...]}` in den
   frisch gestarteten Pipeline-Run mitgegeben. Der führende
   Underscore sorgt dafür dass der Pipeline-Main-Loop
   (`if step_code in existing_results: continue`) die Sentinel-
   Liste ignoriert — nur IA-08 liest sie explizit aus.

3. **`pipeline/step_ia08_sort.py`** — `_tag_immich_asset()` bekommt
   einen neuen `previous_tags`-Parameter und gibt jetzt ein
   3-Tupel zurück: `(tags_written, tags_failed, tags_removed)`.
   Nach dem normalen Tagging-Loop wird jeder Tag, der in
   `previous_tags` war aber NICHT im neuen `tag_keywords`-Set,
   via `untag_asset()` entfernt. **Wichtig:** nur Tags aus der
   previous-Liste werden angefasst — Tags die der User manuell in
   der Immich-UI hinzugefügt hat bleiben unangetastet.

   Beide Aufrufer in `step_ia08_sort.py:execute()` (webhook-Branch
   + first-upload-Branch) übergeben die Sentinel weiter und
   schreiben das Resultat in `IA-08.immich_tags_removed`. Der
   Sentinel wird am Ende aus dem step_result entfernt, damit er
   beim nächsten Lauf nicht als "from previous retry" wieder
   auftaucht.

**Test-Coverage:** `_run_stuck_state_retry_test` (existierend)
wurde erweitert. Vor dem Retry werden die stale Tags jetzt nicht
nur in der DB-step_result eingetragen, sondern **wirklich via
API** auf den Immich-Asset geschrieben. Die bestehenden
Immich-API-Asserts prüfen danach dass sie echt aus Immich
entfernt wurden — nicht nur aus der DB-Sicht.

Pre-Retry-Asserts (neu):
- "pre-retry, stale 'unknown' is really on the Immich asset" ✓
- "pre-retry, stale 'STUCK_STALE_GEO' is really on the Immich asset" ✓

Post-Retry-Asserts (bestehend, jetzt aussagekräftig):
- "Immich-API confirms 'unknown' is gone" ✓
- "Immich-API confirms 'STUCK_STALE_GEO' is gone" ✓

108/108 grün (`test_retry_file_lifecycle.py`), 26/26
(`test_duplicate_fix.py`).

**Was du jetzt tun solltest:** nach `docker compose pull` und
Restart (v2.28.39) einmal auf deine problematischen Jobs (MA-2026-
28111, -28115, -28121, ...) "Erneut verarbeiten" klicken. Diesmal:
- v2.28.37 Nuclear-Retry droppt IA-01..IA-11 und läuft alle Steps frisch
- v2.28.39 vergleicht die neuen Tags mit den alten und **entfernt** die stale
- In Immich bleiben nur die echten, neuen Tags über

## v2.28.38 — 2026-04-08

### Performance: `_tag_immich_asset` Wait-Loop komplett entfernt

User-Frage: "wenn man Tags direkt via API schreibt, braucht man den
Wait überhaupt?" Richtig — die Wait-Schleife war von Anfang an eine
Mikro-Optimierung: sie wartete darauf dass Immich die Tags aus der
XMP-Sidecar selbst extrahiert, um doppelte API-Calls zu vermeiden.

Die Rechnung war nie zugunsten der Optimierung:
- Gesparte API-Calls: ~10 pro Job × ~50ms = **~0.5s**
- Kosten im Worst-Case: **bis zu 120s pro Job** (Wait-Timeout wenn
  Immich die Tags nicht parst)

Zusätzlich ist die Immich Tag-API `POST /api/tags` auf Tag-Namen
**idempotent** — duplicate POSTs werden mit 400/409 abgewiesen und
vom bestehenden `tag_asset()`-Code abgefangen. Doppelte Calls sind
also harmlos, nicht einmal warnings-würdig.

**Fix:** `_wait_for_immich_tags()` ist weg. `_tag_immich_asset()`
macht jetzt:
1. Einen einzigen GET `get_asset_info()` (nur für Dedup-Reporting —
   unterscheiden zwischen "schon da" und "neu geschrieben")
2. Für jeden fehlenden Tag direkt POST via API

Kein Poll, kein Sleep, kein Timeout. IA-08 upload-to-tagged ist
jetzt von der Anzahl API-Calls bounded statt von einem Wait-Timer.

**Messung** (gegen echtes Dev-Immich, voller Test-Lauf):

| Version | Total | Avg pro Immich-Job |
|---|---|---|
| v2.28.32 (vor perf-work) | 401s | ~130s (R5/R6) |
| v2.28.36 (max_wait 120s → 15s) | 230s | ~22s (R5/R6) |
| **v2.28.38 (Wait raus)** | **180s** | **~8s (R5/R6)** |

Gesamt-Speedup v2.28.32 → v2.28.38: **55% schneller pro Job, 2.2×
höherer Durchsatz**. Live sollte der User von ~2-3 Files/Min (in
der Durchsatz-Regression ab 2026-04-08 ~16:00) zurück auf **6+
Files/Min** kommen.

**Test:** 106/106 grün (`test_retry_file_lifecycle.py`), 26/26
(`test_duplicate_fix.py`).

**Offene Architektur-Frage für v2.28.39+:** im Modus
`use_immich=True` könnte IA-07's lokale Sidecar-Erzeugung komplett
entfallen und alle Tags nur via Immich-API geschrieben werden.
Würde IA-07 vollständig skippen, pro Job nochmal ~10s sparen
(kein ExifTool-Call). Nachteil: Tags nur noch in Immichs DB, nicht
in einer lokalen .xmp. Bruch des v2.18.0-Versprechens "Sidecar-
Mode = file-hash preserving mit lokaler Tag-Preservation".
Zurückhalten bis User-Entscheidung.

## v2.28.37 — 2026-04-08

### Fix: Nuclear retry — drop ALL step results, period (15 stuck Live-Jobs)

User-Aussage: "es kann doch nicht so schwer sein, beim retry einfach
alle alten daten zu verwerfen und das einfach neu abzuarbeiten".
Hat komplett recht. Meine v2.28.33-36 cascade-Logik war zu schlau
und scheiterte an einem Live-Zustand mit 15 betroffenen Jobs:

- `status='done'`
- `error_message=None`  ← gecleart durch einen früheren partiellen Retry
- `step_result.IA-05` = success **ohne** status field (frische Klassifikation)
- `step_result.IA-07/IA-08` = stale, mit `'unknown'` aus der Pre-Fix-Zeit

In dem Zustand griff KEIN Cascade:
- by-status (v2.28.33): IA-05 hat keinen warning-Status
- by-error_message (v2.28.35): error_message ist None
- Selbst wenn der User auf "Erneut verarbeiten" klickte, refused
  das Retry-Endpoint die Annahme, weil `is_warning` nur für
  `error_message LIKE "Warnungen in:%"` matched. Auf der Detail-
  Page war der Button gar nicht sichtbar wenn `error_message=None`.
- Die Jobs hingen für immer fest. Nichts konnte sie reparieren.

**Drei zusammenhängende Fixes:**

1. **Nuclear drop in `pipeline/__init__.py:reset_job_for_retry()`**:
   `drop_step_codes = {IA-01, IA-02, ..., IA-11}`. Komplett alles.
   Keine Cleverness, keine Cascade-Versuche, keine Optimierungen.
   IA-01 (EXIF) ist deterministisch und schnell — kein Verlust.

2. **Atomic-Claim erweitert** in `reset_job_for_retry()`: akzeptiert
   jetzt jeden terminal-Status (`error`, `done`, `review`,
   `duplicate`, `skipped`, `orphan`). Nur `queued`/`processing`
   werden abgelehnt (Race-Schutz).

3. **Retry-Endpoint + Detail-Page-Button** in `routers/api.py` und
   `templates/log_detail.html`: der "Erneut verarbeiten"-Button
   ist jetzt für jeden non-running Job sichtbar und das Endpoint
   akzeptiert ihn. Damit können die 15 stuck-Live-Jobs gefixt
   werden ohne SQL-Migration — User klickt einmal auf jeden,
   fertig.

**Test-Coverage:** neuer Test `_run_stuck_state_retry_test`
reproduziert MA-2026-28115/28121 exakt:
- Job mit `status='done'`, `error_message=None`
- IA-05 success-without-status, IA-07/IA-08 mit stale `'unknown'`
- Trigger Retry → muss akzeptiert werden, IA-07/IA-08 müssen
  fresh sein, Immich-API-Verifikation der echten Tags

Pre-v2.28.37 wäre der Test rot (reset_job_for_retry refused).
Post-Fix: **106/106 grün** (`test_retry_file_lifecycle.py`),
26/26 (`test_duplicate_fix.py`).

**Was du jetzt tun solltest:**
1. `docker compose pull && docker compose up -d` auf live (v2.28.37)
2. Auf jede der 15 stuck-Jobs (MA-2026-28111, -28115, -28121, ...)
   "Erneut verarbeiten" klicken — diesmal wird ALLES neu verarbeitet
3. Neue Tags landen sauber in Immich

Falls du eine Liste der betroffenen Jobs willst, kann ich die aus
der Live-DB extrahieren — alle Jobs mit `IA-05.type != 'unknown'`
aber `'unknown' in IA-07.keywords_written`. Das ist die exakte
Smoking-Gun-Signatur.

## v2.28.36 — 2026-04-08

### Performance: `_wait_for_immich_tags` max_wait von 120s → 15s + konfigurierbar

User-Beobachtung in den Test-Läufen: trotz v2.28.34 (Skip-Wait wenn
IA-07 nichts schreibt) brauchten R5/R6-Tests immer noch **128-129
Sekunden pro Job** — exakt der `max_wait=120s`-Timeout aus
`_wait_for_immich_tags`.

**Ursache:** mein v2.28.34 Skip-Wait greift nur wenn
`keywords_written=[]`. Aber sobald IA-07 EGAL WAS schreibt — auch
ein einzelnes Wort wie "unknown" — läuft der Wait. Wenn Immich
diese Keywords aus irgendeinem Grund nicht extracten kann
(falsches XMP-Format, langsame Worker-Queue, große Datei,
unsupported Codec), läuft der Poll bis zum vollen Timeout. Im
Live-System passiert das genauso wie im Test, nur dass der User
es im einzelnen Job-Background nicht merkt.

**Fix:** `max_wait` Default von 120s auf **15s** reduziert. Plus
**konfigurierbar** via Config-Setting `immich.tag_wait_max_seconds`:

- `15` (Default): poll 5× im 3s-Intervall
- `0`: kompletter Skip — direkt zum API-Tagging
- größere Werte: für extrem langsame Setups (Synology mit ML-
  Worker-Queue), via Settings-UI oder DB änderbar

Begründung für 15s als Default: der Original-Commit-Kommentar
behauptete "30-90s, especially for PNG files" auf Synology — aber
in der Praxis (gemessen auf dev mit echtem Immich) extrahiert
Immich entweder innerhalb der ersten 3-6s oder gar nicht. Wenn es
nach 15s noch nichts hat, ist die Wahrscheinlichkeit dass es noch
passiert minimal — und der Fallback auf API-Tagging übernimmt es
sauber, weil die Immich-Tag-API auf Tag-Namen-Ebene idempotent ist
(duplicate POST → 400/409, vom Code abgefangen).

**Messung im Test-Lauf:**

| | Vor v2.28.36 | Nach v2.28.36 | Speedup |
|---|---|---|---|
| R5 (Immich+direct error retry) | 128s | 22s | 6× |
| R6 (Immich+sidecar error retry) | 129s | 22s | 6× |
| **Total `test_retry_file_lifecycle.py`** | **401s** | **230s** | **43%** |

99/99 grün, 26/26 grün im Regression-Suite.

## v2.28.35 — 2026-04-08

### Fix: Cascade-Drop griff nicht wenn IA-05 keinen `status: warning` mehr hatte (Live-Vorfall MA-2026-28121)

User-Bericht nach v2.28.34: Retry für MA-2026-28121 lief durch,
Detail-Page zeigte korrekt das frische KI-Resultat
(`type: 'Persönliches Foto'`, Tags Metallteil/Maschinenteil/...),
**aber IA-07.keywords_written und IA-08.immich_tags_written hatten
weiterhin die alten `["unknown", "Schweiz", "Aargau", "Lupfig"]`
drinstehen.** In Immich landeten also die alten stale Tags, nicht
die neue KI-Analyse.

**Ursache:** v2.28.33 cascade-droppt nur Steps deren `status` in
`{"error", "warning"}` ist. Aber ein erfolgreicher IA-05-Lauf
returnt ein dict OHNE `status` field — `IA-05.status` ist nur
gesetzt, wenn der Pipeline-Error-Handler den Step nach einer
Exception markiert hat.

Im Live-Fall MA-2026-28121: Vorgänger-Retries (vor v2.28.33) liefen
IA-05 frisch durch und überschrieben die "warning"-Markierung mit
einem erfolgreichen Result OHNE status field. IA-07/IA-08 blieben
aber stale (weil das pre-cascade-Code IA-07/IA-08 nicht droppte).
Die `error_message="Warnungen in: IA-05"` blieb stehen, weil sie
beim ersten warning-Run aggregiert wurde und kein späterer Lauf
sie korrigieren konnte.

Konsequenz: jeder spätere Retry mit v2.28.33 cascade fand bei
IA-05 keinen warning-Status mehr, droppte gar nichts, IA-05/06/07/08
blieben alle gecacht. Die alten Tags klebten für immer am Job.

**Fix in `pipeline/__init__.py:reset_job_for_retry()`:** parst
`error_message="Warnungen in: IA-XX, IA-YY"` und gibt die
gefundenen Step-Codes als neuen Parameter `drop_step_codes` an
`prepare_job_for_reprocess()`. `_reset_step_results()` matcht jetzt
auf BEIDE — Status-basiert UND explizit per Code — und triggert
den Cascade in beiden Fällen.

`error_message` ist die einzig verlässliche Quelle der Wahrheit
für "was muss repariert werden", weil sie nicht von späteren
partiellen Retries überschrieben wird.

### Test-Coverage: User-Vorschlag, direkte Immich-API-Verifikation

Bisher prüften die Tests nur das `step_result` in der DB — also
"was wir denken geschrieben zu haben". Auf User-Vorschlag fragt
der Test jetzt **direkt aus Immich via API** ab welche Tags
tatsächlich am Asset hängen. Das ist deutlich stärker, weil es
auch zwischen "DB sagt OK aber Immich hat's nie übernommen" und
"alles wirklich propagiert" unterscheidet.

Neue Asserts in `test_retry_file_lifecycle.py`:
- `_run_lifecycle_test`: "immich-API confirms 'unknown' is NOT
  on the live asset (sidecar/direct)"
- `_run_stale_warning_state_retry_test` (NEU, reproduziert
  MA-2026-28121): erstellt einen Job mit IA-05 success-without-status
  + stale IA-07/IA-08 + `error_message="Warnungen in: IA-05"`,
  triggered Retry, prüft per DB-Step-Result UND per Immich-API-Call
  dass IA-07/IA-08 frisch durchgelaufen sind und die stale 'unknown'
  und 'STALE_GEO_TAG' weg sind.

Vor v2.28.35 wäre der `_run_stale_warning_state_retry_test` rot.
Post-Fix: **99/99 grün** (`test_retry_file_lifecycle.py`),
26/26 (`test_duplicate_fix.py`).

**Was du jetzt tun solltest:** auf live nach `docker compose pull`
+ Restart (v2.28.35) MA-2026-28121 nochmal "Erneut verarbeiten"
klicken. Diesmal sollten die echten KI-Tags (Metallteil,
Maschinenteil, Nahaufnahme, Gestrichene Oberfläche, Geschliffene
Kanten) auch in Immich landen.

## v2.28.34 — 2026-04-08

### Performance: IA-08 wartet nicht mehr 120s auf Immich-Tag-Extraktion wenn IA-07 nichts geschrieben hat

User-Beobachtung: "wieso geht IA-08 im dev system so lange?" — Im
dev mit echtem Immich brauchten Pipeline-Läufe pro Job 60-130s,
verglichen mit 7-30s im File-Storage-Modus. Der Unterschied
kommt komplett von `_wait_for_immich_tags()` in
`pipeline/step_ia08_sort.py`, das nach jedem Upload alle 3s pollt
ob Immich die Tags aus dem File extrahiert hat — bis zu 120s
lang.

**Warum die Wartezeit überhaupt:** wir wollen wissen welche Tags
Immich aus dem hochgeladenen File schon selbst extrahiert hat,
damit wir sie nicht doppelt via API anhängen. Auf einem Synology
NAS dauert die Tag-Extraktion laut Original-Commit-Kommentar
"30-90s, especially for PNG files".

**Warum es jetzt erst auffällt:** der Code lebt seit 2026-04-01.
Im Live-Betrieb pro Job einmal 60-130s warten merkt der User
nicht — der Filewatcher arbeitet im Hintergrund. Erst die Test-
Suite ab v2.28.28+ macht 18+ Pipeline-Läufe in Folge → die
kumulierte Wartezeit wird sofort sichtbar (~36 Min Worst-Case).

**Fix (Option 3 vom User-Vote):** `_tag_immich_asset()` bekommt
einen neuen Parameter `ia07_wrote_tags: bool`. Nur wenn IA-07
tatsächlich Keywords ins File (oder die `.xmp`-Sidecar)
geschrieben hat, läuft die Wait-Schleife. Sonst hat Immich gar
nichts zum Extrahieren — wir machen einen einzigen GET um zu
sehen welche Tags der Asset eventuell aus einem früheren Import
hat, und schreiben alles via API. Die Immich-Tag-API ist auf
Tag-Namen-Ebene idempotent (duplicate POST → 400/409), das
fängt der bestehende Code schon ab.

Beide Aufrufer in `pipeline/step_ia08_sort.py` (webhook-Branch
+ first-upload-Branch) übergeben jetzt
`ia07_wrote_tags=bool(ia07_result.get("keywords_written"))`.

**Messung auf dev (echtes Immich, kein Mock):**
- Fast path (`ia07_wrote_tags=False`): **0.1s** (1 GET)
- Slow path (`ia07_wrote_tags=True`): **3.1s** (Immich extracts
  fast hier)
- Speedup: **41× schneller**
- Auf einem Synology-NAS wäre der Slow-Path im Worst Case 30-120s
  → Speedup zwischen **300× und 1200×**

**Test-Coverage:** neuer Test
`_run_immich_tag_wait_skip_test` in `test_retry_file_lifecycle.py`
lädt eine echte HEIC ins Dev-Immich hoch, ruft `_tag_immich_asset`
einmal mit `ia07_wrote_tags=False` und einmal mit `True` auf,
misst die Zeit und assertiert dass der Fast-Path in <10s
fertig ist. Beide Pfade müssen funktionieren (kein Crash, Tags
korrekt geschrieben).

Vor v2.28.34 wäre der Fast-Path-Test rot (würde wie der Slow-Path
auf den Wait warten). Post-Fix:
- 89/89 grün (`test_retry_file_lifecycle.py`)
- 26/26 grün (`test_duplicate_fix.py`)

## v2.28.33 — 2026-04-08

### Fix: Retry läuft, schreibt aber nichts in Immich (Live-Vorfall MA-2026-28111 Folge)

User-Bericht: nach v2.28.32 lief der Retry für MA-2026-28111 zwar
durch (Status `done`), aber **in Immich landete kein neuer Tag**.
Der KI-Lauf hatte korrekt "Persönliches Foto" mit Tags Metall,
Nahaufnahme, Gewinde, Seil, Maschine erkannt, die Detail-Seite
zeigte das auch — aber `IA-07.keywords_written = [unknown,
Schweiz, Aargau, Lupfig]` und `IA-08.immich_tags_written =
[unknown, Schweiz, Aargau, Lupfig, Persönliches Foto]`. Die alten
"unknown"-Tags vom Pre-Retry-Zustand sind in der Pipeline hängen
geblieben.

**Ursache:** `_reset_step_results()` in `pipeline/reprocess.py`
hat beim Retry nur die Steps mit `status='warning'`/`'error'` aus
dem `step_result` gedroppt. Dropping `IA-05` aber war zu wenig:
**IA-07 (schreibt Tags ins File) und IA-08 (lädt zu Immich +
schreibt Immich-Tags) konsumieren beide IA-05's Output.** Da
ihre Step-Results aber unverändert blieben, hat die Pipeline sie
beim erneuten Lauf als "schon erledigt" übersprungen, mit dem
ALTEN Output. Das frische IA-05-Resultat ging nirgendwo hin.

**Fix:** `_reset_step_results()` macht jetzt **Cascade-Drop**:
wenn ein Step nach Status gedroppt wird, werden alle Steps die
**nach** ihm in der Pipeline-Reihenfolge laufen ebenfalls
gedroppt. Konkret: bei `IA-05`-Warning droppt der Reset jetzt
auch `IA-06`, `IA-07`, `IA-08` — und alle vier laufen frisch
durch beim Retry. Die neue KI-Klassifikation propagiert über
IA-07 in die EXIF/Sidecar-Tags und über IA-08 in Immich.

Pipeline-Reihenfolge ist als `_PIPELINE_ORDER` in
`pipeline/reprocess.py` hartcodiert (parallel zu MAIN_STEPS in
`pipeline/__init__.py`, ohne Import-Cycle).

**Bonus-Cleanup:** der `target_was_local`-IA-08-Drop in
`reset_job_for_retry()` (aus v2.28.29) ist jetzt redundant —
der Cascade erledigt das automatisch in beiden Pfaden (warning
+ error retry, immich + file-storage). Entfernt.

**Test-Coverage:** `_run_lifecycle_test` hat drei neue Asserts
unter "F) Cascade-reset":
- IA-05 ran with non-'unknown' classification
- IA-07 keywords no longer carry the synthetic 'unknown'
- IA-08 immich_tags no longer carry the synthetic 'unknown'

Vor v2.28.33 wären alle drei rot. Post-Fix: 86/86 grün
(`test_retry_file_lifecycle.py`), 26/26 (`test_duplicate_fix.py`).

**Was du jetzt tun solltest:** auf live nach dem Pull und Restart
(v2.28.33) MA-2026-28111 nochmal "Erneut verarbeiten" klicken.
Diesmal landen die echten KI-Tags (Metall, Nahaufnahme, Gewinde,
Seil, Maschine) auch in Immich.

## v2.28.32 — 2026-04-08

### Fix: Retry bricht ab obwohl Datei in Immich noch lebt (MA-2026-28111)

User-Bericht: Job MA-2026-28111 (`IMG_2500.HEIC`), `target_path =
immich:154a3211-...`, `original_path = /inbox/iPhone/2022/12/IMG_2500.HEIC`,
Status `error` mit "Datei nicht auffindbar — Retry abgebrochen". Der
User bestätigte: "ich kann die datei aber manuel finden in immich".

**Was war kaputt:** Mein v2.28.28-Fix gegen die Endlos-Retry-Schleife
hat zu pauschal auf "weder target_path noch original_path existieren
auf der Disk → abort" geprüft. Wenn aber `target_path` ein
`immich:<asset_id>`-Reference ist, lebt die Datei nach wie vor in
Immich — sie ist nicht verloren, nur nicht lokal. Das ist sogar der
**häufigste Live-Zustand überhaupt**: jeder Inbox-Job, der erfolgreich
nach Immich hochgeladen wurde, hat ab dem Moment KEINE lokale Kopie
mehr (IA-08 räumt die Inbox-Datei nach Upload auf). Ein späterer Retry
wegen einer Soft-Warning hat dann immer abgebrochen.

**Fix in `pipeline/reprocess.py:_move_file_for_reprocess()`:**
Wenn die lokalen Quellen (target_path, original_path) leer sind UND
target_path eine `immich:`-Reference ist, wird die Datei jetzt via
`download_asset()` aus Immich nach `/app/data/reprocess/` runtergeladen
und der Pipeline-Lauf läuft normal weiter. Der debug_key wird ans
Filename suffigiert um Kollisionen zwischen parallelen Reprocesses
des gleichen Immich-Filenames zu vermeiden.

Wenn weder lokal noch in Immich was zu finden ist (echter "missing"-
Fall), bricht der Retry weiterhin sauber ab — wie bisher.

**Test-Matrix-Lücke geschlossen (Sektion 14):**
- Neuer Test `_run_immich_only_retry_test`: setzt das exakte
  MA-2026-28111-Szenario auf — erster Lauf hochladen, Inbox-Datei
  weg, Warning injizieren, Retry → muss erfolgreich sein. Vor
  v2.28.32 rot, nach v2.28.32 grün.
- Neuer Test `_run_truly_missing_test`: weder lokal noch in Immich.
  Retry muss abbrechen, kein Endlos-Loop.
- Sektion 14 R15 umformuliert (jetzt explizit: "weder Disk noch Immich")
- Sektion 14 R17 neu hinzugefügt für den Immich-only-Pfad.

Test-Lauf: 80/80 grün (`test_retry_file_lifecycle.py`).
Regressionen: 26/26 (`test_duplicate_fix.py`), 59/0/1-block
(`test_testplan_final.py`).

**Selbstkritik:** Die Test-Matrix in v2.28.30 hat genau diese Achse
übersehen. Sektion 14 hatte zwar "R12-R14: Immich-Poller-Source"-
Lücken aber nicht den **Inbox-Job-nach-erfolgreichem-Upload**-Pfad,
obwohl das der häufigste Job-Endzustand überhaupt ist. Das ist eine
ehrliche Lücke in meiner Coverage-Analyse, die Sektion 14 ab v2.28.32
mit R17 schliesst.

## v2.28.31 — 2026-04-08

### Fix: Doppelter Status-Badge auf der Job-Detail-Seite

User-Bericht: "Im Verarbeitungs-Log zeigt eine Datei zuerst den
einen Status (z.B. `review`), und nach ein paar Sekunden erscheint
ein zweiter Status (z.B. `duplicate`) daneben."

Ursache: `static/js/app.js:111` selektierte mit
`document.querySelectorAll(".status-badge")` ALLE Elemente mit
dieser Klasse und überschrieb deren Text mit `job.status`. Bei
`dry_run=True` rendert `templates/log_detail.html` aber ZWEI
Badges mit derselben Klasse: das normale Status-Badge plus ein
"Preview"-Badge. Beim Polling-Refresh wurde das Preview-Badge
also auch zum Status-Badge, und der User sah zwei identische
Badges nebeneinander.

Fix in zwei Stellen:
- `templates/log_detail.html`: das Status-Badge bekommt
  `data-field="status"`, das Preview-Badge eine eigene Klasse
  `status-preview`.
- `static/js/app.js:updateJobDetail()`: aktualisiert nur noch
  `[data-field="status"]`, lässt alle anderen `.status-badge`
  Elemente in Ruhe.

### Fix: IA-02 Duplicate-Handler löscht stale `error_message`

Beim Aufräumen der Test-DB fielen 8 Job-Rows mit intern
inkonsistentem Zustand auf: `status='duplicate'` UND
`error_message='Warnungen in: IA-05'`. Das ist semantisch
unmöglich (ein Duplikat bricht die Pipeline nach IA-02 ab,
kommt nie bis IA-05).

Wie der Zustand entstanden war: bei einem Retry, der zwischen
zwei Pipeline-Läufen einen Soft-Warning erbte, hat IA-02 im
zweiten Lauf das Duplikat erkannt und `job.status='duplicate'`
gesetzt — die alte `error_message="Warnungen in: ..."` aus dem
ersten Lauf blieb aber stehen. Live-DB ist davon nicht
betroffen (geprüft: 0 Treffer), nur die Dev-DB durch die
Test-Pollution.

Defensiver Fix in `pipeline/step_ia02_duplicates.py:_handle_duplicate()`:
beim Setzen von `status='duplicate'` wird `error_message` jetzt
explizit auf `None` zurückgesetzt — sowohl im Dry-Run-Pfad als
auch im normalen Pfad. Damit kann der inkonsistente Zustand
nicht mehr entstehen, egal woher der Job kommt.

Dev-DB Cleanup: 8 Test-Jobs hatten ihre stale `error_message`
geleert, Status bleibt `duplicate`.

## v2.28.30 — 2026-04-08

### Feature: "Alle Warnungen retry" Button im Verarbeitungs-Log

Analog zum bestehenden "Alle Fehler retry"-Button gibt es jetzt einen
zweiten Bulk-Action-Button im Logs-Header, der alle Jobs im Status
`done` mit `error_message='Warnungen in: ...'` (also Soft-Failures
aus IA-02..IA-06, häufigster Fall: kurzer KI-Backend-Aussetzer) in
einem Klick neu queued.

- Neuer Endpoint `POST /api/jobs/retry-all-warnings` (`routers/api.py`).
  Selbe Architektur wie `retry-all-errors`: ein einzelner sequentieller
  Background-Task, kein Pool-Exhaustion.
- Button im Logs-Header (`templates/logs.html`), JS-Handler in einen
  gemeinsamen `_bulkRetry()`-Helper refaktoriert (kein Copy-Paste).
- i18n: `retry_all_warnings` + `retry_all_warnings_confirm` in
  `i18n/de.json` und `i18n/en.json`.

### Fix: AI-Prompt fällt nach "Reset" nicht auf Source-Default zurück

`pipeline/step_ia05_ai.py:105` las den Prompt mit
`config_manager.get("ai.prompt", DEFAULT_SYSTEM_PROMPT)`. Der Default
greift aber **nur** wenn der Key komplett fehlt — wenn der Settings-UI
"Reset"-Button den Wert auf `""` setzte (so dass die Audit-Row in der
DB erhalten bleibt), bekam die KI einen leeren System-Prompt und
halluzinierte. Fix: zusätzlich `or DEFAULT_SYSTEM_PROMPT`, sodass auch
ein leerer String auf den Source-Default zurückfällt.

### Test-Coverage: Stufe 1 Retry-Matrix (R5/R6/R10/R11)

`test_retry_file_lifecycle.py` `_run_error_retry_test` parametrisiert
über die zwei Achsen `mode` ∈ {direct, sidecar} × `use_immich` ∈
{True, False}. Damit deckt der Test jetzt alle vier
Sektion-14-Szenarien für Error-Retries ab:

- R5  = Immich + direct + IA-08-Error retry  (war schon)
- R6  = Immich + sidecar + IA-08-Error retry  (NEU)
- R10 = File-Storage + direct + IA-08-Error retry  (NEU)
- R11 = File-Storage + sidecar + IA-08-Error retry  (NEU)

Sidecar-Varianten checken zusätzlich, dass die `.xmp` weder in
`/library/error/` noch in `reprocess/` strandet, sondern korrekt
zum finalen Target-Pfad wandert. File-Storage-Varianten checken,
dass das `target_path` aus `/library/error/` heraus in eine echte
Kategorie (`/library/photos/...`) wandert.

### Test-Verhalten: Tests laufen wie normale Files durch (kein Cleanup)

Die `_cleanup_job_artifacts()`-Funktion ist komplett entfernt. Test-
Files bleiben jetzt nach dem Lauf in `/library/`, in Immich, und als
Job-Rows in der DB — genau wie ein vom User reingelegter File. Damit
sind die Tests im Verarbeitungs-Log sichtbar (zuvor wurden die
Job-Rows gelöscht und waren weg).

Zwei Konsequenzen, die im `main()`-Setup adressiert sind:
- `duplikat_erkennung` wird zusätzlich zum `filewatcher` während der
  Tests **temporär deaktiviert**, weil die pHash-Detektion sonst die
  Test-Files vom n-ten Run als Duplikate des n-1-ten Runs flaggen
  würde (jeder Run nutzt zwar einen unique-content Source via
  `_make_unique_source()`, das ändert aber nur SHA256, nicht pHash).
- Beide Module + `metadata.write_mode` werden im `finally`-Block
  garantiert auf den Vor-Test-Stand zurückgesetzt.

Test-Resultat post-Stufe-1: **73/73 grün** gegen echtes Dev-Immich.

## v2.28.29 — 2026-04-08

### Fix: Retry verliert Datei auch im File-Storage-Modus (`use_immich=False`)

Nachzügler-Fix zu v2.28.28: der vorherige Patch hat das Datei-Verlust-
Problem für Immich-gestützte Jobs gefixt, aber im **reinen File-
Storage-Modus** (`use_immich=False`, IA-08 verschiebt nach
`/library/photos/...`) blieb derselbe Pathologie-Pfad offen.

**Was passierte:**

`_move_file_for_reprocess` verschiebt die Datei aus `target_path`
(z.B. `/library/photos/2024/.../X.jpg`) nach `/app/data/reprocess/`.
Da IA-08 sein Step-Result aus dem ersten erfolgreichen Lauf
gecacht hat, läuft IA-08 beim Retry **nicht** erneut — der Move
zurück nach `/library/` passiert nie. Die Datei strandet in
`reprocess/`, `target_path` ist `None`, und der User findet seine
Datei nicht mehr im erwarteten Library-Ordner.

**Fix in zwei Stellen:**

1. `pipeline/__init__.py:reset_job_for_retry` — vor dem
   Reprocess-Move wird das alte `target_path` festgehalten. War es
   ein lokaler Pfad (kein `immich:`-Ref), wird IA-08 aus dem
   Step-Result entfernt, sodass der nächste Pipeline-Pass den
   Move-to-Library erneut ausführt und `target_path` auf die neue,
   gültige Library-Location setzt. Für `immich:`-Refs bleibt
   IA-08 weiterhin gecacht (Asset überlebt, Re-Upload unnötig).

2. `pipeline/reprocess.py:_move_file_for_reprocess` — beim
   Verschieben des `.xmp`-Sidecars wird auch die gecachte
   `IA-07.sidecar_path` im Step-Result auf den neuen Pfad
   aktualisiert. Sonst würde IA-08 beim Re-Run die Sidecar-Datei
   am alten (jetzt leeren) Inbox-Pfad suchen und ein orphan
   `.xmp` in `reprocess/` zurücklassen.

**Test-Coverage:** `test_retry_file_lifecycle.py` um den
file-storage-Fall erweitert. Pre-Fix scheiterte die neue Assertion
"target_path points to an existing file post-retry", post-Fix
**31/31 grün** (Sidecar Immich, Direct Immich, File-Storage,
verschwundene Quelldatei).

## v2.28.28 — 2026-04-08

### Fix: Retry löscht die Datei (Live-Bug MA-2026-28123 / -15415)

Drei eng zusammenhängende Bugs im Retry-Pfad führten dazu, dass ein
Klick auf „Retry" auf einem Job mit `Warnungen in: IA-05` die Datei
permanent von der Disk gelöscht hat — obwohl sie kurz vor dem Klick
nachweislich noch vorhanden war.

**1) `pipeline/step_ia10_cleanup.py` — IA-10 löscht zu aggressiv**

IA-10 räumte `job.original_path` immer dann ab, wenn `immich_asset_id`
gesetzt war. Diese Bedingung sollte ursprünglich nur die Tempdirs des
Immich-Pollers (`/tmp/ma_immich_xxxxxxxx/`) treffen — feuerte aber
auch auf Inbox-Jobs, sobald der erste erfolgreiche IA-08-Upload eine
`immich_asset_id` gesetzt hatte. Folge: nach einem Retry verschob
`_move_file_for_reprocess` die Inbox-Datei nach
`/app/data/reprocess/`, IA-10 löschte sie dort weg, und nichts blieb
auf der Disk übrig. Die einzige Spur war die Immich-Kopie.

Fix: zusätzlich `source_label == "Immich"` UND
`original_path.startswith("/tmp/ma_immich_")` prüfen, sodass nur
echte Poller-Tempdirs geräumt werden.

**2) `pipeline/__init__.py:reset_job_for_retry` — Endlos-Retry bei
verschwundener Quelldatei**

`prepare_job_for_reprocess` gab `False` zurück, wenn weder
`target_path` noch `original_path` auf der Disk existierten — der
Aufrufer hat den Rückgabewert aber ignoriert und den Job trotzdem
auf `queued` gesetzt. Damit lief jeder Retry-Versuch in dieselbe
`FileNotFoundError`-Schleife (siehe MA-2026-15415, -23077, -22930
auf live).

Fix: Rückgabewert wird jetzt geprüft. Bei `False` wird der Job auf
`status='error'` gesetzt mit klarer Meldung „Datei nicht
auffindbar — Retry abgebrochen", statt blind requeued zu werden.

**3) `pipeline/reprocess.py:_move_file_for_reprocess` — `target_path`
wird beim Retry zerstört**

`_move_file_for_reprocess` und `prepare_job_for_reprocess` haben
`job.target_path` unbedingt auf `None` gesetzt. Bei Inbox-Jobs ist
`target_path` aber bereits beim Retry-Zeitpunkt eine
`immich:<asset_id>`-Referenz. Da IA-08 sein Step-Result aus dem
ersten Lauf gecacht hat und beim Retry NICHT erneut läuft, wurde
das gecleared `target_path` nie wieder gesetzt — der Job stand am
Ende mit `target_path=None` da, obwohl das Immich-Asset weiterhin
existierte.

Fix: ein neuer Helper `_is_immich_target()` erkennt
`immich:`-Referenzen, und das Cleanup erfolgt nur noch für lokale
Disk-Pfade. `immich:`-Referenzen werden über den Retry hinweg
erhalten.

**Test-Coverage:**

`backend/test_retry_file_lifecycle.py` reproduziert das Live-Szenario
1:1 gegen das echte Dev-Immich (Sidecar + Direct Mode + Negativ-Fall
für verschwundene Quelldatei). Vor dem Fix 8 Asserts rot, nach dem
Fix 24/24 grün. `test_duplicate_fix.py` Tests 7+8 (Race-Conditions
für `retry_job`) wurden auf reale Dummy-Files (0-Byte) umgestellt,
weil der neue `reset_job_for_retry`-Vertrag eine existierende
Quelldatei voraussetzt.

## v2.28.27 — 2026-04-07

### UI: Header-Buttons mit Title oben bündig statt vertikal zentriert

`align-items: center` auf den Headern von Dashboard und Logs hat die
Action-Buttons vertikal zur Mitte des H1 zentriert — das wirkte
optisch zu tief, weil das H1 mit `font-size: 1.75rem` deutlich höher
ist als die `btn-small`-Buttons. Auf `align-items: flex-start`
umgestellt, sodass die Buttons jetzt oben am H1 sitzen statt in der
Mitte zu schweben.

## v2.28.26 — 2026-04-07

### Fix: Dashboard-Header-Layout-Shift + Module-Grid auf 4 Spalten gedeckelt

**Layout-Shift bei Pipeline-Pause-Button:** Der `pipeline-toggle-btn`
startete bisher mit `style="display: none;"` und wurde erst per JS
sichtbar gemacht (`refreshPipelineStatus()` setzte `btn.style.display
= ''` nach dem ersten API-Call). Das ergab einen Layout-Shift kurz
nach Page-Load — der Button erschien plötzlich im Header und drückte
Title + Buttons in eine zweite Zeile.

Fix: Button von Anfang an sichtbar mit Default-Label „⏸ Pipeline
pausieren" und `data-state="running"`. Die JS aktualisiert nur noch
`textContent` und `dataset.state` wenn der API-Call wirklich `paused`
zurückgibt. Header bleibt damit von Anfang an stabil in einer Zeile,
wie auf der Logs-Seite.

**Module-Grid 4-Spalten-Cap auf Desktop:** `repeat(auto-fit, minmax(
180px, 1fr))` ließ die 8 Module-Karten auf sehr breiten Viewports zu
5+ Spalten ausufern. Eine Media-Query ab 920px Breite deckelt jetzt
auf `repeat(4, 1fr)` — ergibt das gewohnte 4×2-Layout am Desktop, ohne
das responsive Verhalten unter 920px (1–3 Spalten je nach Breite) zu
verlieren.

## v2.28.25 — 2026-04-07

### Fix: Cache-Buster für CSS/JS an die App-Version koppeln

`base.html` hatte hardcoded `?v=20` (style.css), `?v=4` (light.css) und
`?v=4` (app.js) als Cache-Buster — die wurden seit Ewigkeiten nicht
mehr von Hand gebumpt. Jeder Browser hatte deswegen die alten Asset-
Versionen unter dieser URL gecacht und hat die UI-Änderungen aus
v2.28.21–v2.28.24 (responsive Module-Karten, Header-Wrap, Scan-Button-
Refactor) gar nicht zu sehen bekommen.

Cache-Buster jetzt an `{{ version }}` gekoppelt — bei jedem Release
ändert sich die URL automatisch und der Browser holt frisch.

## v2.28.24 — 2026-04-07

### UI: Dashboard-Header analog zu Logs-Header + Module-Karten Text-Wrap

Auf der `/logs`-Seite sind alle drei Action-Buttons direkte `<a>`-Children
des Flex-Containers — auf dem Dashboard war einer davon (`Jetzt scannen`)
in einem `<form>` gewrappt, also war die Form das Flex-Item statt der
Button. Beim Wrappen auf Mobile wirkte das uneinheitlich.

Umgestellt: Der Scan-Button ist jetzt ebenfalls ein direkter Anchor
mit `onclick="triggerScan(event)"`-Handler nach dem Muster von
`retryAllErrors()` aus `logs.html`. Die POST-Semantik bleibt erhalten
(Fetch auf `/api/trigger-scan`), inklusive temporärem `⏳`-State und
Fehler-Alert wie bei den anderen Action-Buttons.

Zusätzlich darf `.module-detail` auf den Module-Karten jetzt umbrechen:
`white-space: nowrap; text-overflow: ellipsis;` ersetzt durch
`word-break: break-word; overflow-wrap: anywhere;`. Auf schmalen
Mobile-Karten wird Detail-Text damit über mehrere Zeilen umgebrochen
statt mit Ellipsis abgeschnitten.

## v2.28.23 — 2026-04-07

### UI: Logs-Header-Buttons brechen auf Mobile um

Gleicher Fix wie v2.28.22 für die `/logs`-Ansicht: Dryrun-Report,
Retry-All-Errors und Cleanup-Orphans bekommen `flex-wrap: wrap` und
brechen auf engen Viewports unter den Titel um.

## v2.28.22 — 2026-04-07

### UI: Dashboard-Header-Buttons brechen auf Mobile um

Die `Pipeline pausieren` / `Jetzt scannen` Buttons im Dashboard-Header
saßen in einem `flex`-Container ohne `flex-wrap` — auf engen Viewports
wurden sie aus der Zeile gedrängt oder überliefen den Container.
`flex-wrap: wrap` auf Header-Container und Button-Gruppe lässt sie
jetzt sauber unter den Titel umbrechen.

## v2.28.21 — 2026-04-07

### UI: Module-Karten auf dem Dashboard skalieren responsiv

`.modules-grid` hatte seit Tag 1 ein hardcoded `grid-template-columns:
repeat(4, 1fr)`, was die 8 Module-Karten auf dem Dashboard auf jedem
Viewport in 4 Spalten zwingt. Auf Mobile ergab das vier viel zu schmale
Spalten, die optisch wie zwei „Gruppen" zu je vier Karten wirkten.

Umgestellt auf `repeat(auto-fit, minmax(180px, 1fr))` — die Karten
fließen jetzt von 1 Spalte (kleines Mobile) bis 4+ Spalten (Desktop)
ohne starre Zeilen-Gruppierung. Zusätzlich `flex-wrap: wrap` auf der
`.module-legend` darunter, damit die Status-Legende auf engen Viewports
nicht mehr horizontal überläuft.

## v2.28.20 — 2026-04-07

### Refactor: gemeinsamer `prepare_job_for_reprocess()` Helper

Vier Codepfade haben bisher denselben „Job zurück in die Queue"-Tanz
inline implementiert: `pipeline.reset_job_for_retry()` (error/warning
Retry), `routers/duplicates.py` Review-Keep-One, `routers/duplicates.py`
Not-Duplicate, und das geplante Wartungs-Tool aus #42. Die Logik ist
jetzt als `pipeline.reprocess.prepare_job_for_reprocess()` zentralisiert.

**Bonus-Fix beim Refactor:** Der File-Move in den `reprocess/`-Ordner
verschiebt jetzt das `.xmp`-Sidecar **mit** der Datei. Vorher wurden
Sidecars im alten Library-Pfad orphaned, was bei `metadata.write_mode =
sidecar` dazu führen konnte, dass nach einem Reprocess Tags nicht mehr
am ursprünglichen Speicherort lagen. IA-07 schreibt jetzt im neuen
Reprocess-Pfad mit konsistentem Modus weiter — direct bleibt direct,
sidecar bleibt sidecar.

**Policies des Helpers:**
- `keep_steps={"IA-01"}` — nur diese Schritte behalten (Duplicates-Flow)
- `drop_step_statuses={"error","warning"}` — Schritte mit diesen Status
  verwerfen (Retry-Flow)
- `inject_steps={"IA-02": {...}}` — synthetische Step-Results einfügen
  (Not-Duplicate markiert IA-02 als skipped)
- `move_file=False` — In-Place Reprocess für Tools wie tag_cleanup, die
  die Datei am Library-Pfad lassen und nur das EXIF wipen

Issue #42 (tag_cleanup) wurde nachgeführt — Phase 3 (REQUEUE) ist jetzt
ein Einzeiler über `prepare_job_for_reprocess(move_file=False, ...)`.

## v2.28.19 — 2026-04-07

### Feature: Filter „Warnung" im Verarbeitungs-Log + Retry für Warning-Jobs (#43)

Ergänzt den Status-Filter im Verarbeitungs-Log (`/logs?tab=jobs`) um einen
neuen Eintrag **„Warnung"**. Da Jobs mit aggregierten Step-Warnungen technisch
weiterhin den Status `done` tragen (siehe v2.28.18), ist das ein Pseudo-Filter:
Backend matcht `status='done' AND error_message LIKE 'Warnungen in:%'`.

Zusätzlich kann ein einzelner Warning-Job jetzt über die Detail-Ansicht
nochmal durch die Pipeline geschickt werden — der Retry-Button war bisher nur
für `error`-Jobs sichtbar. `reset_job_for_retry()` akzeptiert jetzt beide
Zustände und verwirft sowohl `error`- als auch `warning`-Step-Results, damit
die betroffenen Schritte beim nächsten Lauf neu ausgeführt werden.

Schliesst marcohediger/mediaassistant#43.

## v2.28.18 — 2026-04-07

### Fix: Soft-Warnungen werden jetzt im Job sichtbar

User-Frage: „Werden jetzt alle Warnungen in den Job geschrieben?" —
Antwort: nicht ganz. Es gab drei Lücken die Warnungen still in
Sub-Feldern versteckt haben, ohne dass der Job-Status oder das
`error_message`-Feld irgendwas davon zeigte.

#### 1) IA-08: `immich_tags_failed` wird nicht mehr stillschweigend versteckt

Wenn beim Hochladen zu Immich ein oder mehrere Tags nicht gesetzt
werden konnten (`immich_tags_failed: ["tag1", "tag2"]`), war das
bisher nur in einem Sub-Feld des Step-Results sichtbar. Der Job
zeigte „done" ohne jegliche Warnung — wenn man nicht ins Detail
schaute, wusste man nicht dass Tags gefehlt haben.

**Fix:** `step_ia08_sort.py` setzt jetzt zusätzlich `status="warning"`
und ein `reason` mit der Liste der fehlgeschlagenen Tags. Beide
IA-08-Return-Pfade (Upload und Replace) sind angepasst.

#### 2) Pipeline aggregiert jetzt `status="warning"` zusätzlich zu `status="error"`

`pipeline/__init__.py` hat den `has_step_errors`-Check erweitert: er
prüft jetzt sowohl `status == "error"` als auch `status == "warning"`.
Das `error_message`-Feld zeigt entsprechend `Warnungen in: IA-08`
auch bei reinen Soft-Warnungen.

Nebenbei: das Feld heißt weiterhin `error_message`, beinhaltet aber
sowohl Errors als auch Warnungen — der Name ist historisch.

#### 3) Finalizer-Block: bessere Diagnose-Strings

`pipeline/__init__.py:238-244` (Finalizer-Catch-Block für IA-09/10/11)
benutzte noch `str(e)` für Exception-Reasons. Wenn die Exception einen
leeren `__str__` hatte (z.B. manche httpx-Fehler), landete `reason: ""`
in der DB und im System-Log. Jetzt: `f"{type(e).__name__}: {e}"`
konsistent mit dem main loop von v2.28.17.

### Was noch NICHT als Warnung erscheint (bewusst still)

- `_skipped: True`-Pfade in IA-05 (zu kleines Bild, Format nicht
  konvertierbar) — Skip ist semantisch kein Fehler, bleibt still wie
  bisher
- `IA-09.errors_reported: N` — das ist die Bestätigung dass eine
  Notification erfolgreich versendet wurde mit N Errors aus VORIGEN
  Steps. Die eigentlichen Warnungen kommen aus diesen vorigen Steps
  und werden separat aggregiert. Doppel-Tracking wäre Noise.

### Geänderte Dateien

- `backend/pipeline/__init__.py` (Finalizer-Diagnose, has_step_errors-Check)
- `backend/pipeline/step_ia08_sort.py` (immich_tags_failed → status=warning)

## v2.28.17 — 2026-04-07

### Fix: Pipeline Auto-Pause/Auto-Resume bei Service-Outages

User-Report: Das KI-Backend hatte Verbindungsfehler und Timeouts, **die
Pipeline lief aber stur weiter** und produzierte hunderte Files mit
leeren KI-Tags ("unknown") in der Library und in Immich. Pro File
wurden bis zu 6 Minuten verschwendet (3 Retries × 120s Timeout +
Backoff), bevor der Job stillschweigend als `done` markiert wurde.

**Ursache:** Die Pipeline kannte nur zwei Fehlerklassen — *critical*
(IA-01, IA-07, IA-08, IA-11) und *non-critical* (IA-02..IA-06).
Verbindungsfehler in non-critical Steps wurden behandelt wie inhaltliche
Fehler ("AI hat schlechte Antwort geliefert") → einzelner Step als
error markieren, weiter mit dem nächsten File. Keine Unterscheidung
zwischen *"AI ist offline"* und *"AI hat geantwortet, war aber Müll"*.

**Fix:** Drei Komponenten in einem zusammenhängenden Patch:

#### 1) Service-Outage-Klassifizierung

Neue Exception-Klassen die explizit „Backend ist tot" signalisieren:

- `pipeline.step_ia05_ai.AIConnectionError` — Backend nicht erreichbar
  (httpx.ConnectError/ConnectTimeout/ReadTimeout/NetworkError nach allen
  Retries, oder dauerhaft HTTP 5xx)
- `pipeline.step_ia05_ai.AIResponseError` — Backend hat geantwortet,
  Antwort aber unbrauchbar (HTTP 4xx etc.) → bleibt non-critical wie heute
- `pipeline.step_ia03_geocoding.GeocodingConnectionError` — Geo-Backend
  nach allen Retries unerreichbar oder dauerhaft HTTP 502/503/504. 429
  (Rate Limit) wird NICHT eskaliert — das ist ein Per-Request-Problem,
  kein Outage.

#### 2) Auto-Pause der Pipeline

`pipeline/__init__.py` fängt diese Connection-Errors gezielt ab und
setzt drei Config-Keys:

- `pipeline.paused = true`
- `pipeline.auto_paused_reason = "ai_unreachable" | "geo_unreachable"`
- `pipeline.auto_paused_at = ISO timestamp`

Der aktuelle Job wird als `error` markiert (nicht `done`!) und landet
in `error/` — keine Müll-Daten in der Library oder in Immich. Ein
prominenter `log_error("pipeline", ...)`-Eintrag erscheint im
System-Log mit Klartext-Hinweis dass die Pipeline pausiert wurde und
auf den health_watcher wartet.

#### 3) Health-Watcher mit Auto-Resume

Neuer Background-Task `backend/health_watcher.py`, registriert in der
`main.py` lifespan zusammen mit dem filewatcher. Pollt alle 30 Sekunden
(konfigurierbar via `health.check_interval`):

- Liest `pipeline.auto_paused_reason`
- Wenn gesetzt: ruft die **bestehenden Health-Check-Funktionen** aus
  `routers.dashboard` auf (`_check_ai_backend`, `_check_geocoding`) —
  selbe Checks die der User auch in der Modul-Liste sieht, kein
  duplizierter Code
- Wenn der Service wieder antwortet: setzt `pipeline.paused = false`,
  cleart die Auto-Pause-Keys, schreibt `log_info("pipeline", ...)`
  „Service wieder erreichbar — Pipeline AUTO-RESUMED"
- Pipeline-Worker übernimmt automatisch beim nächsten Loop-Iteration

**Wichtig — manuelle Pause-Trennung:**
- User klickt Pause-Button → setzt nur `pipeline.paused`, leeres
  `auto_paused_reason`. Health-Watcher fasst das **nicht** an. Auto-Resume
  erfolgt **nur** wenn die Pause auch automatisch war.
- User klickt manuell Resume während Auto-Pause → beide Keys werden
  gelöscht. Wenn Backend immer noch tot ist, wird der nächste Job die
  Auto-Pause sofort wieder triggern.

#### 4) Diagnose-Verbesserung

`pipeline/__init__.py` verwendet jetzt `f"{type(e).__name__}: {e}"`
statt `str(e)` an drei Stellen. Vorher landeten Exceptions mit leerem
`__str__` als `reason: ""` in der DB — z.B. der Job aus dem User-Report
hatte `IA-05.reason = ""` und niemand wusste warum. Jetzt sieht man
`"ConnectError: "` oder `"JSONDecodeError: ..."` und kann sofort
nachgehen.

#### 5) Sampling-Härtung gegen Repetition-Loops

In `step_ia05_ai.py` Payload:

```python
"frequency_penalty": 0.5,
"presence_penalty": 0.3,
```

Verhindert „Hügel Hügel Hügel..."-Token-Loops in kleinen Vision-Modellen
wie `qwen3-vl-4b`. Unbekannte Felder werden von OpenAI-kompatiblen
Backends ignoriert, kein Risiko. `response_format=json_object`
bewusst ausgelassen — wird nicht von allen Backends verstanden.

#### 6) "unknown"-Tag-Filter in IA-07

`step_ia07_exif_write.py` schrieb bisher den Wert von `ai_result["type"]`
literal als Keyword. Wenn IA-05 fehlgeschlagen ist und `type="unknown"`
default war, landete **literal „unknown"** als Tag im Sidecar und in
Immich (siehe User-Report `keywords_written: ["unknown"]`). Jetzt wird
„unknown" gezielt rausgefiltert.

### Geänderte Dateien

- `backend/pipeline/step_ia05_ai.py` (Exceptions, Klassifizierung, Sampling)
- `backend/pipeline/step_ia03_geocoding.py` (Exception, Retry-Eskalation)
- `backend/pipeline/__init__.py` (Auto-Pause + bessere Diagnose-Strings)
- `backend/pipeline/step_ia07_exif_write.py` (unknown-Filter)
- `backend/health_watcher.py` **NEU** (Background-Task)
- `backend/main.py` (Watcher-Registrierung in lifespan)

### Effekt im UI

- Pipeline pausiert sich selbst bei Service-Outages — keine Müll-Daten
  mehr in der Library oder in Immich während AI/Geo down sind
- System-Log zeigt rote Errors beim Auto-Pause und grüne Infos beim
  Auto-Resume
- Pause-Banner unter dem Header (existiert seit `v2.28.14`) bleibt
  weiterhin sichtbar während Auto-Pause aktiv ist
- Manuelle Pause/Resume-Workflows sind unverändert

### Konfiguration

- `health.check_interval` (Sekunden, default 30, minimum 5)

### Bekannte Einschränkungen

- Health-Check für `google` Geocoding-Provider triggert echte (kostenpflichtige)
  API-Calls. Workaround: Provider auf nominatim/photon umstellen oder
  bei Bedarf einen separaten "kein Ping für google"-Pfad einbauen.
- Reprocess der bereits kaputten Jobs (Issue #34/#42) wird durch diesen
  Fix NICHT mit erledigt — das kommt mit dem Cleanup-Tool.

## v2.28.16 — 2026-04-07

### Fix: Stille IA-05 parse_error landeten als 'done' im Log

User-Report: Eine HEIC-Datei wurde von `qwen3-vl-4b` mit einer
Repetition-Loop-Antwort verarbeitet (`"Hügel", "Hügel", "Hügel", ...`
bis `max_tokens=500` voll war), das JSON war abgeschnitten und
unparsbar. **Trotzdem** wurde der Job stillschweigend als `done`
markiert — keine Warnung im UI, keine `error_message`, keine
System-Log-Notification. IA-07 schrieb dann eine Datei mit leeren
KI-Tags in die Library.

**Ursache** in `pipeline/step_ia05_ai.py:340-343`: bei
`json.JSONDecodeError` wurde ein Result mit `parse_error: True`
zurückgegeben, aber **ohne** `status="error"`. Die Pipeline-Logik in
`pipeline/__init__.py:203-206` prüft ausschließlich auf
`status == "error"` — das `parse_error`-Flag wurde komplett ignoriert.
Konsequenz: `has_step_errors = False` → Job wird als `done` markiert,
Datei landet in der Library, Bug bleibt unsichtbar.

**Fix:**

1. parse_error-Pfad in IA-05 returniert jetzt ein vollständiges
   Error-Result mit `status="error"`, einem klaren `reason`, der
   `raw_response` (zur Diagnose) und sane Default-Feldern (`tags=[]`,
   `type="unknown"` etc.) damit IA-07 nicht crasht.
2. Zusätzlich wird via `log_warning("ai", ...)` ein prominenter
   System-Log-Eintrag erzeugt: Modell, debug_key, Parse-Fehler und
   die ersten 800 Zeichen der kaputten Antwort. Damit ist das Problem
   im Dashboard sichtbar und debuggbar.

**Effekt im UI:**
- Job-Status: `done` mit `error_message: "Warnungen in: IA-05"`
  (statt stillem `done` ohne Hinweis)
- System-Log-Eintrag mit Quelle `ai` und der vollständigen kaputten
  KI-Antwort

**Nicht im Scope dieses Fixes** (eigene Folge-Issues möglich):
- Repetition-Loop selbst verhindern (würde `frequency_penalty` /
  `presence_penalty` / `response_format=json_object` in der API-Payload
  brauchen)
- JSON-Reparatur bei abgeschnittenen Antworten
- Auto-Retry bei parse_error mit härteren Sampling-Parametern

## v2.28.15 — 2026-04-07

### Fix: AI-Tag-Halluzinationen ("Hund" ohne sichtbaren Hund)

User-Report: "die AI hat bei den Tags Halluzinationen, es kommt immer
wieder der Tag 'Hund' vor obwohl kein Hund sichtbar ist".

**Ursache:** Der DEFAULT_SYSTEM_PROMPT in `pipeline/step_ia05_ai.py`
listete im Tag-Abschnitt eine konkrete Beispiel-Vokabelliste auf
(`Landschaft, Essen, Tier, Hund, Katze, Gruppe, ...`). Gerade kleinere
lokale Vision-Modelle übernehmen solche Beispiele aus dem Prompt
häufig wörtlich als Output, auch wenn die Bildinhalte nichts damit zu
tun haben — klassisches In-Context-Bias / Priming. „Hund" stand früh
in der Liste und tauchte deshalb überdurchschnittlich oft auf.

**Fix:** Beispiel-Vokabelliste entfernt. Stattdessen explizite
Anweisung im Prompt:

- Tags **nur** für Dinge vergeben, die klar sichtbar sind
- Keine festen Vokabeln, Tags müssen aus dem tatsächlichen Bildinhalt
  abgeleitet werden
- Bei Unsicherheit lieber kein Tag

Hinweis: Wer in den Settings einen eigenen `ai.prompt` gespeichert
hat, muss diesen manuell aktualisieren — der Code-Default greift nur,
wenn kein Custom-Prompt in der DB liegt.

## v2.28.14 — 2026-04-07

### Feature: Pipeline-Pause für sauberen Container-Stop

User-Feedback: "filewatcher stoppen bringt nichts wenn die jobs schon
'wartend' sind". Korrekt — der Filewatcher-Modul-Toggle verhindert nur
neues Scannen, der Pipeline-Worker arbeitet bereits gequeuete Jobs
trotzdem weiter ab.

**Neuer "Drain & Pause"-Mechanismus:**

Der Pipeline-Worker checkt am Anfang jeder Loop-Iteration den
Config-Key `pipeline.paused`. Wenn `True`:
- Bereits laufende Jobs (`status=processing`) laufen zu Ende
- Worker pulled keine neuen Jobs aus der `queued`-Queue
- Filewatcher-Scanner läuft weiter und legt neue Jobs an (kein
  Datenverlust durch hängengebliebene Inbox-Files)
- Sobald alle laufenden Jobs fertig sind, ist der Worker komplett im
  Leerlauf — sicher für `docker stop`

**Neuer Button im Dashboard** (rechts oben neben "Jetzt scannen"):
- `⏸ Pipeline pausieren` / `▶ Pipeline fortsetzen` (Toggle)
- Confirm-Dialog vor Aktion
- Live-Status-Banner unter dem Header zeigt "Pipeline pausiert" mit
  Drain-Status: "(N aktiv, M wartend)"
- Auto-Refresh alle 5s via `/api/pipeline/status`

**Neue API-Endpoints:**
- `POST /api/pipeline/pause` → setzt `pipeline.paused=True`
- `POST /api/pipeline/resume` → setzt `pipeline.paused=False`
- `GET /api/pipeline/status` → `{paused, in_flight, queued}`

Alle Endpoints unterstützen `Accept: application/json` für Fetch-Calls
und 303-Redirect für klassische Form-POSTs.

**Empfohlener Workflow für sauberen Container-Stop:**

1. Dashboard → "⏸ Pipeline pausieren" klicken
2. Banner zeigt "(N aktiv, M wartend)" — warten bis N=0
3. `docker stop -t 60 mediaassistant`
4. Beim nächsten Start: Pause-Status persistiert via Config (auch
   nach Restart noch pausiert!) — Erst dann auf Resume klicken oder
   in Settings rücksetzen.

Wichtiger Hinweis: `pipeline.paused` ist persistent in der Config-DB.
Wenn der Container neu startet während Pause aktiv ist, bleibt die
Pipeline pausiert bis explizit ein Resume gesendet wird. Das ist
gewollt — verhindert dass eine vorherige Pause vergessen wird.

**Tests im Dev-Container — alle grün:**

| Test | Resultat |
|---|---|
| Pause via API setzt config | ✅ paused=True |
| 3 queued Jobs während Pause werden nicht gepulled | ✅ alle 3 bleiben queued |
| Status-Endpoint liefert in_flight + queued counts | ✅ |
| Resume → Worker startet sofort, processed alle 3 | ✅ |

## v2.28.13 — 2026-04-07

### Hotfix: IA-07 "ExifTool Sidecar already exists" — atomic write

**Symptom:**
```
[IA-07] ExifTool Sidecar Fehler: Error: '/app/data/reprocess/IMG_8484.HEIC.xmp'
already exists - /app/data/reprocess/IMG_8484.HEIC
```

**Ursache:** Sequenzielles Retry-Szenario:
1. Job A processed `/app/data/reprocess/IMG_8484.HEIC`, IA-07 schrieb
   `IMG_8484.HEIC.xmp` erfolgreich
2. Ein späterer Step (z.B. IA-08 Immich-Upload) failte
3. Sidecar bleibt am Ort liegen (kein Cleanup im Fehlerfall)
4. Bulk-Retry-Click → `reset_job_for_retry` cleared step_result, aber
   nicht das `.xmp`-File auf der Disk
5. Pipeline rennt erneut bis IA-07 → ExifTool refused mit "already
   exists"

In v2.28.2 hatte ich den `os.path.exists + os.remove`-Pre-Check entfernt
weil er TOCTOU-anfällig war. Das war zu radikal — es löste die Race,
nicht aber den sequenziellen Retry-Fall.

**Fix:** Atomic-Write-Pattern in `_write_sidecar`:
1. ExifTool schreibt zu `<sidecar>.{debug_key}.tmp` (eindeutiger Name)
2. Bei Erfolg: `os.replace(tmp, final)` → POSIX-atomar, überschreibt
   bestehendes File cleanly
3. Bei Fehler: tmp wird gelöscht, ursprüngliches Sidecar bleibt unberührt

Vorteile:
- **Sequenzielles Retry**: stale `.xmp` von vorherigem Run wird sauber
  überschrieben (anders als ExifTool-`-o` das refused)
- **Race-frei**: jeder Job hat eindeutigen tmp-Namen via `debug_key`
- **Atomar**: `os.replace` ist auf POSIX atomar, kein Half-State möglich
- **Kein TOCTOU**: keine Existenz-Checks, einfach replacen

**Defensive cleanup in `reset_job_for_retry`:**
Räumt jetzt zusätzlich leftover `.xmp` und `.xmp.<key>.tmp` Files
proaktiv weg, falls ein Job-Reset getriggert wird. Belt-and-suspenders
zur atomic write — schadet nicht, hilft bei interrupted ExifTool-Runs.

**Tests im Dev-Container — alle 3 grün:**

| Test | Resultat |
|---|---|
| Stale 43-byte sidecar wird durch 869KB XMP ersetzt | ✅ STALE_MARKER weg |
| First-time write ohne Leftover | ✅ Sidecar erstellt |
| Kein `.tmp`-File leftover nach Replace | ✅ aufgeräumt |

## v2.28.12 — 2026-04-07

### i18n: "Orphan" → "Verwaist" (Deutsch)

User-Feedback: Es gibt ein deutsches Wort dafür. Eingedeutschung der
Orphan-Strings im DE-Locale:

| Key | Vorher | Nachher |
|---|---|---|
| `orphan` | "Orphan" | "Verwaist" |
| `cleanup_orphans` | "Orphans aufräumen" | "Verwaiste aufräumen" |
| `cleanup_orphans_confirm` | "...als 'orphan' markieren?" | "...als 'verwaist' markieren?" |

Auch der hardcoded Alert-Text im JS-Handler eingedeutscht:
- "Orphan-Scan gestartet" → "Scan auf verwaiste Einträge gestartet"
- "Status orphan" → "Status Verwaist"
- "Lokale Pfade only" → "Nur lokale Pfade"

**Internal:** Der DB-Status-Wert bleibt `orphan` und URLs verwenden
weiter `?status=orphan` — das ist API-Contract und nicht
benutzersichtbar. Nur die i18n-Labels und User-Texte sind übersetzt.

`en.json` bleibt unverändert ("Orphan" / "Cleanup orphans").

## v2.28.11 — 2026-04-07

### Feature: Orphan-Cleanup (manueller Trigger im Logs-View)

Neuer Button **"Orphans aufräumen"** rechts oben neben "Alle Fehler retry".
Click triggert einen Background-Scan der alle Jobs im Status `done`,
`duplicate` und `review` durchgeht und diejenigen, deren `target_path`
oder `original_path` nicht mehr existiert, atomar als `status='orphan'`
markiert.

**Folgewirkung:**
- Orphan-Jobs werden aus IA-02 Candidate-Queries ausgeschlossen
  (`Job.status.in_(("done", "duplicate", "review", "processing", "error"))`
  enthält 'orphan' nicht)
- Daher keine Orphan-Logs (auch nicht auf DEBUG) mehr für diese Jobs
- Neue Filter-Option im Logs-View: `Status: Orphan` zeigt alle markierten

**Endpoint:** `POST /api/jobs/cleanup-orphans`
- `?check_immich=1` (optional) prüft auch Immich-Asset-Existenz via API
  (langsamer, default: nur lokale Pfade)
- JSON-Response mit `{scanning, check_immich}` für Fetch-Calls
- Background-Task läuft mit 50ms Pause zwischen Batches (200 Jobs/Batch)
- System-Log-Eintrag mit final count + reason wenn fertig

**JS-Handler im Logs-View:**
- Doppel-Confirm: erst Hauptaktion, dann ob Immich auch geprüft werden soll
- Button zeigt `⏳ ...` während des Calls (disabled)
- Alert mit Job-Anzahl und Hinweis auf Status-Filter
- Auto-redirect auf `/logs?tab=jobs&status=orphan` zur direkten Inspektion

**Recovery:** `error_message` dokumentiert den vorherigen Status:
`"Auto-orphaned from done (file gone) at 2026-04-07T...`. Falls die
Dateien wieder auftauchen, kann ein Operator manuell den Status
zurücksetzen.

### Performance: Pipeline-Worker Stagger reduziert

Worker-Stagger zwischen parallelen Job-Starts: **2.0s → 0.3s**.

In v2.28.x davor wartete der Worker 2 Sekunden zwischen jedem neuen Job
beim parallelen Start, um DB-Bursts zu vermeiden. Mit dem v2.28.8
Pool-Tuning (20/40 Connections) ist das nicht mehr nötig — und 2s
war zu lang: bei `slots=4` und Jobs mit ~5s Dauer war der erste Job
fertig bevor der vierte überhaupt startete, also effektiv nur 1–2
parallel statt 4. 0.3s ist genug Pause für DB-Atomic-Claims, lässt
aber alle 4 Slots in <1.5s vollaufen.

### i18n

Neue Strings in `de.json` und `en.json`:
- `logs.cleanup_orphans` / `logs.cleanup_orphans_confirm`
  / `logs.cleanup_orphans_immich` / `logs.orphan`

### Tests im Dev-Container

| Setup | Resultat |
|---|---|
| 5 done jobs mit existierenden lokalen Files | ✅ bleiben `done` |
| 5 done jobs mit fehlenden lokalen Files | 🗑️ alle 5 → `orphan` |
| 3 done jobs mit `target_path: immich:*` | ✓ bleiben `done` (kein API-Check) |
| Mit `check_immich=1`: fake immich:* IDs | 🗑️ würden via API als gone erkannt |

## v2.28.10 — 2026-04-07

### Fix: IA-02 Warnungen für orphan-Kandidaten in jeden Job-Detail

**Symptom:** Nach dem Bulk-Retry zeigte jeder neue Job mehrere Warnungen
in IA-02 vom Typ:
```
Orphaned job MA-2026-XXXX: file missing, skipping duplicate match
```

**Ursache:** Die Duplikat-Erkennung sucht im DB nach Jobs mit gleichem
file_hash oder ähnlichem pHash. Nach dem Retry-All wurden viele Files
von `/library/error/duplicates/` nach `/app/data/reprocess/` verschoben,
aber die alten DB-Einträge zeigen noch auf den ursprünglichen Pfad.
`_file_exists()` gibt False zurück, und die Pipeline loggt ein
**WARNING** für jeden Treffer — auch wenn der Orphan korrekt übersprungen
und die Pipeline normal weiterläuft.

**Fix:** Die Orphan-Meldungen werden jetzt nur noch auf **DEBUG-Level**
geloggt, nicht mehr als WARNING. Die Funktionalität ändert sich nicht
— Orphans werden weiter korrekt übersprungen, aber tauchen nicht mehr
in der system_logs Warning-Liste oder im Job-Detail auf.

Betrifft beide Stellen in `step_ia02_duplicates.py`:
- Stage 1: SHA256 exact-match Loop
- Stage 2: pHash similarity Loop

## v2.28.9 — 2026-04-07

### 🔥 Hotfix: Geocoding HTTP 429 (Nominatim Rate-Limit)

**Symptom:** Nach dem Bulk-Retry hagelte es HTTP 429 vom Nominatim-Server.
Geocoding-Step fiel reihenweise mit `RuntimeError: Nominatim HTTP 429`.

**Vier konkrete Probleme im alten Code (`step_ia03_geocoding.py`):**

1. **Kein User-Agent** — Nominatim Usage Policy verlangt einen
   identifizierenden User-Agent, sonst rate-limited oder blockiert
2. **Kein Retry bei 429** — wirft direkt RuntimeError, Job geht auf error
3. **Kein Client-Side Rate-Limit** — Nominatim erlaubt **max 1 req/s**
4. **Kein Cache** — gleiche Koordinaten (z.B. iCloud-Batch von einem Ort)
   wurden hunderte Male neu angefragt

**Fix:**

- **`USER_AGENT = "MediaAssistant/{VERSION} (self-hosted photo manager)"`**
  in allen drei Provider-Calls (Nominatim, Photon, Google)
- **Globaler asyncio-Throttle**: `_rate_lock` + `_last_request_ts`,
  enforce ≥ 1.1s zwischen Nominatim-Calls (gilt für alle parallelen
  Pipeline-Worker)
- **Retry-Helper `_http_get_with_retry()`**: max 4 Versuche bei
  HTTP 429 / 502 / 503 / 504, exponential backoff 5s → 10s → 20s.
  Wartet **mindestens** den exponential backoff, auch wenn der Server
  `Retry-After: 0` zurückgibt (das macht Nominatim bei abusive IPs)
- **In-Memory FIFO-Cache** mit ~11m Präzision (rounding auf 4 Dezimal-
  stellen), max 1024 Einträge. Bei iCloud-Batch-Imports trifft der
  Cache 90%+ der Anfragen
- **Non-fatal error handling**: Bei finalem Geocoding-Fail wird
  `{"status": "error", ...}` zurückgegeben statt RuntimeError → IA-03
  bleibt non-critical, Pipeline läuft weiter

**Tests im Dev-Container — alle grün:**

| Test | Resultat |
|---|---|
| Throttle 5× sequenziell | ✅ 4.40s (~1.1s/Call) |
| Retry-After=0 ignoriert + Backoff 5s+10s | ✅ 15.0s gesamt |
| Cache-Hit für gleiche Koordinaten | ✅ 12ms statt Network-Call |

## v2.28.8 — 2026-04-07

### 🔥 Hotfix: Retry-All erschöpfte den DB-Connection-Pool (v2.28.7 Folgebug)

**Symptome aus Production-Logs nach v2.28.7-Klick:**
```
sqlalchemy.exc.TimeoutError: QueuePool limit of size 5 overflow 10 reached, connection timed out, timeout 30.00
```
- Pipeline-Jobs scheiterten reihenweise an IA-08
- Dashboard JSON gab HTTP 500
- `PendingRollbackError` Kaskaden in zerstörten Sessions

**Root Cause:** Der v2.28.4-Endpoint feuerte für jeden errored Job ein
`asyncio.create_task(retry_job(...))`. Bei 33 parallelen Retries hat
jeder Task zwei DB-Sessions geöffnet (atomic claim + run_pipeline-claim
+ Pipeline-Steps), was den Default-Pool von 5+10=15 sofort überlief.

**Fix in zwei Schritten:**

**1. Refactor `retry_job` → `reset_job_for_retry`:**
- Neue Helper-Funktion `reset_job_for_retry()` macht NUR die Vorbereitung:
  atomic claim (error → processing), File-Move, step_result Cleanup,
  flip auf `queued`. **Ruft `run_pipeline()` NICHT auf.**
- `retry_job()` (für Single-Retry per Detail-Button) bleibt: ruft
  `reset_job_for_retry()` + dann sofort `run_pipeline()` für instant
  feedback.
- `/api/jobs/retry-all-errors` nutzt jetzt nur `reset_job_for_retry()`
  in einem **einzigen** Background-Task, der die Jobs **sequenziell**
  mit 50ms Delay zwischen jedem reseted. Der normale Pipeline-Worker
  picked die Jobs danach an seiner konfigurierten Slot-Concurrency auf.

**2. DB Pool-Tuning:**
- `pool_size`: 5 → **20**
- `max_overflow`: 10 → **40**
- `pool_timeout`: default → **60s**
- `pool_pre_ping`: True (verhindert stale connections)

Damit ~60 max. Connections, ausreichend für Worker + Bulk-Reset-Task +
Dashboard-Polling auch unter Last.

**Test im Dev-Container:**
- 30 errored Test-Jobs erstellt + Endpoint aufgerufen
- Endpoint kehrte in **138ms** zurück (vorher: blockierender Burst)
- Nach 4s alle 30 Jobs in `queued`, kein einziger TimeoutError
- Dashboard parallel weiter erreichbar (kein 500)

## v2.28.7 — 2026-04-07

### UX: "Alle Fehler retry"-Button zeigt jetzt visuelles Feedback

User-Feedback: "ich weis nicht ob er wirklich alle auf retry setzt".

**Vorher:** Click → kurzer Page-Reload, keine Bestätigung. User wusste
nicht ob 0 oder 100 Jobs retried wurden.

**Jetzt:**
1. Click → Confirm-Dialog
2. Button zeigt `⏳ ...` während die Anfrage läuft (disabled)
3. Endpoint gibt JSON `{count, debug_keys[]}` zurück (vorher nur Redirect)
4. Alert: `✅ 13 Jobs für Retry vorgemerkt. Erste IDs: MA-2026-0003, ...`
5. Erst nach OK auf dem Alert wird die Seite geladen
6. Bei `count=0` (keine Error-Jobs gefunden): klare Meldung statt
   silent reload
7. Bei HTTP-Fehler: Alert mit Status-Code, Button kommt zurück

**Endpoint-Änderung (`/api/jobs/retry-all-errors`):**
- Detection via `Accept: application/json` oder `X-Requested-With: fetch`
- Fetch-Mode → JSONResponse mit `count`, `debug_keys[]` (max 20),
  `truncated`-Flag
- Klassischer Form-POST-Fallback → 303 Redirect (rückwärtskompatibel)
- System-Log-Eintrag enthält jetzt die ersten 20 Debug-Keys als Detail

## v2.28.6 — 2026-04-07

### Fix: "Alle Fehler retry"-Button — Höhe und Funktionalität

**Problem 1 (Höhe):** Der `<button>`-Tag im POST-Form hatte eine andere
Höhe als der `<a>`-Tag des "Dry-Run Report"-Buttons, weil `.btn` keine
expliziten `font-family`, `line-height` oder `box-sizing` Properties
hatte und Browser diese für `<button>` und `<a>` unterschiedlich
defaulten.

**Problem 2 (Funktionalität):** Das Form-POST war fragil — bei manchen
Browser/Auth-Konstellationen wurde das Submit nicht ausgeführt, oder die
Redirect-Kette mit Session-Cookie ging schief.

**Fix:**
- `style.css` `.btn`: explizit `font-family: inherit`, `line-height: 1.5`,
  `box-sizing: border-box`, `vertical-align: middle` gesetzt → identische
  Box-Maße für `<a>` und `<button>` (Cache-Buster v19 → v20)
- `logs.html`: Form durch `<a href="#">` mit `onclick="retryAllErrors()"`
  ersetzt. Der JS-Handler nutzt `fetch()` mit `credentials: 'same-origin'`,
  ruft den Endpoint async auf und reloadet danach die Seite mit
  preserved Filter-State
- Confirm-Dialog wird via `tojson` filter sicher in JS gerendert (mit
  korrektem Escaping für Sonderzeichen in der i18n-Übersetzung)

Dadurch:
- Beide Buttons sind exakt gleich hoch und visuell identisch
- Click ist robust auch bei Session-Edge-Cases
- Filter-State bleibt 100% erhalten (return_url wird via JS aus
  `current_query` gebaut und an POST + window.location übergeben)

## v2.28.5 — 2026-04-07

### Fix: Log-Filter bleiben erhalten beim Tab-Wechsel und Button-Klick

Bisher gingen die gesetzten Filter (Status, Level, Suchbegriff, Page) auf
der Logs-Seite verloren, sobald man:

- Zwischen den Tabs "System-Log" und "Verarbeitungs-Log" wechselte
  (Links zeigten hardcoded auf `/logs?tab=...` ohne Filter-Params)
- Den "Alle Fehler retry"-Button (v2.28.4) drückte (Redirect ging immer
  auf `/logs?tab=jobs&status=error`, ungeachtet der vorher gesetzten Filter)

**Fix:**
- Tab-Links übernehmen jetzt alle gesetzten Filter via `non_tab_query`
- Retry-All-Endpoint akzeptiert ein verstecktes `return_url`-Form-Field
  (gefüllt aus dem aktuellen Filter-State) und nutzt sonst den Referer-Header
  als Fallback. Open-Redirect ist via Whitelist (`return_url muss /logs...
  enthalten`) abgesichert
- Pagination, Detail-Navigation und Browser-Reload waren bereits
  filter-stable und bleiben unverändert

Tests im Dev-Container — alle 4 Redirect-Szenarien grün:
1. explizite `return_url` → preserved
2. nur `Referer` Header → preserved (mit `/logs`-Extraktion)
3. weder noch → Default `/logs?tab=jobs&status=error`
4. bösartige URL `https://evil.com/` → Default (Open-Redirect-Schutz)

## v2.28.4 — 2026-04-07

### Feature: "Alle Fehler retry" Button im Logs-View

Neuer Button neben "Dry-Run Report" oben rechts auf der Logs-Seite. Klick
ruft `POST /api/jobs/retry-all-errors` auf, das alle Jobs im Status `error`
parallel über `retry_job()` neu startet. Da `retry_job` einen atomaren
Claim (`error → processing`) verwendet, ist der Endpoint sicher gegen
Doppelklicks und kann beliebig oft aufgerufen werden — derselbe Job wird
nie zweimal parallel verarbeitet.

Nach dem Klick wird der User auf `/logs?tab=jobs&status=error` umgeleitet,
damit er den Fortschritt verfolgen kann. Confirm-Dialog vor dem Trigger.

i18n: `logs.retry_all_errors` + `logs.retry_all_confirm` für DE und EN.

## v2.28.3 — 2026-04-07

### Fix: retry_job hatte Folge-Race-Window

Beim Test des v2.28.2-Fixes im Dev-Container fiel auf, dass `retry_job`
zwischen seinen zwei Commits (1. status=queued, 2. step_result aufgeräumt)
ein TOCTOU-Window hat, in dem ein paralleler Aufrufer mit *stale* step_result
claimen konnte — Pipeline würde dann IA-01 überspringen, weil der alte
Error-Eintrag noch im step_result liegt.

**Fix:** `retry_job` claimt jetzt atomar `error → processing` (transienter
Lock-State), führt die Cleanup-Operationen durch (Datei-Move, step_result
bereinigen), und flippt erst danach auf `queued`. Erst dann darf
`run_pipeline` claimen. Das verhindert sowohl parallele `retry_job`-Aufrufe
(z.B. Doppelklick / mehrere Browser-Tabs) als auch die Race mit dem Worker.

### Test Suite: 4 neue Race-Condition-Tests in `test_duplicate_fix.py`

- **Test 5:** 10 parallele `run_pipeline()` für denselben queued Job → exakt
  1 Ausführung, 9 mit `already claimed` geblockt, exakt 1 IA-01 Error-Log
- **Test 6:** `run_pipeline()` auf Job mit Status `done` ist No-op
- **Test 7:** `retry_job()` parallel zu 5× `run_pipeline()` → nur retry_job
  läuft, IA-01 wird tatsächlich frisch ausgeführt (kein stale Reuse)
- **Test 8:** 5 parallele `retry_job()`-Aufrufe → exakt 1 erfolgreich, 4
  geben False zurück

Alle 26 Tests im Dev-Container grün (`docker exec mediaassistant-dev
python3 /app/test_duplicate_fix.py`).

## v2.28.2 — 2026-04-07

### Fix: Race-Condition — derselbe Job wurde von mehreren Pipeline-Instanzen parallel verarbeitet

**Root Cause:** `run_pipeline()` hatte keinen atomaren Schutz gegen den Übergang
`queued → processing`. Da `run_pipeline` von 5 Stellen aufgerufen wird (Worker,
`retry_job`, `_poll_immich`, Startup-Resume, Duplikate-Router), konnten zwei
Aufrufer denselben Job gleichzeitig starten — z.B. Worker selektiert einen
Job, der gleichzeitig per API-Retry wiederaufgenommen wird. Beide Pipelines
schrieben dann parallel in dieselben Dateien:

- IA-07 schlug mit `XMP Sidecar already exists` fehl, weil Run B die Datei
  vorfand, die Run A gerade geschrieben hatte
- IA-08 schlug mit `File disappeared before upload` fehl, weil Run A die
  Quelldatei nach Immich-Upload bereits gelöscht hatte
- IA-01 schlug mit `ExifTool File not found` fehl aus demselben Grund

In den Logs sichtbar als doppelte `Pipeline done`-Einträge mit
unterschiedlichen Tag-Counts für dieselbe debug_key, sowie Jobs mit Status
`done`, deren `error_message`-Feld trotzdem einen IA-07-Traceback enthielt.
**~30 betroffene Jobs / 120 inkonsistente error_messages über 2 Tage.**

**Fix:** Atomarer Claim am Anfang von `run_pipeline` via `UPDATE jobs SET
status='processing' WHERE id=? AND status='queued'`. Nur der Aufrufer mit
`rowcount == 1` läuft weiter; alle anderen brechen sofort ab.

### Fix: Symptom-Pflaster zurückgebaut

Mit dem echten Race-Fix sind die folgenden Workarounds aus v2.28.0/v2.27.x
nicht mehr nötig und wurden entfernt:

- `step_ia07_exif_write.py`: pre-delete des XMP-Sidecars vor dem ExifTool-Aufruf
  (war ein TOCTOU-Pflaster für die Race)
- `step_ia08_sort.py`: `os.path.exists`-Check vor Immich-Upload und Library-Move
  (war ebenfalls ein TOCTOU-Pflaster)

Falls echte Filesystem-Probleme auftreten, sollen Fehler aus `upload_asset`
oder `safe_move` direkt durchgereicht werden — die irreführende Meldung
"file disappeared … or was moved by another process" wurde ohnehin durch die
Race ausgelöst, nicht durch externe Prozesse.

### Hinweis

Das Startup-Resume in `filewatcher.py` setzt jetzt `status='queued'` bevor es
`run_pipeline` aufruft, damit der atomare Claim zugreift.

## v2.28.1 — 2026-04-05

### UI: Durchsatz als Grid-Karten statt Inline-Balken

- Durchsatz-Anzeige (Dateien/Min, /Std, /24h) als 3 einzelne Karten im Grid-Layout
- Konsistenter mit dem Stats-Grid darüber

## v2.28.0 — 2026-04-05

### Feature: Durchsatz-Anzeige & ETA auf dem Dashboard (#41)

- Neuer Throughput-Balken unter den Stats-Karten zeigt:
  - Dateien/Min (letzte 5 Minuten)
  - Dateien/Std (letzte Stunde)
  - Dateien gesamt (letzte 24 Stunden)
- **ETA bei wartenden Jobs:** Bei der "Wartend"-Karte wird die geschätzte Restzeit angezeigt (z.B. "~50 Min", "~5.6 Std"), berechnet aus aktuellem Durchsatz und Anzahl wartender Jobs
- Wird automatisch via Live-Polling aktualisiert
- i18n-Unterstützung für DE und EN

### Fix: UnicodeDecodeError in ExifTool-Aufrufen (#38)

- Alle `subprocess.run(..., text=True)` Aufrufe durch manuelle `decode('utf-8', errors='replace')` ersetzt
- Betrifft: IA-01 (EXIF Read), IA-07 (EXIF Write), Duplikat-Merge, API Health-Check
- Verhindert Crash bei Nicht-UTF-8-Bytes in ExifTool stderr

### Fix: Immich Upload Retry bei 5xx (#39)

- Upload versucht bei HTTP 5xx bis zu 3 Retries mit Backoff (30s, 60s, 120s)
- File-Handles werden pro Retry neu geöffnet
- Jeder Retry wird geloggt (System-Log + Python-Logger)

### Fix: Log-Filter geht verloren beim Zurücknavigieren (#40)

- Filter-Parameter (Status, Suche, Seite) werden als URL-Params an die Detail-Ansicht weitergereicht
- Zurück-Button in der Detail-Ansicht stellt den Filter wieder her

## v2.27.5 — 2026-04-05

### Fix: Duplikate fälschlicherweise bis IA-08 weitergeleitet (#38)

- **Ursache:** Wenn nach dem Verschieben einer Duplikat-Datei das Aufräumen leerer Ordner fehlschlug, wurde IA-02 als "unkritischer Fehler" übersprungen. Die Pipeline lief weiter bis IA-08, wo die bereits verschobene Datei nicht mehr gefunden wurde → "File disappeared before upload".
- **Fix 1:** Cleanup in `_handle_duplicate` ist jetzt in try-except gewrappt — ein Fehler beim Aufräumen kann nicht mehr die Duplikat-Erkennung sabotieren.
- **Fix 2:** Fallback in der Pipeline: Wenn IA-02 fehlschlägt aber `job.status == "duplicate"` bereits gesetzt ist, wird die Pipeline korrekt als Duplikat beendet.

## v2.27.2 — 2026-04-04

### Fix: XMP Sidecar "already exists" bei Retry

- Bestehende `.xmp` Sidecar-Datei wird vor dem Schreiben gelöscht (z.B. von einem früheren fehlgeschlagenen Lauf)

## v2.27.1 — 2026-04-04

### Fix: debug_key Kollision ab 10000 Jobs

- **Ursache:** `MAX(debug_key)` ist ein String-Vergleich in SQLite. `MA-2026-9999` ist alphabetisch grösser als `MA-2026-10000` (weil `9` > `1`). Der Counter las immer 9999, inkrementierte auf 10000, kollidierte mit dem existierenden Key.
- **Fix:** `CAST(SUBSTR(debug_key, N) AS INTEGER)` — numerischer MAX statt String-MAX.
- Betrifft nur Systeme mit >9999 Jobs pro Jahr.

## v2.27.0 — 2026-04-04

### Stabilität & Performance bei grossen Imports (#28-#35)

- **Immich Streaming Download** (#28/#21) — Downloads werden jetzt in 1 MB Chunks auf Disk geschrieben statt komplett in den RAM geladen. Verhindert OOM bei grossen Videos (1-4 GB).
- **SQLite Timeout 120s** (#29/#22) — Timeout von 30s auf 120s erhöht (connect_args + busy_timeout). Verhindert "Database is locked" bei vielen parallelen Pipeline-Workers.
- **Batch-ExifTool mit 100er-Limit** (#30/#23) — ExifTool-Aufrufe werden in Batches von max. 100 Dateien aufgeteilt. Verhindert Command-Line-Overflow bei 1000+ Dateien. Dynamischer Timeout (2s pro Datei).
- **ExifTool Timeout dynamisch** (#31/#24) — IA-01 ExifTool-Timeout basiert jetzt auf Dateigrösse (30s Base + 1s pro 10 MB). Grosse RAW-Dateien (>500 MB) scheitern nicht mehr.
- **Immich Temp-Dirs Cleanup** (#32/#25) — IA-10 Cleanup räumt leere `ma_immich_*` Temp-Verzeichnisse auf (war bereits teilweise implementiert, jetzt mit Error-Handling).
- **Composite-Indexes** (#33/#26) — Neue Indexes `(file_hash, status)`, `(phash, status)`, `(status, created_at)` für schnellere Queries bei 150k+ Jobs.
- **Cleanup Error-Handling** (#34/#27) — IA-10 Cleanup crasht nicht mehr bei gesperrten Dateien (try/except pro Datei, Warnung statt Fehler).
- **Sidecar File-Handle-Leak** (#35/#28) — `upload_asset()` nutzt jetzt `contextlib.ExitStack` für garantiertes Schliessen aller File-Handles bei Netzwerk-Timeouts.

## v2.26.3 — 2026-04-04

### Fix: debug_key Kollision trotz Lock bei hoher Last

- **Ursache:** `asyncio.Lock` schützte die MAX-Query + INSERT Sequenz, aber bei hoher DB-Last (200 GB Import + Immich-Poll gleichzeitig) konnte SQLite die Session nicht schnell genug committen. Die nächste Query sah den gleichen MAX-Wert.
- **Fix:** In-Memory-Counter ersetzt die DB-Query. Counter wird einmalig aus der DB initialisiert, danach nur noch im Speicher inkrementiert. Keine zwei Coroutines können jemals den gleichen Wert bekommen.
- Bei IntegrityError (z.B. nach Container-Restart mit veraltetem Counter) wird der Counter automatisch aus der DB re-initialisiert.

## v2.26.2 — 2026-04-04

### Fix: debug_key Kollision bei vielen gleichzeitigen Dateien

- **Race Condition** — wenn viele Dateien gleichzeitig eintreffen (z.B. Immich-Poll mit 60+ Assets), fragten alle Coroutines gleichzeitig `MAX(debug_key)` ab und erhielten denselben Wert. Das führte zu Endlos-Kollisionen und alle Jobs scheiterten nach 10 Versuchen.
- **Fix:** `asyncio.Lock` serialisiert die debug_key-Generierung. Key-Vergabe + INSERT erfolgen atomar — Kollisionen sind ausgeschlossen.
- Retry-Loop entfernt (nicht mehr nötig)

## v2.26.1 — 2026-04-04

### Video-Vorschau in Duplikat- und Review-Ansicht (#24)

- **Video-Thumbnails** — ffmpeg extrahiert ein Frame (bei Sekunde 1) und liefert es als JPEG-Thumbnail
- Funktioniert für MP4, MOV, AVI, MKV, WebM, M4V, MTS
- Gilt für beide Ansichten: Duplikat-Review und manuelle Review-Seite

## v2.26.0 — 2026-04-04

### Duplikat-Ansicht: Performance, Metadaten-Merge & Bestätigungsdialog (#25, #27)

- **Performance:** Batch-ExifTool — alle Dateien einer Gruppe werden in einem einzigen ExifTool-Aufruf gelesen statt einzeln (deutlich schneller bei vielen Duplikaten)
- **Performance:** Paginierte API (`GET /api/duplicates/groups?page=1&per_page=10`) — nur die ersten 10 Gruppen werden beim Laden der Seite abgefragt, weitere per "Mehr laden"-Button
- **Metadaten-Merge** — neuer Endpoint `POST /api/duplicates/merge-metadata` überträgt fehlende Metadaten (GPS, Datum, Kamera, Keywords, Beschreibung) vom Duplikat auf die behaltene Datei
- **Metadaten-Differenz** — in der Duplikat-Ansicht werden Felder visuell hervorgehoben (grün), die bei einem Mitglied vorhanden sind, beim anderen aber fehlen. Badge "+Mehr Metadaten" zeigt auf einen Blick, welche Datei reichere Daten hat
- **Merge-Button** — pro Karte ein "Metadaten übernehmen ← Dateiname"-Button, wenn die andere Datei fehlende Felder ergänzen kann
- **Bestätigungsdialog ausschaltbar** — neues Setting `duplikat.skip_confirm` in den Duplikat-Einstellungen: deaktiviert die Sicherheitsabfrage für Behalten, Löschen und "Kein Duplikat"
- Duplikat-Gruppen-Template als Partial (`_dup_group.html`) extrahiert
- i18n: DE + EN für alle neuen Texte

## v2.25.10 — 2026-04-04

### Optionen-Übersicht im Eingangsverzeichnisse-Bereich

- **Ausklapp-Info** unter den Eingangsverzeichnissen erklärt alle Inbox-Optionen (Immich, Ordner-Tags, Dry-Run, Aktiv) und wann Änderungen übernommen werden
- Ordner-Tags: sofort (Runtime-Prüfung), Immich/Dry-Run: bei Job-Erstellung, Aktiv: beim nächsten Scan
- i18n: DE + EN

## v2.25.9 — 2026-04-04

### Fix: Inbox folder_tags Einstellung wird live nachgelesen

- **Runtime-Prüfung** — IA-07 und IA-08 lesen die `folder_tags` Einstellung der Inbox jetzt direkt aus der Datenbank statt den bei Job-Erstellung gespeicherten Wert zu verwenden
- Umschalten der Inbox-Option greift sofort, auch für bereits erstellte Jobs in der Queue
- Prüft sowohl das globale Modul `ordner_tags` als auch die Inbox-Einstellung zur Laufzeit

## v2.25.8 — 2026-04-04

### Album-Logging im IA-08 Ergebnis

- **`immich_albums_added`** — neues Feld im IA-08 Step-Result zeigt welche Alben bei der Verarbeitung erstellt/zugewiesen wurden
- `upload_asset()` gibt jetzt die Namen der hinzugefügten Alben im Response zurück
- Betrifft beide Upload-Pfade: Webhook (Replace) und normaler Immich-Upload

## v2.25.7 — 2026-04-04

### Fix: Ordner-Tags werden trotz deaktiviertem Modul erstellt

- **Modul-Prüfung zur Laufzeit** — IA-07 (EXIF-Tags) und IA-08 (Immich-Alben) prüfen jetzt zusätzlich ob das Modul `ordner_tags` zur Pipeline-Laufzeit noch aktiv ist
- Zuvor wurde nur `job.folder_tags` geprüft (zum Zeitpunkt der Job-Erstellung gesetzt), sodass bei nachträglicher Deaktivierung des Moduls trotzdem Ordner-Tags und Immich-Alben erstellt wurden
- Betrifft: EXIF/XMP-Keywords aus Ordnernamen und Immich-Album-Erstellung aus Ordnerstruktur

## v2.25.6 — 2026-04-03

### Fix: Race Condition bei paralleler Verzeichnis-Bereinigung

- **_cleanup_empty_dirs absturzsicher** — wenn parallele Jobs Dateien im gleichen Verzeichnis verarbeiten, konnte ein Job das Verzeichnis löschen während ein anderer noch darauf zugriff
- Prüft jetzt ob das Verzeichnis noch existiert bevor es gelöscht wird
- FileNotFoundError wird sauber abgefangen statt die Pipeline zu unterbrechen

## v2.25.5 — 2026-04-03

### Fix: FileNotFoundError nach Immich-Upload

- **Quelldatei-Löschung absturzsicher** — wenn die Quelldatei bereits entfernt wurde (z.B. durch parallelen Job), wird dies sauber protokolliert statt einen Fehler auszulösen

## v2.25.4 — 2026-04-03

### Kontinuierlicher Worker-Pool

- **Gleichmässige Lastverteilung** — Jobs werden sofort nachgefüllt wenn ein Slot frei wird, statt auf den ganzen Batch zu warten
- Vorher: Start N → warte auf alle → Start N (Burst-Idle-Muster)
- Nachher: Slot frei → nächster Job startet sofort (kontinuierlich)

## v2.25.3 — 2026-04-03

### Fix: Multi-Slot Semaphore

- **Slot-Anzahl wird jetzt korrekt angewendet** — Semaphore wird bei Änderung der Slot-Konfiguration neu erstellt
- Zuvor blieb der Semaphore auf dem initialen Wert (1) stecken, unabhängig von der Einstellung

## v2.25.2 — 2026-04-03

### Stabilität & zeitversetzter Start

- **Zeitversetzter Job-Start** — parallele Jobs starten 2s versetzt statt alle gleichzeitig, reduziert Lastspitzen auf KI-Backend und SQLite
- **DB-Lock Recovery** — Filewatcher bleibt nicht mehr hängen wenn SQLite bei paralleler Verarbeitung kurzzeitig gesperrt ist
- **Immich Upload Fehlerbehandlung** — ungültige Upload-Ergebnisse werden sauber als Fehler gemeldet statt die Pipeline zu blockieren

## v2.25.1 — 2026-04-03

### Dashboard: KI-Status zusammengefasst

- **Dashboard zeigt einen einzelnen KI-Kasten** mit Verbindungsstatus `(X/Y)` statt zwei separate Module
  - `(0/0)` = keine KI aktiviert, `(1/1)` = 1 von 1 verbunden, `(1/2)` = 1 von 2 verbunden, etc.
- **Konfigurierbare Slots pro Backend** — `ai.slots` / `ai2.slots` (1–16) für parallele Verarbeitung
- **Pipeline verarbeitet mehrere Bilder gleichzeitig** entsprechend der verfügbaren Slots

## v2.25.0 — 2026-04-03

### Zweites KI-Backend für parallele Verarbeitung

- **Multi-Backend Load Balancing** — optional ein zweites OpenAI-kompatibles KI-Backend konfigurierbar
  - Bilder werden automatisch dem gerade freien Backend zugewiesen
  - Wenn beide Backends beschäftigt sind, wird auf das nächste freie gewartet
  - Funktioniert für KI-Analyse (IA-05) und OCR (IA-06)
  - Kein zweites Backend konfiguriert = Verhalten wie bisher (single backend)
- **Konfiguration über Setup-Wizard und Einstellungsseite** — URL, Modell und API Key für Backend 2
- **Umgebungsvariablen** — `AI2_BACKEND_URL`, `AI2_MODEL`, `AI2_API_KEY`

## v2.18.0 — 2026-04-02

### XMP-Sidecar-Modus + Einstellungen neu geordnet

- **Neuer Metadaten-Schreibmodus: XMP-Sidecar** — optionale Alternative zum direkten Schreiben in die Datei
  - Originaldatei bleibt komplett unverändert (Datei-Hash ändert sich nicht)
  - Separate `.xmp`-Sidecar-Datei wird neben dem Original erstellt (z.B. `foto.jpg` → `foto.jpg.xmp`)
  - Bei neuen Immich-Uploads wird die Sidecar-Datei als `sidecarData` mitgesendet
  - Bei bestehenden Immich-Assets (Polling/Webhook) wird **kein Re-Upload** durchgeführt — Tags werden nur via Immich-API gesetzt
  - Bei lokaler Dateiablage wird die Sidecar-Datei neben die Bilddatei in die Bibliothek verschoben
  - Ideal für Handy-App-Synchronisierung, da sich der Datei-Hash nicht ändert
  - Bestehender Modus (direkt in Datei schreiben) bleibt Standard und unverändert
- **Einstellungsseite neu geordnet** — logischer Aufbau entlang der Pipeline:
  - Eingang: Eingangsverzeichnisse → Filewatcher
  - Klassifikation: Sortier-Regeln → Ziel-Ablage
  - Verarbeitung: Duplikate → Geocoding → KI → Video-Thumbnails → OCR → Ordner-Tags
  - Ausgabe: Metadaten-Schreibmodus → Immich
  - System: SMTP → Darstellung
- **Detailliertere Beschreibungen** für alle Einstellungs-Sektionen — jede Option erklärt jetzt klar was sie bewirkt, wie sie wirkt und welche Abhängigkeiten bestehen
- Betroffene Dateien: `step_ia07_exif_write.py`, `immich_client.py`, `step_ia08_sort.py`, `step_ia10_cleanup.py`, `config.py`, `routers/settings.py`, `settings.html`, `de.json`, `en.json`

## v2.17.5 — 2026-04-02

### Video-Tags + vollständige Format-Kompatibilität

- MP4/MOV-Videos können jetzt auch Tags erhalten (XMP Subject)
- Format-aware Tag-Schreibung für alle unterstützten Formate:
  - JPEG/PNG/TIFF/DNG → `Keywords` (IPTC)
  - HEIC/HEIF/WebP/MP4/MOV → `Subject` (XMP dc:subject)
- XPComment wird bei MP4/MOV übersprungen (nicht unterstützt)
- Format-Mismatch-Erkennung um MP4/MOV erweitert
- Alle 8 Formate getestet: Tags + Description in Immich verifiziert ✓

## v2.17.4 — 2026-04-02

### HEIC-Tag-Schreibung repariert

- HEIC/HEIF/PNG/WebP unterstützen kein IPTC — `Keywords+=` hat bei diesen Formaten nichts geschrieben
- IA-07 erkennt jetzt das Format und wählt das passende Tag-Feld:
  - JPEG/TIFF/DNG → `Keywords` (IPTC)
  - HEIC/HEIF/PNG/WebP → `Subject` (XMP dc:subject)
- Immich liest beide Felder korrekt aus und erstellt Tags

## v2.17.3 — 2026-04-02

### EXIF-Tags: nur Keywords schreiben

- IA-07 schreibt Tags nur noch in `Keywords` (IPTC) statt in 4 Felder (Keywords, Subject, TagsList, HierarchicalSubject)
- Die zusätzlichen Felder wurden als vermeintlicher Immich-Fix in v2.16.4 hinzugefügt, der echte Fix war aber die Tag-Wait-Logik (v2.16.5)
- Reduziert Dateigrösse und vermeidet doppelte/vierfache Tag-Einträge in EXIF-Metadaten

## v2.17.2 — 2026-04-02

### Ordner-Tags als globales Modul

- Ordner-Tags fehlte als Modul im Dashboard und in den Einstellungen
- Neues Modul `ordner_tags` in `DEFAULT_MODULES`, Dashboard, Settings und Filewatcher
- Globaler Modul-Toggle deaktiviert Ordner-Tags auch wenn pro Inbox aktiviert
- Toggle in Einstellungen zwischen OCR und SMTP hinzugefügt
- i18n-Übersetzungen (DE/EN) für Modul-Beschreibung und Hinweistext

## v2.17.1 — 2026-04-02

### Bugfixes aus exotischen Tests

**GPS-Koordinaten bei Longitude/Latitude 0 ignoriert**
- `step_ia01_exif.py`: `bool(0)` war `False` → GPS am Äquator/Greenwich-Meridian wurde als "kein GPS" behandelt
- `step_ia03_geocoding.py`: `if not lat or not lon:` war falsy bei 0 → jetzt `if lat is None or lon is None:`
- GPS-Koordinaten werden jetzt validiert (lat: -90 bis 90, lon: -180 bis 180)

**Format/Extension-Mismatch verursacht Pipeline-Fehler**
- `step_ia07_exif_write.py`: Dateien mit falscher Extension (z.B. JPG als .png) werden jetzt erkannt
- ExifTool Write wird übersprungen statt mit Fehler abzubrechen
- Mismatch wird als "skipped" mit erklärender Meldung geloggt

**Settings-Save akzeptiert partielle/bösartige Formulardaten (kritisch)**
- Partielle POST-Requests konnten alle Module deaktivieren und Konfiguration löschen
- Neuer `_form_token` Guard: nur vollständige Formular-Submits werden verarbeitet
- Input-Sanitisierung gegen XSS (HTML-Escaping) für alle Text-Felder

## v2.17.0 — 2026-04-01

### Synology-Kompatibilität & neue Features

**Issue #11: Inbox-Ordner werden auf Synology nicht gelöscht**
- `@eaDir` (Synology Metadaten), `.DS_Store` (macOS), `Thumbs.db` (Windows) werden beim Aufräumen ignoriert
- Ordner mit nur diesen Systemdateien gelten als leer und werden gelöscht
- Auch nach Duplikat-Erkennung (IA-02) werden leere Inbox-Ordner jetzt aufgeräumt
- Filewatcher überspringt `@eaDir`, `.synology`, `#recycle` Verzeichnisse beim Scannen

**Issue #12: Ordnertag generiert kein Album in Immich**
- Album-Erstellung aus Inbox-Ordnerstruktur funktioniert jetzt auch im Webhook/Polling-Route
- Bisher wurde `upload_asset` im Webhook-Pfad ohne `album_names` aufgerufen

**Issue #13: Filter für Dateien die nicht verarbeitet werden sollen**
- Neuer Zieltyp "Überspringen" in den Sortier-Regeln
- Dateien die einer Skip-Regel entsprechen werden nicht verarbeitet und bleiben in der Inbox
- Übersprungene Dateien werden beim nächsten Scan nicht erneut aufgenommen
- Im UI als "⛔ Überspringen (nicht verarbeiten)" auswählbar (DE/EN)

**Issue #14: PNG-Bilder im Archiv nicht in Immich sichtbar**
- Fallback-Archiv-Logik für Kategorien ohne DB-Eintrag korrigiert: erkennt jetzt `sourceless_foto`/`sourceless_video` korrekt (vorher nur `sourceless`)

## v2.16.6 — 2026-04-01

### Bugfix: Immich-Tags auf Synology verloren (Wait-Logik verbessert)
- Wartet jetzt explizit bis Immich **Tags aus der Datei gelesen** hat (nicht nur Thumbnail/EXIF)
- Polling alle 3s, max 60s Timeout — reicht für langsame Systeme (Synology NAS)
- v2.16.5 wartete nur auf `thumbhash`+`make`, was auf Synology zu früh auslöste

## v2.16.5 — 2026-04-01

### Bugfix: Immich-Tags gehen nach Upload verloren
- IA-08 wartet jetzt bis Immich das Asset fertig verarbeitet hat (Thumbnail + EXIF), bevor Tags per API gesetzt werden
- Tags die Immich bereits aus der Datei (`TagsList`) gelesen hat, werden nicht nochmal per API gesetzt — keine Duplikate
- Ursache: Immich's Hintergrund-Verarbeitung überschrieb Tag-Zuordnungen die zu früh nach dem Upload gesetzt wurden

## v2.16.4 — 2026-04-01

### Bugfix: pHash-Berechnung für HEIC/HEIF
- HEIC/HEIF-Dateien erhalten jetzt einen pHash dank `pillow-heif` als Pillow-Plugin
- Bisher lieferte `Image.open()` einen Fehler für HEIC, und der ExifTool-Fallback war nur für RAW-Formate aktiv
- Neue Dependency: `pillow-heif>=0.18` in `requirements.txt`

## v2.16.3 — 2026-04-01

### EXIF: Zusätzliche XMP-Tag-Felder für Immich-Kompatibilität
- IA-07 schreibt Tags jetzt in **vier Felder**: `Keywords` (IPTC), `Subject` (XMP), `TagsList` (digiKam/Immich), `HierarchicalSubject` (Lightroom)
- Immich liest primär `TagsList` und `HierarchicalSubject` — diese fehlten bisher

## v2.16.2 — 2026-04-01

### Bugfix: Rollback bei fehlgeschlagenem Copy/Delete
- Wenn `copy_asset_metadata` oder `delete_asset` fehlschlägt, wird das neu hochgeladene Asset automatisch gelöscht — verhindert Duplikat-Loops im Polling-Mode
- Duplikat-Status von `upload_asset` wird geprüft bevor Copy/Delete ausgeführt wird

## v2.16.1 — 2026-04-01

### Bugfix: copy_asset_metadata API Felder
- Fix: Immich erwartet `sourceId`/`targetId` statt `from`/`to` im Copy-Endpoint

## v2.16.0 — 2026-04-01

### Immich: replace_asset durch Upload+Copy+Delete ersetzt
- **Deprecated `replace_asset()` entfernt**: `PUT /api/assets/{id}/original` wurde in Immich v1.142.0 deprecated und erzeugte `+1` Dateien auf Synology/btrfs
- **Neuer 3-Schritt-Workflow** für Polling-Mode (wie [lrc-immich-plugin PR #84](https://github.com/bmachek/lrc-immich-plugin/pull/84)):
  1. `upload_asset()` — getaggte Datei als neues Asset hochladen
  2. `copy_asset_metadata()` — Albums, Favoriten, Gesichter, Stacks vom alten auf neues Asset kopieren (`PUT /api/assets/copy`)
  3. `delete_asset()` — altes Asset löschen (`DELETE /api/assets` mit `force: true`)
- Kein `+1` Suffix mehr, keine verwaisten Dateien im Papierkorb

## v2.15.1 — 2026-04-01

### Bugfix: ExifTool auf Synology/btrfs
- **`-overwrite_original_in_place`** statt `-overwrite_original`: Bewahrt die Inode auf btrfs-Dateisystemen — verhindert dass Immich die Datei als neu erkennt (DELETE+CREATE → nur MODIFY Event)
- **`-P` Flag** hinzugefügt: Bewahrt Datei-Timestamps, reduziert unnötige Immich-Scan-Trigger
- Behebt Duplikat-Problem beim Betrieb auf Synology NAS

## v2.10.0 — 2026-03-31

### NSFW-Erkennung
- **KI erkennt nicht-jugendfreie Inhalte**: Neues `nsfw`-Feld in der KI-Antwort
- **Immich: Gesperrter Ordner**: NSFW-Assets werden automatisch in den gesperrten Ordner verschoben (`visibility: locked`)
- Funktioniert im Upload-Pfad (Inbox → Immich) und Polling-Pfad (Immich → Pipeline)
- Locked hat Vorrang vor Archivierung

### Ordner-Tags überarbeitet
- **Einzelwort-Tags**: Ordnernamen werden in Wörter aufgesplittet (`Ferien/Mallorca 2025/` → `Ferien`, `Mallorca`, `2025`)
- **Zusammengesetzter Tag**: Zusätzlich kombinierter Tag aus dem Gesamtpfad (`Ferien Mallorca 2025`)
- **`album:`-Prefix entfernt**: Kein `album:`-Prefix mehr in EXIF-Keywords

### Stabilität
- **Immich Polling-Loop behoben**: Nach `replace_asset` erhielt das Asset eine neue ID, was zu endloser Wiederverarbeitung führte. Jetzt wird SHA256-Hash nach Download geprüft
- **Reprocess-Verzeichnis**: Dateien werden nie zurück in die Inbox verschoben. Retry und Duplikat-Keep nutzen `/app/data/reprocess/`
- **Duplikat-Keep Fix**: file_hash wird auf gelöschten Group-Members genullt, damit IA-02 sie nicht erneut matcht

## v2.9.0 — 2026-03-31

### Video-Kategorien & Medientyp-Filter
- **Sorting Rules mit Medientyp-Filter**: Jede Regel kann auf Bilder, Videos oder Alle eingeschränkt werden — ermöglicht getrennte Regeln für Bilder und Videos
- **Separate Video-Kategorien**: `sourceless_foto`/`sourceless_video` und `personliches_foto`/`personliches_video` statt gemeinsamer Kategorien
- **Video Pre-Classification**: Videos erhalten korrekte Vorklassifikation (z.B. "Persönliches Video" statt "Persönliches Foto")
- **AI-Prompt für Videos**: Separate Beispiele für Bild- und Video-Quellen (Kameravideo, Drohnenvideo etc.)

### Video-Duplikaterkennung (pHash)
- **pHash aus Video-Frames**: Durchschnitts-pHash wird aus den IA-04 Thumbnail-Frames berechnet (kein zusätzlicher Rechenaufwand)
- **Re-encoded Videos erkannt**: Videos mit anderem Codec/Bitrate aber gleichem Inhalt werden als "similar" Duplikat erkannt
- **Post-IA-04 Check**: pHash-Duplikatprüfung läuft nach Frame-Extraktion als zweiter Check

### Duplikat-Review: Volle Pipeline beim Behalten
- **"Behalten" startet Pipeline nach**: Behaltene Duplikate durchlaufen die volle Pipeline (KI-Analyse, Tags schreiben, Sortierung/Immich-Upload) statt direkt verschoben zu werden
- **Funktioniert für alle Modi**: Lokale Ablage und Immich-Upload, Bilder und Videos

### Inbox-Garantie
- **Nichts bleibt unbeachtet**: Dateien die noch in der Inbox liegen werden immer verarbeitet — egal ob schon ein Done/Duplikat-Job existiert
- **Pipeline entscheidet**: Der Filewatcher ignoriert keine Dateien mehr; IA-02 erkennt Duplikate korrekt

### Stabilität
- **Retry-Counter**: Jobs die beim Container-Neustart in "processing" hängen, werden max. 3× versucht — danach Status "error" statt Endlosschleife
- **Config-Crash-Resilience**: Ungültiges JSON in Config-Werten führt nicht mehr zum Internal Server Error
- **Immich Tag-Fix**: HTTP 400 (statt nur 409) wird korrekt als "Tag existiert bereits" behandelt — alle Tags werden zugewiesen

### NSFW-Erkennung
- **KI-Prompt um `nsfw`-Feld erweitert**: Die KI erkennt nicht-jugendfreie Inhalte automatisch
- **Immich: Gesperrter Ordner**: NSFW-Bilder/Videos werden in den gesperrten Ordner verschoben (`visibility: locked`)
- **Locked hat Vorrang** vor Archivierung — ein NSFW-Bild wird nicht archiviert, sondern gesperrt
- Funktioniert sowohl im Upload-Pfad (Inbox → Immich) als auch im Polling-Pfad (Immich → Pipeline)

### Ordner-Tags
- **Einzelwort-Tags**: Ordnernamen werden in einzelne Wörter aufgesplittet (`Ferien/Spanien 2024/` → `Ferien`, `Spanien`, `2024`)
- **Zusammengesetzter Tag**: Zusätzlich wird ein kombinierter Tag aus dem gesamten Pfad erstellt (`Ferien Spanien 2024`)
- **`album:`-Prefix entfernt**: Tags enthalten kein `album:`-Prefix mehr

### Immich Polling Fix
- **Duplikat-Loop behoben**: Nach `replace_asset` erhält das Asset eine neue ID — der Poller erkannte es als "neues Asset" und verarbeitete es endlos. Jetzt wird auch der SHA256-Hash nach dem Download geprüft

### UI
- **"Jetzt scannen" und "Dry-Run Report" Buttons** nach oben neben Seitentitel verschoben

## v2.8.0 — 2026-03-31

### Dynamische KI-Klassifikation & DB-gesteuerte Kategorien
- **Statische Regeln primär, KI ergänzt**: Sortier-Regeln werden immer zuerst ausgewertet. Die KI prüft anschliessend ALLE Dateien und kann das Ergebnis korrigieren (z.B. ein persönliches Foto aus «Sourceless» retten)
- **Kategorien aus Datenbank**: Alle Kategorien (Ziel-Ablagen) kommen dynamisch aus der `library_categories`-Tabelle — keine hardcodierten Kategorie-Werte mehr im Code
- **KI-Prompt dynamisch**: Verfügbare Kategorien werden aus der DB geladen und dem AI-Prompt als Kontext übergeben, inkl. Vor-Klassifikation durch statische Regeln
- **Drei KI-Ausgabefelder**: `type` (Kategorie-Key aus DB), `source` (Herkunft wie Meme/Kamerafoto/Internetbild), `tags` (beschreibende Tags wie Landschaft, Tier, Haus)
- **Tag-Strategie überarbeitet**:
  - IA-07 schreibt AI-Tags + Source als EXIF-Keywords
  - IA-08 schreibt Kategorie-Label + Source als EXIF-Keywords
  - Keine doppelten Tags durch statische Regeln
- **Review-Seite dynamisch**: Klassifikations-Buttons werden aus der DB geladen statt hardcodiert
- **OCR Smart-Modus**: Verwendet AI `source`-Feld statt hardcodierter Typen für die Relevanzprüfung
- **Immich-Archivierung**: Pro Kategorie konfigurierbar in der Ziel-Ablage (DB-Feld `immich_archive`)
- **i18n aktualisiert**: Beschreibungen der Sortier-Regeln spiegeln den neuen Ablauf wider

## v2.7.0 — 2026-03-31

### Settings UI Redesign & EXIF Expression Engine
- **EXIF-Ausdrücke**: Neue Bedingung `exif_expression` für Sortier-Regeln mit Operatoren (`==`, `!=`, `~`, `!~`) und Verknüpfungen (`&` AND, `|` OR)
- **Nested-Form-Fix**: Delete/Add-Buttons in Einstellungen verwenden JavaScript statt verschachtelter HTML-Formulare
- **Immich-Archiv-Toggle**: Pro Ziel-Ablage konfigurierbar ob Dateien in Immich archiviert werden
- **Alte Bedingungen entfernt**: `exif_empty` und `exif_contains` durch `exif_expression` ersetzt

## v2.6.0 — 2026-03-31

### Schedule-Modus Enforcement
- **Zeitfenster-Modus**: Filewatcher verarbeitet nur innerhalb des konfigurierten Zeitfensters (z.B. 22:00–06:00), unterstützt Overnight-Fenster
- **Geplanter Modus**: Verarbeitung nur an bestimmten Wochentagen zu einer festen Uhrzeit (z.B. Mo–Fr 23:00)
- **Manueller Modus**: Keine automatische Verarbeitung — nur über "Jetzt scannen" Button im Dashboard
- **Kontinuierlich**: Wie bisher, 24/7 Verarbeitung
- Neuer API-Endpoint `POST /api/trigger-scan` für manuellen Scan-Trigger
- "Jetzt scannen" Button im Dashboard (funktioniert unabhängig vom Modus)

### Sortier-Regeln
- Editierbare Sortier-Regeln im Webinterface (Einstellungen → Sortier-Regeln)
- Bedingungen: Dateiname enthält, EXIF leer, EXIF enthält, Dateiendung
- Jede Regel mappt auf eine Zielkategorie (Foto, Video, Screenshot, Sourceless, Review)
- Reihenfolge per Pfeil-Buttons änderbar (erste Regel die matcht gewinnt)
- KI-Klassifikation hat immer Vorrang — Regeln greifen nur ohne KI-Ergebnis
- Standard-Regeln werden beim ersten Start geseedet

### HTML-Report nach Dry-Run
- Neuer Report unter Logs → "Dry-Run Report"
- Übersicht: Anzahl Dateien, Kategorien, Fehler, Duplikate, Review
- Aufschlüsselung nach Eingangsverzeichnis
- Vollständige Dateiliste mit Zielpfad und Status
- Fehlerübersicht mit Details

### Geocoding
- Photon und Google Maps API aus Auswahlmenü entfernt (verschoben auf v2)
- Nur noch Nominatim (OpenStreetMap) als Provider wählbar
- Backend-Code für Photon/Google bleibt erhalten für spätere Aktivierung

## v2.5.0 — 2026-03-30

### Performance-Optimierung für NAS-Betrieb (150k+ Dateien)
- **R1: Immich Streaming-Upload** — Dateien werden direkt von Disk gestreamt statt komplett in RAM geladen. Spart bei 500MB Video → 500MB RAM
- **R2: Dashboard 1 Query statt 6** — `GROUP BY status` statt 6 separate `COUNT`-Queries. Dashboard-JSON in ~22ms
- **R3: Duplikat-Erkennung optimiert** — pHash-Vergleich in Batches à 5000 statt ganze Tabelle (150k Rows) in RAM. Nur leichte Spalten geladen (`id`, `phash`, `debug_key`)
- **R4: Database-Indexes** — 7 Indexes auf `status`, `file_hash`, `phash`, `original_path`, `created_at`, `updated_at`, `system_logs.created_at`. Beschleunigt alle Queries massiv
- **R5: Docker Memory/CPU Limit** — `mem_limit: 2g`, `cpus: 2.0` in docker-compose.yml. NAS wird nicht mehr ausgelastet
- **R6: Temp-Cleanup** — `shutil.rmtree()` statt `os.rmdir()` bei fehlgeschlagenen Immich-Downloads. Keine Dateileichen mehr
- **R7: Log-Rotation** — System-Logs älter als 90 Tage werden automatisch gelöscht (stündliche Prüfung). DB wächst nicht mehr unbegrenzt
- **R8: safe_move optimiert** — Source-Datei wird nur noch 1× gelesen (Hash während Kopieren berechnet) statt 3× (Copy + Hash-src + Hash-dst). Spart 33% Disk-I/O

## v2.4.5 — 2026-03-30

### Security
- **Fix S1: Path Traversal Schutz** in `step_ia08_sort.py`, `review.py`
  - Neue Funktion `_sanitize_path_component()`: Entfernt `..`, `/`, `\` und Steuerzeichen aus EXIF-Werten (Country, City, Camera, Type) bevor sie in Pfade eingesetzt werden
  - Neue Funktion `_validate_target_path()`: Prüft mit `os.path.realpath()` dass der Zielpfad innerhalb der Bibliothek bleibt (Defense in Depth)
  - Geschützte Stellen: Pipeline IA-08 Sort, Review Classify, Review Classify-All
- **Fix S7: Dateigrössenlimit** in `filewatcher.py`
  - `MAX_FILE_SIZE = 10 GB` — Dateien über 10 GB werden übersprungen und geloggt
  - Verhindert Out-of-Memory bei extrem grossen Dateien
- **Fix S8: Immich Filename Sanitisierung** in `immich_client.py`
  - Neue Funktion `_sanitize_filename()`: Entfernt Path-Traversal-Muster (`../`, absolute Pfade) aus Immich-API-Dateinamen
  - Schützt `download_asset()` vor manipulierten `originalFileName`-Werten

## v2.4.3 — 2026-03-30

### Bugfix
- **Fix B10: Review-Status überschrieben**: Pipeline hat `job.status = "review"` (gesetzt von IA-08 für unklare Dateien) mit `"done"` überschrieben — UUID-Dateien ohne EXIF landeten im richtigen Verzeichnis (`unknown/review/`), aber mit Status "done" statt "review"

### Umfassendes E2E-Testing
- **Format-Tests**: PNG, HEIC, WebP, GIF, TIFF, MOV — alle Formate durch Pipeline verifiziert
- **Edge Cases**: Leere Dateien (abgewiesen), nicht unterstützte Formate (.txt abgewiesen), Dateinamenkollisionen (_1 Suffix), Screenshots (AI-Erkennung), kurze Videos (<1s, bekannte Limitation)
- **Modul-Disable**: AI, Geocoding, OCR einzeln deaktiviert — Pipeline läuft korrekt weiter mit Fallback-Werten
- **Job Retry/Delete**: Fehlgeschlagene Jobs wiederholt, gelöschte Jobs korrekt bereinigt
- **Review-System**: Einzelklassifikation und Batch-Classify-All verifiziert
- **Immich**: Ordner-Tags → Album-Erstellung, Sourceless-Archivierung bestätigt
- **Geocoding-Fehler**: Ungültige URL → nicht-kritischer Fehler, Pipeline fährt fort
- **Dry-Run**: Tags werden berechnet aber nicht geschrieben, Datei bleibt im Inbox
- **OCR**: Smart-Modus erkennt Screenshots, All-Modus verarbeitet alle Bilder
- **Blurry-Erkennung**: Unscharfe Bilder erhalten `blurry` Tag und Quality-Flag
- **Messenger-Dateien**: UUID-Dateinamen werden als sourceless erkannt, gehen in Review

## v2.4.2 — 2026-03-30

### Bugfixes aus E2E-Testing (DJI DNG, MP4, JPG+DNG Paare)
- **Fix: Video-Datumsformate**: ISO 8601 mit Mikrosekunden (`.000000`) und Timezone (`Z`, `+02:00`) werden jetzt korrekt geparst — Videos werden ins richtige Jahres-Verzeichnis sortiert statt ins aktuelle Datum
- **Fix: Filewatcher done_hashes**: Erkennt bereits verarbeitete Dateien zuverlässig — prüft dry_run-Jobs, Immich-Assets und Target-Existenz auf Dateisystem
- **Fix: Logging**: `logging.basicConfig()` in main.py — alle Pipeline-Logs erscheinen in Docker stdout (`docker logs`)
- **Fix: Pipeline-Fehler**: werden geloggt statt verschluckt (logger in `pipeline/__init__.py`)
- **Fix: ExifTool-Fehlermeldungen**: Bessere Fehlermeldungen bei korrupten/unlesbare Dateien
- **Fix: Kleine Bilder**: Bilder unter 16×16 Pixel werden von der KI-Analyse übersprungen (verhindert API-Fehler)
- **Fix: pHash-Threshold**: von 5 auf 3 gesenkt (weniger False Positives bei Duplikaterkennung)
- **Fix: Batch-Clean Label**: verdeutlicht, dass nur exakte SHA256-Duplikate automatisch bereinigt werden
- **UI: Preview-Badge**: Dry-Run-Jobs zeigen "Preview"-Badge in Log-Übersicht und Job-Detail

### Getestete Szenarien (DJI-Daten)
- DNG RAW-Dateien (25MB–97MB): EXIF, pHash aus Preview, Konvertierung, KI, Geocoding ✓
- MP4-Videos (57MB–304MB): ffprobe, Thumbnails, KI, Immich-Upload ✓
- JPG+DNG Paare: Paar-Erkennung (keep_both true/false) ✓
- Sonderzeichen in Dateinamen: Leerzeichen, Klammern ✓
- Alle Modi: Dateiablage, Immich, Dry-Run ✓
- Duplikat-Szenarien: SHA256, Cross-Mode, Keep/Delete, Batch-Clean ✓

## v2.4.0 — 2026-03-30

### JPG+RAW Paar-Erkennung
- **Konfigurierbares Verhalten**: Schalter in Einstellungen unter Duplikaterkennung
- **AN** (Standard): JPG + RAW werden beide unabhängig verarbeitet und übernommen
- **AUS**: Paare werden als Duplikat erkannt und landen im Review zur manuellen Auswahl
- Eigener "JPG+RAW" Badge in der Duplikat-Review-Seite

### Duplikat-Erkennung Verbesserungen
- **Fehlerhafte Jobs einbezogen**: SHA256- und pHash-Vergleich matcht jetzt auch gegen Jobs mit Status "error" — diese landen im Duplikat-Review statt automatisch verarbeitet zu werden
- **error_message Bereinigung**: Duplikat-Review setzt error_message korrekt auf NULL (verhindert doppelte Verarbeitung im Filewatcher)

### Filewatcher Stabilisierung
- **Hash-basierte Deduplizierung**: Nur noch erfolgreich abgeschlossene Jobs (done + kein Fehler) blockieren erneute Verarbeitung — fehlerhafte Dateien können erneut eingefügt werden
- **Vereinfachter Stabilitätscheck**: Einfache Dateigrössen-Prüfung nach 2s Wartezeit (robust bei Docker/SMB)

### Immich Upload Stabilität
- **Grosse Dateien**: Upload/Replace liest Datei komplett in Memory vor dem Senden (verhindert halbfertige DNG/RAW Uploads)
- **Separate Timeouts**: connect=10s, read=120s, write=300s für grosse Dateien (bis 10GB Videos)

### KI-Kontext im Log
- **IA-05 Detail-Ansicht**: Zeigt Modell, Anzahl Bilder, Metadaten-Kontext und KI-Antwort separat an
- Auto-Refresh erhält die formatierte Darstellung bei

### UI-Verbesserungen
- **Inbox-Pfade versteckt**: Temporäre Inbox-Pfade werden nie als Referenz angezeigt, "(Inbox — temporär)" Markierung im Job-Detail
- **Video-Thumbnails konfigurierbar**: Anzahl Frames (1–50) und Skalierung (25/50/75/100%) in Einstellungen
- Cache-Busting für JavaScript (v3)

## v2.3.0 — 2026-03-29

### Lightbox
- **Bild-Vollansicht**: Klick auf Thumbnail öffnet Originalbild als Fullscreen-Overlay (Review, Duplikate, Log-Detail)
- RAW/DNG: PreviewImage wird via ExifTool oder Immich-Preview extrahiert
- HEIC: wird zu JPEG konvertiert für Anzeige
- Schliessen mit ESC oder Klick auf Overlay

### Review-Seite
- **Löschen-Button** zum direkten Entfernen von Review-Dateien
- Dateigrösse wird via Immich API abgefragt (Fallback)
- Datum-Fallback auf FileModifyDate bzw. job.created_at
- Bildabmessungen (Auflösung) angezeigt
- Metadatenfelder bedingt angezeigt (Datum/Kamera nur wenn vorhanden)

### Duplikat-Review
- EXIF-Daten werden via Immich API geholt für Immich-Assets
- "Dieses behalten" Button auf allen Gruppenmitgliedern (nicht nur lokale Dateien)
- Badge (ORIGINAL/EXAKT) ist jetzt klickbarer Link (Immich → öffnet Immich, lokal → lädt Datei herunter)
- Keep-Aktion lädt Datei zu Immich hoch wenn Gruppe im Immich-Modus ist
- Immich-Delete repariert (httpx DELETE mit Request Body)

### Video-Verarbeitung
- **IA-01**: Video-Metadaten via ffprobe ergänzt ExifTool — Datum, GPS (ISO 6709 Parser), Dauer (roh + formatiert), Auflösung, Megapixel, Codec, Framerate, Bitrate, Rotation
- **IA-04**: Video-Thumbnail Extraktion via ffmpeg bei 10% der Dauer (vorbereitet, `VIDEO_THUMBNAIL_ENABLED = False`)

### Pipeline-Stabilität
- **Filewatcher**: Dateigrössen-Check nach 2s Wartezeit verhindert Verarbeitung halbkopierter Dateien
- **IA-07**: ExifTool `-m` Flag ignoriert kleinere Warnungen (z.B. DJI DNG "Maker notes")
- **IA-01**: Speichert file_size, Fallback auf FileModifyDate für Datum
- **httpx DELETE**: Korrektur — `json=` nicht unterstützt, stattdessen `client.request` mit `content=`

## v2.1.0 — 2026-03-29

### Pipeline-Optimierung
- **Neue Reihenfolge**: IA-01 EXIF → IA-02 Duplikate → IA-03 Geocoding → IA-04 Temp. Konvertierung → IA-05 KI → IA-06 OCR → IA-07–11
- Duplikaterkennung direkt nach EXIF (spart KI-Kosten bei Duplikaten)
- Geocoding vor KI-Analyse (Ortsdaten verbessern Klassifikation)
- Formatkonvertierung nur noch direkt vor KI (wird nur bei Bedarf ausgeführt)
- pHash-Fallback für RAW-Formate (DNG, CR2, NEF, ARW) via ExifTool PreviewImage

### Tags
- Mood-Tags (indoor/outdoor) entfernt — kein Nutzen als Keyword
- Quality nur noch bei `blurry` geschrieben
- OCR: einfaches `OCR` Flag statt `text:screenshot` etc.
- AI-Type bleibt als Tag erhalten

### Fehler-Logging
- Voller Python-Traceback bei allen Pipeline-Fehlern (kritisch, nicht-kritisch, Finalizer)
- Job-Detail zeigt Traceback in Monospace an
- System-Log Detail-Spalte mit Traceback

### Verarbeitungs-Log
- Zeit-Spalte direkt nach Debug-Key
- Verarbeitungsdauer angezeigt (z.B. "1m 23s")
- Datei und Ziel mit natürlichem Zeilenumbruch
- Fehler-Spalte kompakt mit Tooltip für Details

## v2.0.0 — 2026-03-29

### Review-System
- Neue Review-Seite für manuelle Klassifikation unklarer Dateien
- Kategorien: Foto, Video, Screenshot, Sourceless
- Immich-Integration: Sourceless → archiviert, andere bleiben in Timeline
- Batch-Aktion: alle Review-Dateien als Sourceless klassifizieren
- Alle unklaren Dateien gehen zu Review (keine automatische Sourceless-Zuordnung)

### Immich-Archivierung
- Screenshots und Sourceless werden automatisch in Immich archiviert (aus Timeline ausgeblendet)
- Fallback für ältere Immich-Versionen (isArchived vs. visibility API)

### KI-Optimierung
- Optimierter KI-Prompt mit allen gesammelten Metadaten (EXIF, Geocoding, Dateigrösse, Dateiname)
- Messenger-Erkennung (WhatsApp, Signal, Telegram) aus Dateiname
- UUID-Dateinamen als Messenger-Hinweis erkannt
- Dateigrösse als Klassifikations-Signal

### UI-Verbesserungen
- Review-Link in Navigation
- Zurück-Button in Job-Detail geht zu Verarbeitungs-Log (nicht System-Log)
- Immich-Thumbnail in Job-Detail-Seite

## v1.5.0

### Features
- Immich bidirektionale Integration (Upload + Polling)
- Immich-Alben aus Ordner-Tags
- Duplikat-Review mit Immich-Thumbnails
- OCR-Texterkennung (Smart/Alle Modi)
- Dry-Run Modus pro Inbox
- Ordner-Tags als EXIF-Keywords
- i18n (DE/EN)
- Dark/Light Theme

## v1.0.0

- Initial release
- 11-Step Pipeline
- Web Interface (Dashboard, Settings, Logs)
- EXIF, KI-Analyse, Geocoding, Duplikaterkennung
- SMTP Benachrichtigung
- Docker Deployment
