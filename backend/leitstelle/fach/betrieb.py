"""Betrieb: der echte Vollzug für den Entscheidungskern.

Hält den Verbund (Laufzustand), gleicht ihn im Takt mit den Diensten ab, führt aus, was der Kern
beschließt (laden, entladen, umleiten, Hintergrund), gibt wartende Aufrufe frei und misst jede Lade-
und Laufzeit. Alle Änderungen am Verbund geschehen in der Ereignisschleife zwischen zwei `await`, der
Kern selbst ist synchron; so gibt es keine halben Zustände.

Dasselbe tut im Test die Schein-Welt (`simulation/welt.py`); beide erfüllen `kern.umschichter.Vollzug`.
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
from collections import deque
from collections.abc import Callable, Coroutine
from dataclasses import dataclass, field
from typing import Any
from uuid import NAMESPACE_URL, uuid4, uuid5

from pydantic import BaseModel

from ..kern.fenster import Bedarf, Frei
from ..kern.leitstelle import Leitstelle
from ..kern.messungen import Messwerk
from ..kern.zuteiler import platz
from ..kern import speicherlage
from ..kern.speicherlage import Entladung, Speichermessung
from ..kern.speicherplaner import planen
from ..kern.modelle import (Anwendung, Appslast, Appteillast, Auftrag, Containerlast, Dienst, Dockerlast, Knoten, Massnahme, Modell, Prozesslast,
                            Verbund)
from ..kern.rechnerlast import arbeitet_ohne_auftrag, befund, datei, laeuferarbeit, last_uebernehmen, ohne_auftrag
from ..kern.werte import (WORT, Auftragsart, Auftragszustand, Betriebsmodus, Dienstzustand, Faehigkeit, Hintergrundstufe, Laeuferrolle, Massnahmenzustand,
                          Modellzustand, Prioritaet, Zone)
from ..konfig import Konfig
from ..ports.ablage.eintraege import (Adapterart, AnwendungEintrag, AuftragEintrag, Ausgang, BetriebEinstellung, Bewegung, DienstEintrag,
                                      FaehigkeitsprobeEintrag, KnotenEintrag, PruefEintrag, Richtung, RuhezeitEintrag, Schlafstand, Schritt, SteckbriefEintrag)
from ..ports.agenten import AgentGetrennt, AgentVerbindung, Agentenvermittlung
from ..ports.ablage.repositorien import Ablage
from ..ports.dienste import AdapterFabrik, DienstAdapter, DienstFehler, ModellBericht, agent_adresse
from ..ports.dienste.bilder import Bildablauf, bildablauf_waehlen
from ..ports.tresor import Tresor, fingerabdruck
from ..ports.uebersetzer import Uebersetzer
from ..ports.uhr import Uhr
from ..protokoll.knoten import Befehl, BefehlErgebnis, Befehlsart, Fremdzugriffe, KnotenLast, KnotenSchlaeft, Selbstauskunft
from ..protokoll.steckbrief import Bildsteckbrief, Messwerte, Steckbrief
from ..protokoll.umschlag import umschlag
from .ereignisse import Ereignisbus
from .fehler import Ablehnung, Zusatz
from .bildablage import Bildablage
from .schreibfolge import Schreibfolge
from .steckbrief import Grenzen, aktive_parameter, messwerte_aus, rollen, zusammensetzen
from .umgehungen import Umgehungsbuch, beschreibung, deuten, kurz, umgehungen
from ..kern.text import komma, schlaf_satz

log = logging.getLogger("leitstelle.betrieb")

LADEPAUSEN_S = (10.0, 20.0, 40.0, 60.0)    # Pausen nach abgelehnten Ladeversuchen, wachsend
LADEFEHLER_BIS_ABBRUCH = 3                  # so oft darf das Laden für einen Auftrag scheitern
ABRISSE_BIS_STOERUNG = 3                    # so viele abgerissene Anfragen in Folge, bis ein Dienst als gestört gilt


class Zurueckgestellt(DienstFehler):
    """Die Ladeprüfung der Leitstelle hält eine zugelassene Ladung zurück (LS-38): kein Fehler des Dienstes, für Apps aber
    dasselbe Wort wie dort (modell_passt_nicht)."""

    def __init__(self, meldung: str) -> None:
        super().__init__("modell_passt_nicht", meldung, wiederholbar=True)


def _schlafdauer(s: float) -> str:
    """Wie lange ein Rechner schlief, für die Meldung beim Aufwachen."""
    return f"{komma(s / 3600)} h" if s >= 3600 else f"{max(1, round(s / 60))} min"


def modell_kennung(dienst: str, schluessel: str) -> str:
    """Stabil über Neustarts und Abgleiche: dasselbe Modell auf demselben Dienst hat dieselbe Kennung."""
    return uuid5(NAMESPACE_URL, f"leitstelle:{dienst}:{schluessel}").hex


@dataclass
class ModellOrt:
    """Wie die Leitstelle ein Modell beim Dienst anspricht."""

    schluessel: str
    instanzen: list[str] = field(default_factory=list)
    kontext: int | None = None
    weitere: tuple[str, int] | None = None   # weitere Instanz, noch nicht geladen: Schlüssel der Grundinstanz und Stufe

    @property
    def anfragename(self) -> str:
        return self.instanzen[0] if self.instanzen else self.schluessel


@dataclass
class Pruefstand:
    """Wann ein abgefragter Dienst wieder gefragt wird: gesund nach seinem Abgleichabstand, nach Fehlschlägen in
    wachsenden Abständen (ZUSAMMENSPIEL Z4)."""

    fehlschlaege: int = 0
    naechste_s: float = 0.0
    seit_s: float | None = None        # erster Fehlschlag der laufenden Reihe


@dataclass
class Messung:
    erstes_stueck_s: float | None = None
    token_ein: int | None = None
    token_aus: int | None = None
    teilergebnis_zeichen: int = 0


class Freigabe(BaseModel):
    """Eine Zeile der Vorschau "Speicher freigeben"."""

    modell: str
    name: str
    gb: float
    darf: bool
    grund: str


NOTBREMSE_ABBRUCH_S = 10.0              # so lange darf ein Auftrag nach dem Abbruch brauchen, bis er sein Modell loslässt
SCHRITTE_JE_ZUSTAND = 20                # so viele verschiedene Begründungen in Folge behält ein Auftrag je Zustand


class Lauf:
    """Verbindung zwischen einem wartenden Aufruf und seinem Auftrag im Verbund."""

    def __init__(self, kennung: str, titel: str) -> None:
        self.kennung = kennung
        self.titel = titel
        self.freigabe = asyncio.Event()     # Modell bereit, Platz frei: los
        self.ende = asyncio.Event()         # abgelehnt oder abgebrochen
        self.grund: str | None = None
        self.begruendung: str = ""
        self.zusatz: Zusatz | None = None   # geht als error.x-leitstelle an die Anwendung (etwa schlafende Rechner)
        self.danach_sperren: str | None = None   # Auslaufen: nach dem Ende die Anwendung sperren, mit diesem Grund
        self.ladefehler = 0
        self.schritte: list[Schritt] = []
        self._stand: tuple[str, str] | None = None
        self.abbrecher: Callable[[], None] | None = None   # setzt die Durchleitung: schließt den Strom des Dienstes

    def notieren(self, zeit_s: float, zustand: Auftragszustand, text: str) -> None:
        """Hält einen Schritt fest, wenn sich Zustand oder Begründung geändert haben. Kommt eine Begründung im selben Zustand
        wieder, rückt ihr Schritt ans Ende, statt doppelt dazustehen: ein Wartender, dessen Grund mit jeder fremden Anfrage
        hin und her wechselt, sammelte sonst Tausende an, und sie gehen mit jedem Lagebild hinaus (HELF-542)."""
        if self._stand == (zustand.value, text):
            return
        self._stand = (zustand.value, text)
        beginn = len(self.schritte)
        while beginn > 0 and self.schritte[beginn - 1].zustand == zustand:
            beginn -= 1
        bisher = [s for s in self.schritte[beginn:] if s.text != text]
        self.schritte[beginn:] = [*bisher[-(SCHRITTE_JE_ZUSTAND - 1):], Schritt(zeit_s=zeit_s, zustand=zustand, text=text)]

    def beenden_mit(self, grund: str, begruendung: str, zusatz: Zusatz | None = None) -> None:
        if not self.ende.is_set():
            self.grund, self.begruendung, self.zusatz = grund, begruendung, zusatz
            self.ende.set()
            if self.abbrecher:
                self.abbrecher()


class Betrieb:
    def __init__(self, ablage: Ablage, tresor: Tresor, uhr: Uhr, fabrik: AdapterFabrik, bus: Ereignisbus, konfig: Konfig,
                 agenten: Agentenvermittlung | None = None) -> None:
        self.ablage, self.tresor, self.uhr, self.fabrik, self.bus, self.konfig = ablage, tresor, uhr, fabrik, bus, konfig
        self.agenten = agenten or Agentenvermittlung()   # dieselbe Vermittlung wie in der Adapter-Fabrik
        self.bildablage = Bildablage(ablage.bildablage, konfig.daten / "bildablage", konfig.bildablage_mb)
        self.verbund = Verbund()
        self.messwerk = Messwerk()
        self.kern = Leitstelle()
        self.adapter: dict[str, DienstAdapter] = {}
        self.dienste: dict[str, DienstEintrag] = {}
        self.knoten: dict[str, KnotenEintrag] = {}
        self.anwendungen: dict[str, AnwendungEintrag] = {}
        self.aliasse: dict[str, str] = {}
        self.steuerbar: dict[str, bool] = {}
        self._notbremse_laeuft: set[str] = set()       # Rechner, auf denen gerade ein rechnendes Modell weichen muss
        self._notbremse_ohne_wahl: set[str] = set()    # Notfall gemeldet, aber nichts zu entladen (nur einmal melden)
        self.dienst_meldung: dict[str, str] = {}
        self.pruefstand: dict[str, Pruefstand] = {}
        self.abrisse: dict[str, int] = {}                         # je Dienst: abgerissene Anfragen in Folge
        self.auskunft: dict[str, Selbstauskunft] = {}            # je Modell: was der Dienst über es sagt
        self.steckbriefe_hand: dict[str, SteckbriefEintrag] = {}  # je Familie: von Hand eingetragen
        self.proben: dict[str, dict[Faehigkeit, FaehigkeitsprobeEintrag]] = {}   # je Familie: Fähigkeitsproben von Hand (fach/faehigkeitsprobe.py)
        self.gemessen: dict[str, Messwerte] = {}                  # je Familie: aus dem Verlauf
        self.bildsteckbriefe: dict[str, Bildsteckbrief] = {}      # je Familie: was ein Bilddienst über sein Modell sagt
        self._bildsteckbrief_lesen: dict[str, asyncio.Task] = {}  # je Familie: laufendes Lesen beim Dienst
        self._letzte_messung = 0.0
        self.orte: dict[str, ModellOrt] = {}
        self.laeufe: dict[str, Lauf] = {}
        self.ladeversuche: dict[str, int] = {}
        self.ladeaufgaben: dict[str, asyncio.Task] = {}
        self.entladungen: dict[str, set[asyncio.Task]] = {}   # je Knoten laufendes Entladen; Laden dort wartet darauf
        self.messung_neu: dict[str, asyncio.Event] = {}       # je Knoten: eine neue Messung kam (Ladungen warten darauf, LS-38)
        self.ladewarten: dict[str, str] = {}                  # je Modell: worauf seine zugelassene Ladung vor dem Start wartet
        self.massnahmen: deque[Massnahme] = deque(maxlen=40)
        self.meldungen: deque[tuple[float, str]] = deque(maxlen=60)
        self.umgehungsbuch = Umgehungsbuch(konfig.fremde_nachlauf_s)   # je Rechner: gemeldete Zugriffe am Leitstand vorbei
        self.ohne_auftrag_gemeldet: dict[str, dict[int, Prozesslast]] = {}   # je Rechner: Arbeiter des Läufers, die ohne Auftrag gemeldet sind
        self._gesperrt_gemeldet: dict[tuple, float] = {}
        self._hintergrund: set[asyncio.Task] = set()
        self.schreibfolge = Schreibfolge()   # alles, was im Hintergrund in die Ablage geht, in der Reihenfolge des Geschehens
        self._schleife: asyncio.Task | None = None
        self._letzter_abgleich = 0.0
        self._zuletzt_gesehen_s: dict[str, float] = {}   # je Dienst: wann sein Bestand zuletzt gelesen wurde (für fremde Bewegungen)
        self._letzte_umschichtung = 0.0
        self.aenderung = 0                  # zählt Änderungen; das Lagebild wird nur bei Änderung neu gesendet
        self.uebersetzer: Uebersetzer | None = None      # Anschluss des Übersetzers (UEB-2), gesetzt beim Zusammenbau; None: nicht eingerichtet

    # ── Start und Ende ───────────────────────────────────────────────────
    async def starten(self, mit_schleife: bool = True) -> None:
        jetzt = self.uhr.jetzt()
        self.verbund.regelwerk = await self.ablage.einstellungen.regelwerk()
        einst = await self.ablage.einstellungen.betrieb()
        self.verbund.betriebsmodus, self.verbund.hintergrund_erlaubt = einst.modus, einst.hintergrund_an
        self.messwerk = await self.ablage.messungen.laden()
        abgebrochen = await self.ablage.auftraege.offene_als_abgebrochen(jetzt)
        if abgebrochen:
            self.melden(f"{abgebrochen} offene Aufträge aus der Zeit vor dem Neustart als abgebrochen vermerkt")
        for k in await self.ablage.knoten.alle():
            self.knoten_setzen(k)
        await self._schlaf_wiederherstellen()
        for d in await self.ablage.dienste.alle():
            self.dienst_setzen(d)
        for a in await self.ablage.anwendungen.alle():
            self.anwendung_setzen(a)
        self.aliasse = {a.alias: a.familie for a in await self.ablage.aliasse.alle()}
        self.steckbriefe_hand = {e.familie: e for e in await self.ablage.steckbriefe.alle()}
        self.verbund.ruhezeiten = await self.ablage.ruhezeiten.alle()
        for p in await self.ablage.proben.alle():
            self.proben.setdefault(p.familie, {})[p.faehigkeit] = p
        self.bildsteckbriefe = await self.ablage.bildsteckbriefe.alle()
        await self.abgleichen()
        await self._messwerte_holen()
        if mit_schleife:
            self._schleife = asyncio.create_task(self._takt_schleife(), name="leitstelle-takt")

    async def beenden(self) -> None:
        if self._schleife:
            self._schleife.cancel()
            try:
                await self._schleife
            except asyncio.CancelledError:
                pass
        for lauf in self.laeufe.values():
            lauf.beenden_mit("wartung", "Die Leitstelle wird beendet.")
        for t in list(self.ladeaufgaben.values()) + list(self._hintergrund):
            t.cancel()
        await asyncio.gather(*self._hintergrund, *self.ladeaufgaben.values(), return_exceptions=True)
        await self.schreibfolge.leeren()
        await self.ablage.messungen.speichern(self.messwerk)
        for a in self.adapter.values():
            await a.schliessen()

    def _nebenbei(self, coro: Coroutine[Any, Any, Any]) -> asyncio.Task:
        """Was den Ablauf nicht aufhalten soll (schließen, abgleichen, entladen); Fehler landen im Protokoll. Schreiben in
        die Ablage geht über die Schreibfolge, damit nichts Älteres etwas Neueres überholt."""
        t = asyncio.create_task(coro)
        self._hintergrund.add(t)

        def fertig(x: asyncio.Task) -> None:
            self._hintergrund.discard(x)
            if not x.cancelled() and x.exception():
                log.error("Hintergrundaufgabe gescheitert: %r", x.exception())

        t.add_done_callback(fertig)
        return t

    def geaendert(self) -> None:
        self.aenderung += 1

    # ── Verzeichnis in den Verbund übernehmen ────────────────────────────
    def knoten_setzen(self, k: KnotenEintrag) -> None:
        self.knoten[k.kennung] = k
        alt = self.verbund.knoten.get(k.kennung)
        fenster = (k.hintergrund_von, k.hintergrund_bis) if k.hintergrund_von is not None and k.hintergrund_bis is not None else None
        laufend = {f: getattr(alt, f) for f in ("erreichbar", "schlaeft_seit_s", "last", "laeufer_umgehungen", "hintergrund_stufe",
                                                 "hintergrund_grund", "hintergrund_seit_s", "hintergrund_lage_grund", "vorrang_zuletzt_s", "andere_arbeit_ende_s",
                                                 "akku_prozent", "akku_gemessen", "akku_gesperrt",
                                                 "grafik_grenze_gemessen_gb", "grafik_gemeinsam", "messung", "entladungen")} if alt else {}
        # gemessen bleibt gemessen, bis die nächste ruhige Messung es neu bestimmt; sonst der Eintrag
        system = alt.system_gb if alt is not None and alt.messung is not None else k.system_gb
        self.verbund.knoten[k.kennung] = Knoten(kennung=k.kennung, name=k.name, zone=k.zone, speicher_gb=k.speicher_gb, system_gb=system,
                                                 hintergrund_fenster=fenster, budget_fest_gb=k.budget_fest_gb, bevorzugt_fuer=set(k.bevorzugt_fuer),
                                                 maschinenraum=k.agent_fingerabdruck is not None, **laufend)
        v = self.agenten.verbindung(k.kennung)
        if v and v.messwerte:
            self.messwerte_uebernehmen(v)
        self.geaendert()

    def knoten_entfernen(self, kennung: str) -> None:
        self.knoten.pop(kennung, None)
        self.verbund.knoten.pop(kennung, None)
        self.geaendert()

    def dienst_setzen(self, d: DienstEintrag) -> None:
        alt_adapter = self.adapter.pop(d.kennung, None)
        if alt_adapter:
            self._nebenbei(alt_adapter.schliessen())
        self.dienste[d.kennung] = d
        zugang = self.tresor.entschluesseln(d.zugang_geheim) if d.zugang_geheim else None
        self.adapter[d.kennung] = self.fabrik(d.art, d.adresse, zugang, lambda name, k=d.kennung: self.verbund.anfrage_gesendet(
            k, self.uhr.jetzt(), self.familie_am_dienst(k, name)))
        self.pruefstand.pop(d.kennung, None)            # geändert: sofort neu prüfen
        alt = self.verbund.dienste.get(d.kennung)
        self.verbund.dienste[d.kennung] = Dienst(kennung=d.kennung, name=d.name, knoten=d.knoten, art=d.art.value,
                                                  faehigkeiten=alt.faehigkeiten if alt else set(), zustand=alt.zustand if alt else Dienstzustand.NICHT_ERREICHBAR,
                                                  installiert=False, extern=d.extern, plaetze=d.plaetze, anfragen_je_minute=d.anfragen_je_minute,
                                                  token_ein_je_minute=d.token_ein_je_minute, token_aus_je_minute=d.token_aus_je_minute,
                                                  gesendet=alt.gesendet if alt else [], token=alt.token if alt else [],
                                                  gesperrt_bis_s=alt.gesperrt_bis_s if alt else None,
                                                  einbettung_instanzen=d.einbettung_instanzen, einbettung_spielraum_gb=d.einbettung_spielraum_gb)
        self.geaendert()

    def dienst_entfernen(self, kennung: str) -> None:
        a = self.adapter.pop(kennung, None)
        if a:
            self._nebenbei(a.schliessen())
        self.dienste.pop(kennung, None)
        self.verbund.dienste.pop(kennung, None)
        for mk in [m.kennung for m in self.verbund.modelle.values() if m.dienst == kennung]:
            self.verbund.modelle.pop(mk, None)
            self.orte.pop(mk, None)
            self.auskunft.pop(mk, None)
        self.geaendert()

    def anwendung_setzen(self, a: AnwendungEintrag) -> None:
        self.anwendungen[a.kennung] = a
        self.verbund.anwendungen[a.kennung] = Anwendung(kennung=a.kennung, name=a.name, prioritaet=a.prioritaet, faehigkeiten=set(a.faehigkeiten),
                                                         zonen=set(a.zonen), extern_erlaubt=a.extern_erlaubt, gleichzeitig=a.gleichzeitig,
                                                         docker_projekte=list(a.docker_projekte))
        self.geaendert()

    def anwendung_entfernen(self, kennung: str) -> None:
        self.anwendungen.pop(kennung, None)
        self.verbund.anwendungen.pop(kennung, None)
        self.geaendert()

    def anwendung_zum_schluessel(self, schluessel: str) -> AnwendungEintrag | None:
        fp = fingerabdruck(schluessel)
        return next((a for a in self.anwendungen.values() if a.schluessel_fingerabdruck == fp), None)

    # ── Knoten-Agenten ───────────────────────────────────────────────────
    def knoten_zum_agentschluessel(self, schluessel: str) -> KnotenEintrag | None:
        fp = fingerabdruck(schluessel)
        return next((k for k in self.knoten.values() if k.agent_fingerabdruck == fp), None)

    def agentdienst(self, knoten: str) -> str | None:
        """Kennung des Dienstes, unter dem die Prozessdienste dieses Knotens erscheinen."""
        return next((d.kennung for d in self.dienste.values() if d.art == Adapterart.AGENT and d.knoten == knoten), None)

    def agent_angemeldet(self, v: AgentVerbindung) -> None:
        """Die Anmeldung des Maschinenraums hebt einen Schlaf auf: der Rechner ist wach. Auch ohne vermerkten Schlaf
        (der Rechner verschwand ohne Meldung, HELF-183) ist er jetzt da: Dienste, die nicht antworteten, werden sofort
        geprüft statt erst nach den wachsenden Abständen eines Ausfalls."""
        k = self.knoten[v.knoten]
        self.melden(f"Maschinenraum auf {k.name} verbunden ({v.anmeldung.betriebssystem}, Fassung {v.anmeldung.agent_version})")
        self.bus.senden(umschlag("knoten.angemeldet", {"knoten": k.kennung, "name": k.name, **v.anmeldung.model_dump(mode="json")}))
        kn = self.verbund.knoten.get(v.knoten)
        if kn is not None:
            self._grafik_uebernehmen(kn, v)
        if kn is not None and kn.schlaeft_seit_s is not None:
            self._wecken(kn, f"{kn.name} ist aufgewacht nach {_schlafdauer(self.uhr.jetzt() - kn.schlaeft_seit_s)}")
        elif kn is not None:
            self._wieder_da(kn)
        self.geaendert()

    def _grafik_uebernehmen(self, k: Knoten, v: AgentVerbindung) -> None:
        """Grafikgrenze aus der Anmeldung (LS-38). Ohne gemessene Grenze teilt ein Mac mit Apple-Chip Speicher und Grafik
        trotzdem (älterer Maschinenraum: dann gilt der vorsichtige Anteil), andere Rechner nicht."""
        a = v.anmeldung
        if a.grafik_arbeitsmenge_gb is not None:
            k.grafik_grenze_gemessen_gb, k.grafik_gemeinsam = round(a.grafik_arbeitsmenge_gb, 2), True
        else:
            k.grafik_gemeinsam = a.betriebssystem.startswith(("Darwin", "macOS")) and a.architektur == "arm64"
        b = speicherlage.budget(k, self.verbund.regelwerk)
        self.melden(f"Budget auf {k.name}: {komma(b.gb)} GB ({b.text})")

    def _wieder_da(self, k: Knoten) -> None:
        """Der Rechner meldet sich wieder an, ohne dass ein Schlaf vermerkt war: die Prüfabstände seiner Dienste, die
        nicht antworteten, gelten nicht mehr; sie werden sofort gefragt. Bereite Dienste bleiben unberührt."""
        stumm = [d for d in self.verbund.dienste_auf(k.kennung) if d.zustand in (Dienstzustand.AUSFALL, Dienstzustand.NICHT_ERREICHBAR)]
        if not stumm:
            return
        for d in stumm:
            self.pruefstand.pop(d.kennung, None)
        self.melden(f"{k.name} ist wieder da; {', '.join(d.name for d in stumm)} werden sofort geprüft")
        self._nebenbei(self._knoten_pruefen(k.kennung))

    def agent_getrennt(self, knoten: str) -> None:
        """Ohne Agent gelten wieder die eingetragenen Werte des Rechners."""
        e = self.knoten.get(knoten)
        k = self.verbund.knoten.get(knoten)
        if e is None or k is None:
            return
        k.system_gb, k.speicher_gb = e.system_gb, e.speicher_gb
        if k.schlaeft:
            self.melden(f"Maschinenraum auf {e.name} getrennt: der Rechner schläft")
        else:
            self.melden(f"Maschinenraum auf {e.name} getrennt; es gelten wieder die eingetragenen Speicherwerte")
        self.bus.senden(umschlag("knoten.getrennt", {"knoten": knoten, "name": e.name}))
        self.umgehungsbuch.vergessen(knoten)
        k.last, k.laeufer_umgehungen = None, []          # ohne Maschinenraum keine Aussage; die Regel gibt einen gebremsten Hintergrund frei
        k.messung = None                                 # die echte Sicht fehlt; es gilt das Budget (die Grafikgrenze bleibt, sie gehört zum Gerät)
        speicherlage.entladungen_aufraeumen(k)
        self.ohne_auftrag_gemeldet.pop(knoten, None)
        dienst = self.agentdienst(knoten)
        if dienst:
            self._nebenbei(self._abgleich(dienst))   # seine Dienste sofort als nicht erreichbar zeigen (schläft er: als schlafend)
        self.geaendert()

    # ── Zugriffe am Leitstand vorbei ─────────────────────────────────────
    def laeufer_direkt(self, knoten: str) -> bool:
        """Spricht die Leitstelle einen Modell-Läufer dieses Rechners an (immer direkt unter seiner Adresse)? Dann ist eine
        Verbindung von ihrem Rechner zum Läufer vermutlich sie selbst."""
        return any(d.art == Adapterart.OPENAI_KOMPATIBEL and d.knoten == knoten for d in self.dienste.values())

    def agent_fremde(self, v: AgentVerbindung, fremde: Fremdzugriffe) -> None:
        """`knoten.fremde` im Takt der Messung: übernehmen; neue und verschwundene Umgehungen je einmal melden."""
        if fremde != v.fremde:
            v.fremde = fremde
            self.geaendert()
        if not fremde.beobachtet:
            return                                   # ohne Beobachtung sagt die Liste nichts, auch nicht, dass etwas weg ist
        name = self.knoten[v.knoten].name if v.knoten in self.knoten else v.knoten
        direkt = self.laeufer_direkt(v.knoten)
        neu, weg = self.umgehungsbuch.abgleichen(v.knoten, umgehungen(fremde, direkt), self.uhr.jetzt())
        for z in neu:
            self.melden(f"Am Leitstand vorbei auf {name}: {beschreibung(z, deuten(z, direkt))}")
        for z in weg:
            self.melden(f"Am Leitstand vorbei auf {name}: {kurz(z)} nicht mehr gesehen")
        if (k := self.verbund.knoten.get(v.knoten)) is not None:
            k.laeufer_umgehungen = [kurz(z) for z in self.umgehungsbuch.am_laeufer(v.knoten)]

    # ── Last des Läufers und des Rechners (ZUSAMMENSPIEL Z6) ─────────────
    def agent_last(self, v: AgentVerbindung, last: KnotenLast) -> None:
        """`knoten.last` im Takt der Beobachtung: in den Verbund (je Arbeiter die Reihe über der Schwelle, Fremdlast und
        Docker-Last im Fenster der Frist, Apps des Stellwerks und Docker-Rechner zur Anzeige); neue und vergangene Befunde
        "rechnet ohne Auftrag" je einmal in den Verlauf."""
        k = self.verbund.knoten.get(v.knoten)
        if k is None:
            return
        self._zeit_setzen()
        prozesse = [Prozesslast(pid=p.pid, name=p.name, rolle=p.rolle, modelldatei=p.modelldatei, gb=p.gb, cpu_prozent=p.cpu_prozent)
                    for p in last.laeufer]
        apps = None if last.apps is None else Appslast(gemessen=last.apps.gemessen, meldung=last.apps.meldung,
                                                       teile=[Appteillast(**t.model_dump()) for t in last.apps.teile])
        docker = None if last.docker is None else Dockerlast(gemessen=last.docker.gemessen, kerne=last.docker.kerne, speicher_gb=last.docker.speicher_gb,
                                                             container=[Containerlast(**c.model_dump()) for c in last.docker.container])
        last_uebernehmen(self.verbund, v.knoten, last.gemessen, last.kerne, prozesse, last.fremd_prozent, apps=apps, docker=docker)
        if last.gemessen:
            self._befunde_abgleichen(k)
        self.geaendert()

    def _befunde_abgleichen(self, k: Knoten) -> None:
        jetzt = {p.pid: p for p in ohne_auftrag(self.verbund, k)}
        vorher = self.ohne_auftrag_gemeldet.get(k.kennung, {})
        for pid, p in jetzt.items():
            if pid not in vorher:
                self.melden(befund(self.verbund, k, p))
        da = {p.pid for p in k.last.prozesse} if k.last else set()
        for pid, p in vorher.items():
            if pid not in jetzt:
                self.melden(f"Läufer auf {k.name}: {p.name} (Prozess {pid}) {'rechnet nicht mehr ohne Auftrag' if pid in da else 'ist beendet'}")
        self.ohne_auftrag_gemeldet[k.kennung] = jetzt

    def laeufer_prozess_beenden(self, knoten: str, pid: int) -> None:
        """Vollzug der Regel "Läufer arbeitet ohne Auftrag": den Maschinenraum des Rechners den Arbeiter beenden lassen.
        Bis zur nächsten Meldung gilt er als "wird beendet" und löst nicht erneut aus."""
        if self._beenden_vermerken(knoten, pid) is not None:
            self._nebenbei(self._laeufer_beenden_lassen(knoten, pid))

    def _beenden_vermerken(self, knoten: str, pid: int) -> Prozesslast | None:
        k = self.verbund.knoten.get(knoten)
        p = next((x for x in (k.last.prozesse if k and k.last else []) if x.pid == pid), None)
        if p is not None:
            p.beenden_s = self.uhr.jetzt()
            self.geaendert()
        return p

    async def _laeufer_beenden_lassen(self, knoten: str, pid: int) -> BefehlErgebnis:
        """Der Befehl an den Maschinenraum; er prüft selbst noch einmal, dass es ein Arbeiter ist. Ein Fehlschlag hebt den
        Vermerk auf (die Regel darf es nach ihrem Schleifenschutz erneut versuchen)."""
        name = self.verbund.knoten[knoten].name if knoten in self.verbund.knoten else knoten
        befehl = Befehl(befehl=Befehlsart.LAEUFER_PROZESS_BEENDEN, ziel=str(pid))
        try:
            e = await asyncio.wait_for(self.agenten.befehl(knoten, befehl), self.konfig.laeufer_befehl_s)
        except AgentGetrennt:
            e = BefehlErgebnis(befehl=befehl.befehl, ziel=befehl.ziel, erfolg=False, meldung="kein Maschinenraum verbunden")
        except TimeoutError:
            e = BefehlErgebnis(befehl=befehl.befehl, ziel=befehl.ziel, erfolg=False,
                               meldung=f"keine Antwort des Maschinenraums in {self.konfig.laeufer_befehl_s:.0f} s")
        if e.erfolg:
            self.melden(f"Läufer auf {name}: {e.meldung}")
        else:
            k = self.verbund.knoten.get(knoten)
            for p in k.last.prozesse if k and k.last else []:
                if p.pid == pid:
                    p.beenden_s = None
            self.melden(f"Läufer auf {name}: Prozess {pid} nicht beendet: {e.meldung}")
        self.geaendert()
        return e

    async def laeufer_prozess_beenden_von_hand(self, knoten: str, pid: int, wer: str) -> BefehlErgebnis:
        """Rückfall per Hand (Knopf "Prozess beenden"), mit derselben Prüfung wie die Regel: ein Arbeiter des Läufers, der
        laut Messung seit der Frist ohne Auftrag rechnet; der Maschinenraum prüft danach selbst noch einmal."""
        k = self.verbund.knoten.get(knoten)
        if k is None:
            raise Ablehnung("unbekannt", "Diesen Rechner gibt es nicht.")
        self._zeit_setzen()
        p = next((x for x in (k.last.prozesse if k.last else []) if x.pid == pid), None)
        if p is None or p.rolle != Laeuferrolle.ARBEITER:
            raise Ablehnung("nicht_anhaltbar", f"Prozess {pid} ist laut der letzten Messung kein Arbeiter des Läufers auf {k.name}.")
        if p.beenden_s is not None:
            raise Ablehnung("nicht_anhaltbar", f"{p.name} (Prozess {pid}) wird schon beendet.")
        if not arbeitet_ohne_auftrag(self.verbund, knoten, p):
            arbeit = laeuferarbeit(self.verbund, knoten)
            warum = (f"auf dem Läufer arbeitet die Leitstelle gerade ({arbeit.auftraege} Aufträge)" if arbeit.auftraege or arbeit.laedt
                     else "er rechnet nicht seit der Frist über der Schwelle ohne Auftrag")
            raise Ablehnung("nicht_anhaltbar", f"{p.name} (Prozess {pid}) wird nicht beendet: {warum}.")
        self._beenden_vermerken(knoten, pid)
        e = await self._laeufer_beenden_lassen(knoten, pid)
        await self.ablage.pruefung.anhaengen(PruefEintrag(zeit_s=self.uhr.jetzt(), wer=wer, was="Prozess des Läufers von Hand beendet" if e.erfolg
                                                          else "Beenden eines Prozesses des Läufers gescheitert",
                                                          gegenstand=f"{k.name}: {p.name} (Prozess {pid}, {datei(p.modelldatei)})"))
        if not e.erfolg:
            raise Ablehnung("dienst_fehler", e.meldung)
        return e

    # ── Schlaf der Rechner ───────────────────────────────────────────────
    def agent_schlaeft(self, v: AgentVerbindung, meldung: KnotenSchlaeft) -> None:
        """Der Rechner schläft gleich ein (`knoten.schlaeft`): kein Ausfall, sondern Warten, bis er wach ist. Laufende
        Aufträge auf ihm enden mit `rechner_schlaeft` (auch ohne Automatik, sie hingen sonst), zugeteilte und wartende
        entscheidet der Zuteiler neu; seine Dienste werden bis zum Aufwachen nicht geprüft und zählen keine Fehlschläge."""
        k = self.verbund.knoten.get(v.knoten)
        if k is None:
            return
        self._zeit_setzen()
        if k.schlaeft_seit_s is None:
            k.schlaeft_seit_s = self.verbund.zeit_s
        k.erreichbar = False
        for d in self.verbund.dienste_auf(k.kennung):
            d.zustand = Dienstzustand.SCHLAEFT
            self.pruefstand.pop(d.kennung, None)
        self.schreibfolge.einreihen(self.ablage.einstellungen.schlaf_speichern(self._schlafstand()))
        self._laufende_beenden(k.kennung, "rechner_schlaeft", schlaf_satz([k.name]), Zusatz(rechner=[k.name]))
        self.wartende_neu_einreihen(k.kennung)
        self.melden(f"{k.name} schläft ({WORT[meldung.grund.value]}); Aufträge warten in den Apps, bis er wach ist")
        self.bus.senden(umschlag("knoten.schlaeft", {"knoten": k.kennung, "name": k.name, "grund": meldung.grund.value}))
        self.anstossen()

    async def schlaf_beenden(self, knoten: str, wer: str) -> None:
        """"Nicht mehr warten": der Rechner gilt wieder als wach, aber nicht erreichbar, bis seine Dienste antworten.
        Für einen Rechner, der aufgewacht ist, ohne dass sich sein Maschinenraum meldet (oder der nie aufwacht)."""
        k = self.verbund.knoten.get(knoten)
        if k is None:
            raise Ablehnung("unbekannt", "Diesen Rechner gibt es nicht.")
        if k.schlaeft_seit_s is None:
            raise Ablehnung("unbekannt", f"{k.name} schläft nicht.")
        self._wecken(k, f"{k.name}: Schlafzustand von Hand beendet; seine Dienste werden wieder geprüft")
        await self.ablage.pruefung.anhaengen(PruefEintrag(zeit_s=self.uhr.jetzt(), wer=wer, was="Schlafzustand von Hand beendet", gegenstand=k.name))

    def _wecken(self, k: Knoten, text: str) -> None:
        """Ende des Schlafs: die Dienste des Rechners gelten als ungeprüft und werden sofort gefragt (nicht erst nach den
        wachsenden Abständen eines Ausfalls)."""
        k.schlaeft_seit_s = None
        for d in self.verbund.dienste_auf(k.kennung):
            d.zustand = Dienstzustand.NICHT_ERREICHBAR
            self.pruefstand.pop(d.kennung, None)
        self.schreibfolge.einreihen(self.ablage.einstellungen.schlaf_speichern(self._schlafstand()))
        self.melden(text)
        self.bus.senden(umschlag("knoten.aufgewacht", {"knoten": k.kennung, "name": k.name}))
        self._nebenbei(self._knoten_pruefen(k.kennung))
        self.geaendert()

    async def _knoten_pruefen(self, knoten: str) -> None:
        """Alle abgefragten Dienste eines Rechners sofort prüfen; der Maschinenraum meldet seine selbst."""
        await asyncio.gather(*(self._abgleich(d.kennung) for d in self.verbund.dienste_auf(knoten)
                               if d.kennung in self.adapter and not self.adapter[d.kennung].meldet_sich_selbst))
        self._erreichbarkeit_setzen()
        self.anstossen()

    def _schlafstand(self) -> Schlafstand:
        return Schlafstand(seit_s={k.kennung: k.schlaeft_seit_s for k in self.verbund.knoten.values() if k.schlaeft_seit_s is not None})

    async def _schlaf_wiederherstellen(self) -> None:
        """Nach dem Neustart der Leitstelle: wer schlief, schläft weiter, bis sich sein Maschinenraum meldet."""
        for kennung, seit in (await self.ablage.einstellungen.schlaf()).seit_s.items():
            k = self.verbund.knoten.get(kennung)
            if k is not None:
                k.schlaeft_seit_s, k.erreichbar = seit, False
                self.melden(f"{k.name} schläft noch (seit dem Neustart der Leitstelle vermerkt)")

    def messwerte_uebernehmen(self, v: AgentVerbindung) -> None:
        """Gemessener Speicher ersetzt die Schätzung: was die bekannten Modelle nicht wirklich belegen, belegt das System.
        Verplant wird für die Modelle trotzdem ihr Bedarf; so bleibt Platz für Dienste, die noch wachsen. Das System
        bestimmt nur eine ruhige Messung (nichts lädt oder wird entladen, LS-38); die echte Sicht nimmt jede Messung."""
        k = self.verbund.knoten.get(v.knoten)
        if k is None or v.messwerte is None:
            return
        self._zeit_setzen()
        mw = v.messwerte
        k.speicher_gb = round(mw.speicher_gesamt_gb, 2)
        k.messung = Speichermessung(zeit_s=v.messzeit_s if v.messzeit_s is not None else self.uhr.jetzt(), gesamt_gb=mw.speicher_gesamt_gb,
                                    belegt_gb=mw.speicher_belegt_gb, grafik_belegt_gb=mw.grafik_belegt_gb, druck=mw.speicherdruck)
        if speicherlage.ruhig(self.verbund, v.knoten, k.messung):
            k.system_gb = speicherlage.system_gb(self.verbund, v.knoten, k.messung)
        speicherlage.entladungen_aufraeumen(k)
        if (neu := self.messung_neu.get(v.knoten)) is not None:
            neu.set()
        akku = v.messwerte.akku
        if (gesperrt := self.verbund.akku_melden(v.knoten, akku.prozent if akku else None)) is not None:
            self._akku_melden(v.knoten, gesperrt)
            self.anstossen()
        self._notbremse(k)
        self.geaendert()

    def _notbremse(self, k: Knoten) -> None:
        """Der Speicher eines Rechners läuft voll: sofort ein Modell entladen, bevor der Rechner abstürzt (HELF-724). Eines nach
        dem anderen: das nächste erst, wenn eine Messung nach dem Entladen immer noch den Notfall zeigt. Hängt nicht an Regeln,
        Automatik oder Hauptregler."""
        grund = speicherlage.notfall(self.verbund, k)
        if grund is None:
            self._notbremse_ohne_wahl.discard(k.kennung)
            return
        if k.entladungen or k.kennung in self._notbremse_laeuft:
            return
        m = speicherlage.notbremse_wahl(self.verbund, k.kennung, lambda d: self.steuerbar.get(d, False))
        if m is None:
            if k.kennung not in self._notbremse_ohne_wahl:
                self._notbremse_ohne_wahl.add(k.kennung)
                self.melden(f"Notbremse auf {k.name}: {grund}, aber dort ist kein Modell, das die Leitstelle entladen darf")
            return
        self._notbremse_ohne_wahl.discard(k.kennung)
        rechnet = m.zustand == Modellzustand.RECHNET or bool(self.verbund.belegung(m.kennung))
        self.melden(f"Notbremse auf {k.name}: {grund}; {m.name} ({komma(m.belegt_gb)} GB) wird entladen" + (", sein Auftrag bricht ab" if rechnet else ""))
        log.warning("Notbremse auf %s: %s; %s wird entladen", k.name, grund, m.name)
        if not rechnet:
            self.modell_entladen(m.kennung)
            return
        self._notbremse_laeuft.add(k.kennung)
        self._nebenbei(self._notbremse_rechnend(k.kennung, m.kennung, f"{k.name}: {grund}. Damit der Rechner nicht abstürzt, entlädt die Leitstelle {m.name}."))

    async def _notbremse_rechnend(self, knoten: str, modell: str, begruendung: str) -> None:
        """Aufträge des Modells beenden (zugeteilte warten neu), dann entladen."""
        try:
            for a in self.verbund.belegung(modell):
                if a.zustand == Auftragszustand.LAEUFT and a.kennung in self.laeufe:
                    self.laeufe[a.kennung].beenden_mit("speicher", begruendung)
                elif a.zustand == Auftragszustand.ZUGETEILT:
                    a.zustand = Auftragszustand.EINGEREIHT
                    a.dienst = a.modell = a.knoten = None
            async with asyncio.timeout(NOTBREMSE_ABBRUCH_S):
                while modell in self.verbund.modelle and self.verbund.belegung(modell):
                    await asyncio.sleep(0.05)
            if (m := self.verbund.modelle.get(modell)) is not None and m.im_speicher:
                if m.zustand == Modellzustand.RECHNET:
                    m.zustand = Modellzustand.GELADEN         # kein Auftrag hält es mehr
                self.modell_entladen(modell)
        except TimeoutError:
            self.melden(f"Notbremse: {self.verbund.modelle[modell].name} rechnet trotz Abbruch weiter; die nächste Messung entscheidet neu")
        finally:
            self._notbremse_laeuft.discard(knoten)
            self.geaendert()

    async def agent_dienste(self, v: AgentVerbindung) -> None:
        """Neue Dienstliste des Agenten: beim ersten Mal den Dienst `agent` anlegen, dann sofort abgleichen."""
        dienst = self.agentdienst(v.knoten)
        if dienst is None and v.dienste.dienste:
            k = self.knoten[v.knoten]
            e = DienstEintrag(kennung=uuid4().hex, name=f"Dienste auf {k.name}", art=Adapterart.AGENT, adresse=agent_adresse(v.knoten),
                              knoten=v.knoten, plaetze=1)
            await self.ablage.dienste.speichern(e)
            self.dienst_setzen(e)
            self.melden(f"{e.name} eingerichtet: {len(v.dienste.dienste)} Dienste im Maschinenraum")
            dienst = e.kennung
        if dienst:
            await self._abgleich(dienst)
            self.geaendert()

    # ── Abgleich mit den Diensten ────────────────────────────────────────
    async def abgleichen(self) -> None:
        """Fragt jeden fälligen Dienst nach Zustand und Modellen (Dienste, die sich selbst melden, jedes Mal)."""
        jetzt = self.uhr.jetzt()
        faellig = [k for k, a in self.adapter.items() if a.meldet_sich_selbst or jetzt >= self.pruefstand.get(k, Pruefstand()).naechste_s]
        await asyncio.gather(*(self._abgleich(k) for k in faellig))
        self._erreichbarkeit_setzen()
        self._letzter_abgleich = self.uhr.jetzt()
        self.geaendert()

    def _erreichbarkeit_setzen(self) -> None:
        """Ein Rechner ist erreichbar, wenn einer seiner Dienste antwortet; ein schlafender bleibt es nicht, bis er wach ist."""
        for k in self.verbund.knoten.values():
            if k.schlaeft:
                continue
            dienste = self.verbund.dienste_auf(k.kennung)
            erreichbar = any(d.zustand not in (Dienstzustand.NICHT_ERREICHBAR, Dienstzustand.AUSFALL) for d in dienste) if dienste else True
            if erreichbar != k.erreichbar:
                k.erreichbar = erreichbar
                self.melden(f"{k.name} ist {'wieder erreichbar' if erreichbar else 'nicht erreichbar'}")

    async def _abgleich(self, dienst: str) -> None:
        adapter = self.adapter.get(dienst)
        if adapter is None:
            return
        if self.verbund.auf_schlafendem(dienst):
            self.verbund.dienste[dienst].zustand = Dienstzustand.SCHLAEFT   # nicht fragen: kein Fehlschlag, kein Ausfall
            return
        bericht = await adapter.zustand()
        d = self.verbund.dienste.get(dienst)
        if d is None or self.verbund.auf_schlafendem(dienst):   # während der Abfrage entfernt oder eingeschlafen
            return
        neu = Dienstzustand.BEREIT if bericht.erreichbar else self._fehlschlag_vermerken(dienst) if not adapter.meldet_sich_selbst else Dienstzustand.NICHT_ERREICHBAR
        if bericht.erreichbar and not adapter.meldet_sich_selbst:
            self._gesund_vermerken(dienst)
        if neu != d.zustand:
            p = self.pruefstand.get(dienst)
            naechste = f"; nächste Prüfung in {komma(p.naechste_s - self.uhr.jetzt())} s" if p and p.fehlschlaege else ""
            self.melden(f"{d.name}: {WORT[neu.value]}{', ' + bericht.meldung if bericht.meldung and not bericht.erreichbar else ''}{naechste}")
        d.zustand = neu
        self.steuerbar[dienst] = bericht.steuerbar
        self.dienst_meldung[dienst] = bericht.meldung
        if not bericht.erreichbar:
            return
        jetzt = self.uhr.jetzt()
        gesehen: set[str] = set()
        for mb in bericht.modelle:
            kennung = self._kennung_fuer(dienst, mb)
            if kennung not in self.verbund.modelle and self._startet_noch(dienst, mb):
                continue                     # gehört zu einer weiteren Instanz, deren Laden gerade zurückkommt
            gesehen.add(kennung)
            self._modell_abgleichen(kennung, d, mb, bericht.steuerbar, jetzt)
        for m in [m for m in self.verbund.modelle.values() if m.dienst == dienst and m.kennung not in gesehen]:
            if not self.verbund.belegung(m.kennung) and m.kennung not in self.ladeaufgaben:   # eine startende Instanz meldet sich gleich
                if m.zustand == Modellzustand.GELADEN:   # die Leitstelle setzt beim eigenen Entladen vorher frei
                    self._fremd_bewegt(m.kennung, Richtung.ENTLADEN, jetzt)
                self.verbund.modelle.pop(m.kennung, None)
                self.orte.pop(m.kennung, None)
                self.auskunft.pop(m.kennung, None)
        d.faehigkeiten = set().union(*(m.faehigkeiten for m in self.verbund.modelle_von(dienst))) if self.verbund.modelle_von(dienst) else set()
        self._zuletzt_gesehen_s[dienst] = jetzt

    def _kennung_fuer(self, dienst: str, mb: ModellBericht) -> str:
        """Eine weitere Instanz, die die Leitstelle gestartet hat, behält ihre Kennung: geplant wurde sie unter
        `<familie>.<stufe>`, ihre Kennung beim Dienst vergibt der Dienst erst beim Laden (Modell-Läufer: `<schlüssel>:<n>`)."""
        if mb.familie and mb.instanzen:
            for kennung, ort in self.orte.items():
                m = self.verbund.modelle.get(kennung)
                if m is not None and m.dienst == dienst and m.zusatz and ort.instanzen[:1] == mb.instanzen[:1]:
                    return kennung
        return modell_kennung(dienst, mb.schluessel)

    def _startet_noch(self, dienst: str, mb: ModellBericht) -> bool:
        """Meldet der Dienst eine weitere Instanz, während die Leitstelle noch auf die Antwort ihres Ladens wartet?"""
        return mb.familie is not None and any(
            m.dienst == dienst and m.familie == mb.familie and m.zusatz and k in self.ladeaufgaben and not self.ort(k).instanzen
            for k, m in self.verbund.modelle.items())

    def abgleich_vorgabe_s(self, e: DienstEintrag) -> float | None:
        """Abstand der Zustandsabfrage eines gesunden Dienstes ohne eigenen Eintrag: extern selten (jede Abfrage zählt für
        seine Grenze), im eigenen Netz im Takt; None für Dienste, die sich selbst melden (Maschinenraum)."""
        if e.art == Adapterart.AGENT:
            return None
        return self.konfig.extern_abgleich_s if e.extern else self.konfig.dienst_takt_s

    def _gesund_vermerken(self, dienst: str) -> None:
        e = self.dienste.get(dienst)
        abstand = (e.abgleich_s or self.abgleich_vorgabe_s(e)) if e else None
        self.pruefstand[dienst] = Pruefstand(naechste_s=self.uhr.jetzt() + (abstand or self.konfig.dienst_takt_s))

    def _fehlschlag_vermerken(self, dienst: str) -> Dienstzustand:
        """Abstand verdoppelt sich je Fehlschlag (bis höchstens einen Tag); ab dem n-ten in Folge heißt es Ausfall."""
        k, jetzt = self.konfig, self.uhr.jetzt()
        alt = self.pruefstand.get(dienst, Pruefstand())
        fehlschlaege = alt.fehlschlaege + 1
        abstand = min(k.pruefung_ab_s * 2 ** (fehlschlaege - 1), k.pruefung_hoechstens_s)
        self.pruefstand[dienst] = Pruefstand(fehlschlaege=fehlschlaege, naechste_s=jetzt + abstand, seit_s=alt.seit_s or jetzt)
        return Dienstzustand.AUSFALL if fehlschlaege >= k.ausfall_ab_fehlschlag else Dienstzustand.NICHT_ERREICHBAR

    async def dienst_pruefen(self, dienst: str, wer: str) -> Dienstzustand:
        """"Jetzt prüfen": sofort fragen, unabhängig vom Prüfplan; antwortet der Dienst, gilt wieder der normale Abstand."""
        if dienst not in self.adapter:
            raise Ablehnung("unbekannt", "Diesen Dienst gibt es nicht.")
        await self._abgleich(dienst)
        self._zeit_setzen()
        self.anstossen()
        await self.ablage.pruefung.anhaengen(PruefEintrag(zeit_s=self.uhr.jetzt(), wer=wer, was="Dienst von Hand geprüft", gegenstand=self.dienste[dienst].name))
        return self.verbund.dienste[dienst].zustand

    def verbindung_abgerissen(self, dienst: str, meldung: str) -> bool:
        """Eine Anfrage erreichte den Dienst nicht oder riss ab. Erst nach `ABRISSE_BIS_STOERUNG` in Folge gilt er als
        gestört (dann bekommt er bis zur nächsten erfolgreichen Prüfung keine Aufträge); liefert, ob es so weit ist."""
        self.abrisse[dienst] = self.abrisse.get(dienst, 0) + 1
        if self.abrisse[dienst] < ABRISSE_BIS_STOERUNG:
            return False
        self.abrisse[dienst] = 0
        self.dienst_gestoert(dienst, meldung)
        return True

    def speicherabbruch(self, modell: str | None) -> str | None:
        """Hat der Maschinenraum das Modell (seinen Dienst) wegen Speicher beendet und gesperrt? Dann der Grund. Er meldet die
        Sperre, bevor er beendet; reißt danach eine Verbindung ab, ist das kein Ausfall zum Wiederholen, sondern ein Abbruch."""
        m = self.verbund.modelle.get(modell or "")
        return m.sperre if m is not None else None

    def verbindung_gesund(self, dienst: str) -> None:
        """Der Dienst hat geantwortet: die Reihe der Abrisse ist unterbrochen."""
        self.abrisse.pop(dienst, None)

    def dienst_gestoert(self, dienst: str, meldung: str) -> None:
        """Eine Anfrage erreichte den Dienst nicht: bis zur nächsten erfolgreichen Prüfung bekommt er keine Aufträge."""
        d, a = self.verbund.dienste.get(dienst), self.adapter.get(dienst)
        if d is None or a is None or a.meldet_sich_selbst or self.verbund.auf_schlafendem(dienst):
            return
        d.zustand = self._fehlschlag_vermerken(dienst)
        self.melden(f"{d.name}: {WORT[d.zustand.value]} ({meldung[:120]}); nächste Prüfung in {komma(self.pruefstand[dienst].naechste_s - self.uhr.jetzt())} s")

    def dienst_ueberlastet(self, dienst: str, warte_s: float, status: int) -> None:
        """Der Dienst meldete Überlast (429, extern auch 5xx): gesperrt für seine Wartezeit, kein Fehlschlag."""
        d = self.verbund.dienste.get(dienst)
        if d is None:
            return
        self._zeit_setzen()
        d.gesperrt_bis_s = self.verbund.zeit_s + warte_s
        was = "zu viele Anfragen" if status == 429 else f"Überlast (Antwort {status})"
        self.melden(f"{d.name} meldet {was}; gesperrt für {komma(warte_s)} s")

    # ── Steckbrief (PROTOKOLL 4.8) ───────────────────────────────────────
    async def _messwerte_holen(self) -> None:
        self.gemessen = messwerte_aus(await self.ablage.auftraege.fertige_mit_familie())
        self._letzte_messung = self.uhr.jetzt()

    def steckbrief(self, m: Modell) -> Steckbrief:
        d = self.verbund.dienste[m.dienst]
        zone = Zone.EXTERN if d.extern else (self.verbund.knoten[d.knoten].zone if d.knoten in self.verbund.knoten else Zone.HEIM)
        gemessen = self.gemessen.get(m.familie, Messwerte()).model_copy()
        lade = self.messwerk.ladezeiten.get(f"{m.familie}@{d.knoten}") if d.knoten else None
        if lade and lade.anzahl:
            gemessen.ladezeit_s = round(lade.wert, 1)
        # Schnell und gründlich nur bei externen Anbietern: sie sagen über ihre Modelle nichts außer Namen und Kontext; im eigenen
        # Netz beschreibt der Modell-Läufer seine Modelle selbst, und ein Vergleich über beliebige Modelle eines Läufers trüge nicht
        rolle = rollen([(x, aktive_parameter(x, self.steckbriefe_hand.get(x.familie))[0]) for x in self.verbund.modelle_von(m.dienst)]).get(m.kennung) \
            if d.extern else None
        return zusammensetzen(m, self.auskunft.get(m.kennung, Selbstauskunft()), self.steckbriefe_hand.get(m.familie), self.ort(m.kennung).kontext, zone,
                              Grenzen(anfragen_je_minute=d.anfragen_je_minute, token_ein_je_minute=d.token_ein_je_minute,
                                      token_aus_je_minute=d.token_aus_je_minute),
                              gemessen, rolle, list(self.proben.get(m.familie, {}).values()), self.bildsteckbriefe.get(m.familie))

    def frei(self, dienst: str, bedarf: Bedarf | None = None) -> Frei:
        """Jetzt: wann der Dienst Anfragen mit diesem Bedarf annimmt (Grenzen je Minute, Sperre nach Überlast)."""
        self._zeit_setzen()
        return self.verbund.frei(dienst, bedarf)

    def familie_am_dienst(self, dienst: str, name: str | None) -> str | None:
        """Die Modellfamilie zu einem Namen, den eine Anfrage an diesen Dienst nennt (Schlüssel, Instanz, Name beim Anbieter)."""
        if not name:
            return None
        for kennung, m in self.verbund.modelle.items():
            ort = self.orte.get(kennung)
            if m.dienst == dienst and (name == m.familie or (ort is not None and (name == ort.schluessel or name in ort.instanzen))):
                return m.familie
        return None

    def mit_proben(self, familie: str, faehigkeiten: set[Faehigkeit]) -> set[Faehigkeit]:
        """Fähigkeiten eines Modells nach seinen Proben: belegte kommen dazu, widerlegte fallen weg (Bild beschreiben bei
        externen Anbietern nur, wenn belegt). Bild bearbeiten hat ein Bildmodell, dessen Steckbrief es nennt
        (`kann_bearbeiten`): das sagt der Dienst selbst, die Dienstdatei muss es nicht wiederholen. Bis der Steckbrief nach
        dem ersten Start bekannt ist, gilt es als möglich (wie Bildvorlagen in der Vorprüfung); dann entscheidet er."""
        proben = self.proben.get(familie, {})
        aus = (faehigkeiten | {f for f, p in proben.items() if p.belegt}) - {f for f, p in proben.items() if not p.belegt}
        s = self.bildsteckbriefe.get(familie)
        if Faehigkeit.BILD_ERZEUGEN in aus and (s is None or s.kann_bearbeiten):
            aus.add(Faehigkeit.BILD_BEARBEITEN)
        return aus

    def _bildfaehigkeit_abgleichen(self, familie: str) -> None:
        """Nach einem neuen Steckbrief: Bild bearbeiten in die Modelle der Familie und die Fähigkeiten ihrer Dienste."""
        s = self.bildsteckbriefe.get(familie)
        for m in self.verbund.modelle.values():
            if m.familie != familie:
                continue
            if Faehigkeit.BILD_ERZEUGEN in m.faehigkeiten and (s is None or s.kann_bearbeiten):
                m.faehigkeiten.add(Faehigkeit.BILD_BEARBEITEN)
            else:
                m.faehigkeiten.discard(Faehigkeit.BILD_BEARBEITEN)
            d = self.verbund.dienste[m.dienst]
            d.faehigkeiten = set().union(*(x.faehigkeiten for x in self.verbund.modelle_von(d.kennung)))

    def probe_uebernehmen(self, p: FaehigkeitsprobeEintrag) -> None:
        """Ergebnis einer Fähigkeitsprobe: sofort in die Modelle der Familie und die Fähigkeiten ihrer Dienste (nicht erst
        beim nächsten Abgleich, der bei externen Anbietern selten ist)."""
        self.proben.setdefault(p.familie, {})[p.faehigkeit] = p
        for m in self.verbund.modelle.values():
            if m.familie == p.familie:
                if p.belegt:
                    m.faehigkeiten.add(p.faehigkeit)
                else:
                    m.faehigkeiten.discard(p.faehigkeit)
                d = self.verbund.dienste[m.dienst]
                d.faehigkeiten = set().union(*(x.faehigkeiten for x in self.verbund.modelle_von(d.kennung)))
        self.geaendert()

    async def steckbrief_setzen(self, e: SteckbriefEintrag, wer: str) -> None:
        """Von Hand: ganz leer entfernt den Eintrag, dann gilt wieder nur die Auskunft des Dienstes."""
        if not any(m.familie == e.familie for m in self.verbund.modelle.values()):
            raise Ablehnung("unbekannt", "Dieses Modell gibt es im Verbund nicht.")
        if e.zweck.strip() or e.eignung or e.sprachen or e.parameter_aktiv_mrd:
            await self.ablage.steckbriefe.speichern(e)
            self.steckbriefe_hand[e.familie] = e
        else:
            await self.ablage.steckbriefe.loeschen(e.familie)
            self.steckbriefe_hand.pop(e.familie, None)
        await self.ablage.pruefung.anhaengen(PruefEintrag(zeit_s=self.uhr.jetzt(), wer=wer, was="Steckbrief von Hand geändert", gegenstand=e.familie))
        self.geaendert()

    async def ruhezeit_setzen(self, e: RuhezeitEintrag, wer: str) -> None:
        """Eigene Ruhezeit einer Modellfamilie (HELF-521); ohne Sekunden gilt wieder "Entladen nach" aus dem Regelwerk."""
        if not any(m.familie == e.familie for m in self.verbund.modelle.values()):
            raise Ablehnung("unbekannt", "Dieses Modell gibt es im Verbund nicht.")
        alt = self.verbund.ruhezeiten.get(e.familie)
        await self.ablage.ruhezeiten.setzen(e.familie, e.sekunden)
        if e.sekunden is None:
            self.verbund.ruhezeiten.pop(e.familie, None)
        else:
            self.verbund.ruhezeiten[e.familie] = e.sekunden
        wort = lambda s: "Vorgabe" if s is None else f"{s:.0f} s"
        await self.ablage.pruefung.anhaengen(PruefEintrag(zeit_s=self.uhr.jetzt(), wer=wer, was=f"Ruhezeit {wort(alt)} -> {wort(e.sekunden)}",
                                                          gegenstand=e.familie))
        self.geaendert()

    # ── Bilddienste: Ablauf und Bild-Steckbrief (PROTOKOLL 4.8, 6.1) ─────
    def bildablauf(self, familie: str) -> Bildablauf | None:
        """Wie dieser Bilddienst Bilder erzeugt: eigener Eintrag (`bildablaeufe`), sonst die Vorgabe (`bildablauf_vorgabe`)."""
        return bildablauf_waehlen(self.konfig.bildablaeufe, self.konfig.bildablauf_vorgabe, familie)

    def bildsteckbrief_veraltet(self, modell: str) -> bool:
        """Noch nie gelesen, oder der Dienst ist seit dem letzten Lesen neu gestartet (etwa mit anderer Quantisierung)."""
        m = self.verbund.modelle.get(modell)
        if m is None:
            return False
        s = self.bildsteckbriefe.get(m.familie)
        return s is None or (m.geladen_seit_s is not None and s.abgerufen_s < m.geladen_seit_s)

    async def bildsteckbrief_lesen(self, modell: str) -> Bildsteckbrief | None:
        """Den Bild-Steckbrief beim laufenden Dienst lesen; wer gleichzeitig fragt, teilt das eine Lesen. Bricht der Aufrufer ab,
        liest es trotzdem zu Ende."""
        return await asyncio.shield(self._bildsteckbrief_anstossen(modell))

    def _bildsteckbrief_anstossen(self, modell: str) -> asyncio.Task:
        familie = self.verbund.modelle[modell].familie
        t = self._bildsteckbrief_lesen.get(familie)
        if t is None or t.done():
            t = self._nebenbei(self._bildsteckbrief_holen(modell))
            self._bildsteckbrief_lesen[familie] = t
        return t

    async def _bildsteckbrief_holen(self, modell: str) -> Bildsteckbrief | None:
        """Fragt den Ablauf des Dienstes; ohne Auskunft oder bei einem Fehler bleibt der bisherige Steckbrief (die Anfrage
        rechnet dann mit ihm oder mit den Vorgabegrenzen)."""
        m = self.verbund.modelle[modell]
        bisher = self.bildsteckbriefe.get(m.familie)
        ablauf, adapter = self.bildablauf(m.familie), self.adapter.get(m.dienst)
        if ablauf is None or adapter is None:
            return bisher
        schluessel = self.ort(modell).schluessel
        try:
            s = await ablauf.steckbrief(lambda d: adapter.durchleiten(schluessel, d))
        except DienstFehler as f:
            log.warning("Steckbrief von %s nicht gelesen: %s", m.name, f.meldung)
            return bisher
        if s is None:
            return bisher
        s = s.model_copy(update={"abgerufen_s": self.uhr.jetzt()})
        self.bildsteckbriefe[m.familie] = s
        self._bildfaehigkeit_abgleichen(m.familie)
        self.schreibfolge.einreihen(self.ablage.bildsteckbriefe.speichern(m.familie, s))
        if bisher is None or bisher.model_copy(update={"abgerufen_s": 0.0}) != s.model_copy(update={"abgerufen_s": 0.0}):
            self.melden(f"Steckbrief von {m.name} gelesen: {s.kurz()}")
        self.geaendert()
        return s

    def wartehinweis(self, a: Auftrag) -> tuple[str, float | None]:
        """Was ein wartender Aufruf als Hinweis bekommt: der Grund des Zuteilers und, solange er in der Reihe steht, sein
        Platz darin (HELF-130); startet sein Dienst oder lädt sein Modell gerade, seit wann und wie lange das nach der
        Messung noch dauert (ein Bilddienst braucht bis zu Minuten)."""
        m = self.verbund.modelle.get(a.modell or "")
        d = self.verbund.dienste.get(a.dienst or "")
        if a.zustand != Auftragszustand.ZUGETEILT or m is None or d is None or m.zustand != Modellzustand.LAEDT or m.geladen_seit_s is None:
            p = platz(self.verbund, a)
            reihe = f"Platz {p[0]} von {p[1]} in der Reihe" if p else ""
            return "; ".join(t for t in (a.begruendung, reihe) if t), a.voraussichtlich_s
        if (warten := self.ladewarten.get(m.kennung)) is not None:
            return warten, None
        seit = max(0.0, self.uhr.jetzt() - m.geladen_seit_s)
        ort = self.verbund.knoten[d.knoten].name if d.knoten in self.verbund.knoten else d.name
        dauer = self.messwerk.ladezeit(m.familie, d.knoten or "", m.gb)
        text = f"{m.name} {'startet' if d.maschinenraum else 'lädt'} auf {ort} seit {seit:.0f} s"
        if dauer.gemessen:
            return text, max(1.0, dauer.sekunden - seit)
        return text + f" ({'Startdauer' if d.maschinenraum else 'Ladedauer'} noch nicht gemessen)", None

    def _modell_abgleichen(self, kennung: str, d: Dienst, mb: ModellBericht, steuerbar: bool, jetzt: float) -> None:
        m = self.verbund.modelle.get(kennung)
        familie = mb.familie or mb.schluessel
        faehigkeiten = self.mit_proben(familie, set(mb.faehigkeiten))
        if m is None:
            m = Modell(kennung=kennung, name=mb.name, dienst=d.kennung, familie=familie, faehigkeiten=faehigkeiten, gb=mb.gb,
                       parameter_mrd=mb.parameter_mrd or 0.0)
            self.verbund.modelle[kennung] = m
        else:
            m.name, m.faehigkeiten, m.gb = mb.name, faehigkeiten, mb.gb
            m.parameter_mrd = mb.parameter_mrd or 0.0
        m.aufgabe = mb.aufgabe
        m.schutz_vorgabe, m.gb_jetzt, m.plaetze, m.plaetze_je_anwendung = mb.schutz, mb.gb_jetzt, mb.plaetze, mb.plaetze_je_anwendung
        if mb.sperre != m.sperre:
            self.melden(f"{m.name} {'gesperrt: ' + mb.sperre if mb.sperre else 'wieder freigegeben (Sperre von Hand aufgehoben)'}")
            m.sperre = mb.sperre
        if mb.fehlt != m.fehlt:
            self.melden(f"{m.name}: Modell fehlt ({mb.fehlt})" if mb.fehlt else f"{m.name}: Modell wieder da")
            m.fehlt = mb.fehlt
            if not mb.fehlt:
                m.ladesperre_bis_s, m.ladesperre_grund = None, ""     # zurück heißt: sofort wieder nutzbar
        # Einbettungsmodelle eines steuerbaren Läufers: Höchstzahl der Instanzen aus dem Eintrag des Dienstes (ZUSAMMENSPIEL Z5)
        eigene = d.einbettung_instanzen if mb.einbettung and steuerbar and not d.extern else 1
        m.instanzen_hoechstens, m.zusatz = max(mb.instanzen_hoechstens, eigene), mb.familie is not None
        if mb.aktiv:
            m.letzte_nutzung_s = jetzt      # arbeitet ohne Auftrag über die Leitstelle: gilt als genutzt, weicht nicht
        ort = self.orte.setdefault(kennung, ModellOrt(schluessel=mb.schluessel))
        ort.kontext = mb.kontext
        self.auskunft[kennung] = mb.selbstauskunft
        if mb.instanzen or not steuerbar:
            ort.instanzen = list(mb.instanzen)
        if not steuerbar or d.extern:
            # Der Dienst lädt selbst; für die Leitstelle ist das Modell immer verfügbar
            if m.zustand == Modellzustand.FREI:
                m.zustand = Modellzustand.GELADEN
                m.geladen_seit_s, m.letzte_nutzung_s = None, jetzt
            return
        if mb.geladen and m.zustand == Modellzustand.FREI:
            # Wann es geladen wurde, weiß die Leitstelle nicht: keine Mindestverweildauer (die schützt nur vor eigenem
            # Hin und Her). Wann zuletzt genutzt, auch nicht: als gerade genutzt werten, dann schützt die Bedarfsfrist.
            m.zustand = Modellzustand.GELADEN
            m.geladen_seit_s, m.letzte_nutzung_s = None, jetzt
            self.melden(f"{m.name} auf {d.name} ist geladen (von außen oder beim Start der Leitstelle)")
            if d.kennung in self._zuletzt_gesehen_s:     # beim ersten Blick nach dem Start ist nichts fremd bewegt
                self._fremd_bewegt(kennung, Richtung.LADEN, jetzt)
        elif not mb.geladen and m.zustand == Modellzustand.GELADEN and kennung not in self.ladeaufgaben:
            self._fremd_bewegt(kennung, Richtung.ENTLADEN, jetzt)
            m.zustand = Modellzustand.FREI
            m.geladen_seit_s = None
            ort.instanzen = []
            self.melden(f"{m.name} auf {d.name} wurde vom Dienst selbst entladen")

    # ── Takt ─────────────────────────────────────────────────────────────
    async def _takt_schleife(self) -> None:
        while True:
            try:
                await asyncio.sleep(1.0)
                await self.takt()
            except asyncio.CancelledError:
                raise
            except Exception:                        # der Takt darf nie sterben
                log.exception("Fehler im Takt")

    async def takt(self) -> None:
        jetzt = self.uhr.jetzt()
        if jetzt - self._letzter_abgleich >= self.konfig.dienst_takt_s:
            await self.abgleichen()
        self._zeit_setzen()
        if self.verbund.prueffenster is not None and not self.verbund.pruefung_offen:
            await self._pruefung_zu("System", "Frist abgelaufen")
        if jetzt - self._letzte_umschichtung >= self.verbund.regelwerk.umschichter_takt_s:
            self._letzte_umschichtung = jetzt
            self.kern.takt(self.verbund, self.messwerk, self)
            self._nach_kern()
        else:
            self.anstossen()
        for a in self.verbund.auftraege.values():
            if a.zustand == Auftragszustand.LAEUFT and a.start_s is not None:
                a.fortschritt_s = jetzt - a.start_s
        if jetzt - self._letzte_messung >= self.konfig.steckbrief_takt_s:
            self._letzte_messung = jetzt
            self._nebenbei(self._messwerte_holen())
        self.bus.senden(umschlag("leitstelle.takt", {"zeit_s": jetzt}))

    def _zeit_setzen(self) -> None:
        self.verbund.zeit_s = self.uhr.jetzt()
        self.verbund.stunde = self.uhr.stunde()

    def anstossen(self) -> None:
        """Sofort zuteilen und freigeben, was bereit ist (nach neuem Auftrag, Ende, Laden)."""
        self._zeit_setzen()
        self.kern.zuteilen(self.verbund, self.messwerk, self)
        self._nach_kern()

    def _nach_kern(self) -> None:
        for a in list(self.verbund.auftraege.values()):
            lauf = self.laeufe.get(a.kennung)
            if a.zustand == Auftragszustand.ABGELEHNT and lauf:
                lauf.beenden_mit(a.grund or "kein_dienst", a.begruendung, self._ablehnungszusatz(a))
        self._massnahmen_uebernehmen()
        self.verbund.ereignisse.clear()
        self._starten_was_bereit()
        for a in self.verbund.auftraege.values():
            lauf = self.laeufe.get(a.kennung)
            if lauf:
                lauf.notieren(self.verbund.zeit_s, a.zustand, self._schritttext(a))
        self.geaendert()

    def _ablehnungszusatz(self, a: Auftrag) -> Zusatz | None:
        """Was die Anwendung zur Ablehnung erfährt: ohne Modell die Modelle, unter denen sie wählen kann
        (error.x-leitstelle.modelle), sonst die Namen schlafender Rechner (error.x-leitstelle.rechner)."""
        if a.grund == "modell_fehlt":
            return Zusatz(modelle=self.modelle_zur_wahl(a.anwendung, a.faehigkeit))
        knoten = a.schlafende_knoten
        return Zusatz(rechner=[self.verbund.knoten[k].name for k in knoten if k in self.verbund.knoten]) if knoten else None

    def modelle_zur_wahl(self, anwendung: str, faehigkeit: Faehigkeit) -> list[str]:
        """Die Modelle (Familien), die die Anwendung für die Fähigkeit nutzen darf (Recht und Zone), zur Wahl als `model`."""
        app = self.verbund.anwendungen.get(anwendung)
        if app is None or faehigkeit not in app.faehigkeiten:
            return []
        aus = set()
        for m in self.verbund.modelle.values():
            d = self.verbund.dienste.get(m.dienst)
            if d is None or m.zusatz or m.fehlt or faehigkeit not in m.faehigkeiten:
                continue
            zone = Zone.EXTERN if d.extern else (self.verbund.knoten[d.knoten].zone if d.knoten in self.verbund.knoten else None)
            if zone in app.zonen:
                aus.add(m.familie)
        return sorted(aus)

    def _schritttext(self, a: Auftrag) -> str:
        if a.zustand == Auftragszustand.LAEUFT:
            m = self.verbund.modelle.get(a.modell or "")
            d = self.verbund.dienste.get(a.dienst or "")
            return f"rechnet mit {m.name if m else 'dem Modell'} auf {d.name if d else 'dem Dienst'}"
        return a.begruendung

    def _massnahmen_uebernehmen(self) -> None:
        jetzt = self.verbund.zeit_s
        fenster = self.verbund.regelwerk.fenster_s
        for m in self.verbund.massnahmen:
            if m.zustand in (Massnahmenzustand.AUSGEFUEHRT, Massnahmenzustand.GEPLANT):
                pass
            elif m.zustand == Massnahmenzustand.GESPERRT:
                schluessel = (m.regel, tuple(m.auftraege), m.grund)
                if jetzt - self._gesperrt_gemeldet.get(schluessel, -1e18) < fenster:
                    continue
                self._gesperrt_gemeldet[schluessel] = jetzt
            else:
                continue
            self.massnahmen.appendleft(m)
            self.schreibfolge.einreihen(self.ablage.massnahmen.speichern(m))
            self.bus.senden(umschlag("leitstelle.massnahme", m))
        self.verbund.massnahmen.clear()
        self._gesperrt_gemeldet = {k: z for k, z in self._gesperrt_gemeldet.items() if jetzt - z < fenster}

    def _starten_was_bereit(self) -> None:
        v = self.verbund
        bereit = sorted((a for a in v.auftraege.values() if a.zustand == Auftragszustand.ZUGETEILT), key=lambda a: (-int(a.prioritaet), a.eingang_s))
        for a in bereit:
            m = v.modelle.get(a.modell or "")
            d = v.dienste.get(a.dienst or "")
            if m is None or d is None or not d.nutzbar or m.zustand not in (Modellzustand.GELADEN, Modellzustand.RECHNET):
                continue
            if m.auftraege_aktiv >= v.plaetze(m):
                continue
            a.zustand = Auftragszustand.LAEUFT
            a.start_s = v.zeit_s
            m.auftraege_aktiv += 1
            m.zustand = Modellzustand.RECHNET
            m.letzte_nutzung_s = v.zeit_s
            lauf = self.laeufe.get(a.kennung)
            if lauf:
                lauf.freigabe.set()

    # ── Aufträge ─────────────────────────────────────────────────────────
    def anlegen(self, anwendung: str, faehigkeit: Faehigkeit, festes_modell: str | None, prioritaet: Prioritaet | None, titel: str,
                arbeit: str | None = None, extern: list[str] | None = None, instanz: str | None = None,
                token: tuple[int, int] = (0, 0), alternativen: list[str] | None = None, art: Auftragsart = Auftragsart.EINZEL,
                wichtig: bool = False, rechner: list[str] | None = None, halten_s: float | None = None) -> tuple[Auftrag, Lauf]:
        """`festes_modell` und `alternativen` sind die Wahl der Anwendung (Familien, in ihrer Reihenfolge); ohne Modell lehnt
        der Zuteiler den Auftrag ab (`modell_fehlt`), die Leitstelle wählt keins. `art` (Einzel oder Masse, LS-24) und
        `wichtig` (vom Nutzer markiert, LS-23) und `rechner` (Kennungen, die sie bevorzugt, LS-28) sagt die Anwendung, ebenso
        `halten_s` (so lange soll das Modell danach geladen bleiben, HELF-265)."""
        app = self.anwendungen[anwendung]
        if self.verbund.betriebsmodus == Betriebsmodus.HALT:
            raise Ablehnung("halt", "Der Hauptregler steht auf Halt; es wird nichts gerechnet.")
        if app.gesperrt:
            raise Ablehnung("gesperrt", app.sperrgrund or "Die Anwendung ist gesperrt.")
        self._zeit_setzen()
        a = Auftrag(kennung=uuid4().hex, anwendung=anwendung, faehigkeit=faehigkeit, prioritaet=app.prioritaet if prioritaet is None else prioritaet,
                    eingang_s=self.verbund.zeit_s, festes_modell=festes_modell, alternativen=list(alternativen or []), anhaltbar=False, laufzeit_s=0.0,
                    arbeit=f"{anwendung}:{arbeit}" if arbeit else None, extern_familien=list(extern or []), feste_instanz=instanz,
                    token_ein_geschaetzt=token[0], token_aus_geschaetzt=token[1], art=art, wichtig=wichtig,
                    rechner_wunsch=[k for k in (rechner or []) if k in self.verbund.knoten], halten_s=halten_s)
        self.verbund.arbeiten_aufraeumen()
        self.verbund.arbeit_zaehlen(a, titel)
        lauf = Lauf(a.kennung, titel)
        wahl = f", Modell {festes_modell} verlangt" + (f", sonst {', '.join(a.alternativen)}" if a.alternativen else "") if festes_modell else ""
        einordnung = ((", vom Nutzer als wichtig markiert" if wichtig else "") + (", Massenaufgabe" if art == Auftragsart.MASSE else "")
                      + (f", bevorzugt {', '.join(self.verbund.knoten[k].name for k in a.rechner_wunsch)}" if a.rechner_wunsch else "")
                      + (f", hält das Modell danach {min(halten_s, self.verbund.regelwerk.halten_hoechstens_s):.0f} s" if halten_s else ""))
        lauf.notieren(a.eingang_s, Auftragszustand.EINGEREIHT, f"angenommen von {app.name}{wahl}{einordnung}")
        self.verbund.auftraege[a.kennung] = a
        self.laeufe[a.kennung] = lauf
        self.anstossen()
        self.schreibfolge.einreihen(self.ablage.auftraege.speichern(self._eintrag(a, lauf, Messung())))
        self.bus.senden(umschlag("auftrag.angenommen", {"auftrag": a.kennung, "anwendung": anwendung, "zustand": a.zustand.value,
                                                        "faehigkeit": faehigkeit.value, "titel": titel}))
        return a, lauf

    def abschliessen(self, kennung: str, zustand: Auftragszustand, messung: Messung, grund: str | None = None, begruendung: str | None = None) -> None:
        """Ende eines Auftrags: Modell freigeben, messen, speichern, weiter zuteilen."""
        a = self.verbund.auftraege.get(kennung)
        lauf = self.laeufe.pop(kennung, None)
        if a is None:
            return
        self._zeit_setzen()
        jetzt = self.verbund.zeit_s
        if a.zustand == Auftragszustand.LAEUFT and a.modell in self.verbund.modelle:
            m = self.verbund.modelle[a.modell]
            m.auftraege_aktiv = max(0, m.auftraege_aktiv - 1)
            m.letzte_nutzung_s = jetzt
            if m.auftraege_aktiv == 0 and m.zustand == Modellzustand.RECHNET:
                m.zustand = Modellzustand.GELADEN
            self.verbund.arbeit_nutzte(a)
        if zustand == Auftragszustand.FERTIG and a.start_s is not None:
            self.messwerk.merke_laufzeit(a.anwendung, a.faehigkeit.value, jetzt - a.start_s)
            self.schreibfolge.einreihen(self.ablage.messungen.speichern(self.messwerk))
        a.zustand = zustand
        a.ende_s = jetzt
        self.verbund.auftrag_beendet(a)
        a.grund = grund
        if begruendung:
            a.begruendung = begruendung
        a.teilergebnis = messung.teilergebnis_zeichen > 0 and zustand != Auftragszustand.FERTIG
        if lauf:
            dauer = f" nach {komma(jetzt - a.start_s)} s" if a.start_s is not None else ""
            lauf.notieren(jetzt, zustand, (begruendung or {Auftragszustand.FERTIG: "fertig"}.get(zustand, grund or "")) + dauer)
        self.schreibfolge.einreihen(self.ablage.auftraege.speichern(self._eintrag(a, lauf, messung)))
        art = {Auftragszustand.FERTIG: "auftrag.ergebnis", Auftragszustand.ABGEBROCHEN: "auftrag.abgebrochen"}.get(zustand, "auftrag.fehler")
        m = self.verbund.modelle.get(a.modell or "")
        self.bus.senden(umschlag(art, {"auftrag": kennung, "zustand": zustand.value, "grund": grund, "teilergebnis": a.teilergebnis,
                                       "anwendung": a.anwendung, "titel": lauf.titel if lauf else "", "faehigkeit": a.faehigkeit.value,
                                       "modell": m.name if m else None, "knoten": a.knoten, "extern": a.extern,
                                       "dauer_s": round(jetzt - a.start_s, 3) if a.start_s is not None else None}))
        del self.verbund.auftraege[kennung]
        if lauf and lauf.danach_sperren:
            self._nebenbei(self.anwendung_sperren(a.anwendung, lauf.danach_sperren, "leitstelle"))
        self.anstossen()

    def _eintrag(self, a: Auftrag, lauf: Lauf | None, messung: Messung) -> AuftragEintrag:
        m = self.verbund.modelle.get(a.modell or "")
        return AuftragEintrag(kennung=a.kennung, anwendung=a.anwendung, faehigkeit=a.faehigkeit, prioritaet=a.prioritaet, titel=lauf.titel if lauf else "",
                              zustand=a.zustand, grund=a.grund, begruendung=a.begruendung, festes_modell=a.festes_modell, familie=m.familie if m else None,
                              modell_name=m.name if m else None, dienst=a.dienst, knoten=a.knoten, extern=a.extern, umgeleitet=a.umgeleitet,
                              eingang_s=a.eingang_s, start_s=a.start_s, ende_s=a.ende_s, erstes_stueck_s=messung.erstes_stueck_s,
                              token_ein=messung.token_ein, token_aus=messung.token_aus, teilergebnis_zeichen=messung.teilergebnis_zeichen,
                              schritte=list(lauf.schritte) if lauf else [], arbeit=a.arbeit)

    def ort(self, modell: str) -> ModellOrt:
        return self.orte.get(modell) or ModellOrt(schluessel=self.verbund.modelle[modell].familie)

    def knoten_ohne_meldung(self) -> list[str]:
        """Rechner, deren Dienste die Leitstelle (noch) nicht kennt: mit eingetragenem Maschinenraum nach ihrem Neustart,
        bis er sich meldet, und jeder Rechner, der seitdem schläft. Ein Name, den sie dann nicht kennt, kann dort liegen."""
        aus: list[str] = []
        for d in self.dienste.values():
            if not d.knoten or any(m.dienst == d.kennung for m in self.verbund.modelle.values()):
                continue
            k = self.verbund.knoten.get(d.knoten)
            if (d.art == Adapterart.AGENT or (k is not None and k.schlaeft)) and d.knoten not in aus:
                aus.append(d.knoten)
        return aus

    def unbekannt(self, name: str, was: str = "Modell") -> Ablehnung:
        """Die Ablehnung für einen unbekannten Namen: endgültig (kein_modell) nur, wenn sich alle Maschinenräume gemeldet
        haben; schlafen die übrigen, wartet die App, bis einer wach ist; sonst "nicht erreichbar" mit kurzer Wartezeit,
        damit Apps nach dem Neustart der Leitstelle nicht aufgeben."""
        fehlend = self.knoten_ohne_meldung()
        if not fehlend:
            return Ablehnung("kein_modell", f"{was} {name} ist im Verbund nicht bekannt.")
        schlafend = [k for k in fehlend if k in self.verbund.knoten and self.verbund.knoten[k].schlaeft]
        if len(schlafend) == len(fehlend):
            namen = [self.verbund.knoten[k].name for k in schlafend]
            return Ablehnung("rechner_schlaeft", schlaf_satz(namen), Zusatz(rechner=namen))
        namen = [self.knoten[k].name if k in self.knoten else k for k in fehlend if k not in schlafend]
        return Ablehnung("dienst_nicht_erreichbar", f"{was} {name} ist noch nicht gemeldet: der Maschinenraum auf "
                                                    f"{', '.join(namen)} hat sich noch nicht gemeldet; gleich erneut versuchen.")

    def familie_fuer(self, name: str) -> str | None:
        """Löst einen Modellnamen der Anwendung auf: eigener Alias, Schlüssel, Instanz, Name ohne Anbieter, Anzeigename, bei
        Bilddiensten auch die Namen ihres Modells aus dem Bild-Steckbrief (etwa moss-image für bildwerk-moss-image)."""
        if not name:
            return None
        if name in self.aliasse:
            return self.aliasse[name]
        klein = name.lower()
        for kennung, m in self.verbund.modelle.items():
            ort = self.orte.get(kennung)
            if name == m.familie or (ort and name in ort.instanzen):
                return m.familie
        for m in self.verbund.modelle.values():
            if klein in (m.familie.lower(), m.familie.lower().split("/")[-1], m.name.lower()):
                return m.familie
        bekannt = {m.familie for m in self.verbund.modelle.values()}
        return next((f for f, s in self.bildsteckbriefe.items() if f in bekannt and klein in s.namen()), None)

    # ── Steuerung durch den Menschen ─────────────────────────────────────
    async def hauptregler(self, modus: Betriebsmodus, hintergrund_an: bool, wer: str, grund: str = "") -> int:
        """Stellt den Hauptregler. Halt bricht alles ab, was läuft oder wartet. Gibt die Zahl betroffener Aufträge zurück."""
        alt = self.verbund.betriebsmodus
        self.verbund.betriebsmodus = modus
        self.verbund.hintergrund_erlaubt = hintergrund_an
        betroffen = 0
        if modus == Betriebsmodus.HALT:
            for lauf in list(self.laeufe.values()):
                lauf.beenden_mit("halt", "Der Hauptregler wurde auf Halt gestellt." + (f" Grund: {grund}" if grund else ""))
                betroffen += 1
        elif modus == Betriebsmodus.AUSLAUFEN:
            betroffen = sum(1 for a in self.verbund.offene_auftraege() if a.wartet)
        await self.ablage.einstellungen.betrieb_speichern(BetriebEinstellung(modus=modus, hintergrund_an=hintergrund_an))
        await self.ablage.pruefung.anhaengen(PruefEintrag(zeit_s=self.uhr.jetzt(), wer=wer, was=f"Hauptregler {alt.value} auf {modus.value}, Hintergrund {'an' if hintergrund_an else 'aus'}" + (f", Grund: {grund}" if grund else "")))
        self.melden(f"Hauptregler: {modus.value}, Hintergrund {'an' if hintergrund_an else 'angehalten'}")
        self.bus.senden(umschlag("leitstelle.modus_gesetzt", {"modus": modus.value, "hintergrund": hintergrund_an, "betroffene_auftraege": betroffen}))
        self.anstossen()
        return betroffen

    # ── Prüffenster (LS-20): Abnahme im Betrieb ───────────────────────────
    async def pruefung_oeffnen(self, anwendung: str, dauer_s: float, grund: str, wer: str) -> None:
        """Nur die Anwendung der Abnahme bekommt neue Arbeit, Durchlass-Fähigkeiten laufen weiter, alles andere wartet mit Grund."""
        self._zeit_setzen()
        try:
            f = self.verbund.pruefung_oeffnen(anwendung, dauer_s, grund)
        except ValueError as e:
            raise Ablehnung("pruefung", str(e)) from None
        name = self.verbund.anwendungen[anwendung].name
        await self.ablage.pruefung.anhaengen(PruefEintrag(zeit_s=self.uhr.jetzt(), wer=wer, was=f"Prüffenster für {name} geöffnet, "
                                                          f"{round((f.bis_s - f.seit_s) / 60)} min" + (f", Grund: {grund}" if grund else "")))
        self.melden(f"Prüffenster offen: nur {name} bekommt neue Arbeit (höchstens {round((f.bis_s - f.seit_s) / 60)} min)")
        self.anstossen()
        self.geaendert()

    async def pruefung_schliessen(self, wer: str, grund: str = "") -> None:
        if self.verbund.prueffenster is None:
            raise Ablehnung("pruefung", "Es ist kein Prüffenster offen.")
        await self._pruefung_zu(wer, grund or "von Hand geschlossen")

    async def _pruefung_zu(self, wer: str, grund: str) -> None:
        wechsel = self.verbund.pruefung_schliessen()
        await self.ablage.pruefung.anhaengen(PruefEintrag(zeit_s=self.uhr.jetzt(), wer=wer, was=f"Prüffenster geschlossen: {grund}"))
        self.melden(f"Prüffenster geschlossen ({grund}): alles läuft wieder wie vorher")
        for kn, gesperrt in wechsel.items():
            self._akku_melden(kn, gesperrt)
        self.anstossen()
        self.geaendert()

    async def pruefung_akku(self, knoten: str, prozent: int | None, wer: str) -> None:
        """Probewert des Akkus im Prüffenster (None: wieder der Messwert)."""
        try:
            gesperrt = self.verbund.pruefung_akku(knoten, prozent)
        except ValueError as e:
            raise Ablehnung("pruefung", str(e)) from None
        k = self.verbund.knoten[knoten]
        await self.ablage.pruefung.anhaengen(PruefEintrag(zeit_s=self.uhr.jetzt(), wer=wer, was=f"Probewert Akku {k.name}: "
                                                          + (f"{prozent} %" if prozent is not None else "wieder Messwert")))
        if gesperrt is not None:
            self._akku_melden(knoten, gesperrt)
        self.anstossen()
        self.geaendert()

    def _akku_melden(self, knoten: str, gesperrt: bool) -> None:
        k = self.verbund.knoten[knoten]
        r = self.verbund.regelwerk
        probe = " (Probewert der Prüfung)" if self.verbund.akku_probewert(knoten) is not None else ""
        self.melden(f"{k.name}: Akku {k.akku_prozent if k.akku_prozent is not None else '-'} %{probe}, "
                    + (f"unter {r.akku_stopp_prozent:.0f} %: nimmt keine neue Arbeit an" if gesperrt
                       else f"wieder über {r.akku_frei_ab_prozent:.0f} %: nimmt wieder Arbeit an"))

    async def stoppen(self, kennung: str, sofort: bool, grund: str, wer: str) -> None:
        """Sofort: abbrechen mit Teilergebnis. Auslaufen: fertig rechnen lassen, danach die Anwendung sperren."""
        lauf = self.laeufe.get(kennung)
        a = self.verbund.auftraege.get(kennung)
        if lauf is None or a is None:
            raise Ablehnung("unbekannt", "Dieser Auftrag ist nicht mehr offen.")
        await self.ablage.pruefung.anhaengen(PruefEintrag(zeit_s=self.uhr.jetzt(), wer=wer, was=f"Auftrag gestoppt ({'sofort' if sofort else 'auslaufen'})",
                                                          gegenstand=f"{self.anwendungen[a.anwendung].name} {kennung[:8]}"))
        if sofort:
            lauf.beenden_mit("nutzer", grund or "Vom Menschen in der Leitstelle sofort gestoppt.")
        else:
            lauf.danach_sperren = grund or "Nach dem Auslaufen eines Auftrags in der Leitstelle gesperrt."
            self.melden(f"Auftrag {kennung[:8]} läuft aus; danach wird {self.anwendungen[a.anwendung].name} gesperrt")
        self.geaendert()

    async def anwendung_sperren(self, kennung: str, grund: str, wer: str) -> None:
        a = self.anwendungen[kennung].model_copy(update={"gesperrt": True, "sperrgrund": grund})
        await self.ablage.anwendungen.speichern(a)
        await self.ablage.pruefung.anhaengen(PruefEintrag(zeit_s=self.uhr.jetzt(), wer=wer, was="Anwendung gesperrt: " + grund, gegenstand=a.name))
        self.anwendung_setzen(a)
        self.bus.senden(umschlag("signal.gesperrt", {"was": "anwendung", "grund": grund}, an=f"anwendung:{kennung}"))

    async def modell_von_hand(self, modell: str, laden: bool, wer: str) -> None:
        """Laden oder Entladen auf Wunsch des Menschen; der Speicherplan der Vorschau wurde vorher gezeigt."""
        m = self.verbund.modelle[modell]
        if laden:
            if m.sperre:
                raise Ablehnung("dienst_gesperrt", f"{m.name} ist im Maschinenraum gesperrt ({m.sperre}); er startet erst, wenn die Sperre dort aufgehoben ist.")
            if m.fehlt:
                raise Ablehnung("modell_nicht_vorhanden", f"{m.name}: Modell fehlt ({m.fehlt}); es startet, sobald es in der Modellablage liegt.")
            self._zeit_setzen()
            self._platz_von_hand(modell)
            self.modell_laden(modell)
        else:
            if m.zustand == Modellzustand.RECHNET or self.verbund.belegung(modell):
                raise Ablehnung("nicht_anhaltbar", f"{m.name} rechnet gerade; es wird nicht unter einem laufenden Auftrag entladen.")
            self.modell_entladen(modell)
        await self.ablage.pruefung.anhaengen(PruefEintrag(zeit_s=self.uhr.jetzt(), wer=wer, was=f"Modell von Hand {'geladen' if laden else 'entladen'}", gegenstand=m.name))
        self.geaendert()

    def _platz_von_hand(self, modell: str) -> None:
        """Laden von Hand geht durch dieselbe Prüfung wie jeder Weg (LS-38). Passt es nicht, weichen erst ungenutzte Modelle
        (Bedarfsfrist, nie mit Auftrag oder geschützt); reicht auch das nicht, lehnt die Leitstelle mit Grund ab."""
        m = self.verbund.modelle[modell]
        if m.zustand != Modellzustand.FREI:
            return
        p = speicherlage.ladung_pruefen(self.verbund, modell)
        if p.passt:
            return
        knoten = self.verbund.dienste[m.dienst].knoten
        if p.nie or knoten is None:
            raise Ablehnung("modell_passt_nicht", p.grund)
        plan = planen(self.verbund, knoten, m.gb, self.messwerk, familie=m.familie, anforderung=True)
        if not plan.passt or not plan.entladen:
            raise Ablehnung("modell_passt_nicht", f"{p.grund}. Ungenutztes, das weichen dürfte, reicht nicht")
        for weg in plan.entladen:
            self.modell_entladen(weg)
        self.melden(f"Für {m.name} entladen: {', '.join(self.verbund.modelle[k].name for k in plan.entladen)}")

    async def speicher_freigeben(self, knoten: str, vorschau: bool, wer: str) -> list[Freigabe]:
        """Was auf dem Rechner jetzt entladen werden darf und warum der Rest bleibt. Ohne Vorschau wird entladen."""
        from ..kern.speicherplaner import entladbar
        if knoten not in self.verbund.knoten:
            raise Ablehnung("unbekannt", "Diesen Rechner gibt es nicht.")
        self._zeit_setzen()
        plan = []
        for m in sorted(self.verbund.modelle_auf(knoten), key=lambda x: -x.gb):
            if not m.im_speicher:
                continue
            darf, grund = entladbar(self.verbund, m, self.verbund.zeit_s, nur_leerlauf=False)
            plan.append(Freigabe(modell=m.kennung, name=m.name, gb=m.belegt_gb, darf=darf, grund=grund))
        if not vorschau:
            for f in plan:
                if f.darf:
                    self.modell_entladen(f.modell)
            frei = sum(f.gb for f in plan if f.darf)
            await self.ablage.pruefung.anhaengen(PruefEintrag(zeit_s=self.uhr.jetzt(), wer=wer, was=f"Speicher freigegeben: {komma(frei)} GB",
                                                              gegenstand=self.verbund.knoten[knoten].name))
            self.anstossen()
        return plan

    # ── Vollzug: was der Kern beschließt ─────────────────────────────────
    def dienst_starten(self, dienst: str) -> None:
        d = self.verbund.dienste[dienst]
        self.melden(f"{d.name} kann nicht gestartet werden: auf dem Rechner läuft kein Maschinenraum")

    def modell_laden(self, modell: str) -> None:
        m = self.verbund.modelle[modell]
        d = self.verbund.dienste[m.dienst]
        if d.extern or not self.steuerbar.get(d.kennung, False):
            m.zustand = Modellzustand.GELADEN
            return
        if m.zustand != Modellzustand.FREI or modell in self.ladeaufgaben:
            return
        self._zeit_setzen()
        if not (p := speicherlage.ladung_pruefen(self.verbund, modell)).passt:
            self.verbund.ladung_abgewiesen(modell, p.grund)    # jeder Weg lädt nur hier: Aufträge, Regeln, Vorwärmen, von Hand (LS-38)
            self._bewegung(modell, Richtung.LADEN, self.uhr.jetzt(), Ausgang.ABGELEHNT, "Ladeprüfung der Leitstelle: " + p.grund)
            self.kern.umschichter.ladung_beendet(m.familie, d.knoten, gelungen=False)
            self.geaendert()
            return
        m.zustand = Modellzustand.LAEDT
        m.geladen_seit_s = self.verbund.zeit_s
        self.ladeaufgaben[modell] = asyncio.create_task(self._laden(modell), name=f"laden-{modell[:8]}")
        self.bus.senden(umschlag("signal.modell", {"modell": m.name, "zustand": "wird_geladen", "knoten": d.knoten,
                                                  "dauer_s": self.messwerk.ladezeit(m.familie, d.knoten or "", m.gb).sekunden}))
        self.geaendert()

    def instanz_starten(self, dienst: str, familie: str, vorbild: str) -> None:
        """Weitere Instanz (ZUSAMMENSPIEL Z3, Z5): im Verbund sofort als ladend eingeplant, damit ihr Speicher zählt;
        geplant unter `<familie>.<stufe>` (kleinste freie Stufe ab 2). Der Dienst startet sie (Maschinenraum unter diesem
        Namen, Modell-Läufer mit eigener Kennung) und meldet sie danach selbst."""
        v = self.verbund.modelle[vorbild]
        stufe = next(n for n in range(2, 1000) if modell_kennung(dienst, f"{familie}.{n}") not in self.verbund.modelle)
        schluessel = f"{familie}.{stufe}"
        kennung = modell_kennung(dienst, schluessel)
        self.verbund.modelle[kennung] = Modell(kennung=kennung, name=f"{v.name} ({stufe})", aufgabe=v.aufgabe, dienst=dienst, familie=familie, faehigkeiten=set(v.faehigkeiten),
                                               gb=v.gb, parameter_mrd=v.parameter_mrd, schutz_vorgabe=v.schutz_vorgabe,
                                               instanzen_hoechstens=v.instanzen_hoechstens, zusatz=True, plaetze=v.plaetze,
                                               plaetze_je_anwendung=v.plaetze_je_anwendung)
        self.orte[kennung] = ModellOrt(schluessel=schluessel, weitere=(self.ort(vorbild).schluessel, stufe))
        self.modell_laden(kennung)

    def ladefrist_s(self, modell: str) -> float:
        """Längste erlaubte Ladedauer (LS-37): der Regelwert, mindestens das Vierfache der gemessenen Ladezeit."""
        m = self.verbund.modelle[modell]
        d = self.verbund.dienste[m.dienst]
        gemessen = self.messwerk.ladezeit(m.familie, d.knoten or "", m.gb)
        return max(self.verbund.regelwerk.ladefrist_s, 4 * gemessen.sekunden if gemessen.gemessen else 0.0)

    async def _laden(self, modell: str) -> None:
        m = self.verbund.modelle[modell]
        d = self.verbund.dienste[m.dienst]
        frist = self.ladefrist_s(modell)
        start = self.uhr.jetzt()
        gelungen = False
        try:
            await self._start_abwarten(modell, d.knoten, frist)
            start = self.uhr.jetzt()
            ort = self.ort(modell)
            adapter = self.adapter[d.kennung]
            aufruf = adapter.instanz_laden(*ort.weitere) if ort.weitere else adapter.laden(ort.schluessel)
            try:
                instanz = await asyncio.wait_for(aufruf, timeout=frist)
            except TimeoutError:
                # Ohne Frist blieb ein Modell für immer auf "laedt" und wartende Aufträge ohne Antwort (LS-37)
                raise DienstFehler("ladefrist", f"Laden dauerte länger als {frist:.0f} s, ohne Antwort von {d.name}") from None
        except DienstFehler as f:
            self._bewegung(modell, Richtung.LADEN, start, Ausgang.ABGELEHNT, f.meldung)
            self._laden_gescheitert(modell, f)
        else:
            gelungen = True
            dauer = self.uhr.jetzt() - start
            self._bewegung(modell, Richtung.LADEN, start)
            self.orte.setdefault(modell, ModellOrt(schluessel=m.familie)).instanzen = [instanz]
            if m.zustand == Modellzustand.LAEDT:
                m.zustand = Modellzustand.GELADEN
            m.geladen_seit_s = m.letzte_nutzung_s = self.uhr.jetzt()
            m.ladesperre_bis_s, m.ladesperre_grund = None, ""
            self.ladeversuche.pop(modell, None)
            self.messwerk.merke_ladezeit(m.familie, d.knoten or "", dauer)
            self.schreibfolge.einreihen(self.ablage.messungen.speichern(self.messwerk))
            self.melden(f"{m.name} auf {d.name} {'gestartet' if d.maschinenraum else 'geladen'} in {komma(dauer)} s")
            self.bus.senden(umschlag("signal.modell", {"modell": m.name, "zustand": "bereit", "knoten": d.knoten, "dauer_s": round(dauer, 1)}))
            if Faehigkeit.BILD_ERZEUGEN in m.faehigkeiten and self.bildablauf(m.familie) is not None:
                self._bildsteckbrief_anstossen(modell)      # gleich nach dem Start: die Grenzen gelten schon für den ersten Auftrag
        finally:
            self.kern.umschichter.ladung_beendet(m.familie, d.knoten, gelungen)
            self.ladeaufgaben.pop(modell, None)
            self.anstossen()

    async def _start_abwarten(self, modell: str, knoten: str | None, frist_entladen_s: float) -> None:
        """Erst frei, dann laden (LS-38): was für dieses Laden weicht, muss den Speicher wirklich hergegeben haben (höchstens
        die Ladefrist lang, LS-37, für alles Entladen zusammen), und wo der Maschinenraum misst, muss eine Messung danach den
        Platz zeigen. Darauf wartet die Ladung höchstens so lange, wie eine Messung gilt; fehlt der Platz dann noch, scheitert
        sie wie eine abgelehnte (Pause, Aufträge warten neu), zurückgestellt von der Leitstelle selbst."""
        schleife = asyncio.get_running_loop()
        gilt = self.verbund.regelwerk.messung_gilt_s
        entladen_bis = schleife.time() + frist_entladen_s
        ende: float | None = None
        try:
            while True:
                if (laufend := self.entladungen.get(knoten or "")) and (rest_entladen := entladen_bis - schleife.time()) > 0:
                    await asyncio.wait(set(laufend), timeout=rest_entladen)
                self._zeit_setzen()
                p = speicherlage.start_pruefen(self.verbund, modell)
                if p.darf:
                    return
                ende = ende if ende is not None else schleife.time() + gilt
                rest = ende - schleife.time()
                if not p.warten or rest <= 0:
                    raise Zurueckgestellt(p.grund if not p.warten else f"{p.grund}, länger als {gilt:.0f} s")
                if self.ladewarten.get(modell) != p.grund:
                    self.ladewarten[modell] = p.grund
                    self.geaendert()
                neu = self.messung_neu.setdefault(knoten or "", asyncio.Event())
                neu.clear()
                with contextlib.suppress(TimeoutError):
                    await asyncio.wait_for(neu.wait(), timeout=min(rest, 1.0))
        finally:
            self.ladewarten.pop(modell, None)

    def _laden_gescheitert(self, modell: str, f: DienstFehler) -> None:
        m = self.verbund.modelle[modell]
        d = self.verbund.dienste[m.dienst]
        jetzt = self.uhr.jetzt()
        versuch = self.ladeversuche.get(modell, 0)
        self.ladeversuche[modell] = versuch + 1
        pause = LADEPAUSEN_S[min(versuch, len(LADEPAUSEN_S) - 1)]
        m.zustand = Modellzustand.FREI
        m.geladen_seit_s = None
        m.ladesperre_bis_s = jetzt + pause
        m.ladesperre_grund = f.meldung[:300] if f.grund == "modell_passt_nicht" and f.meldung.startswith(m.name) else \
            "zu wenig Speicher" if f.grund == "modell_passt_nicht" else f.meldung[:160]
        wer = "Die Ladeprüfung der Leitstelle" if isinstance(f, Zurueckgestellt) else d.name
        tat = "zurückgestellt" if isinstance(f, Zurueckgestellt) else "abgelehnt"
        self.melden(f"{wer} hat das Laden von {m.name} {tat} ({m.ladesperre_grund}); neuer Versuch frühestens in {pause:.0f} s")
        for a in self.verbund.auftraege.values():
            if a.modell == modell and a.zustand == Auftragszustand.ZUGETEILT:
                lauf = self.laeufe.get(a.kennung)
                a.zustand = Auftragszustand.EINGEREIHT
                a.dienst = a.modell = a.knoten = None
                if lauf:
                    lauf.ladefehler += 1
                    if lauf.ladefehler >= LADEFEHLER_BIS_ABBRUCH:
                        lauf.beenden_mit(f.grund, f"{wer} hat das Laden von {m.name} {lauf.ladefehler}-mal {tat}: {f.meldung}")

    def modell_entladen(self, modell: str) -> None:
        m = self.verbund.modelle[modell]
        d = self.verbund.dienste[m.dienst]
        if m.zustand == Modellzustand.RECHNET or self.verbund.belegung(modell):
            log.error("Entladen eines belegten Modells verweigert: %s", m.name)
            return
        if d.extern or not self.steuerbar.get(d.kennung, False):
            return
        instanzen = list(self.ort(modell).instanzen)
        k = self.verbund.knoten.get(d.knoten or "")
        entladung = Entladung(modell=modell, name=m.name, gb=m.belegt_gb, beginn_s=self.uhr.jetzt(), geladen_seit_s=m.geladen_seit_s)
        if k is not None:
            k.entladungen.append(entladung)
        m.zustand = Modellzustand.FREI
        m.geladen_seit_s = None
        if modell in self.orte:
            self.orte[modell].instanzen = []
        if d.knoten:
            laufend = self.entladungen.setdefault(d.knoten, set())
            t = self._nebenbei(self._entladen(modell, instanzen, entladung))
            laufend.add(t)
            t.add_done_callback(laufend.discard)
        else:
            self._nebenbei(self._entladen(modell, instanzen, entladung))
        self.bus.senden(umschlag("signal.modell", {"modell": m.name, "zustand": "entladen", "knoten": d.knoten}))
        self.geaendert()

    async def _entladen(self, modell: str, instanzen: list[str], entladung: Entladung) -> None:
        """Entladen höchstens die Ladefrist lang (LS-37, LS-38): ein Entladen ohne Antwort hielte sonst jede Ladung auf dem
        Rechner für immer zurück. Danach gilt es als gescheitert; den wahren Stand zeigen Abgleich und Messung."""
        m = self.verbund.modelle[modell]
        knoten, frist = self.verbund.dienste[m.dienst].knoten, self.ladefrist_s(modell)
        start = self.uhr.jetzt()
        try:
            await asyncio.wait_for(self._instanzen_entladen(modell, instanzen), timeout=frist)
        except TimeoutError:
            if modell in self.verbund.modelle:
                self._bewegung(modell, Richtung.ENTLADEN, start, Ausgang.GESCHEITERT, f"Entladen dauerte länger als {frist:.0f} s")
            self.melden(f"Entladen von {m.name} dauerte länger als {frist:.0f} s, ohne Antwort; der nächste Abgleich und die "
                        "nächste Messung zeigen den wahren Stand")
        finally:
            entladung.ende_s = self.uhr.jetzt()       # bestätigt oder gescheitert (dann zeigt der Abgleich den Stand)
            if (k := self.verbund.knoten.get(knoten or "")) is not None:
                speicherlage.entladungen_aufraeumen(k)
            self.geaendert()

    async def _instanzen_entladen(self, modell: str, instanzen: list[str]) -> None:
        m = self.verbund.modelle[modell]
        for i in instanzen:
            start = self.uhr.jetzt()
            try:
                await self.adapter[m.dienst].entladen(i)
            except DienstFehler as f:
                self._bewegung(modell, Richtung.ENTLADEN, start, Ausgang.GESCHEITERT, f.meldung)
                self.melden(f"Entladen von {m.name} gescheitert: {f.meldung}; der nächste Abgleich zeigt den wahren Stand")
            else:
                self._bewegung(modell, Richtung.ENTLADEN, start)

    def _fremd_bewegt(self, modell: str, richtung: Richtung, jetzt: float) -> None:
        """Geladen oder entladen, ohne dass die Leitstelle es tat: dauerhaft in den Bewegungen, damit sich später zeigt, wann
        es geschah und wer es gewesen sein kann (HELF-29). Bemerkt wird es beim Abgleich, geschehen ist es seit dem letzten."""
        d = self.verbund.dienste[self.verbund.modelle[modell].dienst]
        vorher = self._zuletzt_gesehen_s.get(d.kennung)
        seit = f"; vorher gesehen vor {komma(jetzt - vorher)} s" if vorher is not None else ""
        tat = "geladen" if richtung == Richtung.LADEN else "entladen"
        self._bewegung(modell, richtung, jetzt, Ausgang.VON_AUSSEN, f"nicht von der Leitstelle {tat}, bemerkt beim Abgleich von {d.name}{seit}")

    def _bewegung(self, modell: str, richtung: Richtung, start: float, ausgang: Ausgang = Ausgang.OK, meldung: str = "") -> None:
        """Laden und Entladen als Rohdatum in den Verlauf."""
        m = self.verbund.modelle[modell]
        knoten = self.verbund.dienste[m.dienst].knoten if m.dienst in self.verbund.dienste else None
        b = Bewegung(zeit_s=start, richtung=richtung, familie=m.familie, name=m.name, knoten=knoten, gb=m.gb,
                     dauer_s=round(self.uhr.jetzt() - start, 3), ausgang=ausgang, meldung=meldung[:300])
        self.schreibfolge.einreihen(self.ablage.bewegungen.anhaengen(b))

    def auftrag_umleiten(self, auftrag: str, dienst: str, modell: str, knoten: str | None) -> None:
        a = self.verbund.auftraege[auftrag]
        a.dienst, a.modell, a.knoten = dienst, modell, knoten
        a.umgeleitet += 1
        a.zustand = Auftragszustand.ZUGETEILT
        a.wartet_auf_familie = a.wartet_auf_knoten = None
        a.zuteilung_gesperrt = False
        a.voraussichtlich_s = None
        if self.verbund.modelle[modell].zustand == Modellzustand.FREI:
            self.modell_laden(modell)

    def auftrag_extern(self, auftrag: str, dienst: str, modell: str) -> None:
        a = self.verbund.auftraege[auftrag]
        a.dienst, a.modell, a.knoten, a.extern = dienst, modell, None, True
        a.umgeleitet += 1
        a.zustand = Auftragszustand.ZUGETEILT
        a.wartet_auf_familie = a.wartet_auf_knoten = None
        a.zuteilung_gesperrt = False
        m = self.verbund.modelle[modell]
        if m.zustand == Modellzustand.FREI:
            m.zustand = Modellzustand.GELADEN

    def melden(self, text: str) -> None:
        jetzt = self.uhr.jetzt()
        self.meldungen.appendleft((jetzt, text))
        log.info(text)
        self.bus.senden(umschlag("leitstelle.meldung", {"zeit_s": jetzt, "text": text}))
        self.geaendert()

    def signal(self, anwendung: str, art: str, nutzlast: dict) -> None:
        self.bus.senden(umschlag(art, nutzlast, an=f"anwendung:{anwendung}"))

    def laufende_abbrechen_mit_teilergebnis(self, knoten: str) -> None:
        """Regel "Umverteilen bei Ausfall"."""
        self._laufende_beenden(knoten, "dienst_nicht_erreichbar", f"{self.verbund.knoten[knoten].name} ist nicht mehr erreichbar.")

    def _laufende_beenden(self, knoten: str, grund: str, begruendung: str, zusatz: Zusatz | None = None) -> None:
        """Laufende Aufträge auf dem Rechner enden mit Teilergebnis, zugeteilte kommen zurück in die Warteschlange."""
        for a in list(self.verbund.auftraege.values()):
            if a.knoten != knoten:
                continue
            if a.zustand == Auftragszustand.LAEUFT and a.kennung in self.laeufe:
                self.laeufe[a.kennung].beenden_mit(grund, begruendung, zusatz)
            elif a.zustand == Auftragszustand.ZUGETEILT:
                a.zustand = Auftragszustand.EINGEREIHT
                a.dienst = a.modell = a.knoten = None

    def wartende_neu_einreihen(self, knoten: str) -> None:
        for a in self.verbund.auftraege.values():
            if a.wartet and (a.wartet_auf_knoten == knoten or a.knoten == knoten):
                a.zustand = Auftragszustand.EINGEREIHT
                a.dienst = a.modell = a.knoten = None
                a.wartet_auf_familie = a.wartet_auf_knoten = None
                a.voraussichtlich_s = None

    def bevorzugter_knoten(self, knoten: str | None) -> None:
        self.verbund.hintergrund_knoten_bevorzugt = knoten

    def hintergrund(self, knoten: str, an: bool, grund: str) -> None:
        """Regel "Hintergrund bei Lage", je Rechner: nur dieser Rechner hält Hintergrund zurück, andere bleiben unberührt.
        Fassaden-Aufträge sind nicht anhaltbar; zurückgehalten wird nur, was noch nicht läuft (der Zuteiler tut das). Der
        Schalter am Hauptregler ist davon getrennt."""
        if knoten in self.verbund.knoten:
            self.verbund.knoten[knoten].hintergrund_lage_grund = "" if an else (grund or "Lage des Rechners")

    def hintergrund_stufe(self, knoten: str, stufe: Hintergrundstufe, grund: str) -> None:
        """Regel "Hintergrund bei Rechnerlast": die Stufe des Rechners; zurückgehalten wird nur, was noch nicht läuft (der
        Zuteiler tut das), laufende Aufträge rechnen zu Ende."""
        k = self.verbund.knoten.get(knoten)
        if k is not None:
            k.hintergrund_stufe, k.hintergrund_grund, k.hintergrund_seit_s = stufe, grund, self.uhr.jetzt()
            self.geaendert()
