"""Fachmodell der Leitstelle: Knoten, Dienste, Modelle, Anwendungen, Aufträge, Regelwerk, Maßnahmen.

Alles Pydantic, nichts als rohes Dict. Der Verbund ist das Aggregat, über das Zuteiler,
Speicherplaner und Umschichter arbeiten. Zeiten sind Sekunden seit Start (float), damit der
Kern ohne echte Uhr läuft und im Schein-Verbund deterministisch bleibt.
"""

from __future__ import annotations

from pydantic import BaseModel, Field

from .fenster import Bedarf, Frei, Gesendet, Nutzung, Tokenbuchung, aufraeumen, frei_in_s, im_fenster, nutzung, zahl
from . import speicherlage
from .regelwerk import Regelwerk
from .speicherlage import Entladung, Speicherlage, Speichermessung
from .werte import (
    IM_SPEICHER,
    OFFENE_ZUSTAENDE,
    WARTENDE_ZUSTAENDE,
    WORT,
    Auftragsart,
    Auftragszustand,
    Betriebsmodus,
    Dienstzustand,
    Faehigkeit,
    Hintergrundstufe,
    Knotenzustand,
    Laeuferrolle,
    Massnahmenart,
    Massnahmenzustand,
    Modellzustand,
    Prioritaet,
    Zone,
)


class Prozesslast(BaseModel):
    """Ein Prozess des Modell-Läufers eines Rechners (knoten.last), so weit die Regeln ihn brauchen (ZUSAMMENSPIEL Z6)."""

    pid: int
    name: str
    rolle: Laeuferrolle
    modelldatei: str = ""
    gb: float | None = None
    cpu_prozent: float | None = None  # letzte Messung, Prozent eines Kerns; leer bei der ersten Messung eines Prozesses
    ueber_seit_s: float | None = None # erste Messung der ununterbrochenen Reihe bis jetzt mit mindestens laeufer_schwelle_prozent
    beenden_s: float | None = None    # seit dann lässt die Leitstelle ihn beenden (Regel oder von Hand); er löst nicht erneut aus


class Appteillast(BaseModel):
    """Ein laufender nativer Teil einer App des Stellwerks (knoten.last), vom Stellwerk gestartet, kein KI-Dienst."""

    app: str
    app_name: str
    teil: str
    name: str
    pids: list[int] = Field(default_factory=list)
    cpu_prozent: float | None = None  # Prozent eines Kerns; leer bei der ersten Messung
    gb: float | None = None


class Appslast(BaseModel):
    """Die Apps des Stellwerks auf einem Rechner, wie sein Maschinenraum sie meldet. Ohne `gemessen` sagt `teile`
    nichts; `meldung` sagt, warum (Stellwerk antwortet nicht, ältere Fassung ohne Prozessnummern)."""

    gemessen: bool
    meldung: str = ""
    teile: list[Appteillast] = Field(default_factory=list)

    @property
    def gb(self) -> float:
        return sum(t.gb or 0.0 for t in self.teile)


class Containerlast(BaseModel):
    """Ein laufender Container im Docker-Rechner eines Rechners."""

    name: str
    projekt: str = ""                 # Compose-Projekt; leer: ohne Compose gestartet
    cpu_prozent: float | None = None  # Prozent eines Kerns des Docker-Rechners
    gb: float | None = None


class Dockerlast(BaseModel):
    """Der Docker-Rechner eines Rechners (die virtuelle Maschine der Container). Ohne `gemessen` sagt der Rest nichts."""

    gemessen: bool
    kerne: int | None = None
    speicher_gb: float | None = None
    container: list[Containerlast] = Field(default_factory=list)


class Rechnerlast(BaseModel):
    """Was der Maschinenraum eines Rechners über die Last meldet (knoten.last), mit Verlauf (ZUSAMMENSPIEL Z6). Zwei
    Maße im Fenster der Frist: die Fremdlast (ohne Läufer, Dienste des Maschinenraums, Apps des Stellwerks und ohne die
    Container des Docker-Rechners, Anteil aller Kerne) und die Docker-Last (Container ohne die von Anwendungen mit
    Hintergrundarbeit, Anteil des Docker-Rechners)."""

    zeit_s: float                     # letzte Meldung
    gemessen: bool                    # falsch: die Liste der Läufer-Prozesse sagt nichts (kein lsof, kein Läufer)
    kerne: int
    prozesse: list[Prozesslast] = Field(default_factory=list)
    fremd: list[tuple[float, float]] = Field(default_factory=list)   # (Zeit, Fremdlast in Prozent) je Messung im Fenster, älteste zuerst
    apps: Appslast | None = None      # None: der Maschinenraum meldet keine Apps (kein Stellwerk eingetragen, ältere Fassung)
    docker: Dockerlast | None = None  # None: der Maschinenraum meldet keinen Docker-Rechner (abgeschaltet, ältere Fassung)
    docker_last: list[tuple[float, float]] = Field(default_factory=list)   # (Zeit, Docker-Last in Prozent) je Messung im Fenster

    def fremd_mittel(self, jetzt_s: float, frist_s: float) -> float | None:
        """Gleitendes Mittel der Fremdlast über die Frist; None ohne Messung darin."""
        return _mittel(self.fremd, jetzt_s, frist_s)

    def docker_mittel(self, jetzt_s: float, frist_s: float) -> float | None:
        """Gleitendes Mittel der Docker-Last über die Frist; None ohne Messung darin."""
        return _mittel(self.docker_last, jetzt_s, frist_s)


def _mittel(reihe: list[tuple[float, float]], jetzt_s: float, frist_s: float) -> float | None:
    werte = [w for t, w in reihe if jetzt_s - t <= frist_s]
    return sum(werte) / len(werte) if werte else None


class Prueffenster(BaseModel):
    """Abnahme im Betrieb (LS-20): solange es offen ist, bekommt nur die Anwendung der Abnahme neue Arbeit; Fähigkeiten aus
    "Durchlass in der Prüfung" (Vorgabe Sprachausgabe) laufen weiter, alles andere wartet mit Grund. Laufendes rechnet zu
    Ende. Es schließt von selbst nach seiner Frist und lebt nur im Speicher (ein Neustart schließt es)."""

    anwendung: str                     # Kennung der Anwendung, die durchkommt
    seit_s: float
    bis_s: float
    grund: str = ""
    akku_probe: dict[str, int] = Field(default_factory=dict)   # Knoten -> Probewert des Akkus, nur solange das Fenster offen ist
    akku_sperre_vorher: dict[str, bool] = Field(default_factory=dict)   # Sperre vor dem ersten Probewert, kommt danach zurück


class Knoten(BaseModel):
    kennung: str
    name: str
    zone: Zone
    speicher_gb: float
    system_gb: float = 6.0            # was System und andere Programme belegen (Messwert des Agenten)
    erreichbar: bool = True           # bleibt falsch, solange er schläft: alle Filter gelten unverändert
    schlaeft_seit_s: float | None = None                 # hat sich schlafen gelegt (knoten.schlaeft); None: wach
    hintergrund_fenster: tuple[int, int] | None = None   # Stunden (von, bis), in denen Hintergrundarbeit hierher darf
    budget_fest_gb: float | None = None                  # von Hand gesetztes Budget; sonst Gesamtspeicher minus Reserve
    last: Rechnerlast | None = None                      # knoten.last seines Maschinenraums; None: keine Meldung (keiner, ältere Fassung)
    laeufer_umgehungen: list[str] = Field(default_factory=list)   # wer den Läufer am Leitstand vorbei anspricht (nach der Deutung)
    hintergrund_stufe: Hintergrundstufe = Hintergrundstufe.FREI   # Regel "Hintergrund bei Rechnerlast"
    hintergrund_grund: str = ""
    vorrang_zuletzt_s: float | None = None    # zuletzt lief oder wartete hier Arbeit mit Vorrang (Regelwerk "Vorrang auf dem Rechner")
    andere_arbeit_ende_s: float | None = None # Ende des letzten Auftrags hier, der nicht nur bei Ruhe läuft (Ruhe je Rechner, LS-16)
    bevorzugt_fuer: set[Faehigkeit] = Field(default_factory=set)   # Rolle: Arbeit dieser Fähigkeiten zuerst hierher (LS-16)
    akku_prozent: int | None = None           # Ladestand, der gilt: gemessen oder im Prüffenster der Probewert (LS-11, LS-20)
    akku_gemessen: int | None = None          # Ladestand laut Maschinenraum; bleibt neben einem Probewert erhalten
    akku_gesperrt: bool = False               # unter der Grenze: keine neuen Aufträge, bis der Akku wieder über "wieder Arbeit ab" ist
    hintergrund_seit_s: float | None = None
    hintergrund_lage_grund: str = ""         # Regel "Hintergrund bei Lage" je Rechner: nicht leer heißt angehalten, mit Grund
    # Ladeprüfung (LS-38, kern/speicherlage.py): Grafikgrenze laut Maschinenraum (bleibt nach dem Trennen, sie gehört zum
    # Gerät); ob der Rechner Speicher und Grafik teilt (None: unbekannt, noch kein Maschinenraum gemeldet); die letzte
    # Messung (fehlt ohne Verbindung) und was die Leitstelle gerade entlädt
    grafik_grenze_gemessen_gb: float | None = None
    grafik_gemeinsam: bool | None = None
    maschinenraum: bool = False               # ein Maschinenraum ist eingetragen (Schlüssel vergeben): ohne gültige Messung keine Ladung
    messung: Speichermessung | None = None
    entladungen: list[Entladung] = Field(default_factory=list)

    @property
    def schlaeft(self) -> bool:
        return self.schlaeft_seit_s is not None

    @property
    def zustand(self) -> Knotenzustand:
        if self.schlaeft:
            return Knotenzustand.SCHLAEFT
        return Knotenzustand.ERREICHBAR if self.erreichbar else Knotenzustand.NICHT_ERREICHBAR


ART_MASCHINENRAUM = "agent"          # Adapterart der Dienste, die ein Maschinenraum startet und anhält


class Dienst(BaseModel):
    kennung: str
    name: str
    knoten: str | None                # None = externer Anbieter
    art: str
    faehigkeiten: set[Faehigkeit]
    zustand: Dienstzustand = Dienstzustand.BEREIT
    installiert: bool = True
    startzeit_s: float = 3.0          # Vorgabe ohne Messung
    extern: bool = False
    plaetze: int = 1                  # gleichzeitige Aufträge je Modell
    anfragen_je_minute: int | None = None   # Grenzen des Anbieters je Minute (gleitend, je Schlüssel); die Leitstelle hält sie ein
    token_ein_je_minute: int | None = None
    token_aus_je_minute: int | None = None
    gesendet: list[Gesendet] = Field(default_factory=list)       # gesendete Anfragen im gleitenden Fenster (kern/fenster.py)
    token: list[Tokenbuchung] = Field(default_factory=list)      # Token je Anfrage, geschätzt oder echt
    gesperrt_bis_s: float | None = None     # nach Überlast des Dienstes (429, extern auch 5xx)
    einbettung_instanzen: int = 1           # so viele Instanzen je Einbettungsmodell darf die Leitstelle laden (Modell-Läufer)
    einbettung_spielraum_gb: float = 4.0    # so viel bleibt im Budget des Rechners frei, wenn sie Einbettungsinstanzen lädt

    @property
    def nutzbar(self) -> bool:
        return self.zustand == Dienstzustand.BEREIT

    @property
    def maschinenraum(self) -> bool:
        """Programme im Maschinenraum eines Rechners: Laden heißt Starten, Entladen heißt Anhalten."""
        return self.art == ART_MASCHINENRAUM


class Modell(BaseModel):
    kennung: str
    name: str
    aufgabe: str = ""                 # klein hinter dem Namen ("Whisper Large V3 · Spracherkennung"), vom Dienst gemeldet
    dienst: str
    familie: str                      # gleiches Modell auf mehreren Diensten trägt dieselbe Familie
    faehigkeiten: set[Faehigkeit]     # ein Textmodell kann auch übersetzen; eine Instanz, ein Speicherblock
    gb: float                         # Bedarf: damit wird geplant
    parameter_mrd: float
    zustand: Modellzustand = Modellzustand.FREI
    instanzen_hoechstens: int = 1     # so viele Instanzen darf die Leitstelle starten (Dienstdatei des Maschinenraums)
    zusatz: bool = False              # weitere Instanz (<familie>.<n>): weicht bei Speichermangel vor allen anderen
    schutz_vorgabe: bool | None = None  # vom Dienst vorgegeben (zum Beispiel Maschinenraum); geht der Regel vor
    gb_jetzt: float | None = None     # tatsächlich belegt, wenn gemessen; sonst gilt gb
    geladen_seit_s: float | None = None
    letzte_nutzung_s: float | None = None
    auftraege_aktiv: int = 0
    plaetze: int | None = None        # gleichzeitige Aufträge, wenn der Dienst es je Modell meldet; sonst die des Dienstes
    plaetze_je_anwendung: int | None = None   # davon höchstens so viele für eine Anwendung (Dienstdatei, MR-19); None: ohne Grenze
    # Hat der Dienst das Laden abgelehnt (zu wenig Speicher, Fehler), wird bis dahin kein neuer Versuch geplant
    ladesperre_bis_s: float | None = None
    ladesperre_grund: str = ""
    # Von Anwendungen beantragte Zeit über den letzten Auftrag hinaus (Kopf X-Leitstelle-Halten, HELF-265), je Anwendung bis wann
    halten: dict[str, float] = Field(default_factory=dict)
    # Vom Dienst gesperrt (der Maschinenraum hat ihn wegen Speicher beendet): kein Kandidat, Aufträge enden mit
    # `dienst_gesperrt`, bis ein Mensch die Sperre dort aufhebt
    sperre: str | None = None
    # Das Modell fehlt beim Dienst (Modellprüfung im Maschinenraum): kein Kandidat, für Apps unsichtbar, eine Anfrage
    # endet sofort mit `modell_nicht_vorhanden`; kommt es zurück, ist es ohne Eingriff wieder da (LS-34)
    fehlt: str | None = None

    @property
    def geschuetzt(self) -> bool:
        """Nur der Dienst schützt ein Modell (im Maschinenraum: "Leitstelle darf nicht anhalten"). Größe, Art und
        Einbettung schützen nicht mehr (Arbeitslogik 07.11.2026, LS-14): alles weicht und wird nach Leerlauf entladen."""
        return bool(self.schutz_vorgabe) and not self.zusatz

    def gehalten(self, jetzt: float) -> bool:
        """Hat eine Anwendung beantragt, dass es jetzt noch geladen bleibt? Gilt nur gegen das Entladen nach Leerlauf."""
        return any(bis > jetzt for bis in self.halten.values())

    @property
    def belegt_gb(self) -> float:
        """Was das Modell gerade wirklich belegt: gemessen, sonst seine Größe."""
        return self.gb_jetzt if self.gb_jetzt is not None else self.gb

    @property
    def speicherbedarf_gb(self) -> float:
        """Mindestens den Bedarf reservieren; ein höherer gemessener Verbrauch bleibt vollständig berücksichtigt."""
        return max(self.gb, self.belegt_gb) if self.im_speicher else self.gb

    def ladbar(self, jetzt_s: float) -> bool:
        """Darf jetzt ein Ladeversuch geplant werden? Nein, solange die Ladesperre läuft."""
        return self.ladesperre_bis_s is None or self.ladesperre_bis_s <= jetzt_s

    @property
    def im_speicher(self) -> bool:
        return self.zustand in IM_SPEICHER


class Anwendung(BaseModel):
    kennung: str
    name: str
    prioritaet: Prioritaet = Prioritaet.NORMAL
    faehigkeiten: set[Faehigkeit]
    zonen: set[Zone] = Field(default_factory=lambda: {Zone.HEIM})
    extern_erlaubt: bool = False
    gleichzeitig: int = 4
    docker_projekte: list[str] = Field(default_factory=list)   # ihre Container im Docker-Rechner: Compose-Projekte oder Containernamen


class Auftrag(BaseModel):
    kennung: str
    anwendung: str
    faehigkeit: Faehigkeit
    prioritaet: Prioritaet
    art: Auftragsart = Auftragsart.EINZEL   # Einzel oder Masse, sagt die App (Kopf X-Leitstelle-Art, LS-24)
    wichtig: bool = False             # der Nutzer hat ihn in der App als wichtig markiert: geht allem vor (LS-23)
    eingang_s: float
    zustand: Auftragszustand = Auftragszustand.EINGEREIHT
    festes_modell: str | None = None  # Familie, die die Anwendung verlangt; ohne sie lehnt der Zuteiler ab (modell_fehlt)
    alternativen: list[str] = Field(default_factory=list)   # Familien, die die Anwendung dazu nennt, in ihrer Reihenfolge: ihre Ausweichliste
    modell: str | None = None
    dienst: str | None = None
    knoten: str | None = None
    laufzeit_s: float = 20.0          # wahre Dauer (nur der Schein-Verbund kennt sie; die Leitstelle schätzt)
    fortschritt_s: float = 0.0
    start_s: float | None = None
    ende_s: float | None = None
    umgeleitet: int = 0
    anhaltbar: bool = True
    begruendung: str = ""
    extern: bool = False
    # vom Zuteiler gesetzt, damit die Regeln wissen, worauf ein Auftrag wartet
    wartet_auf_familie: str | None = None
    wartet_auf_knoten: str | None = None
    # vom Zuteiler gesetzt: der Auftrag darf gerade gar nicht zugeteilt werden (Hintergrund angehalten oder gedrosselt,
    # Vorrang, Akku, freigehaltener Rechner, Prüffenster, Hauptregler); er hält sein Modell dann nur gegen Leerlauf, nicht
    # gegen den Bedarf anderer (Verbund.wartende_auf_familie)
    zuteilung_gesperrt: bool = False
    schlafende_knoten: list[str] = Field(default_factory=list)   # abgelehnt, weil diese Rechner schlafen (rechner_schlaeft)
    voraussichtlich_s: float | None = None
    teilergebnis: bool = False
    grund: str | None = None          # Wort aus PROTOKOLL.md Abschnitt 7, wenn abgelehnt oder abgebrochen
    arbeit: str | None = None         # Arbeit der Anwendung, zu der die Anfrage gehört (Kopf X-Leitstelle-Arbeit)
    extern_familien: list[str] = Field(default_factory=list)   # Erlaubnisliste der App für externe Modelle (Kopf X-Leitstelle-Extern)
    feste_instanz: str | None = None  # Folgeaufruf an genau diese Modellinstanz (Kopf X-Leitstelle-Instanz)
    rechner_wunsch: list[str] = Field(default_factory=list)   # Rechner, die die App bevorzugt, in ihrer Reihenfolge (Kopf X-Leitstelle-Rechner, LS-28): ein Wunsch, die Leitstelle weicht aus
    halten_s: float | None = None     # so lange soll das Modell nach diesem Auftrag bleiben (Kopf X-Leitstelle-Halten, HELF-265); None: nichts beantragt
    token_ein_geschaetzt: int = 0     # aus der Länge der Anfrage, für die Grenzen je Minute; nach der Antwort zählt der echte Verbrauch
    token_aus_geschaetzt: int = 0     # höchstens so viele verlangt die Anfrage (max_tokens); 0: nicht bekannt

    @property
    def bedarf(self) -> Bedarf:
        """Was der Auftrag von den Grenzen seines Dienstes je Minute braucht: eine Anfrage und seine Token."""
        return Bedarf(anfragen=1, token_ein=self.token_ein_geschaetzt, token_aus=self.token_aus_geschaetzt)

    @property
    def offen(self) -> bool:
        return self.zustand in OFFENE_ZUSTAENDE

    @property
    def wartet(self) -> bool:
        return self.zustand in WARTENDE_ZUSTAENDE


class Arbeit(BaseModel):
    """Eine Arbeit einer Anwendung, die aus vielen Anfragen besteht (etwa eine Vertonung: Hören, Übersetzen, Sprechen;
    Kopf X-Leitstelle-Arbeit). Ab der zweiten Anfrage gilt sie als begonnen: Modelle, die sie in der Frist genutzt hat,
    entlädt die Leitstelle nicht für andere (Nutzer 18.10.2026: "Begonnenes nicht wegnehmen")."""

    kennung: str                      # Anwendung und Kennung der App, "anwendung:arbeit"
    anwendung: str
    titel: str
    beginn_s: float
    anfragen: int = 0
    modelle: dict[str, float] = Field(default_factory=dict)   # Modellkennung -> letzte Nutzung (Ende der Anfrage)


class Massnahme(BaseModel):
    kennung: str
    art: Massnahmenart
    zustand: Massnahmenzustand
    regel: str
    zeit_s: float
    grund: str
    gewinn_s: float = 0.0
    aufwand_s: float = 0.0
    schritte: list[str] = Field(default_factory=list)
    auftraege: list[str] = Field(default_factory=list)
    knoten: str | None = None
    modell: str | None = None         # Modellfamilie
    richtung: str | None = None       # laden, entladen, umleiten (Hauptrichtung)
    bewegungen: list[str] = Field(default_factory=list)   # "laden:familie@knoten", "entladen:familie@knoten" für den Flatterschutz


class Ruhe(BaseModel):
    """Ob Arbeit "nur bei Ruhe" gerade ein Modell bekommen darf, mit Grund und, wenn nur die Ruhezeit fehlt, wie lange noch."""

    frei: bool
    grund: str = ""
    in_s: float | None = None


class Verbund(BaseModel):
    """Der ganze Zustand, über den der Kern entscheidet."""

    knoten: dict[str, Knoten] = Field(default_factory=dict)
    dienste: dict[str, Dienst] = Field(default_factory=dict)
    modelle: dict[str, Modell] = Field(default_factory=dict)
    anwendungen: dict[str, Anwendung] = Field(default_factory=dict)
    auftraege: dict[str, Auftrag] = Field(default_factory=dict)
    arbeiten: dict[str, Arbeit] = Field(default_factory=dict)
    regelwerk: Regelwerk = Field(default_factory=Regelwerk)
    betriebsmodus: Betriebsmodus = Betriebsmodus.NORMAL
    hintergrund_erlaubt: bool = True  # Schalter am Hauptregler: aus heißt ohne Ausnahme angehalten
    hintergrund_knoten_bevorzugt: str | None = None
    zeit_s: float = 0.0
    stunde: int = 12                  # Uhrzeit für Zeitfenster
    massnahmen: list[Massnahme] = Field(default_factory=list)
    ereignisse: list[str] = Field(default_factory=list)
    prueffenster: Prueffenster | None = None   # Abnahme im Betrieb (LS-20)
    # Ruhezeit je Modellfamilie, von Hand in der Oberfläche (HELF-521): so lange nach dem letzten Auftrag bleibt es geladen,
    # statt "Entladen nach" aus dem Regelwerk; etwa länger für den Vektorspeicher, damit eine Suchsitzung ihn nicht dauernd lädt
    ruhezeiten: dict[str, float] = Field(default_factory=dict)

    # ── Nachschlagen ─────────────────────────────────────────────────────
    def entladen_nach_s(self, m: Modell) -> float:
        """Ruhezeit eines Modells: die eigene seiner Familie (von Hand), sonst "Entladen nach" aus dem Regelwerk."""
        return self.ruhezeiten.get(m.familie, self.regelwerk.entladen_nach_s)

    def dienste_auf(self, knoten: str) -> list[Dienst]:
        return [d for d in self.dienste.values() if d.knoten == knoten]

    def modelle_auf(self, knoten: str) -> list[Modell]:
        dienste = {d.kennung for d in self.dienste_auf(knoten)}
        return [m for m in self.modelle.values() if m.dienst in dienste]

    def modelle_von(self, dienst: str) -> list[Modell]:
        return [m for m in self.modelle.values() if m.dienst == dienst]

    def knoten_von_dienst(self, dienst: str) -> Knoten | None:
        k = self.dienste[dienst].knoten
        return self.knoten[k] if k else None

    def auf_schlafendem(self, dienst: str) -> bool:
        """Liegt der Dienst auf einem Rechner, der schläft? Externe Anbieter schlafen nie."""
        d = self.dienste.get(dienst)
        k = self.knoten.get(d.knoten) if d and d.knoten else None
        return k is not None and k.schlaeft

    def geladen_gb(self, knoten: str) -> float:
        """Verplanter Speicher der Modelle im Speicher (Bedarf)."""
        return sum(m.speicherbedarf_gb for m in self.modelle_auf(knoten) if m.im_speicher)

    def belegt_bekannt_gb(self, knoten: str) -> float:
        """Was die bekannten Modelle gerade wirklich belegen; Grundlage, um den Rest dem System zuzurechnen."""
        return sum(m.belegt_gb for m in self.modelle_auf(knoten) if m.im_speicher)

    def budget_gb(self, knoten: str) -> float:
        """Speicher, den Modelle auf dem Rechner zusammen höchstens belegen dürfen (kern/speicherlage.py)."""
        return speicherlage.budget(self.knoten[knoten], self.regelwerk).gb

    def speicherlage(self, knoten: str, ausser: str | None = None) -> Speicherlage:
        return speicherlage.lage(self, knoten, ausser)

    def frei_gb(self, knoten: str) -> float:
        """Was für eine neue Ladung frei ist: gemessen, ohne gültige Messung rechnerisch (HELF-724)."""
        return speicherlage.lage(self, knoten).frei_gb

    def belegt_anteil(self, knoten: str) -> float:
        k = self.knoten[knoten]
        return min(1.0, (k.system_gb + self.belegt_bekannt_gb(knoten)) / k.speicher_gb) if k.speicher_gb else 0.0

    def offene_auftraege(self) -> list[Auftrag]:
        return [a for a in self.auftraege.values() if a.offen]

    def wartende_auftraege(self) -> list[Auftrag]:
        return [a for a in self.auftraege.values() if a.wartet]

    def laufende_auf_modell(self, modell: str) -> list[Auftrag]:
        return [a for a in self.auftraege.values() if a.zustand == Auftragszustand.LAEUFT and a.modell == modell]

    def plaetze(self, m: Modell) -> int:
        """Gleichzeitige Aufträge auf diesem Modell. Beim Maschinenraum bestimmt seine Dienstdatei die Plätze je Dienst
        (der Eintrag "Dienste auf ..." ist nur ein Behälter); bei anderen Diensten begrenzt ihr Eintrag nach oben, was
        das Modell meldet (etwa `parallel` des Modell-Läufers), damit eine bewusste Begrenzung gilt."""
        d = self.dienste[m.dienst]
        if d.maschinenraum:
            return m.plaetze or 1
        return min(d.plaetze, m.plaetze) if m.plaetze else d.plaetze

    # ── Grenzen je Minute (kern/fenster.py) ──────────────────────────────
    def anfrage_gesendet(self, dienst: str, zeit_s: float, familie: str | None = None) -> None:
        """Jede Anfrage an den Dienst (Arbeit, Wiederholung, Zustandsabfrage) zählt für seine Grenze, mit dem Modell, das sie nennt."""
        d = self.dienste.get(dienst)
        if d is not None:
            d.gesendet, d.token = aufraeumen(d.gesendet, d.token, zeit_s)
            d.gesendet.append(Gesendet(zeit_s=zeit_s, familie=familie))

    def token_vorbuchen(self, dienst: str, kennung: str, familie: str | None, ein: int, aus: int, zeit_s: float) -> None:
        """Vor dem Senden: die geschätzten Token zählen sofort (eine neue Buchung derselben Kennung ersetzt die alte)."""
        d = self.dienste.get(dienst)
        if d is not None:
            d.gesendet, d.token = aufraeumen(d.gesendet, d.token, zeit_s)
            d.token = [t for t in d.token if t.kennung != kennung] + [Tokenbuchung(kennung=kennung, familie=familie, zeit_s=zeit_s, ende_s=zeit_s,
                                                                                        token_ein=ein, token_aus=aus)]

    def token_abschliessen(self, dienst: str, kennung: str, zeit_s: float, ein: int | None = None, aus: int | None = None) -> None:
        """Nach der Antwort: der echte Verbrauch ersetzt die Schätzung (fehlt er, bleibt die Schätzung); Token heraus zählen
        ab jetzt."""
        d = self.dienste.get(dienst)
        for t in d.token if d is not None else []:
            if t.kennung == kennung and t.offen:
                t.token_ein = t.token_ein if ein is None else ein
                t.token_aus = t.token_aus if aus is None else aus
                t.ende_s, t.offen = zeit_s, False

    def token_streichen(self, dienst: str, kennung: str) -> None:
        """Der Anbieter hat die Anfrage mit Überlast abgelehnt: sie hat keine Token verbraucht."""
        d = self.dienste.get(dienst)
        if d is not None:
            d.token = [t for t in d.token if not (t.kennung == kennung and t.offen)]

    def nutzung(self, dienst: str, familie: str | None = None) -> Nutzung:
        """Anfragen und Token im gleitenden Fenster, für den ganzen Dienst (Schlüssel) oder ein Modell."""
        d = self.dienste[dienst]
        return nutzung(d.gesendet, d.token, self.zeit_s, familie)

    def frei(self, dienst: str, dazu: Bedarf | None = None) -> Frei:
        """Wann der Dienst Anfragen mit dem Bedarf `dazu` annimmt (Vorgabe: eine Anfrage) und welche Grenze bindet: Sperre
        nach Überlast, Anfragen, Token hinein und heraus je Minute. Es zählen das Fenster, zugeteilte und noch nicht gesendete
        Aufträge und `dazu` (in diesem Zuteillauf vergeben und die neue Anfrage)."""
        d = self.dienste[dienst]
        dazu = dazu if dazu is not None else Bedarf(anfragen=1)
        offen = sum((a.bedarf for a in self.auftraege.values() if a.dienst == dienst and a.zustand == Auftragszustand.ZUGETEILT), Bedarf()) + dazu
        jetzt = self.zeit_s
        kandidaten = [Frei(in_s=max(0.0, (d.gesperrt_bis_s or 0.0) - jetzt), grund="Dienst meldete Überlast")]
        if d.anfragen_je_minute:
            kandidaten.append(Frei(in_s=frei_in_s([(g.zeit_s, 1) for g in d.gesendet if im_fenster(g.zeit_s, jetzt)], offen.anfragen, d.anfragen_je_minute, jetzt),
                                   grund=f"Grenze von {zahl(d.anfragen_je_minute)} Anfragen je Minute erreicht"))
        if d.token_ein_je_minute:
            kandidaten.append(Frei(in_s=frei_in_s([(t.zeit_s, t.token_ein) for t in d.token if im_fenster(t.zeit_s, jetzt)], offen.token_ein,
                                                  d.token_ein_je_minute, jetzt),
                                   grund=f"Grenze von {zahl(d.token_ein_je_minute)} Token hinein je Minute erreicht"))
        if d.token_aus_je_minute:
            kandidaten.append(Frei(in_s=frei_in_s([(t.ende_s, t.token_aus) for t in d.token if im_fenster(t.ende_s, jetzt)], offen.token_aus,
                                                  d.token_aus_je_minute, jetzt),
                                   grund=f"Grenze von {zahl(d.token_aus_je_minute)} Token heraus je Minute erreicht"))
        engpass = max(kandidaten, key=lambda f: f.in_s)
        return Frei(in_s=round(engpass.in_s, 1), grund=engpass.grund if engpass.in_s > 0 else "")

    def anfrage_frei_in_s(self, dienst: str, dazu: Bedarf | None = None) -> float:
        """Sekunden, bis der Dienst Anfragen mit diesem Bedarf annimmt (0: jetzt); siehe `frei`."""
        return self.frei(dienst, dazu).in_s

    def belegung(self, modell: str) -> list[Auftrag]:
        """Aufträge, die das Modell halten: laufende und schon zugeteilte."""
        return [a for a in self.auftraege.values() if a.zustand in (Auftragszustand.LAEUFT, Auftragszustand.ZUGETEILT) and a.modell == modell]

    def instanzen(self, familie: str, knoten: str | None) -> list[Modell]:
        """Alle Instanzen einer Familie auf einem Knoten (Grundinstanz und weitere, auch ladende)."""
        return [m for m in self.modelle.values() if m.familie == familie and self.dienste[m.dienst].knoten == knoten]

    def extern_erlaubt(self, auftrag: Auftrag, modell: Modell) -> bool:
        """Daten verlassen das Heimnetz nur, wenn die Leitstelle der App die Zone extern erlaubt und die App das Modell
        selbst im Auftrag als Modell oder ausdrücklich geordnete Alternative verlangt. Eine allgemeine
        Erlaubnisliste ist keine Modellwahl."""
        app = self.anwendungen[auftrag.anwendung]
        return app.extern_erlaubt and Zone.EXTERN in app.zonen and self.verlangt(auftrag, modell.familie)

    def arbeit_haelt(self, modell: str, ausser: str | None = None) -> Arbeit | None:
        """Die begonnene Arbeit, die das Modell in der Frist genutzt hat; die fragende Arbeit selbst zählt nicht, sie
        darf eigene Modelle für ihren nächsten Schritt weichen lassen."""
        r = self.regelwerk
        for w in self.arbeiten.values():
            zuletzt = w.modelle.get(modell)
            if w.kennung != ausser and w.anfragen >= r.arbeit_ab_anfragen and zuletzt is not None and self.zeit_s - zuletzt < r.arbeit_frist_s:
                return w
        return None

    def arbeit_zaehlen(self, a: Auftrag, titel: str) -> None:
        """Eine neue Anfrage einer Arbeit."""
        if a.arbeit is None:
            return
        w = self.arbeiten.get(a.arbeit)
        if w is None:
            w = self.arbeiten[a.arbeit] = Arbeit(kennung=a.arbeit, anwendung=a.anwendung, titel=titel, beginn_s=self.zeit_s)
        w.anfragen += 1

    def arbeit_nutzte(self, a: Auftrag) -> None:
        """Ende einer Anfrage: ihr Modell gilt ab jetzt als zuletzt von der Arbeit genutzt."""
        w = self.arbeiten.get(a.arbeit or "")
        if w is not None and a.modell and a.start_s is not None:
            w.modelle[a.modell] = self.zeit_s

    def arbeiten_aufraeumen(self) -> None:
        """Arbeiten ohne offene Anfrage, deren letzte Nutzung länger als die Frist her ist, sind vorbei."""
        offen = {a.arbeit for a in self.auftraege.values() if a.offen and a.arbeit}
        frist = self.regelwerk.arbeit_frist_s
        for k in [k for k, w in self.arbeiten.items() if k not in offen and self.zeit_s - max(w.modelle.values(), default=w.beginn_s) >= frist]:
            del self.arbeiten[k]

    def wartende_auf_familie(self, familie: str) -> list[Auftrag]:
        """Wartende Aufträge, die diese Familie brauchen und deshalb ihre Modelle gegen das Entladen nach Leerlauf halten.

        Wie stark ein Wartender hält, hängt davon ab, ob er gerade zugeteilt werden darf:
        - wartet er auf Ruhe, hält er nichts (sonst blieben Modelle und weitere Instanzen für Arbeit geladen, die gerade
          gar nicht rechnen darf);
        - ist ihm die Zuteilung gerade gesperrt (`zuteilung_gesperrt`: Hintergrund angehalten oder gedrosselt, Vorrang, Akku,
          freigehaltener Rechner, Prüffenster, Hauptregler), hält er nur gegen Leerlauf, wie ein Antrag auf mehr Zeit; braucht
          ein anderer Auftrag den Platz, weicht das Modell trotzdem (`zuteilbare_wartende_auf_familie`);
        - sonst hält er auch gegen den Bedarf anderer."""
        return [a for a in self.wartende_auftraege()
                if a.zustand != Auftragszustand.WARTET_RUHE and a.festes_modell == familie]

    def zuteilbare_wartende_auf_familie(self, familie: str) -> list[Auftrag]:
        """Wartende, die ihr Modell auch gegen den Bedarf anderer halten (Speicherplaner): nur wer zugeteilt würde, sobald
        Platz oder Speicher da ist. Hielte ein gesperrter Wartender sein Modell, verklemmte es sich: Vordergrund wartet auf
        Speicher, den ein Modell belegt, das nur ein angehaltener Hintergrundauftrag hält, und angehalten ist der gerade,
        weil der Vordergrund auf Speicher wartet (Betrieb 22.12.2026). So geht der Vordergrund vor; der Hintergrund kommt
        danach und lädt sein Modell neu."""
        return [a for a in self.wartende_auf_familie(familie) if not a.zuteilung_gesperrt]

    # ── Arbeit nur bei Ruhe (Regelwerk, Gruppe "Nur bei Ruhe") ───────────
    def nur_bei_ruhe(self, a: Auftrag) -> bool:
        """Ist der Auftrag Arbeit der niedrigsten Stufe? Die App meldet ihn als Masse (LS-24); oder, für Apps, die das noch
        nicht melden, seine Fähigkeit steht in der Liste und seine Priorität liegt nicht über der Grenze. Wichtige Aufträge
        nie (LS-23)."""
        if a.wichtig:
            return False
        if a.art == Auftragsart.MASSE:
            return True
        r = self.regelwerk
        return a.faehigkeit in r.ruhe_faehigkeiten and a.prioritaet <= r.ruhe_bis_prioritaet

    def andere_arbeit(self) -> list[Auftrag]:
        """Offene Aufträge, die nicht nur bei Ruhe laufen: laufen, sind zugeteilt, warten oder sind pausiert."""
        return [a for a in self.offene_auftraege() if not self.nur_bei_ruhe(a)]

    def auftrag_beendet(self, a: Auftrag) -> None:
        """Ende eines Auftrags (fertig, abgebrochen, gescheitert, abgelehnt): endet andere Arbeit, beginnt auf seinem Rechner die Ruhezeit neu;
        endet Arbeit mit Vorrang auf einem Rechner, beginnt dort der Nachlauf des Vorrangs. Hat seine Anwendung mehr Zeit für das
        Modell beantragt, gilt sie ab jetzt; ein neuer Antrag derselben Anwendung ersetzt den alten (0 gibt es frei)."""
        if a.faehigkeit in self.regelwerk.vorrang_faehigkeiten and a.knoten in self.knoten:
            self.knoten[a.knoten].vorrang_zuletzt_s = self.zeit_s
        if not self.nur_bei_ruhe(a) and a.knoten in self.knoten:
            self.knoten[a.knoten].andere_arbeit_ende_s = self.zeit_s
        if a.halten_s is not None and a.modell in self.modelle:
            bis = self.zeit_s + min(a.halten_s, self.regelwerk.halten_hoechstens_s)
            halten = self.modelle[a.modell].halten
            halten[a.anwendung] = bis
            for k in [k for k, x in halten.items() if x <= self.zeit_s]:
                del halten[k]

    def rechner_der_modellwahl(self, a: Auftrag) -> set[str]:
        """Die Rechner, auf denen ein Modell aus der Wahl der Anwendung liegt, das die Fähigkeit des Auftrags kann (ohne
        externe Anbieter). Nur der Ort zählt, nicht ob der Rechner gerade Arbeit nimmt (Akku, Schlaf, Hintergrundstufe; das
        prüft der Zuteiler in `rechner_der_wahl`). Leer, wenn der Ort nicht bestimmbar ist."""
        wahl = self.modellwahl(a)
        orte: set[str] = set()
        for m in self.modelle.values():
            d = self.dienste.get(m.dienst)
            if (m.familie in wahl and a.faehigkeit in m.faehigkeiten and (not a.feste_instanz or m.kennung == a.feste_instanz)
                    and d is not None and d.knoten is not None and a.faehigkeit in d.faehigkeiten):
                orte.add(d.knoten)
        return orte

    def stoert_ruhe_auf(self, a: Auftrag, knoten: str) -> bool:
        """Ob andere Arbeit die Ruhe dieses Rechners stört: laufend oder zugeteilt dort, wartend auf ihn; wartend ohne bekannten
        Rechner nur dort, wo ein Modell ihrer Wahl liegt, denn auf einem anderen Rechner kann sie nie laufen (Betrieb
        22.12.2026: ein angehaltener Auftrag für den großen Mac hielt die Masseneinbettung auf dem kleinen eine Stunde an).
        Ist ihr Ort nicht bestimmbar, zählt sie für alle."""
        if a.zustand in (Auftragszustand.LAEUFT, Auftragszustand.ZUGETEILT):
            return a.knoten == knoten
        if a.wartet_auf_knoten is not None:
            return a.wartet_auf_knoten == knoten
        orte = self.rechner_der_modellwahl(a)
        return not orte or knoten in orte

    def ruhe_auf(self, knoten: str) -> Ruhe:
        """Ruhe je Rechner (Arbeitslogik 07.11.2026, LS-16): Arbeit nur bei Ruhe darf auf einen Rechner, auf dem keine andere
        Arbeit läuft, zugeteilt ist oder auf ihn wartet (`stoert_ruhe_auf`) und deren letzte seit der Ruhezeit vorbei ist. So
        nutzt Masseneinbettung beide Macs, wenn beide frei sind."""
        k = self.knoten.get(knoten)
        name = k.name if k else knoten
        hier = [a for a in self.andere_arbeit() if self.stoert_ruhe_auf(a, knoten)]
        if hier:
            apps = sorted({self.anwendungen[a.anwendung].name if a.anwendung in self.anwendungen else a.anwendung for a in hier})
            return Ruhe(frei=False, grund=f"wartet auf Ruhe: auf {name} läuft oder wartet andere Arbeit ({', '.join(apps)})")
        if k is not None and k.andere_arbeit_ende_s is not None:
            rest = self.regelwerk.ruhe_ab_s - (self.zeit_s - k.andere_arbeit_ende_s)
            if rest > 0:
                return Ruhe(frei=False, grund=f"wartet auf Ruhe: auf {name} ist andere Arbeit eben zu Ende, Ruhe gilt nach {self.regelwerk.ruhe_ab_s:.0f} s",
                            in_s=round(rest, 1))
        return Ruhe(frei=True)

    def akku_melden(self, knoten: str, prozent: int | None) -> bool | None:
        """Neuer gemessener Ladestand eines Rechners (LS-17): unter "keine Arbeit unter" gesperrt, frei erst ab "wieder Arbeit
        ab". Ein Probewert des Prüffensters geht dem Messwert vor. Gibt den neuen Zustand zurück, wenn er sich ändert (True:
        gesperrt), sonst None."""
        k = self.knoten.get(knoten)
        if k is None:
            return None
        k.akku_gemessen = prozent
        return self._akku_bewerten(k)

    def _akku_bewerten(self, k: Knoten) -> bool | None:
        prozent = self.akku_probewert(k.kennung)
        if prozent is None:
            prozent = k.akku_gemessen
        k.akku_prozent = prozent
        r = self.regelwerk
        vorher = k.akku_gesperrt
        if prozent is None or r.akku_stopp_prozent <= 0:
            k.akku_gesperrt = False
        elif prozent < r.akku_stopp_prozent:
            k.akku_gesperrt = True
        elif prozent >= r.akku_frei_ab_prozent:
            k.akku_gesperrt = False
        return k.akku_gesperrt if k.akku_gesperrt != vorher else None

    # ── Prüffenster (LS-20) ──────────────────────────────────────────────
    @property
    def pruefung_offen(self) -> bool:
        f = self.prueffenster
        return f is not None and self.zeit_s < f.bis_s

    def pruefung_haelt(self, a: Auftrag) -> str | None:
        """Warum ein Auftrag im Prüffenster warten muss; None: er darf (Anwendung der Abnahme oder Durchlass)."""
        f = self.prueffenster
        if not self.pruefung_offen or f is None or a.anwendung == f.anwendung or a.faehigkeit in self.regelwerk.pruefung_durchlass:
            return None
        rest = max(1, round((f.bis_s - self.zeit_s) / 60))
        return f"Abnahme im Betrieb, noch höchstens {rest} min: neue Arbeit wartet bis zum Ende" + (f" ({f.grund})" if f.grund else "")

    def pruefung_oeffnen(self, anwendung: str, dauer_s: float, grund: str = "") -> Prueffenster:
        if anwendung not in self.anwendungen:
            raise ValueError("Diese Anwendung gibt es nicht.")
        hoechstens = self.regelwerk.pruefung_hoechstens_s
        if not 0 < dauer_s <= hoechstens:
            raise ValueError(f"Ein Prüffenster dauert höchstens {hoechstens:.0f} s.")
        if self.pruefung_offen:
            raise ValueError("Es ist schon ein Prüffenster offen.")
        self.prueffenster = Prueffenster(anwendung=anwendung, seit_s=self.zeit_s, bis_s=self.zeit_s + dauer_s, grund=grund)
        return self.prueffenster

    def akku_probewert(self, knoten: str) -> int | None:
        return self.prueffenster.akku_probe.get(knoten) if self.pruefung_offen and self.prueffenster else None

    def pruefung_akku(self, knoten: str, prozent: int | None) -> bool | None:
        """Probewert des Akkus setzen (None: wieder den Messwert); nur im offenen Prüffenster. Rückgabe wie akku_melden."""
        if not self.pruefung_offen or self.prueffenster is None:
            raise ValueError("Ein Probewert geht nur im offenen Prüffenster.")
        k = self.knoten.get(knoten)
        if k is None:
            raise ValueError("Diesen Rechner gibt es nicht.")
        f = self.prueffenster
        vorher = k.akku_gesperrt
        if prozent is None:
            f.akku_probe.pop(knoten, None)
            k.akku_gesperrt = f.akku_sperre_vorher.pop(knoten, k.akku_gesperrt)   # wie ohne Probe: der Abstand gilt am Messwert
        else:
            f.akku_sperre_vorher.setdefault(knoten, k.akku_gesperrt)
            f.akku_probe[knoten] = prozent
        self._akku_bewerten(k)
        return k.akku_gesperrt if k.akku_gesperrt != vorher else None

    def pruefung_schliessen(self) -> dict[str, bool]:
        """Schließt das Fenster; Rechner mit Probewert gelten sofort wieder nach dem Messwert. Gibt die Rechner zurück, deren
        Sperre sich dabei ändert (True: jetzt gesperrt)."""
        f, self.prueffenster = self.prueffenster, None
        wechsel: dict[str, bool] = {}
        for kn, sperre in (f.akku_sperre_vorher if f else {}).items():
            k = self.knoten.get(kn)
            if k is None:
                continue
            vorher, k.akku_gesperrt = k.akku_gesperrt, sperre   # wie ohne Probe: der Abstand gilt am Messwert
            self._akku_bewerten(k)
            if k.akku_gesperrt != vorher:
                wechsel[kn] = k.akku_gesperrt
        return wechsel

    def nimmt_arbeit(self, knoten: str | None) -> bool:
        """Ob ein Rechner Arbeit annehmen darf: keine neuen Aufträge und kein Laden, solange sein Akku gesperrt ist. Eine
        Wahrheit für Zuteiler und Selbststeuerung; externe Anbieter (ohne Rechner) nehmen immer Arbeit an."""
        k = self.knoten.get(knoten) if knoten else None
        return k is None or not k.akku_gesperrt

    # ── Vorrang (Regelwerk, Gruppe "Vorrang", LS-15) ─────────────────────
    def rang(self, a: Auftrag) -> int:
        """Rang des Auftrags nach seiner Fähigkeit; kleiner kommt zuerst."""
        return self.regelwerk.rangfolge.get(a.faehigkeit, 10)

    def vorrang_auf(self, knoten: str) -> str | None:
        """Hat ein Rechner gerade Arbeit mit Vorrang (läuft, ist zugeteilt, wartet auf ihn, oder ihr Nachlauf läuft)? Dann
        welche Fähigkeit, sonst None."""
        r = self.regelwerk
        if not r.vorrang_faehigkeiten:
            return None
        for a in self.offene_auftraege():
            if a.faehigkeit not in r.vorrang_faehigkeiten:
                continue
            if (a.zustand in (Auftragszustand.LAEUFT, Auftragszustand.ZUGETEILT) and a.knoten == knoten) or a.wartet_auf_knoten == knoten:
                return WORT[a.faehigkeit.value]
        k = self.knoten.get(knoten)
        if k is not None and k.vorrang_zuletzt_s is not None and self.zeit_s - k.vorrang_zuletzt_s < r.vorrang_nachlauf_s:
            return "Nachlauf nach " + ", ".join(WORT[f.value] for f in r.vorrang_faehigkeiten)
        return None

    @staticmethod
    def modellwahl(auftrag: Auftrag) -> list[str]:
        """Welche Modelle in Frage kommen, immer und nur die Wahl der Anwendung: das verlangte Modell, dann ihre
        Ausweichliste in ihrer Reihenfolge. Die Leitstelle wählt daraus nur den Ort (Rechner, Instanz, Anbieter) und den
        Zeitpunkt, nie ein Modell; nennt die Anwendung keins, ist die Wahl leer (der Zuteiler lehnt mit `modell_fehlt` ab)."""
        return [auftrag.festes_modell, *auftrag.alternativen] if auftrag.festes_modell else []

    @staticmethod
    def verlangt(auftrag: Auftrag, familie: str) -> bool:
        """Hat die Anwendung dieses Modell selbst genannt (als `model` oder als Alternative)?"""
        return familie == auftrag.festes_modell or familie in auftrag.alternativen

    def ladung_abgewiesen(self, modell: str, grund: str) -> None:
        """Die Ladeprüfung hat eine Ladung abgewiesen (LS-38): Aufträge, die schon auf das Modell zugeteilt sind, warten
        wieder auf Speicher, mit dem Grund; der Zuteiler plant sie neu (und die Regeln machen Platz, wo es geht)."""
        m = self.modelle[modell]
        knoten = self.dienste[m.dienst].knoten
        for a in self.auftraege.values():
            if a.modell == modell and a.zustand == Auftragszustand.ZUGETEILT:
                a.zustand = Auftragszustand.WARTET_SPEICHER
                a.dienst = a.modell = a.knoten = None
                a.wartet_auf_familie, a.wartet_auf_knoten, a.begruendung = m.familie, knoten, grund
                a.zuteilung_gesperrt = False
        self.melden(f"Laden von {m.name} abgewiesen: {grund}")

    def melden(self, text: str) -> None:
        self.ereignisse.append(f"{self.zeit_s:08.1f} {text}")
