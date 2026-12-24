"""Lagebild: alles, was die Oberfläche live zeigt, in einem Stück. Schlüssel statt Wörter; die
Oberfläche übersetzt (eine Wortliste dort). Geheimnisse kommen hier nie vor."""

from __future__ import annotations

from pydantic import BaseModel

from .. import version
from ..kern.fenster import Frei, Nutzung
from ..kern.modelle import Knoten, Massnahme, Regelwerk, Verbund
from ..kern.speicherlage import Speicherlage, zu_gross
from ..kern.rechnerlast import anwendung_des_containers, docker_mittel, fremd_mittel, hintergrund_anwendungen, laeuferarbeit, ohne_auftrag_seit
from ..protokoll.steckbrief import Steckbrief
from ..kern.werte import (Auftragsart, Auftragszustand, Automatik, Betriebsmodus, Dienstzustand, Faehigkeit, Hintergrundstufe, Knotenzustand, Laeuferrolle, Lage,
                          Modellzustand, Zone)
from ..ports.ablage.eintraege import DienstEintrag, Schritt
from ..ports.uebersetzer import UebersetzerSicht
from ..protokoll.knoten import Fremdzugriff, Fremdzugriffe, Messwerte
from .betrieb import Betrieb
from .umgehungen import Fremddeutung, deuten
from .verzeichnis import AENDERBAR


class AgentSicht(BaseModel):
    """Knoten-Agent: Schlüssel vergeben, verbunden, und was er zuletzt gemessen hat."""

    schluessel: bool
    verbunden: bool
    seit_s: float | None
    betriebssystem: str | None
    version: str | None
    messwege: list[str]
    messzeit_s: float | None
    messwerte: Messwerte | None


class FremdzugriffSicht(Fremdzugriff):
    """Ein Zugriff am Leitstand vorbei, wie der Maschinenraum ihn meldet, mit der Deutung der Leitstelle."""

    deutung: Fremddeutung


class FremdeSicht(BaseModel):
    """Am Leitstand vorbei (`knoten.fremde`): ohne verbundenen Maschinenraum oder ohne seine Beobachtung nicht beobachtet."""

    beobachtet: bool
    zugriffe: list[FremdzugriffSicht]
    umgehungen: int                    # echte Umgehungen: alle Zugriffe ohne die Leitstelle selbst auf dem direkten Weg


def fremde_sicht(f: Fremdzugriffe, laeufer_direkt: bool) -> FremdeSicht:
    zugriffe = [FremdzugriffSicht(**z.model_dump(), deutung=deuten(z, laeufer_direkt)) for z in f.zugriffe] if f.beobachtet else []
    return FremdeSicht(beobachtet=f.beobachtet, zugriffe=zugriffe,
                       umgehungen=sum(1 for z in zugriffe if z.deutung != Fremddeutung.LEITSTELLE_DIREKT))


class LaeuferprozessSicht(BaseModel):
    """Ein Prozess des Modell-Läufers, wie der Maschinenraum ihn misst, mit dem Befund der Leitstelle."""

    pid: int
    name: str
    rolle: Laeuferrolle
    modelldatei: str
    cpu_prozent: float | None          # Prozent eines Kerns (100 heißt ein Kern)
    gb: float | None
    ohne_auftrag_seit_s: float | None  # rechnet seitdem über der Schwelle ohne Auftrag der Leitstelle (nur ab der Frist gesetzt)
    beenden_s: float | None            # die Leitstelle lässt ihn gerade beenden


class AppTeilSicht(BaseModel):
    """Ein laufender nativer Teil einer App des Stellwerks: vom Stellwerk gestartet, kein KI-Dienst."""

    app: str
    app_name: str
    teil: str
    name: str
    pids: list[int]
    cpu_prozent: float | None          # Prozent eines Kerns; leer bei der ersten Messung
    gb: float | None


class AppsSicht(BaseModel):
    """Apps des Stellwerks auf dem Rechner (`knoten.last.apps`, Maschinenraum ab 0.17.0 mit eingetragenem Stellwerk)."""

    gemessen: bool                     # falsch: Stellwerk antwortet nicht oder meldet keine Prozessnummern; dann sagt teile nichts
    meldung: str                       # warum nicht gemessen
    teile: list[AppTeilSicht]          # größte Last zuerst
    gb: float                          # Speicher aller Teile zusammen (steckt im Anteil System des Speicherbalkens)


class ContainerSicht(BaseModel):
    """Ein laufender Container im Docker-Rechner, mit der Zuordnung der Leitstelle."""

    name: str
    projekt: str                       # Compose-Projekt; leer: ohne Compose gestartet
    cpu_prozent: float | None          # Prozent eines Kerns des Docker-Rechners
    gb: float | None
    anwendung: str | None              # Name der Anwendung, deren Docker-Projekte ihn nennen; None: keiner zugeordnet
    hintergrund: bool                  # seine Anwendung hat gerade Hintergrundarbeit: zählt nicht zur Docker-Last


class DockerSicht(BaseModel):
    """Der Docker-Rechner eines Rechners (`knoten.last.docker`, Maschinenraum ab 0.16.0) und die Docker-Last daraus."""

    gemessen: bool                     # falsch: Docker läuft nicht oder antwortet nicht; dann sagt der Rest nichts
    kerne: int | None
    speicher_gb: float | None
    container: list[ContainerSicht]    # größte Last zuerst
    last_prozent: float | None         # letzte Messung: Container ohne die von Anwendungen mit Hintergrundarbeit, Anteil des Docker-Rechners
    last_mittel_prozent: float | None  # gleitendes Mittel über last_frist_s; zweites Maß der Regel "Hintergrund bei Rechnerlast"


class LastSicht(BaseModel):
    """Last von Läufer, Apps, Rechner und Docker-Rechner (`knoten.last`) und was die Leitstelle daraus macht (ZUSAMMENSPIEL Z6)."""

    gemeldet: bool                     # der Maschinenraum meldet die Last (ab Fassung 0.15)
    gemessen: bool                     # die Liste der Läufer-Prozesse sagt etwas (lsof da, Läufer eingetragen)
    kerne: int | None
    fremd_prozent: float | None        # letzte Messung, Anteil aller Kerne, ohne die Container des Docker-Rechners
    fremd_mittel_prozent: float | None # gleitendes Mittel über last_frist_s; danach (und nach der Docker-Last) richtet sich die Stufe
    laeufer: list[LaeuferprozessSicht]
    auftraege: int                     # Aufträge der Leitstelle, die gerade auf dem Läufer laufen oder ihm zugeteilt sind
    zuletzt_s: float | None            # wann zuletzt ein Auftrag der Leitstelle auf dem Läufer lief
    umgehungen: list[str]              # wer den Läufer am Leitstand vorbei anspricht (Erklärung für Rechnen ohne Auftrag)
    stufe: Hintergrundstufe            # Hintergrund auf diesem Rechner: frei, gedrosselt, angehalten
    stufe_grund: str
    stufe_seit_s: float | None
    apps: AppsSicht | None             # None: der Maschinenraum meldet keine Apps (kein Stellwerk eingetragen, ältere Fassung)
    docker: DockerSicht | None         # None: der Maschinenraum meldet keinen Docker-Rechner (abgeschaltet, ältere Fassung)


def _last_zuerst(cpu: float | None, gb: float | None) -> tuple[float, float]:
    return -(cpu or 0.0), -(gb or 0.0)


def apps_sicht(k: Knoten) -> AppsSicht | None:
    apps = k.last.apps if k.last else None
    if apps is None:
        return None
    teile = sorted((AppTeilSicht(**t.model_dump()) for t in apps.teile), key=lambda t: _last_zuerst(t.cpu_prozent, t.gb))
    return AppsSicht(gemessen=apps.gemessen, meldung=apps.meldung, teile=teile, gb=round(apps.gb, 2))


def docker_sicht(v: Verbund, k: Knoten) -> DockerSicht | None:
    docker = k.last.docker if k.last else None
    if docker is None:
        return None
    hintergrund = hintergrund_anwendungen(v)
    container = []
    for c in docker.container:
        a = anwendung_des_containers(v, c)
        container.append(ContainerSicht(**c.model_dump(), anwendung=a.name if a else None, hintergrund=bool(a and a.kennung in hintergrund)))
    mittel = docker_mittel(v, k)
    return DockerSicht(gemessen=docker.gemessen, kerne=docker.kerne, speicher_gb=docker.speicher_gb,
                       container=sorted(container, key=lambda c: _last_zuerst(c.cpu_prozent, c.gb)),
                       last_prozent=k.last.docker_last[-1][1] if k.last and k.last.docker_last else None,
                       last_mittel_prozent=round(mittel, 1) if mittel is not None else None)


def last_sicht(v: Verbund, k: Knoten) -> LastSicht:
    last = k.last
    frist = v.regelwerk.laeufer_frist_s
    laeufer = []
    for p in last.prozesse if last else []:
        seit = ohne_auftrag_seit(v, k.kennung, p)
        laeufer.append(LaeuferprozessSicht(pid=p.pid, name=p.name, rolle=p.rolle, modelldatei=p.modelldatei, cpu_prozent=p.cpu_prozent, gb=p.gb,
                                           ohne_auftrag_seit_s=seit if seit is not None and v.zeit_s - seit >= frist else None,
                                           beenden_s=p.beenden_s))
    arbeit = laeuferarbeit(v, k.kennung)
    mittel = fremd_mittel(v, k)
    return LastSicht(gemeldet=last is not None, gemessen=bool(last and last.gemessen), kerne=last.kerne if last else None,
                     fremd_prozent=last.fremd[-1][1] if last and last.fremd else None,
                     fremd_mittel_prozent=round(mittel, 1) if mittel is not None else None, laeufer=laeufer,
                     auftraege=arbeit.auftraege, zuletzt_s=arbeit.zuletzt_s, umgehungen=list(k.laeufer_umgehungen),
                     stufe=k.hintergrund_stufe, stufe_grund=k.hintergrund_grund, stufe_seit_s=k.hintergrund_seit_s,
                     apps=apps_sicht(k), docker=docker_sicht(v, k))


class KnotenSicht(BaseModel):
    kennung: str
    name: str
    adresse: str
    zone: Zone
    speicher_gb: float
    system_gb: float
    budget_gb: float
    geladen_gb: float
    frei_gb: float
    belegt_anteil: float
    erreichbar: bool                   # falsch auch, solange er schläft
    zustand: Knotenzustand             # erreichbar, nicht erreichbar oder schläft (kein Ausfall)
    schlaeft_seit_s: float | None
    budget_fest_gb: float | None
    hintergrund_von: int | None
    hintergrund_bis: int | None
    bevorzugt_fuer: list[Faehigkeit]     # Rolle des Rechners: Arbeit dieser Fähigkeiten zuerst hierher (LS-16)
    akku_gesperrt: bool                  # Akku unter der Grenze: nimmt keine neue Arbeit an (LS-17)
    akku_probe: int | None = None        # Probewert des Prüffensters statt des Messwerts (LS-20)
    hintergrund_lage: str = ""           # Regel "Hintergrund bei Lage": nicht leer heißt hier angehalten, mit Grund
    agent: AgentSicht
    fremde: FremdeSicht                # was am Leitstand vorbei auf Modelle dieses Rechners zugreift
    last: LastSicht                    # Last von Läufer und Rechner, Stufe des Hintergrunds
    speicherlage: Speicherlage         # Budget mit Grafikgrenze und woher die Grenze kommt, gemessene Lage (LS-38)


class DienstSicht(BaseModel):
    kennung: str
    name: str
    art: str
    adresse: str
    knoten: str | None
    extern: bool
    zustand: Dienstzustand
    steuerbar: bool
    meldung: str
    plaetze: int
    zugang: bool
    anfragen_je_minute: int | None     # Grenzen des Anbieters je Minute (gleitend, je Schlüssel); None: keine
    token_ein_je_minute: int | None
    token_aus_je_minute: int | None
    nutzung: Nutzung                   # gesendete Anfragen und Token im Fenster, alle Modelle des Dienstes zusammen (Schlüssel)
    frei_in_s: float                   # bis zur nächsten erlaubten Anfrage (0: jetzt)
    frei_grund: str                    # welche Grenze bindet ("" wenn frei)
    gesperrt_bis_s: float | None       # nach Überlast des Anbieters (429, extern auch 5xx)
    fehlschlaege: int                  # Prüfungen ohne Antwort in Folge
    naechste_pruefung_s: float | None  # Zeitpunkt der nächsten Zustandsabfrage (None: meldet sich selbst)
    abgleich_s: float | None           # Abstand der Zustandsabfrage, wenn gesund, von Hand; None: die Vorgabe
    abgleich_vorgabe_s: float | None   # die Vorgabe der Konfiguration (extern selten, im eigenen Netz im Takt); None: meldet sich selbst
    einbettung_instanzen: int          # Instanzen je Einbettungsmodell bei Andrang (1: keine weiteren)
    einbettung_spielraum_gb: float     # bleibt im Budget des Rechners frei
    aenderbar: list[str]               # Felder, die sich von Hand einstellen lassen; den Rest bestimmt der Dienst (Maschinenraum: nur der Name)


class ModellSicht(BaseModel):
    kennung: str
    name: str
    aufgabe: str                       # klein hinter dem Namen; leer bei Modellen ohne Angabe des Dienstes
    familie: str
    dienst: str
    knoten: str | None
    faehigkeiten: list[Faehigkeit]
    gb: float
    gb_jetzt: float | None
    parameter_mrd: float
    zustand: Modellzustand
    geschuetzt: bool
    geladen_seit_s: float | None
    letzte_nutzung_s: float | None
    auftraege_aktiv: int
    belegt: int                        # laufende und zugeteilte Aufträge (Plätze belegt)
    plaetze: int
    nutzung: Nutzung                   # Anfragen und Token dieses Modells im Fenster seines Dienstes
    gehalten_von: str | None          # Titel der begonnenen Arbeit, für die es nicht weicht
    steckbrief: Steckbrief             # wofür es gemacht ist, was es kann, wie es sich verhält (PROTOKOLL 4.8)
    instanzen_hoechstens: int          # so viele Instanzen darf die Leitstelle starten
    zusatz: bool                       # weitere Instanz: weicht bei Speichermangel zuerst
    ladesperre_bis_s: float | None
    ladesperre_grund: str
    sperre: str | None                 # vom Dienst gesperrt (Speicherabbruch im Maschinenraum): der Grund
    fehlt: str | None = None           # das Modell fehlt beim Dienst (Modellprüfung im Maschinenraum): der Grund; für Apps unsichtbar
    zu_gross: str | None = None        # größer als das Budget seines Rechners: wird dort nie geladen, mit Grund (LS-38)
    ruhezeit_s: float = 60.0           # so lange nach dem letzten Auftrag bleibt es geladen (eigene oder "Entladen nach", HELF-521)
    ruhezeit_eigen: bool = False       # von Hand für dieses Modell gesetzt, sonst die Vorgabe des Regelwerks


class AuftragSicht(BaseModel):
    kennung: str
    anwendung: str
    faehigkeit: Faehigkeit
    prioritaet: int
    titel: str
    zustand: Auftragszustand
    begruendung: str
    modell: str | None
    familie_wunsch: str | None
    dienst: str | None
    knoten: str | None
    extern: bool
    eingang_s: float
    start_s: float | None
    voraussichtlich_s: float | None
    umgeleitet: int
    auslaufend: bool
    art: Auftragsart = Auftragsart.EINZEL   # Einzel oder Masse, wie die App ihn meldet (LS-24)
    wichtig: bool = False             # vom Nutzer als wichtig markiert (LS-23)
    schritte: list[Schritt]


class AnwendungSicht(BaseModel):
    kennung: str
    name: str
    prioritaet: int
    faehigkeiten: list[Faehigkeit]
    zonen: list[Zone]
    extern_erlaubt: bool
    gleichzeitig: int
    docker_projekte: list[str]         # ihre Container im Docker-Rechner: Compose-Projekte oder Containernamen
    bildarchiv: bool                   # holt erzeugte Bilder anderer Anwendungen ab (Bildablage)
    schleifenwaechter: bool            # Antwortströme auf Satzschleifen prüfen und abbrechen
    gesperrt: bool
    sperrgrund: str
    angelegt_s: float


class Meldung(BaseModel):
    zeit_s: float
    text: str


class PruefungSicht(BaseModel):
    """Offenes Prüffenster (LS-20): wer durchkommt, bis wann, Probewerte."""

    anwendung: str
    anwendung_kennung: str
    seit_s: float
    bis_s: float
    grund: str
    durchlass: list[Faehigkeit]
    akku_probe: dict[str, int]          # Rechnerkennung -> Probewert


class Lagebild(BaseModel):
    version: str
    zeit_s: float
    modus: Betriebsmodus
    hintergrund_erlaubt: bool
    lage: Lage
    lage_grund: str
    automatik: Automatik
    regelwerk: Regelwerk               # alle Regelwerte, zur Anzeige und Erklärung neben dem, worauf sie wirken
    knoten: list[KnotenSicht]
    dienste: list[DienstSicht]
    modelle: list[ModellSicht]
    auftraege: list[AuftragSicht]
    anwendungen: list[AnwendungSicht]
    pruefung: PruefungSicht | None = None
    uebersetzer: UebersetzerSicht | None = None   # Anschluss des Übersetzers; None: nicht eingerichtet
    massnahmen: list[Massnahme]
    meldungen: list[Meldung]


def dienst_sicht(b: Betrieb, d: DienstEintrag) -> DienstSicht:
    v = b.verbund
    k = v.dienste.get(d.kennung)            # fehlt nur in dem Augenblick, in dem ein Dienst entfernt wird
    frei = v.frei(d.kennung) if k else Frei()
    return DienstSicht(kennung=d.kennung, name=d.name, art=d.art.value, adresse=d.adresse, knoten=d.knoten, extern=d.extern,
                       zustand=k.zustand if k else Dienstzustand.NICHT_ERREICHBAR, steuerbar=b.steuerbar.get(d.kennung, False),
                       meldung=b.dienst_meldung.get(d.kennung, ""), plaetze=d.plaetze, zugang=d.zugang_geheim is not None,
                       anfragen_je_minute=d.anfragen_je_minute, token_ein_je_minute=d.token_ein_je_minute, token_aus_je_minute=d.token_aus_je_minute,
                       nutzung=v.nutzung(d.kennung) if k else Nutzung(), frei_in_s=frei.in_s, frei_grund=frei.grund,
                       gesperrt_bis_s=k.gesperrt_bis_s if k else None,
                       fehlschlaege=b.pruefstand[d.kennung].fehlschlaege if d.kennung in b.pruefstand else 0,
                       naechste_pruefung_s=None if d.kennung in b.adapter and b.adapter[d.kennung].meldet_sich_selbst
                       else b.pruefstand[d.kennung].naechste_s if d.kennung in b.pruefstand else None,
                       abgleich_s=d.abgleich_s, abgleich_vorgabe_s=b.abgleich_vorgabe_s(d),
                       einbettung_instanzen=d.einbettung_instanzen, einbettung_spielraum_gb=d.einbettung_spielraum_gb, aenderbar=list(AENDERBAR[d.art]))


def lagebild(b: Betrieb) -> Lagebild:
    v = b.verbund
    r = v.regelwerk
    knoten = []
    for k in v.knoten.values():
        e = b.knoten[k.kennung]
        av = b.agenten.verbindung(k.kennung)
        agent = AgentSicht(schluessel=e.agent_fingerabdruck is not None, verbunden=av is not None, seit_s=av.seit_s if av else None,
                           betriebssystem=av.anmeldung.betriebssystem if av else None, version=av.anmeldung.agent_version if av else None,
                           messwege=list(av.anmeldung.messwege) if av else [], messzeit_s=av.messzeit_s if av else None,
                           messwerte=av.messwerte if av else None)
        knoten.append(KnotenSicht(kennung=k.kennung, name=k.name, adresse=e.adresse, zone=k.zone, speicher_gb=k.speicher_gb, system_gb=k.system_gb,
                                  budget_gb=round(v.budget_gb(k.kennung), 2), geladen_gb=round(v.geladen_gb(k.kennung), 2),
                                  frei_gb=round(v.frei_gb(k.kennung), 2), belegt_anteil=round(v.belegt_anteil(k.kennung), 3), erreichbar=k.erreichbar,
                                  zustand=k.zustand, schlaeft_seit_s=k.schlaeft_seit_s, budget_fest_gb=k.budget_fest_gb, hintergrund_von=e.hintergrund_von, hintergrund_bis=e.hintergrund_bis,
                                  bevorzugt_fuer=[f for f in Faehigkeit if f in k.bevorzugt_fuer], akku_gesperrt=k.akku_gesperrt, akku_probe=v.akku_probewert(k.kennung), hintergrund_lage=k.hintergrund_lage_grund, agent=agent,
                                  fremde=fremde_sicht(av.fremde if av else Fremdzugriffe(beobachtet=False), b.laeufer_direkt(k.kennung)),
                                  last=last_sicht(v, k), speicherlage=v.speicherlage(k.kennung)))
    dienste = [dienst_sicht(b, d) for d in b.dienste.values()]
    modelle = [ModellSicht(kennung=m.kennung, name=m.name, aufgabe=m.aufgabe, familie=m.familie, dienst=m.dienst, knoten=v.dienste[m.dienst].knoten if m.dienst in v.dienste else None,
                           faehigkeiten=sorted(m.faehigkeiten, key=lambda f: f.value), gb=m.gb, gb_jetzt=m.gb_jetzt, parameter_mrd=m.parameter_mrd, zustand=m.zustand,
                           geschuetzt=m.geschuetzt, geladen_seit_s=m.geladen_seit_s, letzte_nutzung_s=m.letzte_nutzung_s,
                           auftraege_aktiv=m.auftraege_aktiv, belegt=len(v.belegung(m.kennung)), plaetze=v.plaetze(m), nutzung=v.nutzung(m.dienst, m.familie),
                           gehalten_von=w.titel if (w := v.arbeit_haelt(m.kennung)) else None, steckbrief=b.steckbrief(m), instanzen_hoechstens=m.instanzen_hoechstens, zusatz=m.zusatz,
                           ladesperre_bis_s=m.ladesperre_bis_s, ladesperre_grund=m.ladesperre_grund, sperre=m.sperre, fehlt=m.fehlt,
                           zu_gross=zu_gross(v, m), ruhezeit_s=v.entladen_nach_s(m), ruhezeit_eigen=m.familie in v.ruhezeiten)
               for m in sorted(v.modelle.values(), key=lambda x: (x.dienst, -x.gb))]
    auftraege = []
    for a in sorted(v.auftraege.values(), key=lambda x: x.eingang_s):
        lauf = b.laeufe.get(a.kennung)
        m = v.modelle.get(a.modell or "")
        auftraege.append(AuftragSicht(kennung=a.kennung, anwendung=a.anwendung, faehigkeit=a.faehigkeit, prioritaet=int(a.prioritaet),
                                      titel=lauf.titel if lauf else "", zustand=a.zustand, begruendung=a.begruendung, modell=m.name if m else None,
                                      familie_wunsch=a.festes_modell, dienst=a.dienst, knoten=a.knoten, extern=a.extern, eingang_s=a.eingang_s,
                                      start_s=a.start_s, voraussichtlich_s=a.voraussichtlich_s, umgeleitet=a.umgeleitet,
                                      auslaufend=bool(lauf and lauf.danach_sperren), art=a.art, wichtig=a.wichtig,
                                      schritte=list(lauf.schritte) if lauf else []))
    anwendungen = [AnwendungSicht(kennung=x.kennung, name=x.name, prioritaet=int(x.prioritaet), faehigkeiten=sorted(x.faehigkeiten, key=lambda f: f.value),
                                  zonen=sorted(x.zonen, key=lambda z: z.value), extern_erlaubt=x.extern_erlaubt, gleichzeitig=x.gleichzeitig,
                                  docker_projekte=list(x.docker_projekte), bildarchiv=x.bildarchiv,
                                  schleifenwaechter=x.schleifenwaechter, gesperrt=x.gesperrt, sperrgrund=x.sperrgrund, angelegt_s=x.angelegt_s)
                   for x in b.anwendungen.values()]
    return Lagebild(version=version(), zeit_s=b.uhr.jetzt(), modus=v.betriebsmodus, hintergrund_erlaubt=v.hintergrund_erlaubt,
                    lage=b.kern.lage, lage_grund=b.kern.lage_grund, automatik=r.automatik, regelwerk=r,
                    knoten=knoten, dienste=dienste, modelle=modelle, auftraege=auftraege, anwendungen=anwendungen, pruefung=pruefung_sicht(b),
                    uebersetzer=b.uebersetzer.sicht if b.uebersetzer else None,
                    massnahmen=list(b.massnahmen)[:20], meldungen=[Meldung(zeit_s=z, text=t) for z, t in list(b.meldungen)[:30]])


def pruefung_sicht(b: Betrieb) -> PruefungSicht | None:
    v = b.verbund
    f = v.prueffenster
    if f is None or not v.pruefung_offen:
        return None
    app = v.anwendungen.get(f.anwendung)
    return PruefungSicht(anwendung=app.name if app else f.anwendung, anwendung_kennung=f.anwendung, seit_s=f.seit_s, bis_s=f.bis_s,
                         grund=f.grund, durchlass=list(v.regelwerk.pruefung_durchlass), akku_probe=dict(f.akku_probe))
