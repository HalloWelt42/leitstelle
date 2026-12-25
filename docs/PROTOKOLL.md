# Leitstellen-Protokoll, Fassung 1 (`leitstelle/1`)

Offen, einfach, erweiterbar. Ein Umschlag für alles: Aufträge, Signale, Messwerte, Befehle, Fragen.
Dieselbe Form läuft innerhalb der Leitstelle als Ereignis, über den Kanal zu den Anwendungen, von den
Knoten-Agenten herein und in die Oberfläche "Nachrichtenverkehr". Was man dort sieht, ist genau das,
was gesprochen wird.

## 1. Grundsätze

1. **Ein Umschlag.** Jede Nachricht hat dieselben Kopffelder; der Inhalt steht in `nutzlast`.
2. **JSON, UTF-8, Zeit mit Zeitzone.** Keine Binärdaten im Umschlag; Dateien gehen über
   Verweise (`datei_url`) oder die Fassade (multipart).
3. **Beide Richtungen, gleichberechtigt.** Anwendungen schicken Aufträge und Fragen; die Leitstelle
   schickt Zustände, Fortschritt, Ergebnis und Signale. Dienste und Knoten melden sich genauso an.
4. **Unbekanntes wird ignoriert.** Unbekannte Arten und Felder sind kein Fehler. Erweiterungen tragen
   die Vorsilbe `x-` (zum Beispiel `x-tubevault-video_id`). Eine neue Fassung bekommt eine neue
   `protokoll`-Kennung; die Leitstelle spricht alle, die sie kennt.
5. **Wörter statt Codes.** Zustände und Gründe sind Werte aus Listen mit festen Wörtern; die
   Oberfläche übersetzt sie, Anwendungen können sie ebenfalls anzeigen.
6. **Jede Nachricht ist eigenständig.** Sie enthält, was zum Verstehen nötig ist (Auftrags-Kennung,
   Knoten, Zahlen), nicht nur einen Verweis.
7. **Idempotent, wo es zählt.** `auftrag.anlegen` trägt eine von der Anwendung erzeugte `id`; ein
   zweites Anlegen mit derselben `id` legt keinen zweiten Auftrag an.

## 2. Umschlag

```json
{
  "protokoll": "leitstelle/1",
  "art": "auftrag.anlegen",
  "id": "9f1c7e0a3b4d4c6e8e2a1f5b7d9c0e21",
  "zeit": "2026-10-16T14:56:12.431+02:00",
  "von": "anwendung:zusage",
  "an": "leitstelle",
  "bezug": "a7d3c9e1f0b24d6a8c5e2f1b9d0a7c33",
  "nutzlast": { }
}
```

| Feld | Pflicht | Bedeutung |
|---|---|---|
| protokoll | ja | Fassungskennung, hier `leitstelle/1` |
| art | ja | Nachrichtenart `gruppe.verb`, Kleinbuchstaben |
| id | ja | 32 Hex-Zeichen (UUID ohne Striche), vom Absender erzeugt |
| zeit | ja | ISO 8601 mit Zeitzone und Millisekunden |
| von | ja | `rolle:kennung`; Rollen `anwendung`, `dienst`, `knoten`, `leitstelle`, `oberflaeche` |
| an | ja | Empfänger in derselben Form; `leitstelle` für den Kern |
| bezug | nein | Kennung des Auftrags oder der Nachricht, auf die sich diese bezieht |
| nutzlast | ja | Inhalt je Art, siehe unten; darf leer sein |

## 3. Transport

| Weg | Wofür | Form |
|---|---|---|
| WebSocket `/api/kanal` | Dauerverbindung für beide Richtungen: Signale, Fortschritt, Stücke, Herzschlag | Textrahmen, je Rahmen ein Umschlag; Anmeldung als erste Nachricht; Schlüssel im Kopf `Authorization: Bearer` oder in `anwendung.anmelden` |
| HTTP `POST /api/nachrichten` | Frage und Antwort ohne Dauerverbindung (Auftrag anlegen, Kapazität fragen, Steuerung) | Anfrage ist ein Umschlag, Antwort ist ein Umschlag; Streams als SSE mit einem Umschlag je Ereignis |
| HTTP `/v1/*` (Fassade) | Anwendungen ohne Umbau | OpenAI-Format; die Leitstelle wandelt intern in Umschläge |
| HTTP `GET /api/nachrichten?...` | Oberfläche und Werkzeuge lesen den Verkehr seitenweise | Liste von Umschlägen mit Filtern (ab, anzahl, art, teilnehmer, richtung) |

Transportsicherheit: Knoten-Agenten und Dienste außerhalb des Heimnetzes sprechen die Leitstelle nur über TLS
(`wss://`, `https://`) an; der Agent prüft das beim Installieren hinterlegte Zertifikat der Leitstelle. Im Heimnetz
ist Klartext für Anwendungen erlaubt, TLS wird angeboten und bevorzugt.

Verbindungen gehen immer von außen zur Leitstelle: Anwendungen, Dienste und Knoten-Agenten
verbinden sich; die Leitstelle öffnet keine Ports auf fremden Rechnern. Bricht die Verbindung ab,
verbindet sich die Gegenseite neu und bekommt mit `anwendung.angemeldet` den aktuellen Stand ihrer
Aufträge zurück. Verpasste Signale werden nicht nachgeliefert; der Stand ersetzt sie.

Herzschlag: alle 10 Sekunden (einstellbar) von jeder Dauerverbindung; Herzschläge und periodische Messwerte werden gespeichert, aber im Nachrichtenverkehr der Oberfläche standardmäßig ausgeblendet. Ohne Herzschlag gilt eine
Anwendung nach der eingestellten Frist (Vorgabe 60 s) als getrennt. Laufende Aufträge einer getrennten Anwendung laufen
weiter; das Ergebnis wartet, bis sie wiederkommt oder die Aufbewahrung endet.

Knoten-Agenten: eine Frist für Herzschläge gibt es nicht. Ein Agent, der still verschwindet (Netz weg, Strom weg),
fällt erst über den Ping der WebSocket-Verbindung auf (alle 20 s, Antwort binnen 20 s: nach 20 bis 40 s); seine Dienste
gelten dann als nicht erreichbar. Ein Rechner, der einschläft, meldet sich vorher mit `knoten.schlaeft` ab (4.2); er
gilt dann nicht als ausgefallen, sondern als schlafend, bis sich sein Agent wieder anmeldet.

## 4. Nachrichtenarten

### 4.1 Anmeldung

| Art | Richtung | Nutzlast |
|---|---|---|
| `anwendung.anmelden` | Anwendung an Leitstelle | `name`, `version`, `bibliothek` (Name und Fassung), `faehigkeiten` (gewünscht), `signale` (true, wenn die Anwendung Signale verarbeitet), `herkunft` (Adresse), optional `x-*` |
| `anwendung.angemeldet` | Leitstelle an Anwendung | `kennung`, `rechte` (erlaubte Fähigkeiten, Zonen, Priorität, Kostengrenze), `auftraege` (Stand aller offenen Aufträge dieser Anwendung), `lage`, `herzschlag_s` |
| `anwendung.abgelehnt` | Leitstelle an Anwendung | `grund` (unbekannter_schluessel, gesperrt, herkunft_nicht_erlaubt) |
| `anwendung.abmelden` | Anwendung an Leitstelle | leer; laufende Aufträge laufen weiter |
| `herzschlag` | beide | optional `last` (frei formulierbar, zum Beispiel offene Aufträge) |
| `dienst.anmelden` | Dienst oder Adapter an Leitstelle | `name`, `art`, `knoten`, `adresse`, `faehigkeiten`, `modelle` (Liste mit Name, Aliasse, Fähigkeit, Größe, Kontext, Zustand), `besonderheiten` |
| `dienst.zustand` | Dienst an Leitstelle | `zustand` (bereit, rechnet, pausiert, nicht_erreichbar), `auftraege_aktiv` |
| `dienst.modell` | Dienst an Leitstelle | `modell`, `zustand` (laedt, geladen, entladen, frei), `groesse_gb` |

### 4.2 Knoten

| Art | Richtung | Nutzlast |
|---|---|---|
| `knoten.anmelden` | Agent an Leitstelle, erste Nachricht nach dem Verbinden | `name`, `betriebssystem`, `architektur`, `speicher_gb`, `agent_version`, `messwege` (Liste der verfügbaren Messungen); ab Maschinenraum 0.28 `grafik_arbeitsmenge_gb` (empfohlene Arbeitsmenge der Grafik in GiB, Metal recommendedMaxWorkingSetSize; null ohne Metal oder bei älteren Fassungen) |
| `knoten.angemeldet` | Leitstelle an Agent, mit `bezug` | `knoten` (Kennung), `name` |
| `knoten.messwerte` | Agent an Leitstelle, im Takt (Vorgabe 5 s); nicht im Nachrichtenverkehr der Oberfläche | `speicher_gesamt_gb`, `speicher_belegt_gb`, `swap_belegt_gb`, `swap_gesamt_gb`, `cpu_prozent`, `last_1m`, `platte_frei_gb`, `platte_gesamt_gb`, `grafik_prozent`, `temperatur_c`, `leistung_w`; alles in GiB; ab Maschinenraum 0.23 `akku` (nur Rechner mit Akku, sonst null): `prozent` (Ladestand 0 bis 100), `netzteil`, `laedt`, `rest_min` (bis voll beim Laden, bis leer ohne Netzteil, sonst null), `kapazitaet_prozent` (heutige volle Kapazität in Prozent der ursprünglichen, null wenn das System sie nicht nennt), `zyklen`; gefragt höchstens alle 30 s; ab Maschinenraum 0.28 `grafik_belegt_gb` (vom Grafiktreiber belegter Speicher aller Programme) und `speicherdruck` (`normal`, `warnung`, `kritisch`); fehlende Werte sind null, nie genullt |
| `knoten.dienste` | Agent an Leitstelle, bei jeder Änderung und spätestens alle zehn Takte | `dienste`: je Dienst `kennung`, `name`, `faehigkeiten`, `port`, `zustand` (aus, startet, laeuft, stoppt, gestoert), `fremd` (läuft, aber nicht vom Agenten gestartet), `gb_jetzt` (gerade gemessen, sonst null), `bedarf_gb` (was er laufend braucht: höchster gemessener Wert, mindestens die Schätzung; damit plant die Leitstelle), `aktiv` (arbeitet gerade, nach Prozessorlast), `anhalten_erlaubt` (darf die Leitstelle ihn anhalten), `meldung` |
| `knoten.fremde` | Agent an Leitstelle, im Takt der Messung; nicht im Nachrichtenverkehr der Oberfläche | Zugriffe am Leitstand vorbei auf die Modelle dieses Rechners: `beobachtet` (falsch, wenn der Agent es nicht messen kann oder die Beobachtung aus ist; dann sagt die Liste nichts), `zugriffe`: je Zugriff `art` (`laeufer`: Verbindung zum Modell-Läufer, die nicht über die Durchleitung kommt; `speicher`: Programm mit viel Speicher, das weder Dienst noch Läufer ist), `wer` (Programmname oder Adresse im Netz), `pid` (nur auf diesem Rechner), `befehl` (Befehlszeile, gekürzt), `ordner` (Arbeitsordner), `verbindungen` (bei `laeufer`), `gb` (bei `speicher`), `vom_rechner_der_leitstelle` (Adresse im Netz ist die des Rechners der Leitstelle) |
| `knoten.last` | Agent an Leitstelle, im Takt der Beobachtung (Vorgabe 15 s), aus derselben Aufnahme wie `knoten.fremde`; nicht im Nachrichtenverkehr der Oberfläche | Last des Modell-Läufers und des Rechners: `kerne` (logische Kerne), `laeufer`: je Prozess des Läufers (der Prozess am Läufer-Port samt Nachfahren) `pid`, `name`, `rolle` (`haupt`: lauscht am Port, `arbeiter`: hat eine Modelldatei offen oder eine Bibliothek eines Rechenwerks geladen, also eine geladene Instanz, `sonstig`: alles andere), `modelldatei` (bei `arbeiter`: Pfad der offenen Modelldatei, erkannt an den Endungen aus `beobachtung.modelldateien`; leer bei einem Arbeiter ohne offene Modelldatei), `cpu_prozent` (Rechenzeit seit der letzten Messung je Wandzeit, in Prozent eines Kerns; beim ersten Mal und bei neuer pid null), `gb`; `fremd_prozent` (Last aller übrigen Prozesse ohne Läufer, ohne Dienste des Maschinenraums und ohne Apps des Stellwerks, Anteil aller Kerne, 0 bis 100; beim ersten Mal null); `gemessen` (falsch ohne lsof oder ohne Läufer-Port: dann sagt `laeufer` nichts); ab Maschinenraum 0.17 `apps`: die Apps des Stellwerks (vom Stellwerk gestartet, kein KI-Dienst) mit `gemessen` (falsch, wenn das Stellwerk nicht antwortet oder keine Prozessnummern meldet), `meldung` (warum nicht) und je laufendem nativem Teil `app`, `app_name`, `teil`, `name`, `pids` (seine Prozesse samt Nachfahren, jeder nur einmal), `cpu_prozent` (Prozent eines Kerns, nach der Regel der Fremdlast) und `gb`; null ohne eingetragenes Stellwerk. Ihre Prozesse zählen weder als fremder Speicher in `knoten.fremde` noch zur Fremdlast; spricht einer den Läufer direkt an, bleibt das eine Umgehung; ab Maschinenraum 0.16 `docker`: Last des Docker-Rechners (die virtuelle Maschine der Container) mit `gemessen`, `kerne`, `speicher_gb` und je Container `name`, `projekt` (Compose-Projekt), `cpu_prozent` (Prozent eines Kerns des Docker-Rechners), `gb`; null, wenn nicht gemessen. Die Leitstelle zeigt beides beim Rechner und rechnet aus `docker` das zweite Maß der Regel "Hintergrund bei Rechnerlast" (ZUSAMMENSPIEL Z6b). Zeitbasiert, nicht mit `cpu_prozent` der Messwerte zu mischen |
| `knoten.befehl` | Leitstelle an Agent | `befehl` (dienst_starten, dienst_anhalten, laeufer_prozess_beenden), `ziel` (Kennung des Dienstes; bei laeufer_prozess_beenden die pid); Befehle sind auf die Dienstverwaltung und das Beenden eines Arbeiters des Läufers begrenzt. Bei laeufer_prozess_beenden prüft der Agent vorher selbst, dass die pid gerade ein Arbeiter des Läufers ist (den Hauptprozess, fremde und verschwundene Prozesse lehnt er ab), beendet erst freundlich (SIGTERM), nach seiner Anhaltezeit hart (SIGKILL), und nennt im Ergebnis Name, Modelldatei und Weg |
| `knoten.befehl_ergebnis` | Agent an Leitstelle, mit `bezug` auf den Befehl | `befehl`, `ziel`, `erfolg`, `meldung`; ein Start antwortet erst, wenn der Dienst erreichbar ist oder seine Startzeit verstrichen ist |
| `knoten.schlaeft` | Agent an Leitstelle, unmittelbar vor dem Einschlafen des Rechners | `grund` (`leerlauf`: nach der Leerlaufzeit, `angefordert`: von Hand, Deckel, Ein-Taste), `meldung`; danach schließt der Agent die Verbindung mit Code 1000 und Grund `schlaeft` und meldet sich erst nach dem Aufwachen wieder an |
| `knoten.schlaf_vermerkt` | Leitstelle an Agent, mit `bezug` auf `knoten.schlaeft` | leer; der Agent wartet höchstens 3 s darauf (eine ältere Leitstelle antwortet nicht) und schließt in jedem Fall |
| `knoten.angemeldet`, `knoten.getrennt` | Leitstelle an Oberfläche | `knoten`, `name`; bei der Anmeldung dazu die Angaben aus `knoten.anmelden` |
| `knoten.schlaeft`, `knoten.aufgewacht` | Leitstelle an Oberfläche | `knoten`, `name`; beim Einschlafen dazu `grund` |

Durchleitung: der Agent meldet in `knoten.anmelden` den Port `durchleitung_port`. Die Leitstelle ruft dort
`/<dienst>/<pfad>` mit demselben Schlüssel als Bearer auf; der Agent reicht an den Dienst weiter, der nur auf seinem
Rechner lauscht. Ziel ist die Adresse, von der aus sich der Agent verbunden hat.

Den Modell-Läufer eines Rechners spricht die Leitstelle direkt unter seiner Adresse an; durch die Durchleitung gehen nur
die Dienste des Agenten. Die Leitstelle ist die zentrale Steuerung und Überwachung: sie muss nicht jedes Bit
durchschleifen, aber sie sieht, was auf den Rechnern geschieht, und greift ein, wo es nötig ist.

Am Leitstand vorbei: die Leitstelle deutet jeden Zugriff aus `knoten.fremde`. Eine Verbindung zum Läufer aus dem Netz
von der Adresse der Leitstelle ist, solange sie einen Läufer dieses Rechners eingetragen hat (den sie direkt anspricht),
vermutlich sie selbst (`leitstelle_direkt`, keine Umgehung); sonst ist es ein anderes Programm auf ihrem Rechner
(`rechner_der_leitstelle`); alles andere heißt `umgehung`. Das Lagebild trägt je Knoten `fremde` (`beobachtet`,
`zugriffe` mit `deutung`, `umgehungen` als Zahl der echten Umgehungen). Jede Umgehung (Schlüssel aus Art, wer und
Prozess) steht einmal in den Meldungen, wenn sie auftaucht, und einmal, wenn sie verschwunden ist; verschwunden heißt
seit `LEITSTELLE_FREMDE_NACHLAUF_S` (Vorgabe 60 s) nicht mehr gemeldet, damit Programme, die den Läufer immer wieder kurz
ansprechen, nicht flackern.

Last (ZUSAMMENSPIEL Z6): die Leitstelle schreibt je Arbeiter die Reihe der Messungen über `laeufer_schwelle_prozent`
fort und hält die Fremdlast über `last_frist_s` (Regelwerk). Das Lagebild trägt je Knoten `last` (`gemeldet`,
`gemessen`, `kerne`, `fremd_prozent`, `fremd_mittel_prozent`, `laeufer` mit `ohne_auftrag_seit_s` und `beenden_s`,
`auftraege` und `zuletzt_s` der Leitstelle auf dem Läufer, `umgehungen` am Läufer, `stufe`, `stufe_grund`,
`stufe_seit_s`) und dazu das ganze `regelwerk`. Ein Arbeiter, der seit `laeufer_frist_s` über der Schwelle rechnet,
während kein Auftrag der Leitstelle auf einem Läufer des Rechners lief, zugeteilt war oder geladen wurde, steht einmal in
den Meldungen, wenn er so erkannt ist, und einmal, wenn er es nicht mehr ist oder beendet wurde. Beenden von Hand:
`POST /api/knoten/<kennung>/laeufer/<pid>/beenden`, mit derselben Prüfung wie die Regel (409 `nicht_anhaltbar` sonst;
502 `dienst_fehler`, wenn der Agent ablehnt); die Leitstelle wartet höchstens `LEITSTELLE_LAEUFER_BEFEHL_S` (Vorgabe 60 s)
auf die Antwort. Befehl und Regel gibt es nur für Agenten, die `knoten.last` melden.

Schlaf: nach `knoten.schlaeft` führt die Leitstelle den Rechner als schlafend (Zustand `schlaeft`, mit Zeitpunkt; der
Vermerk übersteht ihren Neustart). Seine Dienste heißen `schlaeft`, werden nicht geprüft und zählen keine Fehlschläge;
laufende Aufträge auf ihm enden mit `rechner_schlaeft`, neue werden mit 503 `rechner_schlaeft` abgelehnt (7), solange
ihr Modell nur auf schlafenden Rechnern liegt. Die Lage bleibt ruhig und nennt ihn als Hinweis. Die nächste
`knoten.anmelden` desselben Agenten beendet den Schlaf; seine Dienste werden sofort geprüft. Von Hand beendet ihn
`POST /api/knoten/<kennung>/schlaf_beenden` ("Nicht mehr warten").

Transport: WebSocket `/agent/kanal` mit dem Schlüssel des Agenten als Bearer. Unbekannter Schlüssel: Schließen mit
Code 4401 und Grund `unbekannter_schluessel`; ein neu erzeugter Schlüssel trennt den verbundenen Agenten mit
`schluessel_erneuert`; vor dem Schlaf schließt der Agent selbst mit 1000 und `schlaeft`. Die Modelle der Nutzlasten stehen in `backend/leitstelle/protokoll/knoten.py`; der Agent
führt einen Spiegel, den ein Test deckungsgleich hält.

### 4.3 Aufträge

| Art | Richtung | Nutzlast |
|---|---|---|
| `auftrag.anlegen` | Anwendung an Leitstelle | `faehigkeit`, `titel` (für Menschen), `eingabe` (je Fähigkeit, siehe 5), `modell` (Pflicht, die Wahl der Anwendung), `alternativen` (optional, ihre Ausweichliste in ihrer Reihenfolge), `prioritaet` (optional), `streaming` (true/false), `anhaltbar` (true, wenn die Anwendung mit Pausen leben kann), `frist` (optional, bis wann sinnvoll), `x-*` |
| `auftrag.angenommen` | Leitstelle an Anwendung | `auftrag` (Kennung), `platz` in der Warteschlange, `zustand` (eingereiht, zugeteilt, wartet_speicher, wartet_ruhe), `voraussichtlich_start_s`, `zuteilung` (Dienst, Modell, Knoten, Zone) wenn bekannt, `begruendung` |
| `auftrag.abgelehnt` | Leitstelle an Anwendung | `grund` (faehigkeit_nicht_erlaubt, modell_fehlt, zone_nicht_erlaubt, kostengrenze, kontingent, gesperrt, kein_dienst), `begruendung` |
| `auftrag.laeuft` | Leitstelle an Anwendung | `auftrag`, `zuteilung`, `gestartet` |
| `auftrag.fortschritt` | Leitstelle an Anwendung | `auftrag`, `prozent` (0 bis 100 oder null), `schritt` (Wort), `abschnitt`, `abschnitte`, `rest_s` (Schätzung), `token`, `token_s` |
| `auftrag.stueck` | Leitstelle an Anwendung | `auftrag`, `folge` (laufende Nummer), `inhalt` (Textstück oder Verweis auf Datenblock), `rolle` (text, denken, werkzeugaufruf) |
| `auftrag.ergebnis` | Leitstelle an Anwendung | `auftrag`, `ergebnis` (je Fähigkeit, siehe 5), `messung` (Dauer, erstes Stück, Token rein und raus, Modell, Dienst, Knoten, Kosten) |
| `auftrag.fehler` | Leitstelle an Anwendung | `auftrag`, `grund` (Wort), `meldung` (Text des Dienstes), `wiederholbar` (true/false), `teilergebnis` (optional) |
| `auftrag.abgebrochen` | Leitstelle an Anwendung | `auftrag`, `grund`, `teilergebnis` (bisher Erzeugtes), `speicher_frei_in_s`; nur bei sofortigem Stopp. Beim Auslaufen endet der Auftrag normal mit `auftrag.ergebnis`, und die Anwendung erhält `signal.gesperrt` (bis auf Widerruf nichts Neues) |
| `auftrag.pausiert`, `auftrag.fortgesetzt` | Leitstelle an Anwendung | `auftrag`, `grund` (nutzer, regel_hintergrund, lage, dringend_vor) |

### 4.4 Steuerung

| Art | Richtung | Nutzlast |
|---|---|---|
| `auftrag.anhalten` | Anwendung oder Oberfläche an Leitstelle | `auftrag`; Antwort `auftrag.pausiert` oder `auftrag.fehler` mit Grund `nicht_anhaltbar` |
| `auftrag.fortsetzen` | dito | `auftrag` |
| `auftrag.stoppen` | dito | `auftrag`, `modus` (auslaufen: fertig rechnen, danach `signal.gesperrt` an die Anwendung; sofort: abbrechen mit `auftrag.abgebrochen`), `grund` (Text für die Anwendung) |
| `auftrag.prioritaet` | dito | `auftrag`, `prioritaet` |
| `anwendung.pausieren`, `anwendung.fortsetzen`, `anwendung.sperren`, `anwendung.freigeben` | Oberfläche an Leitstelle | `anwendung`, `grund` |
| `knoten.wartung`, `knoten.wartung_ende` | Oberfläche an Leitstelle | `knoten`; Wartung heißt: laufende Aufträge laufen aus, nichts Neues |
| `leitstelle.modus` | Oberfläche an Leitstelle | `modus` (normal, auslaufen, halt), `hintergrund` (true/false), `grund`; Hauptregler, wirkt sofort auf den Verbund; Antwort `leitstelle.modus_gesetzt` mit `betroffene_auftraege` |
| `leitstelle.massnahme` | Leitstelle an Oberfläche und Protokoll | `massnahme` (Kennung), `art` (umleiten, leerlauf_raeumen, vorwaermen, kette_ausweichen (Auf Alternative ausweichen), extern_ausweichen, umverteilen, verlagern, doppel_aufloesen), `zustand` (geplant, ausgefuehrt, geprueft_ohne_aktion, nicht_ausgeloest, rueckgaengig), `grund`, `gewinn_s`, `kosten_s`, `schritte`, `betroffene_auftraege`, `knoten` |
| `leitstelle.massnahme_rueckgaengig`, `leitstelle.massnahme_ausfuehren` | Oberfläche an Leitstelle | `massnahme`; ausführen gilt für die Stufe Vorschlagen |
| `regel.speichern`, `regel.schalten`, `regel.trockenlauf` | Oberfläche an Leitstelle | `regel` (Kennung), `graph` (Regelgraph als Daten), `aktiv`; Antwort `regel.gespeichert` mit Fassung oder `regel.fehler` (Zyklus, offener Ausgang, Typ), `regel.trockenlauf_ergebnis` mit genommenem Weg und Zwischenwerten |
| `speicher.freigeben` | Oberfläche an Leitstelle | `knoten`, `vorschau` (true liefert nur den Plan), `nach_auftrag` (optional: erst wenn dieser Auftrag fertig ist) |

### 4.5 Signale (Leitstelle an Anwendung oder Dienst)

Signale sind Zustandsmeldungen ohne Antwortpflicht. Eine Anwendung bekommt nur, was sie betrifft.

| Art | Nutzlast | Wann |
|---|---|---|
| `signal.speicher` | `knoten`, `zustand` (frei, knapp, voll), `frei_gb`, `gesamt_gb`, `budget_gb`, `grund`, `voraussichtlich_frei_in_s`, `betroffene_auftraege` | Speicher über oder unter Schwellen; ein Auftrag der Anwendung wartet |
| `signal.lage` | `lage` (ruhig, angespannt, engpass), `begruendung` | Wechsel der Lage |
| `signal.gesperrt`, `signal.freigegeben` | `was` (anwendung, faehigkeit, zone), `grund`, `bis` (optional) | Sperre durch Nutzer oder Regel |
| `signal.pausiert`, `signal.fortgesetzt` | `was` (anwendung, auftraege, knoten), `grund` | Pause durch Nutzer oder Regel |
| `signal.modell` | `modell`, `zustand` (wird_geladen, bereit, entladen, nicht_verfuegbar), `knoten`, `dauer_s` | Modell wechselt den Zustand und die Anwendung nutzt es |
| `signal.kosten` | `anwendung`, `heute_euro`, `grenze_euro`, `anteil_prozent` | 80 Prozent und 100 Prozent der Grenze |
| `signal.zone` | `knoten`, `zone_alt`, `zone_neu` | Zonenwechsel (zum Beispiel VPN fällt aus) |
| `signal.dienst` | `dienst`, `zustand` | Dienst pausiert, zurück, nicht erreichbar |

### 4.6 Fragen (Anwendung an Leitstelle, Antwort kommt mit `bezug`)

| Art | Nutzlast | Antwort |
|---|---|---|
| `frage.kapazitaet` | `faehigkeit`, `modell` (optional), `umfang` (zum Beispiel Abschnitte) | `antwort.kapazitaet`: `jetzt` (true/false), `plaetze_frei`, `voraussichtlich_in_s`, `modell_geladen`, `begruendung` |
| `frage.modelle` | `faehigkeit` (optional) | `antwort.modelle`: Liste mit Name, Fähigkeit, Zustand, Knoten, Zone, Größe, Kontext |
| `frage.auftrag` | `auftrag` | `antwort.auftrag`: vollständiger Stand |
| `frage.lage` | leer | `antwort.lage` |

### 4.7 Einordnung statt Reservierung

Die früher hier beschriebene Reservierung für Stapelarbeit wurde nie gebaut und ist ersetzt (LS-23, LS-24): eine App
meldet Massenarbeit je Auftrag als Masse und der Nutzer markiert einzelne Aufträge als wichtig; Reihenfolge und Wirkung
stehen in [ARBEITSLOGIK.md](ARBEITSLOGIK.md), die Köpfe in 6.2, die Einschätzung vorab in 6.6.

### 4.8 Selbstauskunft: der Steckbrief je Modell

Eine Anwendung soll keine Modellnamen kennen müssen. Sie fragt, wofür ein Modell gemacht ist, und wählt danach:
"Welches Modell übersetzt lange Texte ins Deutsche?", "Was antwortet schnell?". Jedes Modell im Verbund hat dafür
einen Steckbrief. Die Leitstelle setzt ihn aus drei Quellen zusammen und nennt je Angabe, woher sie stammt.

**Felder**

| Feld | Inhalt |
|---|---|
| `zweck` | ein Satz: wofür das Modell oder der Dienst gemacht oder optimiert ist; leer heißt: niemand sagt etwas |
| `eignung` | Wörter (Tabelle unten): wofür es über seine Fähigkeiten hinaus besonders taugt |
| `sprachen` | Kürzel nach ISO 639-1 (`de`, `en`); leer heißt nicht angegeben, nicht "keine" |
| `faehigkeiten` | wie überall im Protokoll (`text`, `uebersetzen`, `stimme`, ...) |
| `kontext` | größter Kontext in Token |
| `parameter_mrd` | Parameter in Milliarden (Gesamtzahl, nicht die aktiven) |
| `parameter_aktiv_mrd` | je Schritt aktive Parameter in Milliarden: bei Mischmodellen weniger (aus dem Namen, `A3B` heißt 3, oder von Hand), sonst gleich gesamt |
| `quantisierung` | wie der Dienst sie nennt (`4bit`, `FP8`) |
| `zone` | `heim`, `fern` oder `extern`; extern heißt: Daten verlassen das Heimnetz |
| `anfragen_je_minute`, `token_ein_je_minute`, `token_aus_je_minute` | Grenzen des Anbieters je Minute (gleitend, je Schlüssel), wenn er welche hat |
| `geprueft` | Fähigkeitsproben der Leitstelle (Quelle `gemessen`): je Fähigkeit `belegt`, `zeit_s` und die gekürzte Antwort als `meldung` |
| `bild` | nur Bildmodelle, deren Dienst es sagt (übliches Bildformat, 6.1): `modell` (Kennung beim Dienst), `name`, `aliase`, `kann_bearbeiten`, `groessen` (`raster`, `kante_min`, `kante_max`, `pixel_min`, `pixel_max`, `vorgabe`, `empfohlen`), `schritte` (`vorgabe`, `kleinste`, `groesste`), `anzahl_max`, `beschreibung_max_token`, `textkodierer`, `lizenz`, `parameter_mrd`, `quantisierung`, `aufgaben` (je Aufgabe wie `entfernen` oder `fuellen` die Anweisungsvorlage des Modells: `anweisung` mit dem Platzhalter `{wunsch}`, `ohne_wunsch`, `sprache`, in die der Wunsch übersetzt wird, `signalfarbe` der markierten Fläche, wahlweise `beispiel` mit `motiv`, `ausgang` (das Bild vor der Markierung, wo es sich unterscheidet), `vorher` und `nachher` als kleine Bilder (data-URL) und `dauer_s` zum Vergleichen der Modelle; zusammensetzen tut die Anwendung), `abgerufen_s`; null, solange die Leitstelle ihn nicht gelesen hat |
| `gemessen` | `auftraege` (Grundlage), `rechenzeit_s`, `erstes_stueck_s`, `token_je_s` (Median der jüngsten 100 fertigen Aufträge), `ladezeit_s` (gleitender Mittelwert) |
| `herkunft` | je Feld die Quelle: `dienst`, `hand`, `gemessen`, `abgeleitet` |

**Eignung**

| Wort | Bedeutung |
|---|---|
| `denken` | schließt schrittweise; für schwierige Fragen, dauert länger |
| `programmieren` | für Quelltext |
| `lange_texte` | großer Kontext; abgeleitet ab 100 000 Token, wenn niemand etwas anderes sagt |
| `schnell` | kurze Wartezeit, auch auf Kosten der Tiefe; bei externen Anbietern abgeleitet für das Mischmodell, wenn der Anbieter auch ein dichtes anbietet |
| `gruendlich` | beste Ergebnisse, auch auf Kosten der Zeit; bei externen Anbietern abgeleitet für das dichte Modell im selben Vergleich |

**Quellen und Vorrang.** Von Hand Eingetragenes geht vor, dann die Auskunft des Dienstes, dann Abgeleitetes. Ein
Eintrag von Hand gilt je Modellfamilie (dasselbe Modell auf zwei Rechnern teilt ihn); ein leeres Feld lässt die
Auskunft des Dienstes stehen. Was die Dienste selbst sagen:

| Dienst | Selbstauskunft |
|---|---|
| Modell-Läufer (`openai_kompatibel` mit nativer Schnittstelle) | Beschreibung der Modellkarte als Zweck, `capabilities.reasoning` als `denken`, Quantisierung, Kontext, Parameter, Bilder und Werkzeuge (als Fähigkeiten) |
| Externer Anbieter (`extern_openai`) | Kontext (`max_model_len`), Parameter gesamt und aktiv aus dem Namen; im Vergleich der Textmodelle des Anbieters abgeleitet schnell (Mischmodell, für kurze Aufgaben) und gründlich (dicht, für lange Texte) mit passendem Zweck; Bild beschreiben nur, wenn eine Fähigkeitsprobe es belegt (von Hand am Dienst, `POST /api/dienste/<kennung>/faehigkeiten_pruefen`: je Modell ein kleines Bild mit einer Frage, zählt gegen die Grenzen) |
| Maschinenraum (Knoten-Agent) | aus der Dienstdatei: `beschreibung` als Zweck, `eignung`, `sprachen`; im Bericht `knoten.dienste` je Dienst als `selbstauskunft` |
| Bilddienst im üblichen Bildformat (etwa die Dienste des Bildwerks) | unter `GET /v1/models` das Feld `steckbrief` des Modelleintrags: daraus `bild`, dazu Parameter und Quantisierung, wenn der Maschinenraum sie nicht nennt. Die Leitstelle liest ihn über die Durchleitung gleich nach jedem Start des Dienstes (und vor dem ersten Auftrag, wenn das nicht ging), hält ihn über Neustarts (Ablage `bildsteckbriefe`) und meldet eine Änderung im Verlauf |

**Abfrage.** `GET /v1/steckbriefe` (Fassade, Schlüssel der Anwendung) mit den Filtern `faehigkeit`, `eignung` und
`sprache` liefert den vollständigen registrierten Katalog, eingeschränkt nur durch diese ausdrücklich gewählten Filter.
Sichtbarkeit erteilt keine Aufrufrechte; `aufruf_erlaubt` meldet die allgemeine Berechtigung der Anwendung.
Fähigkeit und Eignung müssen passen; bei `sprache` kommen zuerst die Modelle, die sie ausdrücklich können, dann die
ohne Angabe, darin geladene vor freien. `GET /v1/models` trägt denselben Steckbrief je Eintrag unter
`x-leitstelle.steckbrief`. Von Hand eintragen: `PUT /api/steckbriefe` (Verwaltung, Heimnetz) mit `familie`, `zweck`,
`eignung`, `sprachen`, `parameter_aktiv_mrd`; alles leer entfernt den Eintrag. Die Wahl zwischen Modellen bleibt bei der
Anwendung: sie nennt das gewünschte als `model` (bei externen zusätzlich mit Erlaubnis) oder sucht über die Eignung.

```json
{"object": "list", "data": [{"id": "qwen/qwen3-next-80b", "name": "Qwen3 Next 80B", "geladen": true,
  "steckbrief": {"zweck": "Übersetzen ins Deutsche", "eignung": ["denken", "lange_texte"], "sprachen": ["de", "en"],
                 "faehigkeiten": ["text", "uebersetzen"], "kontext": 262144, "parameter_mrd": 80.0, "quantisierung": "4bit",
                 "zone": "heim", "anfragen_je_minute": null,
                 "gemessen": {"auftraege": 100, "rechenzeit_s": 6.4, "erstes_stueck_s": 0.9, "token_je_s": 41.2, "ladezeit_s": 38.0},
                 "herkunft": {"zweck": "hand", "eignung": "dienst", "sprachen": "hand", "kontext": "dienst",
                              "parameter_mrd": "dienst", "quantisierung": "dienst", "gemessen": "gemessen"}}}]}
```

## 5. Eingabe und Ergebnis je Fähigkeit

| Fähigkeit | `eingabe` | `ergebnis` |
|---|---|---|
| text | `nachrichten` (Rolle und Inhalt wie im OpenAI-Format), `werkzeuge` (optional), `antwortformat` (optional: json_schema), `parameter` (Temperatur, höchstens Token, Denken an oder aus) | `nachricht` (Inhalt, Werkzeugaufrufe), `denken` (optional), `token` |
| einbettung | `texte` (Liste), `modell` | `vektoren` (Liste), `dimension`, `modell` |
| uebersetzen | `text`, `von`, `nach`, `stil` | `text` |
| hoeren | `datei_url` oder `datei` (Verweis auf Upload), `sprache`, `sprecher_trennen`, `woerter_mit_zeit` | `text`, `abschnitte` (Start, Ende, Text, Sprecher), `sprache` |
| stimme | `text`, `stimme`, `tempo`, `format` | `datei_url`, `dauer_s`, bei Streaming Stücke als Verweise auf Datenblöcke |
| stimme_klonen | `probe_url`, `text` | wie stimme |
| bild_beschreiben | `bild_url` oder `bild` (data-URL), `frage` | `text` |
| bild_erzeugen | `prompt`, `breite`, `hoehe`, `anzahl`, `seed`, `stil` | `bilder` (Liste von `datei_url`) |
| bild_erkennen | Dienst `bild-erkennen` unter `/v1/dienste/bild-erkennen/erkennen`: `bild` (multipart), `sprachen` (etwa de-DE, en-US), `gesichter` (ja oder nein) | `breite`, `hoehe`, `texte` (Text, Rahmen in Anteilen von oben links, Sicherheit), `gesichter` (Rahmen, Sicherheit), `ms` |
| handschrift_erkennen | Dienst `handschrift-erkennen` unter `/v1/dienste/handschrift-erkennen/erkennen`: JSON mit `striche` (je Strich `id` und `punkte` als [x, y, t, f, azimut, hoehe]) oder `inkml`, `bereiche` (Text oder Formel), `erkenner` (system, bildmodell, beide), `bildmodell`, `sprachen`, `vorrang` | `text`, `zeilen` (Text, Rahmen, Striche, `woerter` mit Rahmen, Strichen, `zuverlaessigkeit`, `lesarten`), `formeln` (LaTeX), `erkenner`, `hinweise`, `ms`; Beschreibung im Repo Handschrift, `docs/SCHNITTSTELLE.md` |
| bild_freistellen | `bild_url` | `datei_url` |
| musik | `prompt`, `dauer_s`, `parameter` | `datei_url` |
| werkzeug | `name`, `argumente` | `ergebnis` (frei) |
| vektorsuche | Dienst `vektorspeicher` unter `/v1/dienste/vektorspeicher/<pfad>`: die Schnittstelle des Vektorspeichers unverändert (Sammlungen, Suche, Punkte), dessen Schlüssel im Kopf `api-key` | wie der Vektorspeicher antwortet; der erste Aufruf nach der Ruhezeit wartet, bis er geladen ist (HELF-521) |
| medien | Dienst `ffmpeg` unter `/v1/dienste/ffmpeg/ffmpeg/auftrag`: JSON mit `eingaben` (Name zu http(s)-Adresse, ffmpeg auf dem Mac liest selbst), `ausgaben` (Name zu Endung), `argumente` (alles hinter ffmpeg, unverändert durchgereicht, `{name}` als Platzhalter), optional `dauer_s`. Vorher `GET /v1/dienste`: ist `ffmpeg` dort nicht `bereit`, rechnet die App mit ihrem eigenen ffmpeg | Strom aus JSON-Zeilen `start`, `fortschritt` (Zeit, Anteil, Tempo, Restzeit), `fertig` (Ausgaben, Protokoll) oder `fehler`; Ausgabe abholen mit `GET .../ffmpeg/ergebnis/<auftrag>/<datei>` und Kopf `X-Leitstelle-Instanz` der Antwort, danach `DELETE .../ffmpeg/ergebnis/<auftrag>` (MR-19, Beschreibung im Repo Klangwerk) |

Dateien: Upload über `POST /api/dateien` (multipart) liefert eine `datei_url`, die 24 Stunden gilt;
Ergebnisse liegen ebenso unter `/api/dateien/<kennung>`. Anwendungen im selben Netz dürfen auch
eigene `http://`-Adressen angeben, aus denen der Dienst liest.

## 6. Die Fassade (OpenAI-Format)

Für Anwendungen ohne Umbau. Basisadresse mit oder ohne `/v1` wird angenommen.

| Endpunkt | Wird zu | Besonderheiten |
|---|---|---|
| `GET /v1/models` | `frage.modelle` | listet alle registrierten Modellfamilien, auch ungeladene, gesperrte und derzeit nicht erreichbare; Zustand im Feld `x-leitstelle` (Name, Aufgabe bei Diensten des Maschinenraums, geladen, Knoten, Zone) und dort der Steckbrief (4.8) |
| `GET /v1/steckbriefe` | Selbstauskunft (4.8) | Steckbriefe aller registrierten Modelle mit getrenntem `aufruf_erlaubt`; Filter `faehigkeit`, `eignung`, `sprache` |
| `POST /v1/chat/completions` | `auftrag.anlegen` (text) | Streaming als SSE im OpenAI-Format; `usage` am Ende; `model` ist Pflicht (Name, Alias oder Instanz), `alternativen` (höchstens 8) die Ausweichliste der Anwendung, geht nicht an den Dienst; fehlt `model`, 400 `modell_fehlt` mit `error.x-leitstelle.modelle` |
| `POST /v1/completions` | `auftrag.anlegen` (text) | roher Text ohne Chatvorlage, etwa um Lücken im Code zu füllen: `prompt` geht unverändert an das Modell, samt den Zeichen, die es dafür kennt; sonst alles wie beim Chat, die Antwort trägt `text` statt einer Nachricht |
| `POST /v1/embeddings` | `auftrag.anlegen` (einbettung) | `model` ist Pflicht wie beim Chat; Alternativen nur mit gleichem Vektorraum nennen (Einbettungen sind modellgebunden) |
| `POST /v1/audio/transcriptions` | `auftrag.anlegen` (hoeren) | multipart; lange Dateien laufen als Hintergrund-Auftrag, Antwort erst am Ende |
| `POST /v1/audio/speech` | `auftrag.anlegen` (stimme) | Audio-Stream |
| `POST /v1/images/generations` | `auftrag.anlegen` (bild_erzeugen) | Bilder als `b64_json`, mit und ohne Strom; `model` wählt den Bilddienst (Kennung oder Name seines Modells); den Ablauf des Bilddienstes kennt die Leitstelle, die Grenzen seines Modells prüft sie vorher (6.1) |
| `POST /v1/images/edits` | `auftrag.anlegen` (bild_bearbeiten) | ein Bild nach Anweisung ändern: Formular wie im OpenAI-Format (Datei im Feld `image`) oder JSON mit `images`; mindestens eine Vorlage; sonst wie das Erzeugen, ohne Bildablage (6.4) |
| `GET /v1/dienste` | Liste der Dienste | alle registrierten Dienste im Maschinenraum mit `aufruf_erlaubt`, Zweck, Zustand, Rechner (`rechner` als Namen, `orte` mit Kennung und Name für `X-Leitstelle-Rechner`) und bei Bilddiensten dem Bild-Steckbrief (6.2) |
| `GET, POST, PUT, PATCH, DELETE /v1/dienste/<name>/<pfad>` | `auftrag.anlegen` (Fähigkeit, die Dienst und Anwendung teilen) | jeder Dienst mit eigener Schnittstelle (Sprache, Bild, Musik): die Leitstelle startet ihn bei Bedarf über den Maschinenraum seines Rechners, plant seinen Bedarf ein und reicht Anfrage und Antwort unverändert durch (auch Binärdaten). `<name>` ist die Kennung des Dienstes im Maschinenraum (Dateiname der Dienstdatei) |
| `GET /api/v0/models`, `GET /api/v1/models` | `frage.modelle` | nachgebildete Form des Modell-Läufers (Feld `state`, `loaded_instances`), weil mehrere Anwendungen genau diese Form lesen |

### 6.1 Bilder erzeugen

`POST /v1/images/generations` mit dem Schlüssel einer Anwendung, die `bild_erzeugen` darf. Die Arbeit ist ein Auftrag
wie jeder andere (Rechte, Zonen, Speicherplanung, Start des Dienstes bei Bedarf, Vorrang, Lage, Verlauf).

Welches Bildmodell rechnet, bestimmt die Anwendung (oder der Mensch in ihr), nie die Leitstelle: sie entscheidet nur, ob
und wann (Laden, Warten, Vorrang, Speicher, Entladen) und woher (Rechner, Instanz). Die Anwendung nennt ihr Modell als
`model` und darf `alternativen` mitgeben, in ihrer Reihenfolge; die Leitstelle nimmt eine Alternative nur, wenn das
verlangte Modell nicht geht (sein Dienst ist nicht erreichbar oder sein Modell nimmt die Anfrage nach seinem Steckbrief
nicht an), nie, weil eine Alternative schon geladen ist; wartet das verlangte Modell auf Speicher oder einen Platz,
wartet der Auftrag, bis die Regel "Auf Alternative ausweichen" (Regelwerk, abschaltbar) ihn auf eine geladene und freie
Alternative legt, weil das mehr spart als kostet. Ohne `model` antwortet die Leitstelle mit 400 `modell_fehlt` und der
Liste der Bildmodelle, die die Anwendung nutzen darf (`error.x-leitstelle.modelle`), statt selbst eines auszusuchen. Wie ein
Dienst rechnet, weiß nur sein Bildablauf in der Leitstelle:

| Art | für | was die Leitstelle tut |
|---|---|---|
| `bildformat` | jeden Bilddienst ohne eigenen Eintrag (Vorgabe `LEITSTELLE_BILDABLAUF_VORGABE`), etwa die Dienste des Bildwerks wie `bildwerk-moss-image` | über die Durchleitung `POST v1/images/generations` mit `prompt`, `size`, `n`, `seed`, `steps` und `response_format` `b64_json` (ohne `model`: der Dienst hält genau ein Modell), mit Bildvorlagen dieselben Felder und `images` (Base64) an `POST v1/images/edits`; die Bilder aus `data[].b64_json`; den Steckbrief aus `GET v1/models` |
| `comfyui` | Dienste mit eigenem Eintrag in `LEITSTELLE_BILDABLAEUFE`; Vorgabe: `bildschmiede` mit FLUX.1 schnell, 4 Schritte, cfg 1.0, euler/simple | Arbeitsgraph einreihen, Verlauf abfragen, Bilder holen |

Ein neuer Bilddienst im üblichen Bildformat braucht in der Leitstelle keinen Eintrag; nur eine andere Art braucht einen.
Ist die Vorgabe abgeschaltet (`null`) und hat der Dienst keinen Eintrag, bleibt er nur roh über `/v1/dienste/<name>/`
erreichbar.

| Feld | Pflicht | Bedeutung |
|---|---|---|
| `prompt` | ja | Beschreibung, 1 bis 20000 Zeichen (wie viele Token das Modell liest, steht in `beschreibung_max_token` seines Steckbriefs) |
| `size` | nein | `BreitexHöhe` in Pixeln; Grenzen aus dem Steckbrief des Modells (MOSS-Image: Kanten 256 bis 2048, durch 16 teilbar, Fläche 512x512 bis 2048x2048), ohne Steckbrief die Vorgabegrenzen (Kanten 256 bis 2048, durch 16 teilbar). Fehlt sie, gilt die Vorgabe des Modells, ohne Steckbrief `1024x1024` |
| `n` | nein | Anzahl 1 bis 4 (oder bis `anzahl_max` des Modells), Vorgabe 1 |
| `seed` | nein | Startwert 0 bis 2^53 - 1; fehlt er, zieht die Leitstelle einen und nennt ihn in der Antwort |
| `steps` | nein | Schritte; Grenzen und Vorgabe aus dem Steckbrief (MOSS-Image 1 bis 218, Vorgabe 50). Die Bildschmiede rechnet mit den Schritten ihres Ablaufs |
| `model` | ja | Kennung des Bilddienstes (`GET /v1/dienste`, `GET /v1/models`, etwa `bildwerk-moss-image`) oder, sobald sein Steckbrief bekannt ist, der Name seines Modells (`moss-image`, `MOSS-Image-SFT`, Aliase); fehlt es, 400 `modell_fehlt` |
| `alternativen` | nein | weitere Bildmodelle der Anwendung (höchstens 8, Namen wie bei `model`), in ihrer Reihenfolge; nur zusammen mit `model`; ein unbekannter Name gibt 404 `kein_modell` |
| `images` | nein | Bildvorlagen (Stil, Bezug), 1 bis 4 Bilder als Base64 (PNG, JPEG oder WebP, je höchstens 20 MB), in der Reihenfolge ihres Gewichts; nur für Modelle, deren Steckbrief `kann_bearbeiten` nennt, höchstens `vorlagen_max` |
| `response_format` | nein | nur `b64_json` |
| `stream` | nein | `true`: Server-Sent Events wie beim Chat |

Gleicher Startwert, gleiche Beschreibung, Größe, Anzahl und Schritte beim selben Dienst ergeben dieselben Bilder
("dasselbe Bild, nur dunkler": Startwert behalten, Beschreibung ändern). Unbekannte Felder werden überlesen.

```json
{"created": 1792512802,
 "data": [{"b64_json": "iVBORw0KGgo...", "revised_prompt": null}],
 "x-leitstelle": {"seed": 42, "modell": "bildwerk-moss-image", "groesse": "1344x768", "schritte": 50, "dauer_ms": 61400}}
```

`x-leitstelle.modell` ist die Kennung des Dienstes, der gerechnet hat (als `model` mitgeschickt rechnet derselbe
wieder), `groesse` und `schritte` sagen, wie gerechnet wurde (ohne Angabe die Vorgaben des Modells; `schritte` null: nach
Vorgabe des Dienstes, ohne dass die Leitstelle sie kennt), `dauer_ms` die Rechenzeit im Dienst ohne das Warten auf Start
oder Platz. Köpfe wie bei der übrigen Fassade (`X-Leitstelle-Auftrag`, `X-Leitstelle-Lage`, ohne Strom auch
`X-Leitstelle-Modell`, `X-Leitstelle-Knoten`).

Mit `"stream": true` (`text/event-stream`): solange der Auftrag wartet alle 15 s ein Kommentar `: wartet, <grund>, etwa
<n> s`; startet der Dienst gerade (ein Bilddienst lädt sein Modell beim Start, bis zu Minuten), heißt der Grund
`<Dienst> startet auf <Rechner> seit <n> s`, mit der gemessenen Restzeit oder dem Zusatz "Startdauer noch nicht
gemessen"; während der Dienst rechnet `: rechnet seit <n> s`; dann genau eine Zeile `data: <Antwort wie oben>` und
`data: [DONE]`. Ein Fehler kommt als `data: {"error": {...}}` und `data: [DONE]`.

Prüfen vor dem Dienst: Größe, Anzahl, Schritte und Bildvorlagen prüft die Leitstelle mit dem Steckbrief des Modells, bevor sie
einreiht: gegen das verlangte Modell und die Alternativen (ein Modell, das die Anfrage nicht annimmt, geht für sie nicht,
es gilt das nächste der Anwendung); nimmt keines sie an, 400 `eingabe` mit dem
Grund des ersten. So startet kein Dienst für eine Anfrage, die er ablehnen würde. Nach der Zuteilung prüft
sie noch einmal gegen den einen Dienst, der rechnet, mit seinem frisch gelesenen Steckbrief. Bis die Leitstelle den
Steckbrief eines Dienstes kennt (nach seinem ersten Start), gelten die Vorgabegrenzen; Bildvorlagen gehen dann in der
Vorprüfung durch, und nach dem Start entscheidet sein Steckbrief (ohne `kann_bearbeiten`: 400 `eingabe`).

Abbruch: trennt die Anwendung die Verbindung oder stoppt ein Mensch den Auftrag, endet der Auftrag; beim Bildformat
schließt die Leitstelle ihre Verbindung zum Dienst (die Bildschmiede nimmt den Auftrag aus ihrer Warteschlange).

Fehler im Format der Fassade (7): 400 `eingabe` (Feld falsch oder von keinem der genannten Modelle angenommen, Satz in
`error.message`), 400 `modell_fehlt` (kein `model`; die Modelle zur Wahl in
`error.x-leitstelle.modelle`), 401, 403 `faehigkeit_nicht_erlaubt`, 404 `kein_modell` (Name unbekannt), 503 `kein_dienst`
(für diesen Dienst ist kein Bildablauf eingerichtet), dazu die Absagen des Dienstes mit seinem Satz: 400 `eingabe`
(Größe, Schritte; 422 des Dienstes ebenso), 409 `anderes_modell`, 501 `nicht_unterstuetzt`, 503 `dienst_nicht_bereit`
(Modell lädt oder ist gestört, mit `Retry-After`), 409 `abgebrochen` (der Dienst hat die Rechnung abgebrochen, seine 499),
502 `dienst_fehler` (alles andere), 503 `dienst_nicht_erreichbar` (die Durchleitung sagt ab, etwa weil der Dienst gerade
nicht läuft), dazu alle Gründe der Warteschlange (`rechner_schlaeft`, `halt`, ...). Bilder nach Vorlagen gehen über
`images` derselben Anfrage; ob ein Modell es kann und wie viele, sagen `kann_bearbeiten`, `vorlagen_max` und `vorlagen_min` (über 0: das Modell rechnet nur mit Vorlage) im Steckbrief,
was die Lizenz für die Bilder heißt `lizenz_hinweis`.

Der Modellkatalog (`GET /v1/models`, `GET /v1/steckbriefe`) vereinigt eigene Modelldienste und die API
des Modell-Läufers. Installierte, nachladbare Modelle erscheinen auch ungeladen. Abfragen starten keine Dienste
und laden keine Modelle. `faehigkeiten` und `geladen` beschreiben die Modellfamilie; `orte` nennt je Instanz
`knoten`, `name`, `quelle` (`eigener_dienst`, `modell_laeufer`, `extern`), `zustand`, `sperre` und `aufruf_erlaubt`.
Bei `/v1/models` stehen diese Angaben unter `x-leitstelle`, bei Steckbriefen unmittelbar am Eintrag.
Eine reine Katalogberechtigung ersetzt niemals die Aufrufprüfung.

### 6.2 Liste der Dienste

`GET /v1/dienste` mit dem Schlüssel einer Anwendung: alle registrierten Dienste im Maschinenraum (Sprache, Bild, Musik, ...). Je Dienst ein Eintrag, gleich wie viele Instanzen auf wie vielen Rechnern laufen;
`name` ist der echte Modellname (ohne Modell die Aufgabe), `aufgabe` wofür der Dienst da ist (Spracherkennung,
Sprachausgabe, Tonbearbeitung, Bilderzeugung ...; leer, wenn der Name es schon sagt), wie der Maschinenraum es aus den
Fähigkeiten ableitet; Apps zeigen sie klein hinter dem Namen ("Whisper Large V3 · Spracherkennung") und wählen über
die `kennung`, die bleibt. `faehigkeiten` nennt sämtliche Fähigkeiten des Dienstes, `zweck` den Satz aus dem
Steckbrief (die Dienstdatei), `bild` bei Bilddiensten den Bild-Steckbrief (4.8; null, bis der Dienst einmal lief).
Gesperrte und nicht erreichbare Dienste bleiben sichtbar; ihr Zustand erklärt die Einschränkung.
`aufruf_erlaubt` trennt die allgemeinen Aufrufrechte von der Sichtbarkeit. Konkrete Aufträge werden zusätzlich geprüft.
Ohne Anwendungsschlüssel im erlaubten Heimnetz erteilt die Kataloganzeige keine Aufrufrechte.

```json
{"object": "list", "data": [{"kennung": "bildwerk-moss-image", "name": "MOSS-Image", "aufgabe": "Bilderzeugung",
                             "zweck": "Bilder aus Text mit MOSS-Image (SFT): lange Beschreibungen, Schrift im Bild, Anordnung per JSON; kein Bearbeiten",
                             "faehigkeiten": ["bild_erzeugen"], "zustand": "aus", "rechner": ["MacBook M4 Max 128 GB"],
                             "bild": {"modell": "moss-image", "name": "MOSS-Image-SFT", "aliase": ["OpenMOSS-Team/MOSS-Image-SFT"],
                                      "kann_bearbeiten": false, "groessen": {"raster": 16, "kante_min": 256, "kante_max": 2048,
                                      "pixel_min": 262144, "pixel_max": 4194304, "vorgabe": "1024x1024", "empfohlen": ["1024x1024", "1344x768"]},
                                      "schritte": {"vorgabe": 50, "kleinste": 1, "groesste": 218}, "anzahl_max": 4,
                                      "beschreibung_max_token": 4096, "textkodierer": "Qwen3.5-9B", "lizenz": "Apache-2.0",
                                      "parameter_mrd": 4.9, "quantisierung": "8bit", "abgerufen_s": 1793120000.0}}]}
```

| `zustand` | Bedeutung |
|---|---|
| `bereit` | läuft und nimmt Aufträge an |
| `startet` | wird gerade gestartet |
| `aus` | läuft nicht; der erste Auftrag startet ihn (Startzeit des Dienstes, die Bildschmiede etwa 180 s, MOSS-Image bis 300 s) |
| `schlaeft` | sein Rechner schläft; Aufträge warten in der Anwendung, bis er wach ist |
| `nicht_erreichbar` | sein Maschinenraum meldet sich nicht |

Laufen mehrere Instanzen, zählt die beste (eine bereite genügt). `kennung` dient als `model` und für
`/v1/dienste/<kennung>/<pfad>`.

Hinweise an Fassaden-Anwendungen: Signale lassen sich über die Fassade nicht zustellen. Die Leitstelle
legt deshalb Hinweise in die Antwort: Köpfe `X-Leitstelle-Lage`, `X-Leitstelle-Wartet-S` (geschätzte Wartezeit,
wenn der Auftrag auf Speicher oder einen Platz wartet) und `X-Leitstelle-Auftrag` (Kennung); bei Streams
kommen während des Wartens Kommentarzeilen (`: wartet, 16.2 GB passen nicht neben ..., etwa 25 s`), die jeder SSE-Leser überliest und
die zugleich die Verbindung offen halten. In der Oberfläche heißen solche Nachrichten "Hinweis" statt "Signal".

Priorität der Fassaden-Aufträge: Vorgabe der Anwendung; ein Kopf `X-Leitstelle-Prioritaet` kann sie je
Aufruf absenken (nie heben), ebenso `X-Leitstelle-Titel` für einen lesbaren Titel (prozentkodiert, weil HTTP-Köpfe nur
ASCII tragen), `X-Leitstelle-Arbeit` für die Arbeit, zu der die Anfrage gehört, `X-Leitstelle-Extern` für die
Erlaubnisliste externer Modelle, `X-Leitstelle-Instanz` für Folgeaufrufe (ANBINDUNG), `X-Leitstelle-Art` (`einzel` oder
`masse`, LS-24), `X-Leitstelle-Wichtig` (`ja`, nur auf ausdrückliche Angabe des Nutzers, LS-23),
`X-Leitstelle-Rechner` (bevorzugte Rechner, Kennung oder Name, durch Komma, LS-28) und `X-Leitstelle-Halten` (Sekunden, die
das Modell nach dem Auftrag geladen bleiben soll, HELF-265); was sie bewirken, steht in
[ARBEITSLOGIK.md](ARBEITSLOGIK.md). Unbekannte Werte zählen wie keine Angabe. Mehr als diese neun Köpfe gibt es nicht;
wer mehr will, nutzt das Protokoll.

Bindung an eine Instanz: läuft ein Dienst mehrfach (weitere Instanz auf demselben Rechner, ein zweiter Rechner),
gehören zusammengehörige Aufrufe an dieselbe Instanz, etwa "rechnen" und danach "Ergebnis abholen". Jede Antwort einer
Durchleitung (`/v1/dienste/...`) nennt im Kopf `X-Leitstelle-Instanz` die Instanz, die gerechnet hat; schickt die
Anwendung diesen Wert bei einem Folgeaufruf mit, geht er nur dorthin. Läuft die Instanz nicht mehr, antwortet die
Leitstelle mit 409 `instanz_weg`, und der Vorgang beginnt von vorn. Der Appkern bindet mit `async with
dienst.gebunden():`.

Externe Modelle (Zone extern): eine Anfrage geht nur dorthin, wenn die Leitstelle der Anwendung die Zone extern
erlaubt, externe Nutzung freigegeben ist und die Anwendung das Modell ausdrücklich als `model` oder in
`alternativen` des Auftrags nennt. `X-Leitstelle-Extern` ist eine Erlaubnisliste, keine zusätzliche Modellwahl.
Die Leitstelle darf aus einer allgemeinen Erlaubnis keine fachliche Auswahl ableiten.

### 6.3 Bildablage für ein Bildarchiv

Eine Anwendung mit dem Recht `bildarchiv` (Verwaltung, Anwendungen) ist ein Bildarchiv. Gibt es eines, legt die Leitstelle jedes Bild, das
eine andere Anwendung über `/v1/images/generations` erzeugt (mit oder ohne Strom), mit seinen Angaben ab, bis das Archiv
es abholt. Bilder, die das Archiv selbst erzeugt, legt sie nicht ab. Ohne Archiv legt sie nichts ab. Die Antwort an die
erzeugende Anwendung ändert sich dadurch nicht; ein Fehler beim Ablegen steht nur im Protokoll der Leitstelle.

| Weg | Inhalt |
|---|---|
| `GET /v1/bildablage?anzahl=20` | die ältesten wartenden Bilder (höchstens 200): `{"bilder": [...], "wartend": n, "bytes": b}` |
| `GET /v1/bildablage/<kennung>` | das Bild als PNG |
| `DELETE /v1/bildablage/<kennung>` | abgeholt: Bild und Angaben fallen weg (204; unbekannt: 404) |

Angaben je Bild: `kennung`, `anwendung` (Name der erzeugenden), `auftrag`, `familie` (das Bildmodell), `beschreibung` (der
Prompt), `seed`, `breite`, `hoehe`, `schritte`, `nummer` (Stelle im Ergebnis bei mehreren Bildern), `bytes`,
`erzeugt_s` (Unix-Zeit). Anderen Anwendungen antwortet die Bildablage mit `faehigkeit_nicht_erlaubt` (403).

Der Platz ist begrenzt (Einstellung `LEITSTELLE_BILDABLAGE_MB`, Vorgabe 2048); darüber fallen die ältesten wartenden
Bilder weg, mit einer Warnung im Protokoll. Ein Archiv holt deshalb regelmäßig ab und quittiert jedes Bild erst, wenn
es sicher bei ihm liegt.

### 6.4 Bilder bearbeiten

`POST /v1/images/edits` mit dem Schlüssel einer Anwendung, die `bild_bearbeiten` darf: ein Bild nach Anweisung ändern
(Bildbearbeitung im Atelier, ATL-6). Es ist eine eigene Fähigkeit mit eigenem Recht (Seite
Anwendungen); die Anwendung nennt ein Modell, das Vorlagen annimmt; gerechnet wird wie in 6.1 mit Bildvorlagen, mit denselben Feldern, Strömen, Köpfen und Fehlern.

| Form | Felder |
|---|---|
| Formular (`multipart/form-data`, wie im OpenAI-Format) | die Vorlage als Datei im Feld `image` (mehrere: das Feld wiederholen oder `image[]`), dazu `prompt`, `size`, `n`, `seed`, `steps`, `model`, `alternativen` (wiederholt) und `stream` (`true`) als Textfelder |
| JSON | wie in 6.1, die Vorlagen als `images` in Base64 |

Unterschiede zum Erzeugen: mindestens eine Vorlage (ohne: 400 `eingabe`); `bild_bearbeiten` hat jedes Bildmodell,
dessen Steckbrief `kann_bearbeiten` nennt, und bis zu seinem ersten Start (Steckbrief noch unbekannt) jedes Bildmodell;
danach entscheidet sein Steckbrief (ohne Bearbeiten: 400 `eingabe`). Die Bilder gehen nicht in die Bildablage (6.3): Es
sind Zwischenstände der Anwendung, die das fertige Bild selbst weitergibt. Eine Maske kennt die Schnittstelle nicht; wo
nur ein Teil des Bildes geändert werden soll, schickt die Anwendung diesen Ausschnitt und setzt das Ergebnis selbst
wieder ein.

### 6.5 Auskunft für Apps (`GET /v1/lage`, `GET /v1/lage/strom`)

Jede App kann lesen, was im Haus los ist, und damit selbst entscheiden, welches Modell sie wann und wie dringend
verlangt (die Leitstelle wählt nie das Modell, nur den Rechner). Mit dem App-Schlüssel als Bearer; ohne Schlüssel nur
aus dem Heimnetz. Inhalte stehen nie darin: keine Titel, keine Texte, keine Eingaben.

| Feld | Inhalt |
|---|---|
| `fassung`, `zeit_s` | Fassung der Leitstelle, Zeitpunkt |
| `hauptregler`, `lage` | `normal`, `auslaufen` oder `halt`; Lage (ruhig, angespannt, ...) |
| `rangfolge` | Rang je Fähigkeit aus dem Regelwerk, kleiner kommt zuerst; die Priorität der App ordnet nur innerhalb eines Rangs |
| `apps[]` | je App mit offenen Aufträgen: `name`, `eigene` (die fragende App), `laufend`, `wartend`, `auftraege[]` |
| `apps[].auftraege[]` | `kennung`, `eigener`, `faehigkeit`, `rang`, `prioritaet` (0 Hintergrund bis 3 Dringend), `zustand`, `modell` (Familie), `modell_name`, `rechner` (Name), `seit_s`, `rest_s` (rechnet: geschätzte Restdauer, wartet: voraussichtliche Wartezeit, sonst null), `art` (einzel, masse), `wichtig`, `grund` (nur bei eigenen wartenden: warum, ohne Inhalte) |
| `rechner[]` | `name`, `erreichbar`, `schlaeft`, `cpu_prozent`, `frei_gb`, `budget_gb`, `akku_prozent`, `akku_gesperrt` (nimmt wegen des Akkus keine neue Arbeit an), `akku_probe` (der Ladestand ist ein Probewert einer Abnahme), `akku_gesperrt` (nimmt wegen des Akkus keine neue Arbeit an), `vorrang` (gerade Arbeit mit Vorrang, etwa "Stimme": Niedrigeres geht anderswohin), `bevorzugt_fuer` (Rolle des Rechners), `modelle[]` mit `familie`, `name`, `zustand` (geladen, rechnet, laedt) und `auftraege` |

| `pruefung` | offenes Prüffenster einer Abnahme (LS-20) oder `null`: `anwendung` (die einzige, die neue Arbeit bekommt), `bis_s`, `durchlass` (Fähigkeiten, die trotzdem laufen, Vorgabe `stimme`). Eigene Aufträge warten so lange mit dem Grund "Abnahme im Betrieb" |

Der Strom (`text/event-stream`) sendet dieselbe Auskunft als `event: lage` mit `data: <JSON>` bei jeder Änderung,
sonst alle 15 s den Kommentar `: ruhig`. Wer nur ab und zu entscheidet, fragt `GET /v1/lage`; wer laufend mitlesen
will (etwa um Masseneinbettung zu drosseln, solange Sprachausgabe läuft), hält den Strom offen.

### 6.6 Einschätzung vor dem Senden (`POST /v1/einschaetzung`)

Mit dem App-Schlüssel und einem Körper wie beim Senden: `model`, `alternativen`, dazu `faehigkeit` (ohne Angabe die
erste, die Modell und App teilen), `art` (`einzel`, `masse`) und `wichtig`. Die Leitstelle spielt den Auftrag auf einer
Kopie ihres Zustands mit demselben Zuteiler durch; nichts wird eingereiht. Die Auftragsköpfe für Priorität
und Rechnerwunsch gelten auch hier. Für `art` und `wichtig` hat ein ausdrücklich gesetztes Körperfeld Vorrang
vor dem entsprechenden Kopf. Die Priorität darf die Freigabe der Anwendung nur absenken.

| Feld | Inhalt |
|---|---|
| `sofort` | bekäme jetzt einen Platz (auch wenn erst geladen wird) |
| `wartezeit_s` | geschätzt bis zum Start: Ladezeit oder Wartezeit; null: unbekannt |
| `rechner` | wo er rechnen würde oder worauf er wartet |
| `grund` | Begründung der Leitstelle, ohne Inhalte (etwa "MacBook 32 GB ist für einen wichtigen Auftrag von ... freigehalten") |
| `vor_dir` | so viele wartende Aufträge kämen vorher dran |
| `wichtige[]` | offene, vom Nutzer als wichtig markierte Aufträge: `anwendung`, `faehigkeit`, `rechner`, `zustand`, `seit_s` |
| `abgelehnt` | Grundwort, wenn die Leitstelle ihn ablehnen würde (etwa `modell_fehlt`), sonst null |

### 6.7 Einordnen (`POST /v1/einordnen`, LS-26)

Ein Text und Fragen mit festen Möglichkeiten (Kategorie, Schlagworte, ja oder nein, eine Stufe). Das Modell schreibt
keine Antwort: Es nennt nur einen Buchstaben (oder ja, nein), und die Leitstelle liest die Wahrscheinlichkeiten aller
Möglichkeiten aus dem ersten Token (`logprobs` des Läufers). Das ist schneller als eine Antwort in JSON (gemessen am 80B,
08.11.2026: 0,2 s je Frage statt 1,75 s) und liefert nie eine ungültige Form.

Körper: `model` und `alternativen` wie immer, `text` (bis 200 000 Zeichen), wahlweise `anweisung` (ein Hinweis für alle
Fragen, bis 2000 Zeichen) und `fragen`: je Schlüssel (`a-z`, `0-9`, `_`, `-`, höchstens 20 Fragen) eine Frage.

| Feld der Frage | Inhalt |
|---|---|
| `art` | `auswahl` (Vorgabe: genau eine Möglichkeit), `ja_nein`, `stufe` (geordnet, die erste ist die niedrigste), `mehrfach` (jede Möglichkeit für sich, etwa Schlagworte) |
| `frage` | die Frage, bis 2000 Zeichen |
| `moeglichkeiten` | Schlüssel -> Beschreibung (bis 500 Zeichen), 2 bis 100; bei `ja_nein` keine; bei `stufe` höchstens 10 |

Antwort: `antworten` je Frage, dazu `modell`, `anfragen` (Aufrufe des Modells) und `dauer_ms`; Köpfe wie bei jedem
Auftrag (`X-Leitstelle-Auftrag` nennt den letzten).

| Feld der Antwort | Inhalt |
|---|---|
| `wahl` | der Schlüssel; bei `ja_nein` `ja` oder `nein`; bei `mehrfach` die Liste aller mit mindestens 50 % |
| `wahrscheinlichkeiten` | je Möglichkeit 0 bis 1; zusammen 1, bei `mehrfach` je Möglichkeit für sich |
| `mittel` | bei `stufe`: erwartete Stufe (0 = erste), gewichtet mit den Wahrscheinlichkeiten; sonst null |
| `runden` | über 10 Möglichkeiten mehr als 1 (siehe unten) |

- **Je Aufruf ein Auftrag** der Fähigkeit `einordnen` (Rang 3 wie Text): Recht der App, Art, Wichtig, Priorität und
  Titel aus den Köpfen gelten für jeden. Ohne `X-Leitstelle-Arbeit` gehören alle Aufrufe einer Anfrage zu einer Arbeit.
  `auswahl` und `stufe` brauchen einen Aufruf je Frage, `ja_nein` einen, `mehrfach` einen je Möglichkeit.
- **Grenzen des Läufers** (gemessen 08.11.2026): höchstens 10 Alternativen je Token, darum höchstens 10 Möglichkeiten
  je Aufruf. Mehr rechnet die Leitstelle in Runden: gleich große Gruppen, je Gruppe die stärkste, dann die Sieger
  gegeneinander. `wahrscheinlichkeiten` nennt dann nur die Möglichkeiten der letzten Runde. Eine Skala (`stufe`) wird
  nie geteilt. Mit `max_tokens` 1 antwortet der Läufer leer; die Leitstelle fragt 2 an.
- **Welche Modelle:** die Textmodelle eines steuerbaren Läufers (er liefert `logprobs`), die nicht denken. Ein denkendes
  Modell schreibt die ersten Token ins Denkfeld, die Antwort hat dann keine Wahrscheinlichkeiten (gemessen an GLM 4.6V,
  08.11.2026). Externe Anbieter und Läufer, die nur die OpenAI-Liste kennen, haben die Fähigkeit nicht.
- **Schreibvarianten** zählen zusammen (` A`, `A:`, `Ja`, `yes`), auch Wortanfänge: "nein" kommt beim 80B als erstes
  Token "ne". Fällt weniger als die Hälfte der Wahrscheinlichkeit auf passende Antworten, gibt es keine Wahl
  (`dienst_fehler`), statt einen kleinen Rest auf 100 % hochzurechnen.
- **Die Werte sind nicht geeicht:** Bei einem mehrdeutigen Fall nannte das 80B 100 %. Sie taugen zum Entscheiden und
  Sortieren, nicht als Maß, wie sicher eine Antwort wirklich stimmt.
- **Fehler:** `eingabe` (400) bei unpassenden Fragen, bevor etwas eingereiht wird; `faehigkeit_nicht_erlaubt` (403)
  ohne Recht `einordnen`; `dienst_fehler` (502), wenn das Modell keine Wahrscheinlichkeiten liefert oder mit keiner
  der Möglichkeiten antwortet. Eine Wahl wird nie geraten.

### 6.8 Übersetzen mit Bestand (`/v1/uebersetzer/<pfad>`, UEB-2)

Der Übersetzer führt den gemeinsamen Bestand aller Übersetzungen. Eine App schickt Texte, nie Schlüssel; ob eine
Übersetzung aus dem Bestand kommt oder ein Modell rechnet, entscheidet der Übersetzer am Text. Die App braucht das Recht
`uebersetzen`. Alle Pfade gehen unverändert an den Übersetzer, ohne Auftrag und ohne Warteschlange, auch bei Halt.

| Aufruf | Wirkung |
|---|---|
| `POST uebersetzungen/anfordern` | Treffer sofort (`treffer`, `fehlt`); das Fehlende übersetzt ein Lauf (`lauf`, leer: nichts zu tun, Grund in `meldung`) |
| `GET laeufe/<lauf>?ab=<marke>&warten_s=25` | was seit der Marke fertig wurde (`treffer`, `weiter` als nächste Marke), `zustand` (`laeuft`, `fertig`, `fehler`, `abgebrochen`), je unbrauchbarem Text der Grund in `fehler`; hält, bis es Neues gibt |
| `DELETE laeufe/<lauf>` | hält den Lauf an, auch seine Aufträge; Fertiges bleibt im Bestand |
| `POST uebersetzungen/abrufen` | nur Treffer, rechnet nie |
| `POST uebersetzungen/speichern` | eigene Übersetzungen ablegen |
| `GET einordnungen/auswahl?nach=de` | was eine App zur Wahl anbietet: `textarten`, `fachgebiete`, `toene`, `sprachen` |
| `POST einordnungen` | Voranalyse: die KI bestimmt aus `texte` Sprache, Textart, Fachgebiet, Ton und Begriffe; mit `quelle` wird sie dort gemerkt, `neu` rechnet trotzdem |
| `GET einordnungen/<kennung>?warten_s=25`, `DELETE einordnungen/<kennung>` | auf die Voranalyse warten, sie anhalten |
| `bereiche`, `quellen`, `quellen/<kennung>/texte`, `loeschen/vorschau`, `loeschen`, `auftraege` | Übersicht und Löschen, nur für Verwalter (Einstellung `zugang.verwalter` im Übersetzer) |

Körper von `anfordern`: `richtung` (`von`, `nach`, wahlweise `fachgebiet`), `texte` (`nr`, `text`, wahlweise `format`
`vorformatiert` und `abschnitt`), wahlweise `quelle` (`art`, `adresse`, `titel`), `hinweise` (`textart`, `ton`, `begriffe` mit `original` und
`uebersetzung`; sie gehören zum Schlüssel eines Textes, Begriffe nur, wo sie vorkommen), `privat` (nichts davon wird
aufgehoben) und `titel`. Ohne `quelle` wird nicht
vermerkt, woher ein Text stammt. Fragt fünf Minuten niemand nach einem Lauf, hält er an.

- **Aufträge:** Fehlendes bestellt der Übersetzer als Anwendung "Übersetzer" über `/v1/chat/completions`; der Titel
  nennt die App, die Priorität ist ihre. Fehlt derselbe Text zwei Apps zugleich, rechnet ihn ein Modell einmal.
- **Köpfe zum Übersetzer:** `X-Leitstelle-Anwendung` (Name, prozentkodiert) und `X-Leitstelle-Prioritaet`. Den Schlüssel
  der App bekommt er nicht.
- **Fehler:** 403 `faehigkeit_nicht_erlaubt`, 503 `kein_dienst` (nicht eingerichtet) oder `dienst_nicht_erreichbar`.
  Absagen des Übersetzers an die App (403, 404, 409, 413, 422) kommen unverändert mit `detail`.

## 7. Fehler und Gründe

Gründe sind Wörter aus Listen, die Oberfläche übersetzt sie:

`unbekannter_schluessel`, `gesperrt`, `herkunft_nicht_erlaubt`, `faehigkeit_nicht_erlaubt`,
`zone_nicht_erlaubt`, `kostengrenze`, `kontingent`, `kein_dienst`, `kein_modell`, `modell_fehlt` (400: die Anfrage nennt
kein Modell; die Leitstelle wählt keins, `error.x-leitstelle.modelle` nennt die Modelle zur Wahl),
`modell_passt_nicht`, `dienst_nicht_erreichbar`, `rechner_schlaeft`, `dienst_fehler`, `instanz_weg`, `stillstand`,
`nicht_anhaltbar`, `nutzer`, `regel_hintergrund`, `lage`, `dringend_vor`, `wartung`, dazu für Bilddienste (6.1)
`eingabe` (400), `anderes_modell` (409), `nicht_unterstuetzt` (501), `dienst_nicht_bereit` (503) und
`abgebrochen` (409), dazu für Dienste eines Maschinenraums `speicher` (507), `dienst_gesperrt` (423) und
`modell_nicht_vorhanden` (503), für Antwortströme mit Schleifenwächter `schleife`.

`ladefrist`: das Laden eines Modells kam innerhalb der Ladefrist (Regelwert, mindestens das Vierfache der gemessenen
Ladezeit) nicht zurück. Das Modell gilt wieder als frei mit Ladesperre und Grund, zugeteilte Aufträge werden neu
eingereiht und enden nach mehreren gescheiterten Ladeversuchen mit dem Grund (LS-37).

`speicher`: der Maschinenraum hat den Dienst mitten im Auftrag beendet, weil er über seiner harten Grenze lag oder der
Rechner knapp wurde (Speicherwache). Der Auftrag endet als Abbruch mit dem Grund, nie als Wiederholung. Der Dienst ist
danach gesperrt (`ProzessBericht.sperre` mit dem Grund, `grenze_gb` die Grenze): er ist kein Kandidat mehr, neue Aufträge
enden sofort mit `dienst_gesperrt` (423), bis ein Mensch die Sperre im Maschinenraum aufhebt. Beides ist endgültig und
nicht zum geduldigen Wiederholen gedacht.

`modell_nicht_vorhanden`: die Modellprüfung im Maschinenraum findet das Modell des Dienstes nicht (`ProzessBericht.modell`
mit `stand` `fehlt` und `grund`; entnommen, oder Links ins Leere, weil das Hauptlager nicht eingehängt ist). Der Dienst
ist kein Kandidat und in `/v1/models`, `/v1/dienste`, `/v1/steckbriefe` und der Modellauswahl ausgeblendet; ein Auftrag,
der ihn trotzdem nennt, endet sofort mit dem Grund, ohne Startversuch. Kommt das Modell zurück, meldet der Maschinenraum
`vorhanden`, und der Dienst ist ohne Eingriff wieder da (LS-34). Die Oberfläche der Leitstelle zeigt ihn weiter, mit
dem Grund.

`schleife`: das Modell hat im Strom denselben Satzblock (drei aufeinanderfolgende Sätze Fließtext) innerhalb von zehn
Minuten mindestens dreimal ausgegeben, Block dicht an Block mit höchstens 20 Sätzen Abstand (HELF-496). Die Leitstelle reicht den dritten Block nicht mehr weiter, bricht beim
Dienst ab und schließt den Strom mit einem Fehlerstück (`error.code` `schleife`, der Satz nennt den Block) und
`data: [DONE]`; der Auftrag endet als Abbruch mit dem Grund. Ein Fehler statt eines regulären Endes, damit die Anwendung
die geschleifte Runde verwirft und neu ansetzt; ein neuer Versuch würfelt neu und kommt meist heraus (opencode tut das von
selbst). Der Wächter prüft nur Ströme von Anwendungen mit dem Recht `schleifenwaechter` (Verwaltung, Anwendungen; Vorgabe
aus), denn Wiederholung kann richtig sein, etwa beim Übersetzen von Daten. Kurze Sätze und Code zählen nicht mit; Denken
und Antwort werden getrennt gezählt. Die Schwellen stehen in der Konfiguration unter `schleifenwaechter` (`block_saetze`,
`wiederholungen`, `fenster_s`, `abstand_saetze`, `satz_zeichen`).

Jede Fehler- oder Ablehnungsnachricht trägt zusätzlich `begruendung` in einem Satz und, wenn
vorhanden, die Originalmeldung des Dienstes in `meldung`.

`rechner_schlaeft`: das Modell liegt nur auf Rechnern, die schlafen (4.2). Die Fassade antwortet mit 503,
`Retry-After` 60 s (einstellbar, `LEITSTELLE_SCHLAF_WIEDER_S`) und den Namen der Rechner in `error.x-leitstelle.rechner`;
der Satz lautet zum Beispiel "MacBook M4 Max 128 GB schläft; der Auftrag kann erst laufen, wenn er wach ist." Die Leitstelle hält
die Anfrage nicht selbst fest: die Anwendung wartet und versucht es erneut (der Appkern ohne Grenze, bis er wach ist).
Ein abgebrochener Strom trägt die Namen im letzten Stück unter `x-leitstelle.rechner`. `zone_nicht_erlaubt` (403)
heißt nur noch, dass die Zone wirklich nicht passt; ein Rechner, der unangekündigt verschwunden ist, gibt
`dienst_nicht_erreichbar` (503).

## 8. Erweiterung und Verträglichkeit

- Neue Felder: einfach hinzufügen; Empfänger ignorieren Unbekanntes.
- Neue Arten: Schema unter `backend/leitstelle/protokoll/schema/<art>.json` ablegen; die Oberfläche
  zeigt unbekannte Arten roh an.
- Eigene Felder von Anwendungen: `x-<anwendung>-<name>`; die Leitstelle reicht sie in `auftrag.*`
  unverändert zurück, damit Anwendungen ihre eigenen Bezüge wiederfinden.
- Fassung 2 wird erst nötig, wenn ein Pflichtfeld seine Bedeutung ändert. Bis dahin bleibt es bei
  `leitstelle/1`.

## 9. Beispiel: ein Bildauftrag wartet auf Speicher

```
Kiste            -> Leitstelle   auftrag.anlegen        faehigkeit bild_beschreiben, bild als data-URL, prioritaet normal
Leitstelle       -> Kiste        auftrag.angenommen     zustand wartet_speicher, platz 2, voraussichtlich_start_s 25,
                                                       begruendung "Bildmodell (11,8 GB) passt nicht neben das Textmodell (84,7 GB); 5,1 GB frei"
Leitstelle       -> Kiste        signal.speicher        knoten mac-128, zustand knapp, frei_gb 5.1, voraussichtlich_frei_in_s 25, betroffene_auftraege [a-e77a]
Leitstelle       -> Zusage       auftrag.ergebnis       (der Textauftrag endet)
Leitstelle       -> Kiste        signal.modell          modell glm-vision, zustand wird_geladen, dauer_s 14
Leitstelle       -> Kiste        signal.modell          zustand bereit
Leitstelle       -> Kiste        auftrag.laeuft         zuteilung Modell-Läufer, GLM 4.6V Flash, MacBook M4 Max 128 GB, Heimnetz
Leitstelle       -> Kiste        auftrag.ergebnis       text "...", messung dauer 3.8 s
```

Die Anwendung kann in der Wartezeit entscheiden: warten, Priorität anheben, verwerfen oder (wenn
erlaubt) extern rechnen lassen. Sie muss nichts davon tun; ohne Reaktion läuft der Auftrag von selbst
weiter, sobald Platz ist.
