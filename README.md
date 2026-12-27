# Leitstelle

Zentrale Vermittlungsstelle für KI-Dienste im eigenen Netz. Die Leitstelle kennt die Rechner, die
Dienste darauf (Modell-Läufer mit OpenAI-Schnittstelle und Programme wie Sprachsynthese, Spracherkennung,
Bilderzeugung, die der Maschinenraum des Rechners startet und anhält) und externe Anbieter. Anwendungen geben Aufträge ab; die Anwendung bestimmt das Modell. Die Leitstelle wählt dessen Dienstinstanz und Rechner,
reiht nach Priorität ein, lädt und entlädt Modelle nach gemessenem Bedarf, schichtet selbst um und zeigt alles
live in einer Oberfläche: wer was rechnet, wer wartet und warum.

Jedes Programm, das die gewöhnliche OpenAI-Schnittstelle spricht, kann sie ohne Umbau nutzen: Adresse auf die
Leitstelle stellen, Schlüssel eintragen, fertig.

## Zusammenspiel mit Maschinenraum und Stellwerk

Leitstelle und [Maschinenraum](https://github.com/HalloWelt42/maschinenraum) gehören zusammen. Der Modell-Läufer
verwaltet die Sprachmodelle eines Rechners, der Maschinenraum alle übrigen KI-Modelle und Dienste (Sprache, Bild, Musik,
etwa das [Klangwerk](https://github.com/HalloWelt42/klangwerk)) und meldet sie der Leitstelle als alternative Anbindung;
jeder hat eine eigene Oberfläche. Die Leitstelle ist die zentrale Steuerung und Überwachung: Anwendungen sprechen nur
mit ihr, sie wählt Dienst und Rechner, plant den Speicher, sorgt dafür, dass Ressourcen nicht überlaufen, und greift
ein, wo es nötig ist; jedes Bit durchschleifen muss sie dafür nicht. Dienste des Maschinenraums startet, hält und
erreicht sie über ihn; auch den Modell-Läufer eines Rechners erreicht sie über die Durchleitung seines Maschinenraums
(Adresse `laeufer://<knoten>`, ein Weg je Rechner, mit TLS aus der Hausstelle, Einstellung `LEITSTELLE_CA_DATEI`). Ein
Läufer ohne Maschinenraum lässt sich weiter direkt per Adresse anschließen. Die eigenen Webapps selbst startet und stoppt das
[Stellwerk](https://github.com/HalloWelt42/stellwerk); sie halten keine Modelle und nutzen KI nur über die Leitstelle.

```
Webapps (Stellwerk)  ->  Leitstelle  ->  Modell-Läufer      (Sprachmodelle)
                                     ->  Maschinenraum      (übrige KI-Dienste, je Rechner)
```

Was an der Leitstelle vorbei auf Modelle eines Rechners zugreift, sieht sein Maschinenraum und meldet es (Knoten, "Am
Leitstand vorbei"; Übersicht mit Anzahl); eine Verbindung vom Rechner der Leitstelle zum Läufer ist dabei vermutlich sie
selbst.

Der Maschinenraum misst außerdem die Last (`knoten.last`): je Prozess des Läufers Rolle, Modelldatei, Kerne und
Speicher, die Apps des Stellwerks je Teil (vom Stellwerk gestartet, kein KI-Dienst), den Docker-Rechner mit seinen
Containern und die Fremdlast des Rechners ohne Läufer, Dienste und Apps. Die Leitstelle zeigt das beim Knoten (Läufer und
Last, Apps des Rechners, Docker-Rechner; im Speicherbalken die Apps als Teil von System), dazu wie viel sie selbst
gerade auf dem Läufer rechnen lässt, erkennt Arbeiter, die ohne ihren Auftrag rechnen (Befund im Verlauf, Knopf
"Prozess beenden"; als Regel ab Werk aus), und drosselt oder hält Hintergrundarbeit auf einem Rechner an, solange der
Mensch ihn braucht oder sein Docker-Rechner ausgelastet ist (Regel "Hintergrund bei Rechnerlast" mit Fremdlast und
Docker-Last, ab Werk an). Container von Anwendungen, die gerade Hintergrundarbeit haben, zählen dabei nicht; welche
Container zu einer Anwendung gehören, steht bei ihr (Docker-Projekte).

Weil die Namen im Verbund ähnlich klingen, steht neben jedem ein Kurzzweck: Leitstelle · KI-Vermittlung, Maschinenraum ·
KI-Dienste, Stellwerk · App-Steuerung. Bei der Leitstelle stehen Name und Kurzzweck an einer Stelle,
`frontend/marke.ts`; Kopfzeile, Tab-Titel, Telefonansicht und Manifest der installierten Web-App (`name` mit Zweck,
`short_name` nur der Name) lesen sie dort.

## Was sie kann

- **Fassade im OpenAI-Format** (`/v1/chat/completions` und `/v1/completions` mit und ohne Strom, `/v1/embeddings`, `/v1/images/generations`,
  `/v1/models`, dazu die Modelllisten des Läufers nachgebildet). Wartet ein Auftrag, kommen Hinweiszeilen statt
  Zeitüberschreitung; ein Abbruch liefert den bisherigen Text.
- **Bilddienste** wie die des [Bildwerks](https://github.com/HalloWelt42/bildwerk) (je Bildmodell ein Programm im
  Maschinenraum, übliches Bildformat) ohne Eintrag je Dienst: die Leitstelle startet sie bei Bedarf, liest ihren
  Steckbrief (Größen, Schritte, Anzahl) und prüft jede Anfrage damit, bevor sie den Dienst erreicht; Apps wählen das
  Bildmodell mit `model` (PROTOKOLL 6.1).
- **Speicherplanung und Selbststeuerung:** lädt nur, was passt, entlädt nur bei Bedarf und nie, was rechnet;
  leitet um, räumt Leerlauf, weicht auf Alternativen der Anwendung aus, mit Begründung, Gewinnschwelle und Schutz vor Hin und Her.
  Regeln sind Graphen aus Bausteinen.
- **Hauptregler** für den ganzen Verbund: Normal, Auslaufen, Halt, Hintergrund anhalten.
- **Knoten-Agenten** je Rechner: der [Maschinenraum](https://github.com/HalloWelt42/maschinenraum) (eigenes
  Programm mit Oberfläche) meldet den echten Speicher statt einer Schätzung, und die Leitstelle startet und hält
  über ihn die Dienste an, die nicht über einen Modell-Läufer laufen. Das Protokoll ist offen
  ([docs/PROTOKOLL.md](docs/PROTOKOLL.md) Abschnitt 4.2); andere Agenten sind möglich.
- **Oberfläche** mit lebendigem Netzbild, Aufträgen mit Zeitleiste, Modellen mit Budget, Knoten, Diensten
  (Anschluss per Adresse, alles andere wird erkannt), Anwendungen mit Schlüsseln, Prüfprotokoll; eigene
  Telefonansicht.
- **Geprüft:** Entscheidungskern gegen einen vollständig gemockten Schein-Verbund, Ende zu Ende gegen einen
  Schein-Läufer ([docs/SZENARIEN.md](docs/SZENARIEN.md)); Kosten der Durchleitung gemessen
  ([docs/MESSUNGEN.md](docs/MESSUNGEN.md)).

Was noch kommt (Anmeldung und Signale über den Kanal, Bibliotheken, Regeleditor, Sicherheit, Verlauf): [docs/PLAN.md](docs/PLAN.md).

## Schnellstart

```bash
echo 'LEITSTELLE_ANMELDUNG=offen' > .env
docker compose up -d --build
```

`offen` heißt: Oberfläche und Verwaltung prüfen nur, ob jemand aus einem privaten Netz kommt. Mit
`LEITSTELLE_ANMELDUNG=posten`, `COMPOSE_PROFILES=posten` und `LEITSTELLE_KELLERWOLKE_ADRESSE=https://...` stehen sie hinter
einer Anmeldung mit dem Konto der Kellerwolke; Anwendungen mit ihrem Schlüssel und die Knoten merken davon nichts. Eine
Vorgabe gibt es nicht, ohne die Angabe startet nichts.

Dann `https://<rechner>:8531/` öffnen (nur aus privaten Netzen erreichbar; das Zertifikat der Hausstelle liegt in
`zertifikate/`, `tools/ausrollen.sh` stellt es aus), unter Dienste einen Modell-Läufer per Adresse anschließen, unter
Anwendungen eine Anwendung anlegen und deren Schlüssel kopieren. Im Programm die Basisadresse auf
`https://<rechner>:8531/v1` stellen und den Schlüssel als Bearer eintragen. Daten liegen in
`./daten` (oder `LEITSTELLE_DATENORDNER`). Einzelheiten: [docs/SPICKZETTEL.md](docs/SPICKZETTEL.md),
Anbindung eigener Programme: [docs/ANBINDUNG.md](docs/ANBINDUNG.md).

## Ordner

| Ordner | Inhalt |
|---|---|
| `docs/` | [SPICKZETTEL.md](docs/SPICKZETTEL.md), [ANBINDUNG.md](docs/ANBINDUNG.md) Implementierungsanweisung für KI und Menschen, [UMBAU.md](docs/UMBAU.md) Leitfaden der vier Stufen, [PROTOKOLL.md](docs/PROTOKOLL.md), [ARCHITEKTUR.md](docs/ARCHITEKTUR.md), [SZENARIEN.md](docs/SZENARIEN.md) geprüftes Verhalten, [MESSUNGEN.md](docs/MESSUNGEN.md), [PLAN.md](docs/PLAN.md) |
| `backend/` | Python: `leitstelle/kern/` Entscheidungskern, `fach/` Betrieb, Vermittlung, Verzeichnis, Lagebild, `ports/` Ablage (SQLite, Migrationen), Tresor, Dienst-Adapter, Uhr, `api/` Fassade, Verwaltung, Kanal, `protokoll/` Umschlag und Schemata, `simulation/` Schein-Verbund; Tests `tests/` mit Schein-Läufer |
| `frontend/` | Oberfläche in Svelte 5 und TypeScript nach den Entwürfen; Typen aus den Pydantic-Modellen (`npm run typen`) |
| `mockups/` | Entwürfe als Leitfaden der Gestaltung: `index.html` Galerie, `stil.css` Gestaltungsmarken, `ENTWURFSREGELN.md` |
| `tools/` | `ausrollen.sh` auf einen Rechner im Netz, `version.sh`, Git-Hooks, `screenshots.sh`, `seitenstile.py`, `schein_laeufer.py`, `messen_fassade.py` |

Die Beispielwelt in Entwürfen und Tests trägt die Namen der Programme des Autors; sie dient nur als Anschauung.

## Entwürfe ansehen

```bash
cd frontend && npm install && cd ..
./start-mockups.sh start 8535
```

Dann `http://localhost:8535/mockups/index.html` öffnen. Unten in der Mitte lassen sich Thema (dunkel,
hell) und Schriftstufe (normal, groß, sehr groß) umschalten; die Wahl gilt für alle Seiten.
Bilder aller Seiten: `tools/screenshots.sh .run/shots`.

## Kern prüfen

```bash
cd backend && python3 -m venv .venv && .venv/bin/pip install -e ".[test]" -r requirements-entwicklung.txt && .venv/bin/python -m pytest
```

`requirements-entwicklung.txt` bringt die Werkzeuge des Appkerns für den Git-Haken (Zeichen, Stil, Marken der
Gestaltung); derselbe Commit wie `appkern-oberflaeche` in `frontend/package-lock.json`.

Alle Tests laufen gegen den Schein-Verbund, nie gegen echte Modelle. Der Katalog der Szenarien mit
Erwartung je Zweig steht in [docs/SZENARIEN.md](docs/SZENARIEN.md).

## Auf einen anderen Rechner ausrollen

```bash
ZIEL=benutzer@rechner tools/ausrollen.sh
```

Lädt den eingecheckten Stand hoch, holt ihn auf dem Zielrechner (Vorgabe `/home/<benutzer>/leitstelle`, mit
`ORDNER=/pfad` und `DATEN=/pfad` einstellbar), baut dort mit Docker und startet. Beim Bauen laufen alle Kern-Tests
und die Typprüfung der Oberfläche; ist etwas rot, bricht der Bau ab und der alte Stand läuft weiter. Ohne `ZIEL`
fragt das Skript das Werkzeug handbuch nach Ziel, Ordner und Datenordner (`handbuch ziel leitstelle`); dort stehen
sie privat, nicht im Repository.

## Gestaltung in Kürze

Die Gestaltung kommt aus dem [Appkern](https://github.com/HalloWelt42/appkern), der einen Wahrheit für alle eigenen
Apps: Marken (Farben, Schriften, Größen) und die Bausteine des Leitstands (`appkern-oberflaeche/leitstand.css`, in
`frontend/src/main.ts`). Hier steht nur Eigenes (`frontend/src/stil/app.css`, Netzbild; Seitenstile aus den Entwürfen
in `seiten.css`, erzeugt mit `tools/seitenstile.py`, das die Marken der Entwürfe in die des Appkerns übersetzt). Der
Git-Haken lässt im Stil nur Marken zu (`gestaltung.toml`). Die Seite Gestaltung (System, Gestaltung) zeigt Marken und
Bausteine hell und dunkel.

Bläuliche Flächen, Bernstein (gelb-orange) als einzige Hervorhebung, Zwischenfarben mit je einer
Bedeutung (Himmel: Text, Petrol: Einbettung, Türkis: Übersetzen, Minze: Hören, Flieder: Bild,
Violett: Musik, Rose: Stimme, Koralle: extern, Honig: pausiert, Sand: Werkzeuge und Wartung, Stahl:
Heimnetz). Sanftes Dunkel und mildes Hell mit geprüften Kontrasten. Grundschrift 18 Pixel, nichts
unter 15 Pixel, Zahlen in der Zahlenschrift. Jede Farbe steht mit einem Wort.

## Version

Die Version steht nur in `version.json`; `tools/version.sh patch|minor|major` zählt hoch, der
Pre-Commit-Hook erzwingt es (`git config core.hooksPath tools/git-hooks`).

## Lizenz

**Nicht-kommerzielle Nutzung** - Siehe [LICENSE](LICENSE)

Erlaubt: Private Nutzung, Installation, persönliche Anpassungen, Teilen mit Quellenangabe

Verboten: Kommerzielle Nutzung, Verkauf, Einbindung in kommerzielle Produkte

---

## Unterstützen

Leitstelle ist ein privates Hobby-Projekt. Kein Tracking, keine Werbung, keine Kompromisse.

Wenn dir das Projekt gefällt, kannst du ihm einen Stern geben - oder direkt hier:

[![Ko-fi](https://ko-fi.com/img/githubbutton_sm.svg)](https://ko-fi.com/HalloWelt42)

**Crypto:**

| Coin | Adresse |
|------|---------|
| BTC | `bc1qnd599khdkv3v3npmj9ufxzf6h4fzanny2acwqr` |
| DOGE | `DL7tuiYCqm3xQjMDXChdxeQxqUGMACn1ZV` |
| ETH | `0x8A28fc47bFFFA03C8f685fa0836E2dBe1CA14F27` |

Copyright (c) 2026 HalloWelt42
