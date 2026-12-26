# Szenarienkatalog: geprüftes Verhalten des Entscheidungskerns

Jedes Szenario ist ein Test in `backend/tests/`; die Nummer (S01 bis S53 für den Kern, E01 bis E16 Ende zu Ende, R01 bis R07 Schlaf,
V01 bis V07 Verwaltung, X01 bis X07 externe Anbieter) steht im Testnamen. Alles ist
gemockt: kein echter Modell-Läufer, kein Netz, keine Uhr. Die Schein-Welt (`backend/leitstelle/simulation/`)
bildet den echten Bestand nach (8 Anwendungen, 5 Anbindungen, 4 Knoten, 14 Modellinstanzen) und kennt eine
verborgene Wahrheit, die die Leitstelle nur über Messungen erfährt. Ihre Namen sind erfunden und stehen so in
`simulation/standard.py` ("Mac Studio" ist der große Rechner der Schein-Welt; der echte heißt MacBook M4 Max 128 GB).
Jeder Zweig jeder Regelvorlage ist mit mindestens einem Szenario belegt (Abschnitt 3).

```bash
cd backend && .venv/bin/python -m pytest            # alle Szenarien
cd backend && .venv/bin/python -m pytest -k s34     # ein Szenario
```

## 1. Die Schein-Welt

### Knoten

| Kennung | Name | Zone | Speicher | System | Budget für Modelle | Besonderheit |
|---|---|---|---|---|---|---|
| mac-128 | Mac Studio | heim | 128 GB | 32 GB | 96 GB | Hauptrechner |
| mac-32 | MacBook | heim | 32 GB | 6 GB | 24 GB (fest) | Nachtfenster 23 bis 7 Uhr für Hintergrund |
| pi-archiv | Pi Archiv | heim | 8 GB | 2 GB | 6 GB | keine Modelle |
| server-fern | Server Helsinki | fern | 8 GB | 3 GB | 5 GB | keine Modelle |

Budget = Speicher minus dem Größeren aus Reserve (18 GB) und System, oder ein fester Wert je Knoten. Das gilt ohne Messung wie
hier im Schein-Verbund; misst ein Maschinenraum, zählt der wirklich freie Speicher (ARBEITSLOGIK).

### Anbindungen (Dienste)

| Kennung | Name | Knoten | Art | Fähigkeiten | Zustand am Anfang |
|---|---|---|---|---|---|
| laeufer-128 | Modell-Läufer Mac Studio | mac-128 | openai_kompatibel | text, einbettung, uebersetzen, bild_beschreiben | bereit |
| laeufer-32 | Modell-Läufer MacBook | mac-32 | openai_kompatibel | text, uebersetzen, bild_beschreiben | aus, installiert, Start 3 s |
| txt2voice | txt2voice | mac-128 | txt2voice | hoeren, stimme | bereit |
| hoerer-32 | Hörer MacBook | mac-32 | hoeren_http | hoeren | bereit |
| extern-anbieter | Externer Anbieter | extern | extern_openai | text, bild_beschreiben | bereit, 4 Plätze |

### Modellinstanzen

| Kennung | Name | Familie | Fähigkeiten | GB | Milliarden Parameter | Anfang |
|---|---|---|---|---|---|---|
| qwen80@128 | Qwen3 Next 80B | qwen-next-80b | text, uebersetzen | 84,7 | 80 | geladen |
| bge@128 | bge-m3 Einbettung | bge-m3 | einbettung | 1,1 | 0,6 | geladen, geschützt |
| glm@128 | GLM 4.6V Flash | glm-4.6v | bild_beschreiben | 11,8 | 9 (geschützt durch Schutzgrenze) | frei |
| gemma@128 | Gemma 4 26B | gemma-4-26b | bild_beschreiben | 16,2 | 26 | frei |
| coder@128 | Qwen3 Coder Next | qwen-coder-next | text | 46,3 | 80 | frei |
| klein@128 | Qwen3 4B | qwen-4b | text, uebersetzen | 2,5 | 4 (geschützt) | frei |
| glm@32, gemma@32, klein@32 | dieselben Familien auf dem MacBook | | | | | frei, Dienst aus |
| whisper@128 | Whisper groß v3 | whisper-gross | hoeren | 3,1 | | geladen, geschützt |
| xtts@128 | Stimmklon | xtts | stimme | 1,9 | | geladen, geschützt |
| whisperm@32 | Whisper mittel | whisper-mittel | hoeren | 1,5 | | geladen, geschützt |
| qwen35@extern, qwen27@extern | externe Modelle | | text, bild_beschreiben | 0 | | immer bereit |

### Anwendungen

| Kennung | Priorität | Fähigkeiten | Zonen | Modellwahl der App (Modell, dann Ausweichliste) | Extern erlaubt |
|---|---|---|---|---|---|
| zusage | hoch | text, bild_beschreiben | heim, fern | text: qwen-next-80b, qwen-4b; bild: glm-4.6v, gemma-4-26b | nein |
| tubevault | hintergrund | hoeren, stimme, text | heim | hoeren: whisper-gross, whisper-mittel; stimme: xtts; text: qwen-next-80b | nein |
| fundus | normal | text, einbettung | heim, fern, extern | text: qwen-next-80b, qwen-35b-extern; einbettung: bge-m3 | ja |
| medienpool | normal | uebersetzen | heim | qwen-next-80b, qwen-4b | nein |
| kiste | normal | bild_beschreiben, text | heim | bild: glm-4.6v, gemma-4-26b; text: qwen-next-80b | nein |
| Codehilfe | hoch | text | heim, fern, extern | qwen-coder-next, qwen-next-80b, qwen-35b-extern | ja |
| rufzeichen | dringend | text, hoeren, stimme | heim | text: qwen-next-80b, qwen-4b; hoeren: whisper-mittel, whisper-gross; stimme: xtts | nein |
| bildschmiede | hintergrund | bild_beschreiben, uebersetzen | heim | bild: gemma-4-26b, glm-4.6v; uebersetzen: qwen-4b, qwen-next-80b | nein |

Die Modellwahl gehört den simulierten Apps, nicht der Leitstelle (Arbeitslogik 07.11.2026, LS-19): `Welt.auftrag`
schickt ohne ausdrückliches Modell das erste der Wahl als `festes_modell` und die übrigen als `alternativen`, wie eine
echte App `model` und `alternativen` schickt. Eine App ohne Wahl für die Fähigkeit schickt kein Modell.

### Vorgaben des Regelwerks

| Regel | Vorgabe | Bedeutung |
|---|---|---|
| Reserve je Knoten | 18 GB | bleibt dem System, wenn niemand misst und kein festes Budget gesetzt ist |
| Schutzgrenze | 10 Milliarden Parameter | darunter wird nie entladen (Wunsch des Nutzers) |
| Mindestverweildauer | 600 s | frisch Geladenes weicht nicht |
| Bedarfsfrist | 60 s | so lange muss ein Modell ohne Auftrag sein, bevor es einem Wartenden weicht |
| Leerlaufgrenze | 1800 s | ab wann ein Modell in den Listen als Leerlauf gilt |
| Gewinnfaktor | 2 | Gewinn muss das Doppelte des Aufwands sein (Auf Alternative ausweichen: 1) |
| Extern-Schwelle | 120 s | ab dieser erwarteten Wartezeit darf extern ausgewichen werden |
| Hintergrund spätestens | 900 s | danach rückt Hintergrund auf Normal |
| Fenster, Höchstzahl, Ruhezeit | 600 s, 6, 1800 s | Flatterschutz und Deckel je Fenster |
| Umleitungen je Auftrag | 1 | |
| Takt des Umschichters | 5 s | |
| Automatik | selbst | aus, vorschlagen, selbst |

### Was die Schein-Welt kann

- **Verborgene Wahrheit**: wahre Ladezeit (0,35 s je GB, je Familie und Knoten überschreibbar), wahre
  Startzeit je Dienst, wahre Laufzeit je Auftrag. Die Leitstelle schätzt zuerst (0,4 s je GB, mindestens
  5 s) und lernt aus jeder Messung (gleitendes Mittel).
- **Vollzug**: Dienst starten, Modell laden und entladen, umleiten, extern, melden, Signal, abbrechen mit
  Teilergebnis, neu einreihen, bevorzugter Knoten, Hintergrund an und aus. Alles wird aufgezeichnet:
  Signale je Anwendung, Meldungen, Lade- und Startvorgänge.
- **Wächter**: entlädt jemand ein rechnendes Modell, wirft die Welt eine Ausnahme; kein Test darf sie
  auslösen.
- **Zeit**: Schritte von 1 s; Ankünfte zu festen Zeiten; `laufen_bis_fertig` läuft, bis nichts mehr offen
  ist; `wechsel_je_familie_knoten` zählt Ladevorgänge je Familie und Knoten (Flatterzähler).

## 2. Katalog

### Zuteilung (`test_zuteiler.py`)

| Nr | Szenario | Erwartung |
|---|---|---|
| S01 | Zusage (hoch) schickt Text, das 80B-Modell ist geladen und frei | läuft sofort auf qwen80@128 über den Direktweg, nichts wird geladen |
| S02 | Zweiter Textauftrag, Platz belegt | wartet eingereiht mit Begründung "belegt", startet nach dem ersten |
| S03 | Fundus blockiert, dann TubeVault (hintergrund) und Zusage (hoch) | Zusage startet vor TubeVault |
| S04 | Fairness: Hintergrund wartet länger als die Frist | rückt auf Normal und startet vor einem später gekommenen Normal-Auftrag |
| S05 | Kiste braucht GLM, Platz ist da | Zuteiler lädt ohne Entladen, die Ladezeit wird gemessen |
| S06 | Kiste braucht GLM, Mac Studio voll, MacBook kann nicht helfen | wartet auf Speicher mit Begründung "passen nicht" am Mac Studio |
| S07 | Rechte: Kiste will hören (nicht erlaubt), Zusage will extern | beide abgelehnt mit Grund |
| S08 | Kontingent: Fundus darf eins gleichzeitig | zweiter Auftrag wartet mit "Kontingent" |
| S28 | Hauptregler Auslaufen, dann Halt, dann Normal | Laufendes endet normal, Neues wartet mit "Hauptregler", bei Halt keine Maßnahmen, danach läuft alles weiter |

### Speicherplan (`test_speicherplaner.py`)

| Nr | Szenario | Erwartung |
|---|---|---|
| | GLM passt ohne Entladen | Plan passt, nichts zu entladen |
| | Coder braucht 46 GB, mehrere ungenutzte Modelle | entlädt nur so viel wie nötig, größtes zuerst (qwen80) |
| S13 | 80B-Modell vom Dienst geschützt (seit LS-14 schützt nur noch der Dienst) | Plan passt nicht, Begründung "vom Dienst geschützt"; ohne Schutz passt der Plan |
| S14 | 80B-Modell vor 10 s geladen, ohne Auftrag | darf weichen: keine Mindestverweildauer mehr (LS-14) |
| S15 | 80B-Modell rechnet | Plan passt nicht, aber "frei nach" ist bekannt und qwen80 steht unter blockiert durch |
| | Nur Leerlauf: vor 60 s genutzt | mit Leerlaufgrenze 1800 s nicht entladbar, mit Bedarfsfrist 30 s entladbar, nach 5000 s immer |

### Umleiten (`test_regelzweige.py`)

| Nr | Szenario | Erwartung |
|---|---|---|
| S07 | Der Fall aus dem Entwurf: Zusage rechnet 60 s, Kiste braucht GLM, MacBook hat Platz, Dienst dort ist aus | Dienst wird gestartet, GLM geladen, Kiste läuft auf dem MacBook; Wartezeit unter 25 s; Gewinn mindestens doppelter Aufwand; Startzeit und Ladezeit gemessen; Signal `auftrag.laeuft` an Kiste |
| S09 | MacBook hat kein Budget | keine Umleitung, Ende "weiter warten", Kiste wartet auf Speicher |
| S10 | MacBook liegt in Zone fern, Kiste darf nur heim | "weiter warten" |
| S11 | Dienst auf dem MacBook ist nicht installiert | "weiter warten" |
| S12 | Laden auf dem MacBook ist gemessen langsam (60 s), das Textmodell wird in 12 s frei | "warten lohnt mehr"; danach räumt Leerlauf räumen nach der Bedarfsfrist das ungenutzte Textmodell |
| S12b | Dienst auf dem MacBook läuft schon | schon der Zuteiler nimmt das MacBook (Laden ohne Entladen), kein Dienststart |

### Leerlauf räumen

| Nr | Szenario | Erwartung |
|---|---|---|
| S16 | 80B-Modell lange ungenutzt, Kiste braucht Platz, kein Ausweichen | eine Maßnahme mit Richtung entladen, "Leerlauf geräumt", qwen80 frei, Kiste fertig auf dem Mac Studio |
| S16b | Textmodell rechnet noch 10 s, Gemma liegt ungenutzt daneben | zuerst "warten lohnt mehr" (Räumen dauert länger als Warten); sobald das Textmodell fertig ist, weicht Gemma und das eben genutzte Textmodell bleibt |
| S17 | Das ungenutzte Modell ist vom Dienst geschützt | "kein Leerlauf, der weichen darf", bleibt geladen |
| S18 | Lange ungenutzt, aber vor 30 s geladen | Leerlauf räumen greift (keine Mindestverweildauer mehr, LS-14) |
| S19 | Vor 10 s genutzt | keine Maßnahme innerhalb der Bedarfsfrist |

### Vorwärmen

| Nr | Szenario | Erwartung |
|---|---|---|
| S20 | Hintergrund ist angehalten, TubeVault wartet eingereiht, das 80B-Modell ist nicht geladen, Platz ist da | Modell wird vorab geladen; wird der Hintergrund freigegeben, startet der Auftrag sofort |
| S21 | Bildschmiede wartet, nirgends Platz ohne Entladen | "kein Platz ohne Entladen" |

### Auf Alternative ausweichen

| Nr | Szenario | Erwartung |
|---|---|---|
| S22 | 80B belegt, Zusage nennt dahinter das kleine Textmodell, das geladen und frei ist | der Zuteiler hält die Reihenfolge der App (wartet auf das 80B, nimmt das kleine nicht); nach 5 s Warten greift die Regel und weicht auf das kleine aus |
| S23 | Zusage verlangt das 80B-Modell ohne Alternativen | keine Ausweiche ("keine geladene Alternative"), Auftrag bleibt eingereiht |

### Extern ausweichen

| Nr | Szenario | Erwartung |
|---|---|---|
| S24 | Fundus (extern erlaubt) müsste 300 s warten, Schwelle 30 s | läuft beim externen Anbieter und wird fertig |
| S25 | Kiste darf nicht extern; Fundus unter der Schwelle | "Anwendung darf nicht extern" beziehungsweise "Wartezeit unter der Schwelle", nichts extern |
| S25b | Fundus darf, aber der externe Anbieter ist nicht erreichbar | "kein externer Dienst", Auftrag bleibt eingereiht |

### Umverteilen, Verlagern, Doppel, Hintergrund bei Lage

| Nr | Szenario | Erwartung |
|---|---|---|
| S26 | Kiste läuft nach Umleitung auf dem MacBook, das MacBook fällt aus | Maßnahme Umverteilen; der Auftrag ist abgebrochen mit Teilergebnis, Signal `auftrag.abgebrochen` mit Teilergebnis |
| S27 | 23 Uhr: Nachtfenster des MacBooks beginnt | bevorzugter Knoten für Hintergrund ist das MacBook; um 9 Uhr wieder keiner |
| S29 | Gemma auf beiden Macs, auf dem MacBook wartet GLM auf Platz | genau die ungenutzte Kopie auf dem MacBook weicht, die andere bleibt, Kiste wird dort fertig |
| S30 | Gemma doppelt, niemand wartet; GLM doppelt, beide Kopien vom Dienst geschützt | "kein Bedarf, Kopie bleibt"; GLM: "beide Kopien in Gebrauch oder geschützt" |
| S31 | TubeVault hört, dann wartet Kiste auf Speicher (Lage angespannt) | Hintergrund wird angehalten, der TubeVault-Auftrag pausiert; wird die Lage ruhig, läuft er weiter |
| S31c | Nur ein Hintergrundauftrag wartet auf Speicher (das 80B rechnet für Arbeit mit Vorrang) | der Hintergrund wird nicht angehalten (er hielte sich selbst an und die Regel flatterte bis zur Höchstzahl der Maßnahmen); nach dem Leerlauf des 80B wird geräumt und der Auftrag rechnet (HELF-522) |

### Automatik und Graphprüfung

| Nr | Szenario | Erwartung |
|---|---|---|
| S32 | Automatik vorschlagen | die Umleitung steht als geplant, nichts wird ausgeführt, Kiste wartet |
| S33 | Automatik aus | keine Maßnahmen, auch keine geprüften |
| S41 | Graphprüfung | alle Vorlagen fehlerfrei; Zyklus, fehlender Nein-Ausgang und unbekannter Baustein werden gemeldet; Auswerten eines fehlerhaften Graphen wirft |
| S43 | Gewinnschwelle als Baustein | 5 gegen 3 bei Faktor 2 nein, 6 gegen 3 ja, Gewinn null nie, ohne Parameter gilt der Faktor des Regelwerks; jeder Baustein hat Wort und Erklärung |

### Schleifenschutz und Invarianten (`test_schleifen_und_invarianten.py`)

| Nr | Szenario | Erwartung |
|---|---|---|
| S34 | Ohne Bedarfsfrist würden GLM und Gemma auf dem MacBook alle 20 s tauschen | nach dem ersten Kreis (laden, entladen, wieder laden) wird Flattern erkannt, die Maßnahme gesperrt mit "Flattern erkannt", höchstens drei Wechsel je Familie |
| S35 | Dieselbe Last mit Vorgaben (LS-14: ohne Mindestverweildauer) | jeder Auftrag wird fertig; nie mehr Wechsel als Aufträge |
| S36 | Höchstzahl 2 je Fenster, sechs Fundus-Aufträge wollen extern | höchstens zwei Maßnahmen im Fenster, weitere gesperrt mit "Höchstzahl" |
| S37 | Kiste umgeleitet, dann fällt das MacBook aus | Umverteilen reiht neu ein, der Auftrag wird nicht ein zweites Mal umgeleitet |
| S38 | Drei Zufallsläufe (Saaten 1, 2, 3) über eine Stunde mit allen 8 Anwendungen und allen Fähigkeiten | je Schritt: Budget nie überschritten, Geschütztes nie entladen, Zone nie verletzt, extern nie ohne Erlaubnis und nur mit einem Modell, das die App nennt oder erlaubt; am Ende nichts verhungert (ein angehaltener Hintergrundauftrag, dessen Modell inzwischen gewichen ist, reiht sich beim Fortsetzen neu ein), höchstens 8 Ladevorgänge je Familie und Knoten |
| S39 | Rechnende Modelle | der Speicherplaner schlägt sie nie vor; der Wächter der Welt wirft, falls es je geschähe |
| S40 | Lage | ruhig ohne Wartende; angespannt bei einem Auftrag, der auf Speicher wartet; Engpass bei zweien |
| S42 | Messungen fließen ein | wahre Ladezeit 40 s statt geschätzter 5 s wird gemessen; danach lohnt Umleiten bei kurzer Wartezeit nicht mehr |

### Dauerbetrieb und Rechte (`test_dauerbetrieb.py`, `test_zuteiler.py`)

| Nr | Szenario | Erwartung |
|---|---|---|
| S44 | Der Dienst hat das Laden von GLM abgelehnt (Ladesperre 30 s) | der Auftrag wartet auf Speicher mit dem Grund im Wortlaut, niemand plant vorher einen neuen Versuch, danach wird geladen |
| S45 | Zwei Stunden mit 480 Aufträgen | Verlauf, Bewegungen und Sperren des Umschichters bleiben auf das Fenster begrenzt |
| S46 | Ablehnungen und externe Wunschmodelle | Grundwörter `zone_nicht_erlaubt`, `kein_modell`, `faehigkeit_nicht_erlaubt`, `dienst_nicht_erreichbar`; Fundus bekommt das verlangte externe Modell |
| S47 | Hintergrund am Hauptregler angehalten, Fairness-Frist 20 s | der Hintergrundauftrag bleibt eingereiht, auch nach der Frist; die Regel Hintergrund bei Lage schaltet ihn nicht ein |
| S48 | Schutzvorgabe eines Dienstes | erlaubt der Dienst das Anhalten, darf das Modell weichen; verbietet er es, bleibt auch ein großes stehen; eine weitere Instanz ist nie geschützt |
| S49 | Bedarf und Ist-Wert | verplant (Budget) wird der Bedarf, als belegt gilt der gemessene Ist-Wert |

### Arbeit nur bei Ruhe (`test_nur_bei_ruhe.py`, HELF-89)

| Nr | Szenario | Erwartung |
|---|---|---|
| S54 | Masseneinbettung (Fundus, Hintergrund), sonst nichts los | rechnet im ersten Takt |
| S55 | Hörlauf läuft, Masseneinbettung kommt | wartet in `wartet_ruhe` mit "wartet auf Ruhe ... (TubeVault)"; nach dem Hören noch die Ruhezeit (60 s), dann gleich |
| S56 | Einbettungsstapel rechnet, dann kommt ein Hörlauf und der nächste Stapel | der laufende Stapel rechnet zu Ende (kein Abbruch), der nächste wartet bis Ende des Hörens plus Ruhezeit |
| S57 | Suche (Einbettung mit Priorität normal) während des Hörens | läuft sofort, die Masseneinbettung wartet |
| S58 | Einstellungen: Ruhe ab 0 s, keine Fähigkeit, bis Priorität normal, Text statt Einbettung | gleich nach dem Ende; wie vor HELF-89; auch die Suche wartet; Hintergrundtext wartet, Einbettung nicht |
| S59 | Fairness-Frist 60 s, Hören läuft 400 s | Arbeit nur bei Ruhe rückt nicht auf, sie wartet weiter |
| S60 | Sechs Stapel warten auf Ruhe, eine weitere Einbettungsinstanz ist geladen | kein Einbettung verstärken, Lage ruhig, die weitere Instanz weicht nach der Ruhe der Einbettung |
| S61 | Anderer Auftrag wartet auf einen belegten Platz | zählt wie laufende Arbeit: die Einbettung wartet, bis auch er fertig ist plus Ruhezeit |

### Entladen nach Leerlauf (`test_leerlauf_entladen.py`, LS-14, Arbeitslogik 07.11.2026)

Jedes Modell und jeder Dienst wird die Frist "Entladen nach" (Vorgabe 60 s) nach dem letzten laufenden oder wartenden
Auftrag entladen, auch kleine Modelle und die Einbettung; nur der Schutz des Dienstes hält es. Pflege statt Umschichtung:
keine Höchstzahl je Fenster, kein Flattern, mehrere je Rechner und Takt. Die übrigen Szenarien laufen ohne diese Regel
(sie prüfen je eine Regel an vorgeladenen Modellen).

| Nr | Szenario | Erwartung |
|---|---|---|
| S62 | Einbettung (unter 1 Milliarde) zuletzt genutzt, 75 s nichts | entladen, Maßnahme "bge-m3 Einbettung auf Mac Studio entladen: ... ohne Auftrag" |
| S63 | Dasselbe nach 45 s | bleibt geladen |
| S64 | Ein Auftrag wartet auf die Familie (Hintergrund am Hauptregler angehalten) | bleibt geladen, auch weit über die Frist |
| S64b | Ein Auftrag rechnet 100 s | bleibt; entladen erst 60 s nach seinem Ende |
| S65 | Dienst schützt das Modell | bleibt, keine Maßnahme |
| S66 | Dreimal gebraucht und entladen im Fenster, Höchstzahl 2 | dreimal entladen, nichts gesperrt, kein Kontingent verbraucht |
| S67 | Automatik "Vorschlagen" | nur Vorschlag, bleibt geladen |
| S67b | Modell mit eigener Ruhezeit (Vektorspeicher 600 s), andere mit Vorgabe 60 s | nach 60 s nur die anderen entladen, der Vektorspeicher erst nach 600 s ohne Auftrag (HELF-521) |
| S67c | Ein Auftrag wartet auf Speicher, ein Modell mit eigener Ruhezeit ist im Leerlauf | weicht erst nach seiner eigenen Ruhezeit, nicht nach der Vorgabe |

Gegentest: an der Fassung davor (0.35.0) scheitern alle, die Regel fehlt dort.

### Vorrang, Rolle und Akku (`test_zuteiler.py`, `test_verteilung.py`, `test_akku.py`, LS-15 bis LS-17)

| Nr | Szenario | Erwartung |
|---|---|---|
| S68 | Sprachausgabe (normal), Text (dringend und normal), Suche und Masseneinbettung warten | Reihenfolge: Sprachausgabe, Text dringend, Text normal, Suche, Masseneinbettung; Einbettung auf Rang 1 gestellt kommt nach Eingang neben die Sprachausgabe |
| S69 | Sprachausgabe läuft auf dem Mac Studio, ein Textauftrag kommt | Mac Studio für ihn gesperrt ("Mac Studio hat Vorrang für Stimme"), Nachlauf 30 s nach dem Ende, dann frei |
| S70 | Zweite Sprachausgabe während der ersten; Vorrang ohne Fähigkeiten | nie gesperrt |
| S71 | Dasselbe Modell auf beiden Macs geladen und frei, Rolle "bevorzugt für Bild beschreiben" | rechnet auf dem bevorzugten Mac; Rolle umgestellt, dann auf dem anderen |
| S72 | Verlangtes Modell nur auf dem Mac Studio, MacBook bevorzugt | rechnet auf dem Mac Studio mit dem verlangten Modell (die Rolle ändert nie das Modell) |
| S73 | Zwei Aufträge, je ein Platz auf beiden Macs | verteilen sich auf beide |
| S74 | Hören läuft auf dem Mac Studio, Masseneinbettung kommt | rechnet auf dem ruhigen MacBook statt auf Ruhe im ganzen Haus zu warten |
| S75 | Akku 31, 29, 33, 35 % | gesperrt ab unter 30 %, bleibt bis 35 %, dann frei |
| S76 | MacBook bevorzugt, aber Akku 20 % | Auftrag geht auf den Mac Studio; Sprachausgabe nur auf dem MacBook hat keinen Kandidaten, Grund nennt den Akku |
| S84 | Wie S07 (Bild wartet am Mac Studio, MacBook hätte Platz), aber Akku des MacBooks 20 % | kein Umleiten, kein Dienststart, kein Modell geladen; ab 70 % wieder frei, der Auftrag wird fertig |
| S85 | Einbettung wartet auf dem MacBook, Akku 10 % | keine weitere Instanz dort ("Akku gesperrt") |

Gegentest an der Fassung 0.35.0 (07.11.2026 geprüft): S68 (Einbettung kam zuerst), S69 bis S71 und S74 scheitern, S75
und S76 kennen den Akku nicht. S73 hielt schon dort (geladene Kopien mit freiem Platz wurden schon verteilt), S72 scheitert
nur am fehlenden Feld der Rolle. S84 und S85 scheitern an der Fassung 0.37.0 (Gegentest 07.11.2026): dort sperrte der
Akku nur die Zuteilung, die Selbststeuerung leitete trotzdem auf den gesperrten Mac um und lud dort.

### Auskunft für Apps (`test_auskunft.py`, LS-18, PROTOKOLL 6.5)

| Nr | Szenario | Erwartung |
|---|---|---|
| S77 | Ein Textauftrag der App läuft (mit Titel und Text) | `GET /v1/lage`: App als eigene, Auftrag als eigener mit Fähigkeit, Rang 3, Modell, Rechner Mac Studio; Titel und Text stehen nirgends; Rechner mit geladenem Modell, Rangfolge Stimme 1, Einbettung 7 |
| S78 | Unbekannter Schlüssel | 401 für Abfrage und Strom |
| S79 | Strom | `text/event-stream`, zuerst `event: lage` mit der Auskunft |

Gegentest: an der Fassung 0.36.0 fehlen beide Wege (404).

### Modellwahl nur durch die App (`test_modellwahl.py`, `test_regelzweige.py`, LS-19, Arbeitslogik 07.11.2026)

Ketten der Leitstelle gibt es nicht mehr: jede Anfrage nennt ihr Modell (`model`) und wahlweise ihre Ausweichliste
(`alternativen`, ihre Reihenfolge). Die Leitstelle wählt nur Ort und Zeitpunkt.

| Nr | Szenario | Erwartung |
|---|---|---|
| S80 | Zuteiler: Zusage und TubeVault (Hintergrund am Hauptregler angehalten) schicken Text ohne Modell, das 80B ist geladen und frei; Medienpool ohne Recht auf Text | beide abgelehnt mit `modell_fehlt` und "Die Anwendung muss ihr Modell nennen; die Leitstelle wählt keins.", nichts geladen, keiner wartet; Medienpool `faehigkeit_nicht_erlaubt` (Rechte gehen vor) |
| S81 | Fassade: Chat und Einbettung ohne `model`; `auto`, `leitstelle`, `gross`, `schnell` als Modell; Alternativen ohne Modell, unbekannt oder keine Liste; Chat mit `alternativen` | 400 `modell_fehlt` mit dem Satz und `x-leitstelle.modelle` (für Einbettung nur bge-m3); Platzhalter 404 `kein_modell` mit dem Namen; 400 `eingabe`, 404 `kein_modell`, 400 `eingabe`; der Auftrag nennt "Modell ... verlangt, sonst ...", `alternativen` erreicht den Dienst nie |
| S82 | 80B belegt, das kleine Textmodell geladen und frei, die App nennt aber nur den Coder (nicht geladen) als Alternative | keine Ausweiche auf das kleine ("keine geladene Alternative"), der Auftrag wartet und rechnet danach mit dem 80B; das kleine rechnet nie |
| S83 | 80B belegt, die App nennt Coder und das kleine, beide geladen und frei | die Regel weicht auf den Coder aus, die erste Alternative der App |

Gegentest an der Fassung 0.36.1 (07.11.2026 geprüft, dieselben Szenarien in einer Form ohne die neuen Felder): S80
scheitert (die Kette der Leitstelle teilt das 80B zu), S81 scheitert (404 `kein_modell` "keine Kette"), S83 scheitert
(die Regel wich nie bei einem verlangten Modell aus), S22 scheitert (der Zuteiler nahm über "Geladene zuerst" sofort das
kleine Modell). S82 hielt schon dort, weil die Regel verlangte Modelle gar nicht anfasste; es sichert, dass sie jetzt nur
die Liste der App nimmt.
| E21 | Echte Ports: Text strömt, Masseneinbettung per HTTP (Kopf hintergrund) | Zustand `wartet_ruhe`, Anfrage bleibt offen, Suche (normal) kommt sofort, Masse nach Text plus Ruhezeit mit Vektoren |
| V08 | Regelwerk, Gruppe Nur bei Ruhe | drei Werte mit Möglichkeiten, Änderung im Prüfprotokoll mit Worten, falsche Werte abgelehnt, leere Liste schaltet ab |

Gegentest: an der Fassung davor (0.28.0) scheitern alle außer S54.

### Prüffenster für die Abnahme im Betrieb (`test_pruefung.py`, LS-20)

| Nr | Lage | Erwartet |
|---|---|---|
| S86 | Fenster für Kiste; Text von Fundus, Text von Kiste, Sprachausgabe von Rufzeichen; ein Auftrag lief schon vorher | Fundus wartet mit Grund "Abnahme im Betrieb", Kiste und Sprachausgabe rechnen, der vorher laufende wird fertig |
| S87 | Fenster 120 s, Live-Auftrag wartet | nach der Frist schließt das Fenster von selbst, der Auftrag rechnet |
| S88 | Messwert 50 %, Probewerte 20, 75, 20 %, dann Schließen | sperrt, gibt frei, sperrt; der Messwert ändert nichts am Probewert; nach dem Schließen gilt der Messwert mit der Sperre von vorher (frei) |
| S89 | Fenster länger als erlaubt, unbekannte App, zweites Fenster | abgelehnt mit Grund |
| S90 | Wie S07, aber im Fenster einer anderen App | gehaltene Live-Arbeit löst kein Umleiten aus |
| S91 | Schnittstelle: Probewert ohne Fenster, öffnen, doppelt öffnen, Probewert, Lagebild, `/v1/lage`, schließen | 409, offen, 409, gesperrt mit Probewert und Meldung, sichtbar in Lagebild und Auskunft, danach wieder Messwert |

### Einzel, Masse und Wichtig (`test_einordnung.py`, LS-23, LS-24, ARBEITSLOGIK)

| Nr | Lage | Erwartet |
|---|---|---|
| S92 | Masse-Sprache, Einzel-Einbettung, Einzel-Text | Text, Einbettung, dann die Masse: Einzel vor Masse über alle Fähigkeiten |
| S93 | Einzelarbeit läuft auf dem Mac Studio, MacBook durch Akku gesperrt, Masse kommt | wartet auf Ruhe (Grund nennt nicht den Akku); MacBook frei: rechnet dort, der Mac Studio rechnet ungestört weiter |
| S94 | Sprache dringend, Text, zwei wichtige | die wichtigen zuerst nach Eingang, dann Sprache, dann Text; wichtig ist nie "nur bei Ruhe" |
| S95 | 80B rechnet, wichtiger Auftrag für das 80B wartet, Einbettung kommt | Laufendes wird fertig, die Einbettung wartet mit "freigehalten für ... Kiste", dann der wichtige, dann die Einbettung |
| S96 | zwei wichtige für denselben Mac | wer zuerst kam; der zweite nennt die App des ersten |
| S97 | Sprache läuft, normaler und wichtiger Text | der normale ist durch den Vorrang gesperrt, der wichtige nicht |
| S98 | Fassade mit `X-Leitstelle-Art: masse`, `X-Leitstelle-Wichtig: ja`, unbekannten Werten | kommen am Auftrag an und stehen im Verlauf; Unbekanntes zählt wie keine Angabe |
| S99 | Bild wartet auf Speicher auf dem Mac Studio (Hintergrund dort angehalten), Hintergrund für das MacBook kommt (`test_regelzweige.py`) | rechnet sofort auf dem MacBook: Enge auf einem Mac bremst den anderen nie |
| S100 | `POST /v1/einschaetzung`: frei, ohne Modell, mit offenem wichtigem Auftrag, fremder Schlüssel | sofort mit Rechner; `modell_fehlt`; Liste der wichtigen; 401; nichts eingereiht |
| S101 | Dienst mit 4 Plätzen und `plaetze_je_anwendung = 2` auf beiden Macs (ffmpeg, MR-19), Rolle beim Mac Studio; eine App schickt 3 Aufträge, eine zweite App einen (`test_verteilung.py`) | zwei rechnen auf dem Mac Studio, der dritte der ersten App auf dem MacBook; die zweite App bekommt ihren Platz auf dem Mac Studio. Ist das MacBook aus, wartet der dritte mit Grund |
| S102 | Qwen4 (59,8 GB) braucht den Platz von zwei Modellen, das erste Laden wird abgelehnt, weil gemessen weniger frei ist als geplant | der zweite Versuch räumt auch das zweite Modell und lädt; kein "Flattern erkannt"; im Betrieb bleibt genau ein Laden gemerkt |
| S103 | Zwei große Modelle im Wechsel, jedes Laden gelingt | der nächste Wechsel im Fenster ist gesperrt; der Wartegrund nennt die Sperre mit Restzeit, bei erreichter Höchstzahl diese; nach der Ruhezeit kommt jeder dran |

### Schlaf eines Rechners im Kern (`test_zuteiler.py`)

| Nr | Szenario | Erwartung |
|---|---|---|
| S50 | Stimme liegt nur auf Mac Studio, der schläft | Ablehnung `rechner_schlaeft` mit dem Rechner und dem Satz "Mac Studio schläft; der Auftrag kann erst laufen, wenn er wach ist."; Knotenzustand `schlaeft`; Lage ruhig mit Hinweis, nicht "nicht erreichbar" |
| S51 | Mac Studio unangekündigt weg (nicht schlafend) | `dienst_nicht_erreichbar` statt `zone_nicht_erlaubt`; ein externes Modell ohne Erlaubnis und eine Anwendung ohne Heimnetz bleiben `zone_nicht_erlaubt` |
| S52 | Hören liegt auf Mac Studio (schläft) und MacBook | das MacBook rechnet; ist es nur weg, `dienst_nicht_erreichbar`; schlafen beide, `rechner_schlaeft` mit beiden Namen |
| S53 | Laufender Auftrag auf einem schlafenden Rechner, GLM auf ihm und auf dem MacBook geladen | kein Lauf "Umverteilen bei Ausfall", kein Doppel, Lage ruhig; derselbe Fall ohne Schlaf: Ausfall, Doppel und Engpass |

## 3. Ende zu Ende (`test_ende_zu_ende.py`)

Leitstelle und Schein-Läufer laufen auf echten Ports; die Aufrufe kommen wie von einer Anwendung, die nur die
OpenAI-Schnittstelle kennt. Rechner, Dienst und Anwendung werden über die Verwaltung eingerichtet.

| Nr | Szenario | Erwartung |
|---|---|---|
| E01 | Strom an das geladene 80B-Modell | Antwort unverändert, Köpfe mit Auftrag und Lage, Verlauf mit Token, erstem Stück und Zeitleiste, Tageskennzahlen |
| E02 | Bild an ein nicht geladenes Modell, Name ohne Anbieter | die Leitstelle lädt vorher über die native Schnittstelle, misst die Ladezeit, Fähigkeit Bild beschreiben erkannt |
| E03 | Einbettung und Modelllisten | `/v1/embeddings`, `/v1/models` und die nachgebildete Läuferliste `/api/v0/models` mit Ladezustand |
| E04 | Ablehnungen | 404 `kein_modell`, ohne `model` 400 `modell_fehlt`, 401 `unbekannter_schluessel`, 503 `halt` mit `Retry-After`, 429 `gesperrt`, nach Freigabe wieder 200; Prüfprotokoll |
| E05 | Sofort stoppen mitten im Strom | letztes Stück `leitstelle_abbruch` mit Teiltext-Länge, Auftrag abgebrochen mit Grund, der Läufer bricht ab |
| E06 | Anwendung trennt während des Stroms | Auftrag abgebrochen mit Grund `anwendung`, das Modell ist wieder frei |
| E07 | Drei Aufrufe bei einem Platz | der Läufer sieht nie mehr als einen gleichzeitig |
| E08 | Der Läufer lehnt das Laden wegen Speicher ab | Wartehinweise im Strom, wachsende Pausen, nach dem dritten Mal Fehler `modell_passt_nicht` im Strom |
| E09 | Budget reicht nicht neben dem ungenutzten 80B | Leerlauf räumen entlädt es über den Läufer, lädt GLM, der Auftrag läuft |
| E10 | Der Läufer hat das Modell selbst entladen | Antwort "not loaded", Neuversuch mit Laden, Erfolg |
| E11 | Herkunft außerhalb der erlaubten Netze | Verwaltung 403, Fassade weiter erreichbar |
| E12 | Live-Kanal | der erste Umschlag ist das Lagebild, danach Ereignisse bis `auftrag.ergebnis` |
| E13 | Titel mit Umlauten | prozentkodiert und als rohe UTF-8-Bytes richtig im Verlauf |
| E14 | Nach einem Neustart schon geladene Modelle | ohne bekannten Ladezeitpunkt gilt keine Mindestverweildauer; das ungenutzte 80B weicht nach der Bedarfsfrist |
| E15 | 60 Aufrufe von wenigen Millisekunden über die Dienstfassade und 20 sofortige Ablehnungen (ohne Modell: 400 `modell_fehlt`), alle gleichzeitig | jeder Auftrag steht mit seinem Endzustand im Verlauf (fertig oder abgelehnt), keine gescheiterte Schreibung; Speichern geht über die Schreibfolge |
| E16 | Anwendung trennt während der Durchleitung über die Dienstfassade, vor dem Antwortkopf und mitten in der Antwort, bei langsamem Schließen | abgebrochen mit Grund `anwendung` im Verlauf, Speicher leer, das Modell wieder frei, die Antwort des Dienstes geschlossen |
| E21 | Ein Modell wird am Leitstand vorbei entladen, ein anderes am Leitstand vorbei geladen; danach lädt und entlädt die Leitstelle selbst | beide fremden Bewegungen stehen dauerhaft in `/api/bewegungen` mit Ausgang `von_aussen` und dem Abstand zum letzten Blick; beim Start und bei eigenen Bewegungen (auch eigenen weiteren Instanzen, E19) nie |
| E22 | Einordnen mit einer Auswahl und einer Ja-Nein-Frage (`test_einordnen.py`, LS-26) | zwei Aufrufe mit `logprobs`, 10 Alternativen, `max_tokens` 2, gleichem Anfang (Text vorn); Wahrscheinlichkeiten zusammen 1, ja und Ja zusammengezählt; Auftrag mit Fähigkeit `einordnen` |
| E23 | 25 Möglichkeiten | drei gleich große Gruppen (9, 9, 7), dann die Sieger gegeneinander: vier Aufrufe, zwei Runden; Wahrscheinlichkeiten der letzten Runde |
| E24 | Mehrfach (Schlagworte) und Stufe | je Möglichkeit ein Ja-Nein-Aufruf, Wahl alle ab 50 %; Stufe mit erwarteter Stufe `mittel` |
| E25 | Unpassende Fragen, App ohne Recht, denkendes Modell | 400 mit deutschem Satz, nichts eingereiht; 403 `faehigkeit_nicht_erlaubt`; 404 `kein_modell` für ein denkendes Modell |
| E26 | Das Modell antwortet mit nichts Passendem | 502 `dienst_fehler` mit Grund, nie eine geratene Wahl |
| E27 | Roher Text über `/v1/completions` (LS-41) | `prompt` mit Sonderzeichen unverändert beim Läufer, `alternativen` bleibt bei der Leitstelle, Messung und Verlauf wie beim Chat, Abbruch liefert ein Endstück mit `text`; ohne `model` 400 |

## 3a. Knoten-Agent (`test_knoten_agent.py`; A07 bis A10 im Repo des Maschinenraums, `tests/test_dienste.py`)

Echte Leitstelle auf einem Port, als Agent der Maschinenraum (Paket `maschinenraum`), ein kleiner HTTP-Server als
Prozessdienst.

| Nr. | Situation | Erwartet |
|---|---|---|
| A01 | Agent verbindet sich mit Schlüssel | Lagebild zeigt ihn verbunden mit Fassung; Speicher des Rechners ist der gemessene, System = belegt minus bekannte Modelle |
| A02 | Falscher Schlüssel | Verbindung wird mit 4401 `unbekannter_schluessel` geschlossen |
| A03 | Dienstliste des Agenten | Dienst "Dienste auf <Rechner>" (Art `agent`) entsteht; der Prozessdienst erscheint als Modell mit seinem Bedarf, ohne Ist-Wert, nicht geschützt; Laden startet ihn bis erreichbar, Entladen hält ihn an; beides im Prüfprotokoll |
| A04 | Agent trennt | eingetragene Speicherwerte gelten wieder; sein Dienst wird nicht erreichbar |
| A06 | Dienst braucht mehr, als er nach dem Start belegt | verplant wird der Bedarf (Budget), dem System zugerechnet nur, was die Modelle nicht wirklich belegen (Ist-Wert) |
| A07 | Dienstdatei verbietet der Leitstelle das Anhalten | Modell gilt als geschützt, Speicher freigeben lässt es stehen, ein Entladen von Hand lehnt der Maschinenraum ab |
| A08 | Anwendung ruft einen ausgeschalteten Dienst über `/v1/dienste/<name>/...` | Leitstelle startet ihn über den Maschinenraum, reicht Anfrage und Antwort unverändert durch (auch Fehlerstatus des Dienstes), Auftrag fertig mit Messung; ohne passende Fähigkeit `faehigkeit_nicht_erlaubt`, unbekannter Dienst `kein_modell`, ohne Schlüssel 401 |
| A05 | Neuer Agent-Schlüssel | der verbundene Agent wird getrennt und kommt mit dem alten Schlüssel nicht wieder herein |
| A07 | Absturz eines Dienstes, der laufen soll | Neustart nach Pause; mehr Abstürze im Zeitfenster als erlaubt: bleibt aus |
| A08 | Dienst läuft schon, von außen gestartet | wird übernommen statt doppelt gestartet; Anhalten trifft den lauschenden Prozess und seine Nachfahren |
| A09 | Agent oder Rechner startet neu | Sollzustand bleibt; eigene Gruppen werden innerhalb derselben Systemlaufzeit wiedererkannt, nach Rechnerneustart wird gestartet, was laufen soll |
| A10 | Dienst wird in der Startzeit nicht erreichbar | Versuch wird beendet, Meldung mit der letzten Protokollzeile |
| A11 | Der echte Kanal des Maschinenraums schläft ein und wacht auf | Leitstelle vermerkt sofort (unter 2 s), Dienstfassade 503 `rechner_schlaeft` mit Rechner; die Verbindung ruht; nach dem Aufwachen Anmeldung, Rechner erreichbar, Durchleitung wieder 200 |
| A13 | Ein Dienst wächst im Auftrag über seine Grenze (HELF-85) | Der Maschinenraum meldet die Sperre, beendet ihn sofort; die App bekommt 507 `speicher`, der Auftrag endet als Abbruch mit dem Grund; ein neuer Aufruf 423 `dienst_gesperrt`, der Dienst startet nicht wieder; die Modellansicht zeigt die Sperre. Gesperrt wird er nicht mehr angeboten (`/v1/models`, `/v1/dienste`, `/v1/steckbriefe` ohne ihn, HELF-84), Starten von Hand gibt 423 `dienst_gesperrt` |
| A14 | Das Modell eines Dienstes fehlt (entnommen oder Links ins Leere, LS-34) | Der Maschinenraum meldet `modell` `fehlt` mit Grund und startet ihn nicht; die Leitstelle blendet ihn für Apps aus (`/v1/models`, `/v1/dienste`), eine Anfrage an ihn endet sofort mit 503 `modell_nicht_vorhanden` und dem Grund; die Modellansicht zeigt "Modell fehlt". Kommt das Modell zurück, ist er ohne Eingriff wieder gelistet und nimmt Aufträge an (`test_modellstand.py`) |

Die Beobachtung am Leitstand vorbei ist in diesen Tests aus: sie liest Prozesse und Verbindungen des Rechners, auf dem
der Test läuft (je Takt Sekunden), und hielte damit die Dienstmeldungen auf.

## 3b. Schlaf eines Rechners (`test_schlaf.py`)

Leitstelle, Schein-Läufer und Schein-Agent (`tests/schein/agent.py`) auf echten Ports; Läufer und Agent liegen auf
demselben Rechner, wie LM Studio neben dem Maschinenraum.

| Nr | Szenario | Erwartung |
|---|---|---|
| R01 | Agent meldet `knoten.schlaeft` | Antwort `knoten.schlaf_vermerkt`; Rechner und beide Dienste `schlaeft`, null Fehlschläge, der Läufer wird nicht mehr gefragt; Lage ruhig mit "Mac Studio schläft"; Meldungen nennen Grund und Trennung |
| R02 | Aufrufe während des Schlafs | Chat mit und ohne Strom und Dienstfassade: 503 `rechner_schlaeft`, Retry-After 60, `error.x-leitstelle.rechner` = Mac Studio; im Verlauf abgelehnt mit diesem Grund |
| R03 | Zwei laufende Aufträge (mit und ohne Strom), Automatik "vorschlagen" | beide enden mit `rechner_schlaeft` (503 beziehungsweise letztes Stück `leitstelle_abbruch` mit Rechner), im Verlauf abgebrochen |
| R04 | Zwölf Stunden Schlaf mit vielen Takten (Stelluhr), Läufer antwortet nicht | kein Fehlschlag, kein Ausfall, keine Abfrage; nach dem Aufwachen ohne Takt sofort bereit, Meldung "aufgewacht nach 12,0 h", Chat geht |
| R05 | Neustart der Leitstelle während des Schlafs | Rechner und Dienste weiter `schlaeft`; ein danach unbekannter Name auf ihm gibt `rechner_schlaeft`; nach dem Aufwachen geht der Chat |
| R06 | Agent verschwindet ohne Meldung, Läufer antwortet nicht | 503 `dienst_nicht_erreichbar` (früher 403 `zone_nicht_erlaubt`), Retry-After 30, ohne Rechner |
| R07 | "Nicht mehr warten" von Hand | Dienste geprüft, Rechner nicht erreichbar, Aufrufe `dienst_nicht_erreichbar`; Prüfprotokoll; ein zweites Mal 404 |
| R08 | Rechner verschwindet ohne Schlafmeldung, Läufer im Ausfall mit langem Prüfabstand, dann meldet sich der Maschinenraum wieder an (HELF-183) | Dienste, die nicht antworteten, werden ohne Takt sofort geprüft: Läufer bereit, null Fehlschläge; bereite Dienste unberührt |

## 3c. Am Leitstand vorbei (`test_am_leitstand_vorbei.py`)

`knoten.fremde` mit Leitstelle, Schein-Läufer und Schein-Agent auf echten Ports. Den Läufer spricht die Leitstelle
direkt an; eine Verbindung von ihrem Rechner ist darum vermutlich sie selbst.

| Nr | Szenario | Erwartung |
|---|---|---|
| U06 | `knoten.fremde` mit Programm, Speicherverbraucher und Verbindung vom Rechner der Leitstelle (direkter Weg) | Lagebild `fremde` mit Deutung je Zugriff, `umgehungen` 2; die Leitstelle selbst nicht gemeldet; je Umgehung genau eine Meldung, auch nach weiteren Takten und kurzem Fehlen im Nachlauf |
| U07 | Dieselbe Verbindung, die Leitstelle hat auf dem Rechner keinen Läufer (mehr) eingetragen | sofort `rechner_der_leitstelle`, zählt als Umgehung, eine Meldung |
| U08 | Umgehungen verschwinden; dazwischen eine Meldung ohne Beobachtung | ohne Beobachtung weder weg noch da (Lagebild "nicht beobachtet"); nach dem Verschwinden je eine Meldung "nicht mehr gesehen", danach keine mehr |
| U09 | Nachlauf | kurz fehlend und wieder da: nichts; erst nach dem Nachlauf seit dem letzten Sehen einmal weg; nach dem Trennen des Maschinenraums wird neu gemeldet |

## 3d. Last des Läufers, der Apps, des Rechners und des Docker-Rechners (`test_rechnerlast.py`, `test_am_leitstand_vorbei.py`)

ZUSAMMENSPIEL Z6. In der Schein-Welt kommt `knoten.last` alle 15 s über denselben Weg in den Verbund wie im Betrieb
(L01 bis L17); L20 bis L23 mit Leitstelle, Schein-Läufer und Schein-Agent auf echten Ports. Die Messung selbst und das
Beenden mit nachgestellter Prozesstabelle, nachgestelltem lsof und nachgestellten Signalen prüft der Maschinenraum
(`tests/test_laeuferlast.py`).

| Nr | Szenario | Erwartung |
|---|---|---|
| L01 | Regel "Läufer arbeitet ohne Auftrag" an; ein Arbeiter rechnet 100 % eines Kerns, ein zweiter 2 %, kein Auftrag der Leitstelle auf dem Läufer | nach 285 s nichts, nach der vollen Frist (300 s) genau der Arbeiter über der Schwelle wird beendet, eine Maßnahme "rechnete 5 min ohne Auftrag mit 1,0 Kernen; wird beendet"; meldet der Maschinenraum ihn danach noch, kein zweites Mal |
| L02 | Dasselbe, am Läufer hängt ein Programm am Leitstand vorbei | nicht beendet, Ende "rechnet für ein Programm am Leitstand vorbei, nicht beendet"; der Befund bleibt sichtbar |
| L03 | Ein Auftrag der Leitstelle läuft im Fenster auf dem Läufer | nichts, solange er läuft; die Frist zählt ab seinem Ende |
| L04 | Regel ab Werk aus | nichts beendet, der Befund steht im Verbund |
| L05 | Hauptprozess und Sonstiges rechnen hoch | nie ein Befund, nie beendet |
| L06 | Eine Messung unter der Schwelle | die Frist beginnt neu |
| L07 | Der neue Arbeiter desselben Modells hängt kurz danach wieder | das zweite Beenden innerhalb des Fensters ist Flattern: gesperrt, kein zweites Beenden |
| L10 | Regel "Hintergrund bei Rechnerlast", Fremdlast 30, 55, 80, 70, 60, 45, 35 % je 75 s | frei, gedrosselt, angehalten, angehalten (Abstand), gedrosselt, gedrosselt (Abstand), frei; vier Maßnahmen mit Fremdlast im Mittel und Grenze; andere Rechner unberührt |
| L11 | Angehalten; ein Hintergrund- und ein normaler Einbettungsauftrag | der normale läuft; der Hintergrund wartet mit "Hintergrund auf Mac Studio angehalten", auch nach der Fairness-Frist; nach dem Freigeben läuft er |
| L12 | Angehalten, während ein Hintergrundauftrag läuft | er rechnet zu Ende |
| L13 | Gedrosselt; vier Einbettungen im Hintergrund warten | keine weitere Instanz, die Grundinstanz arbeitet; kommen normale dazu, wird verstärkt |
| L14 | Gedrosselt; eine weitere Einbettungsinstanz ohne Auftrag, eben noch genutzt | sofort entladen, "Hintergrund gedrosselt, kein Auftrag" (frei erst nach der Ruhezeit) |
| L15 | Angehalten, dann keine Messung mehr (Maschinenraum getrennt) | freigegeben, "Last nicht mehr gemessen" |
| L16 | Regel aus | die Stufe bleibt frei |
| L17 | Gespeichertes Regelwerk ohne die neuen Szenarien | "Läufer ohne Auftrag" aus, "Hintergrund bei Rechnerlast" an, Gespeichertes bleibt |
| L20 | `knoten.last` vom Schein-Agenten | Lagebild `last` mit Rollen, Kernen, Aufträgen der Leitstelle; Befund einmal im Verlauf; Beenden von Hand: Hauptprozess 409, Arbeiter ohne Auftrag 200 mit Befehl `laeufer_prozess_beenden` an den Agenten, danach "wird schon beendet" 409; verschwindet er, "ist beendet" im Verlauf |
| L21 | Beenden von Hand gleich nach der ersten Messung | 409: "rechnet nicht seit der Frist über der Schwelle ohne Auftrag", kein Befehl |
| L22 | Regel an | die Leitstelle schickt den Befehl selbst, Maßnahme im Lagebild |
| L23 | Fremdlast 90 %, dann Maschinenraum getrennt | Hintergrund angehalten mit Grund und Meldung; ohne Messung wieder frei |
| L24 | Docker-Last (8 Kerne) 50, 75, 95, 75, 25 % je 75 s | frei, gedrosselt, angehalten, gedrosselt, frei; Gründe nennen die Docker-Last und ihre Grenzen 70 und 90 %; beim Freigeben jedes gemessene Maß |
| L25 | Container von Fundus voll, Fundus hat Hintergrundarbeit (Docker-Projekte `fundus`) | zählt nicht zur Docker-Last, Hintergrund bleibt frei; ohne Hintergrundarbeit zählt er und hält an |
| L26 | Fremdlast 85 % gemeldet, davon 78 Punkte Container der eigenen Hintergrundarbeit | Fremdlast 7 %, Docker-Last 0: frei (die virtuelle Maschine zählt nicht doppelt) |
| L27 | Fremdlast 55 %, dann Docker-Last 95 %, dann Fremdlast 80 % ohne Container | gedrosselt durch die Fremdlast, angehalten durch die Docker-Last, die Fremdlast hält die Stufe |
| L28 | `knoten.last` mit Apps und Docker-Rechner vom Schein-Agenten; Anwendung mit Docker-Projekten | Lagebild: Apps je Teil mit Kernen und Speicher und zusammen, Container mit Anwendung, Docker-Last 26,5 %, Fremdlast ohne Container; Apps ohne Prozessnummern: nur der Vermerk; Docker-Projekte bereinigt, ungültige Namen 422 |

## 3e. Verwaltung (`test_dienste_bearbeiten.py`, `test_regelwerk.py`)

| Nr. | Situation | Erwartet |
|---|---|---|
| V01 | Dienst des Maschinenraums bearbeiten, das Formular schickt alle Felder unverändert mit (auch `agent://<Rechner>`) | gespeichert, nur der Name ändert sich; das Lagebild nennt je Dienst die einstellbaren Felder (`aenderbar`, beim Maschinenraum nur der Name) |
| V02 | Adresse oder Plätze des Maschinenraum-Dienstes ändern | 422 `adresse` ("vergibt die Leitstelle selbst") beziehungsweise `nicht_aenderbar` mit den Feldern; nichts gespeichert |
| V03 | Modell-Läufer mit unveränderter Adresse (auch mit Schrägstrich am Ende) speichern | keine Änderung der Adresse; das Prüfprotokoll nennt, was sich geändert hat ("Dienst geändert: der Name") |
| V04 | Regelwerk lesen | sechs Gruppen; jede Maßnahme genau einmal schaltbar, jeder Wert des Regelwerks genau einmal mit Erklärung, Einheit, Vorgabe und Grenzen (die Vorgabe liegt darin) |
| V05 | Regel "Läufer ohne Auftrag" an, Frist und Warnschwelle ändern, eine zurück auf die Vorgabe, neu starten | wirkt sofort und steht im Lagebild; Prüfprotokoll "Regelwert Frist (Läufer und Last): 5 min auf 10 min" und "Regel Läufer ohne Auftrag: aus auf an"; gespeichert nur die Abweichungen; nach dem Neustart geladen |
| V06 | Wert außerhalb der Grenzen, unbekannter Wert, Bruch bei einer Anzahl, Schalter mit Zahl, unbekannte Automatik, Anhalten unter Drosseln | 400 `eingabe` beziehungsweise 404 `unbekannt` mit Satz; nichts übernommen, nichts gespeichert |
| V07 | Regel "Hintergrund bei Rechnerlast" aus, während ein Rechner gedrosselt ist; Automatik auf Vorschlagen, während Hintergrund nach Lage angehalten ist | der Rechner wird frei, Hintergrund läuft wieder; beides im Verlauf ("wirkt nicht mehr") |

## 3f. Externer Anbieter wie Hetzner (`test_extern.py`, `test_zuteiler.py`, `test_ablage.py`)

| Nr. | Situation | Erwartet |
|---|---|---|
| X01 | Anbieter mit Qwen3.6-35B-A3B und Qwen3.8-27B | beide einzeln mit Kontext 262.144, Parametern 35 (3 aktiv) und 27 (27 aktiv, dicht); Eignung schnell beziehungsweise gründlich samt Zweck abgeleitet; in `/v1/models` und `/v1/steckbriefe?eignung=schnell`; immer bereit, Größe 0; aktive Parameter von Hand gehen vor und heben den Vergleich auf |
| X02 | Chat an Qwen3.8-27B, dann einer mit `max_tokens` 5 bei einer Grenze von 10 Token heraus | Nutzung des Modells 1 Anfrage, 3 Token hinein, 7 heraus (echt aus usage), des Schlüssels mit der Abfrage der Modelle; der zweite wartet mit "Grenze von 10 Token heraus je Minute erreicht" 60 s und läuft danach |
| X03 | Strom ohne `stream_options` | zum Anbieter mit `include_usage`; die Anwendung bekommt kein Stück ohne `choices`, der Verlauf hat die Token; wer es verlangt, bekommt es |
| X04 | Fähigkeiten prüfen | je Modell eine Anfrage mit Bild; das Mischmodell belegt Bild beschreiben (Antwort "Rot."), das dichte nicht (400 des Anbieters); Fähigkeiten, Steckbrief mit Zeitpunkt (Quelle gemessen), Prüfprotokoll, Nutzung; ein Bild an das dichte ist danach `kein_modell`; nach dem Neustart geladen |
| X05 | Fähigkeiten prüfen bei einer Grenze von 2 Anfragen (eine schon durch die Abfrage der Modelle) | 429 `grenze` mit Satz, keine Anfrage an den Anbieter |
| X06 | Grenzen der Token im Kern (Schein-Welt) | geschätzte Token offener Anfragen zählen sofort, der echte Verbrauch ersetzt sie; ein großer Auftrag wartet mit Grund und Frist, ein kleiner läuft; Token heraus zählen ab dem Ende |
| X07 | Datenbank aus 0.23 (Revision 0009) mit Hetzner und Steckbrief von Hand | Migration 0010: Token-Grenzen und aktive Parameter leer, Proben speicherbar |

## 3g. Bilder erzeugen (`test_bilder.py`, `test_bildformat.py`)

Das Bildmodell wählt immer die Anwendung (`model`, ihre `alternativen` in ihrer Reihenfolge; ohne `model` 400
`modell_fehlt`); die Leitstelle entscheidet nur Quelle, Laden, Entladen, Warten und Vorrang (B08, B10, B11).

`test_bilder.py`: der Ablauf der Bildschmiede (ComfyUI) gegen die Schein-Bildschmiede und Ende zu Ende über die Fassade
mit dem echten Maschinenraum. `test_bildformat.py`: der Bildablauf "bildformat" gegen den Schein-Bilddienst (wie ein
Dienst des Bildwerks mit MOSS-Image, `tests/schein/bilddienst.py`; er rechnet kein Bild, die Bilder sind PNG mit einem
Bildpunkt), Ende zu Ende mit dem echten Maschinenraum, der ihn als Prozess startet (Beobachtung, Läufer und Stellwerk
aus), und im Kern gegen die Schein-Welt.

| Nr. | Situation | Erwartet |
|---|---|---|
| B01 | Ablauf erzeugt zwei Bilder 1344x768 mit Startwert 42 und 8 Schritten | Anfrage mit `prompt`, `size`, `n`, `seed`, `steps`, `response_format`, ohne `model`; zwei PNG aus `data[].b64_json`; gleicher Startwert gleiche Bilder, anderer andere; ohne Schritte geht `steps` nicht mit |
| B02 | Steckbrief lesen | aus `GET v1/models`: Modell `moss-image`, Name, Aliase, Fläche ab 262144 Pixeln, Kanten bis 2048, Schritte 1 bis 218 (Vorgabe 50), bis 4 Bilder, Lizenz, Quantisierung, Parameter; ein Dienst ohne diesen Weg (404) sagt nichts |
| B03 | Absagen je Antwortcode | 400 und 422 `eingabe` (Prüffehler als Feld und Satz), 409 `anderes_modell`, 501 `nicht_unterstuetzt`, 503 `dienst_nicht_bereit`, 499 `abgebrochen`, sonst `dienst_fehler`, je mit dem Satz des Dienstes; eine Absage der Durchleitung (`grund`, `meldung`) `dienst_nicht_erreichbar`, wiederholbar; am Dienst selbst: 256x256 gibt `eingabe`, ein ladendes Modell `dienst_nicht_bereit` |
| B04 | Abbruch, während der Dienst rechnet | die Verbindung ist zu, der Dienst hört auf (abgebrochen 1, keine Rechnung mehr, nichts fertig) |
| B05 | Bildregeln mit und ohne Steckbrief | 256x256: "Die Fläche muss zwischen 262144 und 4194304 Pixeln liegen; 256x256 hat 65536. Vorgabe von MOSS-Image-SFT: 1024x1024."; nicht durch 16 teilbar, Kante über 2048, 300 Schritte, mehr Bilder als `anzahl_max` je mit Satz; ohne Größe und Schritte 1024x1024 und 50; ohne Steckbrief die Vorgabegrenzen, Schritte ungeprüft und ungesetzt |
| B06 | Steckbrief speichern und wieder lesen | in der Ablage (Migration 0012), Überschreiben ersetzt |
| B07 | Schein-Welt: Bilddienst des Maschinenraums (24 GB, Start 120 s) für einen Bildauftrag, dann ein Textauftrag, für den nicht beides passt | "MOSS-Image wird auf Dienste auf Mac Studio gestartet"; solange er rechnet, weicht er nicht und der Text wartet; danach Leerlauf räumen entlädt ihn, beide Aufträge fertig |
| B08 | App verlangt `bildwerk-moss-image` (Maschinenraum startet den Schein-Bilddienst in 2,5 s) | vorher: `/v1/models` und `/v1/dienste` mit Zweck aus der Dienstdatei, `bild` null, aus; 4096x4096 gibt 400 `eingabe`, der Dienst bleibt aus. Strom: Hinweis "MOSS-Image startet auf Mac Studio seit ... (Startdauer noch nicht gemessen)", zwei PNG, `x-leitstelle` mit Startwert, Kennung, Größe, Schritten; der Dienst sah die Anfrage ohne `model`. Danach: Steckbrief in `/v1/models` (Herkunft dienst, Parameter 4,9, Quantisierung 8bit), `/v1/dienste`, `/v1/steckbriefe?faehigkeit=bild_erzeugen`, Verlauf "Steckbrief von MOSS-Image gelesen"; gleicher Startwert gleiche Bilder; `moss-image`, `MOSS-Image-SFT` und der Alias wählen denselben Dienst; ohne Größe und Schritte 1024x1024 und 50; 256x256, 300 Schritte, 1000x1000 geben 400 mit Satz, ohne dass der Dienst sie sieht; ohne `model` 400 `modell_fehlt` mit `x-leitstelle.modelle` und dem Satz "Die Anwendung muss ihr Modell nennen; die Leitstelle wählt keins." (die Leitstelle sucht keines aus), Alternativen ohne `model` 400 `eingabe`, eine unbekannte Alternative 404 `kein_modell` |
| B10 | Schein-Welt: die App verlangt MOSS-Image (nicht geladen) mit der Alternative FLUX (geladen und frei); ein drittes Bildmodell ist geladen | MOSS-Image wird gestartet, nicht die geladene Alternative; ist sein Dienst nicht erreichbar, rechnet die Alternative; das dritte, nicht genannte Modell nie |
| B11 | Verlangtes Modell bis 1024 Pixel je Kante, Alternative bis 2048 | 2048x1024 geht an die Alternative (das verlangte nimmt sie nicht an), sonst bleibt das verlangte vorn; nimmt keines die Anfrage an, 400 `eingabe` mit dem Grund des verlangten |
| B09 | Von Hand sofort gestoppt, während der Dienst rechnet; ein Fehler des Dienstes (500) | App 409 `nutzer`, Auftrag abgebrochen mit Grund, Modell wieder geladen ohne Auftrag; der Fehler kommt als 502 `dienst_fehler` mit dem Satz des Dienstes, Auftrag fehlgeschlagen; der Dienst hat die Rechnung abgebrochen (über den Maschinenraum erst ab 0.17.3, ZUSAMMENSPIEL, Bildweg) |
| B12 | Die Anwendung geht (Verbindung zu), während der Dienst rechnet; mit Strom und ohne | Auftrag abgebrochen mit Grund `anwendung`, der Dienst bricht die Rechnung ab (über die Durchleitung des Maschinenraums), Modell wieder geladen ohne Auftrag |
| B15 | Bildvorlagen (`images`) an ein Modell, das bearbeitet (Steckbrief `kann_bearbeiten`, `vorlagen_max` 2), und an eines, das es nicht kann | MOSS-Image: "MOSS-Image-SFT nimmt keine Bildvorlage an."; drei Vorlagen: "Höchstens 2 Bildvorlagen je Anfrage, nicht 3."; Steckbrief noch unbekannt: Vorprüfung lässt durch, danach ohne Steckbrief Absage; kein Base64 oder mehr als 4 Vorlagen: Form falsch; der Ablauf schickt die Vorlagen als Base64 an `v1/images/edits`, ohne Vorlagen an `v1/images/generations`; `lizenz_hinweis` im Steckbrief; ein reines Bearbeitungsmodell (`vorlagen_min` 1) lehnt eine Anfrage ohne Vorlage schon in der Vorprüfung ab: "Qwen-Image-Edit-2511 rechnet nur mit Bildvorlage, mindestens 1." |
| B16 | Bild bearbeiten (ATL-6): `POST /v1/images/edits` als Formular mit Datei `image` und als JSON mit `images`, App mit Recht `bild_bearbeiten`, Schein-Bilddienst mit Bearbeiten | Strom mit einem PNG, Startwert und Größe wie verlangt; der Dienst sah `edits` mit der Vorlage; nach dem Start nennt `/v1/steckbriefe?faehigkeit=bild_bearbeiten` das Modell; ohne Vorlage 400 "mindestens eine Bildvorlage"; ein Archiv ohne das Recht 403 `faehigkeit_nicht_erlaubt`; ohne `model` 400 `modell_fehlt` mit den Bildmodellen; die Bildablage bleibt leer |

## 4. Zweige je Vorlage

| Vorlage | Ende | Szenario |
|---|---|---|
| Umleiten | umgeleitet | S07 |
| | weiter warten | S09 (kein Platz), S10 (Zone), S11 (nicht installiert) |
| | warten lohnt mehr | S12, S42 |
| | Dienst läuft schon (Prüfung ja) | S12b |
| Leerlauf räumen | geräumt | S16, S12, S16b |
| | kein Leerlauf, der weichen darf | S17 (geschützt), S18 (Verweildauer), S19 (Bedarfsfrist) |
| | warten lohnt mehr | S16b |
| Vorwärmen | vorgewärmt | S20 |
| | kein Platz ohne Entladen | S21 |
| Auf Alternative ausweichen | ausgewichen | S22, S83 |
| | keine geladene Alternative | S23, S82 |
| | warten lohnt mehr | nur erreichbar, wenn die erwartete Wartezeit null ist; der Baustein ist in S43 geprüft |
| Extern ausweichen | extern | S24 |
| | Anwendung darf nicht extern | S25 |
| | Wartezeit unter der Schwelle | S25 |
| | kein externer Dienst | S25b |
| Umverteilen | umverteilt | S26, S37 |
| Verlagern | verlagert | S27 |
| Doppel auflösen | aufgelöst | S29 |
| | beide Kopien in Gebrauch oder geschützt | S30 |
| | kein Bedarf, Kopie bleibt | S30 |
| Hintergrund bei Lage | angehalten | S31 |
| | fortgesetzt | S31 |
| | nichts zu tun | S20, S34 (im Verlauf) |
| Hintergrund bei Rechnerlast | angehalten, gedrosselt, freigegeben; nach Fremdlast und Docker-Last | L10, L11, L23, L24 bis L27 |
| | Stufe bleibt | L10 (Abstand) |
| Läufer arbeitet ohne Auftrag | beendet | L01, L22 |
| | rechnet für ein Programm am Leitstand vorbei, nicht beendet | L02 |
| Sperren des Umschichters | Flattern | S34, S103, L07 |
| | abgelehntes Laden zählt nicht | S102 |
| | Höchstzahl je Fenster | S36 |
| | eine je Knoten und Takt | im Zufallslauf S38 |
| | Umleitung nur einmal | S37 |
| | Automatik vorschlagen und aus | S32, S33 |
| | Hauptregler | S28 |

## 5. Ein Szenario hinzufügen

1. Nummer vergeben (nächste freie), Test in die passende Datei, Docstring mit dem Satz, der das
   Szenario für Menschen erklärt.
2. Welt mit `welt_mit(**regeln)` aufbauen, Zustand mit `lade`, `entlade`, Budgets und Dienstzuständen
   einstellen; nie an der Wahrheit der Welt vorbei entscheiden (die Leitstelle sieht nur Messungen).
3. Erwartung über `ausgefuehrt`, `gesperrt`, `abschluesse` (Ende-Titel der Regel) und die Zustände im
   Verbund prüfen; Begründungen als Wortlaut prüfen, weil sie in der Oberfläche stehen.
4. Zeile hier eintragen, bei neuen Zweigen auch in Abschnitt 3.
