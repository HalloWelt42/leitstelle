"""Vermittlung: ein Aufruf der Fassade wird zum Auftrag, wartet mit Hinweisen und wird durchgeleitet.

Die Anfrage geht unverändert an den Dienst, nur `model` wird durch den Namen ersetzt, unter dem der
Dienst das zugeteilte Modell kennt. Die Antwort geht unverändert zurück. Gemessen werden Zeit bis
zum ersten Stück, Token und bei Abbruch die Länge des Teiltextes.
"""

from __future__ import annotations

import asyncio
import json
import secrets
from collections.abc import AsyncIterator, Awaitable
from dataclasses import dataclass, field
from typing import Any

from ..kern.modelle import Auftrag
from ..kern.schleifenwaechter import Schleifenbefund, Schleifenwaechter
from ..kern.werte import Auftragsart, Auftragszustand, Faehigkeit, Modellzustand, Prioritaet
from ..konfig import Konfig
from ..ports.dienste import DienstFehler, Durchleitung, Strom
from ..ports.dienste.bilder import SEED_GRENZE, Bildablauf, Bildauftrag, Bildergebnis, bildablauf_waehlen
from ..protokoll.fassade import BildAnfrage
from .betrieb import Betrieb, Lauf, Messung
from .bildregeln import bildauftrag, regeln_pruefen
from .fehler import Ablehnung, fehler_inhalt

NEUVERSUCHE_NICHT_GELADEN = 2       # Dienst hat das Modell zwischen Abgleich und Anfrage selbst entladen
NEUVERSUCHE_UEBERLAST = 3           # Dienst meldete Überlast (429, extern auch 5xx): gesperrt, Auftrag wartet oder weicht aus
NEUVERSUCHE_ABRISS = 2              # Verbindung zum Dienst abgerissen (etwa ReadError am Modell-Läufer): derselbe Auftrag noch einmal
ABRISS_PAUSE_S = 1.0                # kurze Pause vor dem Neuversuch
UEBERLAST_WARTE_S = 60.0            # Sperre, wenn der Dienst kein Retry-After nennt
# Token vor dem Senden, für die Grenzen je Minute (kern/fenster.py); nach der Antwort zählt der echte Verbrauch. Eher zu viel
# als zu wenig: deutsche Texte haben 3 bis 4 Zeichen je Token, ein Bild kostet je nach Größe einige hundert bis tausend
ZEICHEN_JE_TOKEN = 3
TOKEN_JE_BILD = 1500
TOKEN_JE_NACHRICHT = 4              # Rahmen je Nachricht (Rolle, Trennzeichen)


def token_schaetzen(koerper: dict[str, Any]) -> tuple[int, int]:
    """Token einer Anfrage im OpenAI-Format, geschätzt aus der Länge: hinein aus Nachrichten, Werkzeugen, Eingabe
    (Einbettung) und rohem Text (Vervollständigung), heraus höchstens `max_completion_tokens` oder `max_tokens`, sonst 0 (nicht bekannt)."""
    zeichen = bilder = nachrichten = 0
    for n in koerper.get("messages") or []:
        nachrichten += 1
        inhalt = n.get("content") if isinstance(n, dict) else None
        teile = [inhalt] if isinstance(inhalt, str) else inhalt if isinstance(inhalt, list) else []
        for t in teile:
            if isinstance(t, str):
                zeichen += len(t)
            elif isinstance(t, dict) and t.get("type") == "text":
                zeichen += len(str(t.get("text") or ""))
            elif isinstance(t, dict):
                bilder += 1
    if koerper.get("tools"):
        zeichen += len(json.dumps(koerper["tools"], ensure_ascii=False))
    for feld in ("input", "prompt", "suffix"):
        eingabe = koerper.get(feld)
        for t in [eingabe] if isinstance(eingabe, str) else eingabe if isinstance(eingabe, list) else []:
            zeichen += len(t) if isinstance(t, str) else 0
    aus = koerper.get("max_completion_tokens") or koerper.get("max_tokens") or 0
    return -(-zeichen // ZEICHEN_JE_TOKEN) + bilder * TOKEN_JE_BILD + nachrichten * TOKEN_JE_NACHRICHT, int(aus) if isinstance(aus, (int, float)) else 0


ROHTEXT = "/v1/completions"


def leeres_stueck(pfad: str) -> dict[str, Any]:
    """Ein Stück des Stroms ohne Text, in der Form des Weges: Chat trägt `delta`, die Vervollständigung `text`."""
    if pfad == ROHTEXT:
        return {"object": "text_completion", "choices": [{"index": 0, "text": "", "finish_reason": None}]}
    return {"object": "chat.completion.chunk", "choices": [{"index": 0, "delta": {}, "finish_reason": None}]}


def warte_s_aus(kopf: dict[str, str]) -> float:
    """Retry-After in Sekunden (die Datumsform kommt bei Anbietern im OpenAI-Format nicht vor)."""
    wert = next((w for k, w in kopf.items() if k.lower() == "retry-after"), "")
    try:
        return max(1.0, float(wert))
    except ValueError:
        return UEBERLAST_WARTE_S


class _Abbruch(Exception):
    pass


class _Neuversuch(Exception):
    pass


@dataclass
class Wartet:
    begruendung: str
    voraussichtlich_s: float | None


@dataclass
class Bilderzeugung:
    ergebnis: Bildergebnis
    auftrag: Bildauftrag              # wie gerechnet: Größe und Schritte nach dem Steckbrief des Modells
    familie: str                      # Kennung des Dienstes, der gerechnet hat
    dauer_s: float                    # Rechenzeit im Dienst, ohne Warten


@dataclass
class Vorgang:
    auftrag: Auftrag
    lauf: Lauf
    messung: Messung = field(default_factory=Messung)
    abgeschlossen: bool = False
    neuversuche: int = 0
    modellname: str = ""
    knoten: str | None = None
    start_s: float = 0.0              # Beginn der Durchleitung, für die Zeit bis zum ersten Stück


class Vermittlung:
    def __init__(self, betrieb: Betrieb, konfig: Konfig) -> None:
        self.betrieb = betrieb
        self.konfig = konfig

    # ── Annehmen ─────────────────────────────────────────────────────────
    def annehmen(self, anwendung: str, faehigkeit: Faehigkeit, modellwunsch: str | None, prioritaet: Prioritaet | None, titel: str,
                 arbeit: str | None = None, extern: list[str] | None = None, instanz: str | None = None, koerper: dict[str, Any] | None = None,
                 alternativen: list[str] | None = None, art: Auftragsart = Auftragsart.EINZEL, wichtig: bool = False,
                 rechner: list[str] | None = None, halten_s: float | None = None) -> Vorgang:
        """Ein Aufruf wird ein Auftrag; aus dem Körper schätzt die Leitstelle seine Token für die Grenzen je Minute.
        `modellwunsch` und `alternativen` sind die Wahl der Anwendung (Namen, in ihrer Reihenfolge); ohne Modell lehnt der
        Zuteiler mit `modell_fehlt` ab und nennt die Modelle zur Wahl."""
        familie, ausweichliste = self.modellwahl(modellwunsch, alternativen or [])
        auftrag, lauf = self.betrieb.anlegen(anwendung, faehigkeit, familie, prioritaet, titel, arbeit, extern, instanz,
                                             token=token_schaetzen(koerper) if koerper else (0, 0), alternativen=ausweichliste,
                                             art=art, wichtig=wichtig, rechner=rechner, halten_s=halten_s)
        v = Vorgang(auftrag=auftrag, lauf=lauf)
        if lauf.ende.is_set():                         # sofort abgelehnt (Rechte, Zone, kein Modell)
            self._abschliessen(v, Auftragszustand.ABGELEHNT, lauf.grund, lauf.begruendung)
            raise Ablehnung(lauf.grund or "kein_dienst", lauf.begruendung, lauf.zusatz)
        return v

    def modellwahl(self, modell: str | None, alternativen: list[str], was: str = "Modell") -> tuple[str | None, list[str]]:
        """Löst die Wahl der Anwendung auf: ihr Modell und ihre Ausweichliste als Familien, in ihrer Reihenfolge, ohne
        Doppelte. Ein unbekannter Name gibt `kein_modell` (auch Namen, die früher die Leitstelle wählen ließen, etwa
        `auto`); Alternativen ohne Modell `eingabe`."""
        if not modell:
            if alternativen:
                raise Ablehnung("eingabe", "Alternativen gelten nur zu einem Modell: `model` angeben.")
            return None, []
        familien: list[str] = []
        for name in [modell, *alternativen]:
            familie = self.betrieb.familie_fuer(name)
            if familie is None:
                raise self.betrieb.unbekannt(name, was)
            if familie not in familien:
                familien.append(familie)
        return familien[0], familien[1:]

    def _abschliessen(self, v: Vorgang, zustand: Auftragszustand, grund: str | None = None, begruendung: str | None = None) -> None:
        if not v.abgeschlossen:
            v.abgeschlossen = True
            # der echte Verbrauch ersetzt die Schätzung; ohne ihn (Abbruch, Fehler) bleibt sie stehen
            self.betrieb.verbund.token_abschliessen(v.auftrag.dienst or "", v.auftrag.kennung, self.betrieb.uhr.jetzt(), v.messung.token_ein, v.messung.token_aus)
            self.betrieb.abschliessen(v.auftrag.kennung, zustand, v.messung, grund, begruendung)

    def aufraeumen(self, v: Vorgang) -> None:
        """Aufruf beendet, ohne dass der Auftrag abgeschlossen wurde: die Anwendung ist weg."""
        self._abschliessen(v, Auftragszustand.ABGEBROCHEN, "anwendung", "Die Anwendung hat die Verbindung getrennt.")

    # ── Warten ───────────────────────────────────────────────────────────
    async def warten(self, v: Vorgang, erster_nach_s: float | None = None) -> AsyncIterator[Wartet]:
        """Bis Modell und Platz bereit sind; gibt alle `hinweis_s` den Stand, den ersten auf Wunsch schon nach `erster_nach_s`. Ablehnung oder Abbruch als `Ablehnung` (auch
        wenn die Anwendung gegangen ist: das setzt die Fassade als Ende des Laufs)."""
        lauf = v.lauf
        seit_hinweis = 0.0 if erster_nach_s is None else self.konfig.hinweis_s - erster_nach_s
        while not lauf.freigabe.is_set():
            if lauf.ende.is_set():
                a = v.auftrag
                zustand = Auftragszustand.ABGELEHNT if a.zustand == Auftragszustand.ABGELEHNT else Auftragszustand.ABGEBROCHEN
                self._abschliessen(v, zustand, lauf.grund, lauf.begruendung)
                raise Ablehnung(lauf.grund or "nutzer", lauf.begruendung, lauf.zusatz)
            warte_auf = [asyncio.ensure_future(lauf.freigabe.wait()), asyncio.ensure_future(lauf.ende.wait())]
            fertig, offen = await asyncio.wait(warte_auf, timeout=1.0, return_when=asyncio.FIRST_COMPLETED)
            for t in offen:
                t.cancel()
            if fertig:
                continue
            seit_hinweis += 1.0
            if seit_hinweis >= self.konfig.hinweis_s:
                seit_hinweis = 0.0
                yield Wartet(*self.betrieb.wartehinweis(v.auftrag))

    async def _bis_ende(self, aufgabe: Awaitable[Any], lauf: Lauf) -> Any:
        t = asyncio.ensure_future(aufgabe)
        e = asyncio.ensure_future(lauf.ende.wait())
        fertig, _ = await asyncio.wait({t, e}, return_when=asyncio.FIRST_COMPLETED)
        if t in fertig:
            e.cancel()
            return t.result()
        t.cancel()
        try:
            await t
        except (asyncio.CancelledError, Exception):
            pass
        raise _Abbruch()

    # ── Durchleiten ──────────────────────────────────────────────────────
    async def durchleiten(self, v: Vorgang, pfad: str, koerper: dict[str, Any], strom: bool) -> AsyncIterator[bytes]:
        """Liefert bei Strom die SSE-Zeilen, sonst einmal den ganzen Körper (JSON). Fehler des Dienstes werden
        als Fehler im OpenAI-Format geliefert; `v.messung` und der Auftrag werden abgeschlossen."""
        b = self.betrieb
        a = v.auftrag
        ort = b.ort(a.modell or "")
        modell = b.verbund.modelle.get(a.modell or "")
        v.modellname = modell.name if modell else ort.schluessel
        v.knoten = a.knoten
        anfrage = {**koerper, "model": ort.anfragename}
        start = b.uhr.jetzt()
        b.verbund.token_vorbuchen(a.dienst or "", a.kennung, modell.familie if modell else None, a.token_ein_geschaetzt, a.token_aus_geschaetzt, start)
        try:
            antwort = await self._bis_ende(b.adapter[a.dienst or ""].anfrage(pfad, anfrage), v.lauf)
        except _Abbruch:
            yield self._abbruch_ende(v, strom, pfad)
            return
        except DienstFehler as f:
            if (grund := self._speicherabbruch(v, f)) is not None:
                yield self._fehler(strom, "speicher", grund)
                return
            # Ein einzelner Abriss heißt nicht, dass der Dienst weg ist (der Läufer schließt gelegentlich Verbindungen,
            # gemessen 24.10.2026): derselbe Auftrag noch einmal; gestört erst nach wiederholtem Abriss in Folge
            gestoert = f.grund == "dienst_nicht_erreichbar" and b.verbindung_abgerissen(a.dienst or "", f.meldung)
            if f.grund == "dienst_nicht_erreichbar" and f.wiederholbar and not gestoert and v.neuversuche < NEUVERSUCHE_ABRISS:
                await asyncio.sleep(ABRISS_PAUSE_S)
                self._zurueckstellen(v)
                raise _Neuversuch()
            self._abschliessen(v, Auftragszustand.FEHLGESCHLAGEN, f.grund, f.meldung)
            yield self._fehler(strom, f.grund, f.meldung)
            return
        b.verbindung_gesund(a.dienst or "")
        try:
            if antwort.status in b.adapter[a.dienst or ""].ueberlast_status and v.neuversuche < NEUVERSUCHE_UEBERLAST:
                b.dienst_ueberlastet(a.dienst or "", warte_s_aus(antwort.kopf), antwort.status)
                b.verbund.token_streichen(a.dienst or "", a.kennung)     # abgelehnt: kein Verbrauch
                self._zurueckstellen(v)
                raise _Neuversuch()
            if antwort.status >= 400:
                text = (await antwort.lesen()).decode("utf-8", "replace")
                if (grund := self._speicherabbruch(v, antwort)) is not None:
                    yield self._fehler(strom, "speicher", grund)
                    return
                if self._nicht_geladen(text) and v.neuversuche < NEUVERSUCHE_NICHT_GELADEN:
                    self._neu_einreihen(v)
                    raise _Neuversuch()
                self._abschliessen(v, Auftragszustand.FEHLGESCHLAGEN, "dienst_fehler", text[:500])
                yield self._fehler(strom, "dienst_fehler", text[:500])
                return
            if not strom:
                roh = await self._bis_ende(antwort.lesen(), v.lauf)
                v.messung.erstes_stueck_s = b.uhr.jetzt() - start
                self._usage(v, roh)
                self._abschliessen(v, Auftragszustand.FERTIG)
                yield roh
                return
            # Abbruch schließt den Strom von außen (Lauf.abbrecher); die Schleife liest ohne Zusatzaufwand je Stück
            v.lauf.abbrecher = lambda: self.betrieb._nebenbei(antwort.schliessen())
            if v.lauf.ende.is_set():
                raise _Abbruch()
            waechter = self._waechter_fuer(v)
            schleife: Schleifenbefund | None = None
            try:
                async for zeile in antwort.zeilen():
                    if zeile.startswith(b"data: ") and zeile != b"data: [DONE]":
                        schleife = self._stueck_messen(v, zeile[6:], start, waechter)
                        if schleife is not None:
                            break                     # die Schleife geht nicht mehr an die Anwendung
                    yield zeile + b"\n"
            except DienstFehler as f:
                if not v.lauf.ende.is_set():
                    if (grund := self._speicherabbruch(v, f)) is not None:
                        yield self._fehler(strom, "speicher", grund)
                        return
                    self._abschliessen(v, Auftragszustand.FEHLGESCHLAGEN, f.grund, f.meldung)
                    yield self._fehler(strom, f.grund, f.meldung)
                    return
            finally:
                v.lauf.abbrecher = None
                self._verbrauch_uebernehmen(v, antwort)
            if schleife is not None:
                yield self._schleife_ende(v, schleife)
                return
            if v.lauf.ende.is_set():
                raise _Abbruch()
            self._abschliessen(v, Auftragszustand.FERTIG)
        except _Abbruch:
            yield self._abbruch_ende(v, strom, pfad)
        finally:
            await antwort.schliessen()

    def _speicherabbruch(self, v: Vorgang, ursache: DienstFehler | Strom) -> str | None:
        """Hat der Maschinenraum den Dienst mitten im Auftrag wegen Speicher beendet (Antwort 507 `speicher` seiner
        Durchleitung, oder die Verbindung riss ab und der Dienst ist gesperrt)? Dann wird der Auftrag als Abbruch mit dem
        Grund abgeschlossen, nie wiederholt (derselbe Auftrag ließe ihn wieder wachsen); liefert den Grund."""
        grund = self.betrieb.speicherabbruch(v.auftrag.modell)
        if isinstance(ursache, DienstFehler):
            if grund is None:
                return None
        elif grund is None and (ursache.status != 507 or ursache.kopf.get("x-maschinenraum-grund") != "speicher"):
            return None
        satz = f"Abgebrochen: Speicher. {grund or 'Der Maschinenraum hat den Dienst wegen Speicher beendet.'}"
        self._abschliessen(v, Auftragszustand.ABGEBROCHEN, "speicher", satz[:500])
        return satz

    @staticmethod
    def _verbrauch_uebernehmen(v: Vorgang, antwort: Strom) -> None:
        """Verbrauch, den der Adapter aus dem Strom gelesen hat (etwa ein Stück, das die Anwendung nicht verlangt hat)."""
        if antwort.verbrauch is not None:
            v.messung.token_ein = antwort.verbrauch.token_ein if antwort.verbrauch.token_ein is not None else v.messung.token_ein
            v.messung.token_aus = antwort.verbrauch.token_aus if antwort.verbrauch.token_aus is not None else v.messung.token_aus

    @staticmethod
    def _nicht_geladen(text: str) -> bool:
        t = text.lower()
        return "not loaded" in t or "no models loaded" in t or "has been unloaded" in t

    def _neu_einreihen(self, v: Vorgang) -> None:
        """Der Dienst kennt das Modell nicht mehr als geladen: Modell als frei werten, Auftrag zurück in die Warteschlange."""
        m = self.betrieb.verbund.modelle.get(v.auftrag.modell or "")
        if m is not None:
            m.zustand = Modellzustand.FREI
            m.geladen_seit_s = None
            self.betrieb.melden(f"{m.name} war beim Dienst nicht mehr geladen; der Auftrag wird neu eingereiht")
        self._zurueckstellen(v)

    def _zurueckstellen(self, v: Vorgang) -> None:
        """Auftrag zurück in die Warteschlange; der Zuteiler wählt neu (anderer Platz, anderes Modell oder warten)."""
        b = self.betrieb
        a = v.auftrag
        v.neuversuche += 1
        b.verbund.token_abschliessen(a.dienst or "", a.kennung, b.uhr.jetzt())      # was noch gebucht ist, zählt bis zum Fensterende
        m = b.verbund.modelle.get(a.modell or "")
        if m is not None:
            m.auftraege_aktiv = max(0, m.auftraege_aktiv - 1)
            if m.auftraege_aktiv == 0 and m.zustand == Modellzustand.RECHNET:
                m.zustand = Modellzustand.GELADEN
        a.zustand = Auftragszustand.EINGEREIHT
        a.dienst = a.modell = a.knoten = None
        a.start_s = None
        v.lauf.freigabe.clear()
        b.anstossen()

    def _waechter_fuer(self, v: Vorgang) -> Schleifenwaechter | None:
        """Ein Schleifenwächter für diesen Strom, wenn die Anwendung ihn eingeschaltet hat; sonst keiner (Wiederholung kann
        richtig sein, etwa beim Übersetzen von Daten)."""
        app = self.betrieb.anwendungen.get(v.auftrag.anwendung)
        if app is None or not app.schleifenwaechter:
            return None
        return Schleifenwaechter(self.konfig.schleifenwaechter, self.betrieb.uhr.jetzt)

    def _stueck_messen(self, v: Vorgang, daten: bytes, start: float, waechter: Schleifenwaechter | None = None) -> Schleifenbefund | None:
        """Misst ein Stück des Stroms; mit Wächter liefert es einen Befund, sobald die Ausgabe sich im Kreis dreht."""
        try:
            teil = json.loads(daten)
        except ValueError:
            return None
        befund: Schleifenbefund | None = None
        for wahl in teil.get("choices") or []:
            delta = wahl.get("delta") or {}
            antwort, denken = delta.get("content") or wahl.get("text") or "", delta.get("reasoning_content") or delta.get("reasoning") or ""
            if antwort or denken:
                if v.messung.erstes_stueck_s is None:
                    v.messung.erstes_stueck_s = self.betrieb.uhr.jetzt() - start
                v.messung.teilergebnis_zeichen += len(antwort) + len(denken)
            if waechter is not None and befund is None:
                befund = (denken and waechter.aufnehmen("denken", denken)) or (antwort and waechter.aufnehmen("antwort", antwort)) or None
        if teil.get("usage"):
            v.messung.token_ein = teil["usage"].get("prompt_tokens")
            v.messung.token_aus = teil["usage"].get("completion_tokens")
        return befund

    def _schleife_ende(self, v: Vorgang, befund: Schleifenbefund) -> bytes:
        """Schleife erkannt: Auftrag als Abbruch mit Grund `schleife` abschließen und der Anwendung einen Fehler liefern.
        Ein Fehler statt eines regulären Endes, damit die Anwendung die geschleifte Runde nicht als Antwort übernimmt,
        sondern sie verwirft und neu ansetzt; der neue Versuch würfelt neu und kommt meist aus der Schleife heraus."""
        satz = befund.satz()
        self.betrieb.melden(f"{v.modellname}: {satz[:160]}")
        self._abschliessen(v, Auftragszustand.ABGEBROCHEN, "schleife", satz[:500])
        return self._fehler(True, "schleife", satz)

    def _usage(self, v: Vorgang, roh: bytes) -> None:
        try:
            daten = json.loads(roh)
        except ValueError:
            return
        usage = daten.get("usage") or {}
        v.messung.token_ein = usage.get("prompt_tokens")
        v.messung.token_aus = usage.get("completion_tokens")

    def _abbruch_ende(self, v: Vorgang, strom: bool, pfad: str) -> bytes:
        lauf = v.lauf
        self._abschliessen(v, Auftragszustand.ABGEBROCHEN, lauf.grund or "nutzer", lauf.begruendung)
        if not strom:
            return json.dumps({"error": fehler_inhalt(lauf.grund or "nutzer", lauf.begruendung, lauf.zusatz)}).encode()
        ende = {"id": f"leitstelle-{v.auftrag.kennung}", "model": v.modellname, **leeres_stueck(pfad),
                "x-leitstelle": {"grund": lauf.grund, "begruendung": lauf.begruendung, "teilergebnis_zeichen": v.messung.teilergebnis_zeichen,
                                 **(lauf.zusatz.model_dump(mode="json") if lauf.zusatz else {})}}
        ende["choices"][0]["finish_reason"] = "leitstelle_abbruch"
        return f"data: {json.dumps(ende, ensure_ascii=False)}\n\ndata: [DONE]\n\n".encode()

    @staticmethod
    def _fehler(strom: bool, grund: str, text: str) -> bytes:
        daten = json.dumps({"error": fehler_inhalt(grund, text)}, ensure_ascii=False)
        return f"data: {daten}\n\ndata: [DONE]\n\n".encode() if strom else daten.encode()

    # ── Allgemeine Durchleitung (Dienste mit eigener Schnittstelle) ──────
    def faehigkeit_fuer(self, anwendung: str, familie: str) -> Faehigkeit:
        """Unter welcher Fähigkeit ein Aufruf an ein bestimmtes Modell läuft: die erste, die Modell und Anwendung teilen."""
        a = self.betrieb.verbund.anwendungen.get(anwendung)
        faehig = set().union(*(m.faehigkeiten for m in self.betrieb.verbund.modelle.values() if m.familie == familie)) if a else set()
        gemeinsam = [f for f in Faehigkeit if f in faehig and a and f in a.faehigkeiten]
        if not gemeinsam:
            raise Ablehnung("faehigkeit_nicht_erlaubt", f"Die Anwendung darf {familie} nicht nutzen (keine gemeinsame Fähigkeit).")
        return gemeinsam[0]

    async def roh_anfragen(self, v: Vorgang, d: Durchleitung) -> Strom:
        """Nach der Freigabe: Anfrage unverändert an den zugeteilten Dienst. Fehler schließen den Auftrag ab."""
        b = self.betrieb
        a = v.auftrag
        modell = b.verbund.modelle.get(a.modell or "")
        v.modellname, v.knoten = (modell.name if modell else ""), a.knoten
        v.messung = Messung()
        v.start_s = b.uhr.jetzt()
        try:
            antwort = await self._bis_ende(b.adapter[a.dienst or ""].durchleiten(b.ort(a.modell or "").schluessel, d), v.lauf)
        except _Abbruch:
            self._abschliessen(v, Auftragszustand.ABGEBROCHEN, v.lauf.grund or "nutzer", v.lauf.begruendung)
            raise Ablehnung(v.lauf.grund or "nutzer", v.lauf.begruendung, v.lauf.zusatz) from None
        except DienstFehler as f:
            if (grund := self._speicherabbruch(v, f)) is not None:
                raise Ablehnung("speicher", grund) from None
            self._abschliessen(v, Auftragszustand.FEHLGESCHLAGEN, f.grund, f.meldung)
            raise Ablehnung(f.grund, f.meldung) from None
        return antwort

    async def roh_strom(self, v: Vorgang, antwort: Strom) -> AsyncIterator[bytes]:
        """Die Antwort des Dienstes, wie sie kommt; am Ende wird der Auftrag mit dem Ergebnis abgeschlossen."""
        b = self.betrieb
        v.lauf.abbrecher = lambda: b._nebenbei(antwort.schliessen())
        try:
            async for stueck in antwort.stuecke():
                if v.messung.erstes_stueck_s is None:
                    v.messung.erstes_stueck_s = b.uhr.jetzt() - v.start_s
                yield stueck
            if v.lauf.ende.is_set():
                self._abschliessen(v, Auftragszustand.ABGEBROCHEN, v.lauf.grund or "nutzer", v.lauf.begruendung)
            elif antwort.status >= 400 and self._speicherabbruch(v, antwort) is not None:
                pass                                          # abgeschlossen als Abbruch: Speicher
            elif antwort.status >= 400:
                self._abschliessen(v, Auftragszustand.FEHLGESCHLAGEN, "dienst_fehler", f"Der Dienst antwortet mit {antwort.status}.")
            else:
                self._abschliessen(v, Auftragszustand.FERTIG)
        except DienstFehler as f:
            if self._speicherabbruch(v, f) is None:
                self._abschliessen(v, Auftragszustand.FEHLGESCHLAGEN, f.grund, f.meldung)
        finally:
            # erst abschließen, dann schließen: reißt die Anwendung ab, wird dieser Rest abgebrochen, und jedes weitere
            # `await` kann selbst abgebrochen werden; der Auftrag braucht seinen Endzustand trotzdem
            v.lauf.abbrecher = None
            self.aufraeumen(v)
            await antwort.schliessen()

    # ── Bilder erzeugen (Fassade `/v1/images/generations`) ───────────────
    def bildablauf_fuer(self, familie: str) -> Bildablauf:
        """Wie dieser Bilddienst Bilder erzeugt: eigener Eintrag (`bildablaeufe`), sonst die Vorgabe (`bildablauf_vorgabe`);
        ohne beides kann die Leitstelle ihn nur roh durchleiten."""
        ablauf = bildablauf_waehlen(self.konfig.bildablaeufe, self.konfig.bildablauf_vorgabe, familie)
        if ablauf is None:
            raise Ablehnung("kein_dienst", f"Für den Bilddienst {familie} ist kein Bildablauf eingerichtet; er ist nur über /v1/dienste/{familie}/ erreichbar.")
        return ablauf

    @staticmethod
    def startwert(seed: int | None) -> int:
        """Ohne Startwert zieht die Leitstelle einen; er steht in der Antwort, damit dasselbe Bild wieder entstehen kann."""
        return seed if seed is not None else secrets.randbelow(SEED_GRENZE)

    def bildwahl(self, anwendung: str, anfrage: BildAnfrage, faehigkeit: Faehigkeit = Faehigkeit.BILD_ERZEUGEN) -> tuple[str | None, list[str]]:
        """Welches Bildmodell rechnen darf, bestimmt die Anwendung, nie die Leitstelle: `model` mit ihren `alternativen` (in
        ihrer Reihenfolge); ohne Modell lehnt der Zuteiler mit `modell_fehlt` und der Liste der Bildmodelle ab. Vor dem
        Einreihen prüft die Leitstelle die Anfrage mit den Steckbriefen: ein genanntes Modell, das sie so nicht annimmt,
        geht für diese Anfrage nicht, es gilt das nächste der Anwendung; nimmt keines sie an, `eingabe` mit dem Grund,
        bevor ein Dienst dafür startet. Liefert verlangtes Modell und Alternativen (Familien), ohne Modell (None, []).
        `faehigkeit`: Bild erzeugen oder Bild bearbeiten (Recht und Modelle dieser Fähigkeit)."""
        b = self.betrieb
        app = b.verbund.anwendungen.get(anwendung)
        if app is None or faehigkeit not in app.faehigkeiten:
            return None, []                               # keine Bilder erlaubt: das sagt die Annahme mit ihrem Grund
        verlangt, ausweichliste = self.modellwahl(anfrage.model, anfrage.alternativen, "Bildmodell")
        if verlangt is None:
            return None, []                               # kein Modell: das sagt die Annahme mit ihrem Grund
        familien = [verlangt, *ausweichliste]
        for familie in familien:
            self.bildablauf_fuer(familie)
        gruende = {f: regeln_pruefen(b.bildsteckbriefe.get(f), anfrage.size, anfrage.n, anfrage.steps, len(anfrage.images), vorab=True) for f in familien}
        passende = [f for f in familien if gruende[f] is None]
        if not passende:
            raise Ablehnung("eingabe", gruende[familien[0]] or "")
        return passende[0], passende[1:]

    async def bilder_erzeugen(self, v: Vorgang, anfrage: BildAnfrage, seed: int) -> Bilderzeugung:
        """Nach der Freigabe: den Steckbrief des zugeteilten Bilddienstes lesen, wenn er noch nie gelesen wurde oder der Dienst
        seitdem neu gestartet ist; damit die Anfrage prüfen und vervollständigen (Größe, Schritte); dann sein Ablauf über
        seine Durchleitung. Fehler und Abbruch schließen den Auftrag ab und kommen als `Ablehnung`."""
        b = self.betrieb
        a = v.auftrag
        modell = b.verbund.modelle.get(a.modell or "")
        v.modellname, v.knoten = (modell.name if modell else ""), a.knoten
        v.messung = Messung()
        familie = modell.familie if modell else ""
        try:
            ablauf = self.bildablauf_fuer(familie)
            steckbrief = b.bildsteckbriefe.get(familie)
            if modell is not None and b.bildsteckbrief_veraltet(modell.kennung):
                steckbrief = await self._bis_ende(b.bildsteckbrief_lesen(modell.kennung), v.lauf)
            auftrag = bildauftrag(anfrage, seed, steckbrief)
        except _Abbruch:
            self._abschliessen(v, Auftragszustand.ABGEBROCHEN, v.lauf.grund or "nutzer", v.lauf.begruendung)
            raise Ablehnung(v.lauf.grund or "nutzer", v.lauf.begruendung, v.lauf.zusatz) from None
        except Ablehnung as fehler:
            self._abschliessen(v, Auftragszustand.FEHLGESCHLAGEN, fehler.grund, fehler.begruendung)
            raise
        adapter, schluessel = b.adapter[a.dienst or ""], b.ort(a.modell or "").schluessel
        start = b.uhr.jetzt()
        try:
            ergebnis = await self._bis_ende(ablauf.erzeugen(lambda d: adapter.durchleiten(schluessel, d), auftrag), v.lauf)
        except _Abbruch:
            self._abschliessen(v, Auftragszustand.ABGEBROCHEN, v.lauf.grund or "nutzer", v.lauf.begruendung)
            raise Ablehnung(v.lauf.grund or "nutzer", v.lauf.begruendung, v.lauf.zusatz) from None
        except DienstFehler as f:
            if (grund := self._speicherabbruch(v, f)) is not None:
                raise Ablehnung("speicher", grund) from None
            if f.grund == "dienst_nicht_erreichbar":
                b.verbindung_abgerissen(a.dienst or "", f.meldung)
            zustand = Auftragszustand.ABGEBROCHEN if f.grund == "abgebrochen" else Auftragszustand.FEHLGESCHLAGEN
            self._abschliessen(v, zustand, f.grund, f.meldung)
            raise Ablehnung(f.grund, f.meldung) from None
        b.verbindung_gesund(a.dienst or "")
        dauer = b.uhr.jetzt() - start
        v.messung.erstes_stueck_s = dauer
        self._abschliessen(v, Auftragszustand.FERTIG)
        return Bilderzeugung(ergebnis=ergebnis, auftrag=auftrag, familie=familie, dauer_s=dauer)

    async def ausfuehren(self, v: Vorgang, pfad: str, koerper: dict[str, Any], strom: bool) -> AsyncIterator[bytes | Wartet]:
        """Warten und Durchleiten in einem, mit Neuversuch, wenn der Dienst das Modell inzwischen selbst entladen hat."""
        while True:
            async for w in self.warten(v):
                yield w
            try:
                async for teil in self.durchleiten(v, pfad, koerper, strom):
                    yield teil
                return
            except _Neuversuch:
                continue
