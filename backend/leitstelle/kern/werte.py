"""Wertelisten des Kerns. Gespeichert und gesprochen werden die Schlüssel, gezeigt wird das Wort."""

from __future__ import annotations

from enum import Enum, IntEnum


# Speicher in GB meint überall 1024^3 Byte, wie macOS und der Maschinenraum zählen (vorher teils 10^9: 7 % Abweichung)
GIB = 1024**3


class Faehigkeit(str, Enum):
    TEXT = "text"
    EINBETTUNG = "einbettung"
    UEBERSETZEN = "uebersetzen"
    EINORDNEN = "einordnen"           # feste Möglichkeiten nach ihrer Wahrscheinlichkeit wählen (LS-26); hat jedes Textmodell eines Läufers
    HOEREN = "hoeren"
    BILD_BESCHREIBEN = "bild_beschreiben"
    BILD_ERZEUGEN = "bild_erzeugen"
    BILD_BEARBEITEN = "bild_bearbeiten"   # ein Bild nach Anweisung ändern; hat jedes Bildmodell, dessen Steckbrief kann_bearbeiten nennt
    BILD_ERKENNEN = "bild_erkennen"   # Texte mit Rahmen und Gesichter in einem Bild finden (Apple Vision am Mac, LS-35)
    HANDSCHRIFT_ERKENNEN = "handschrift_erkennen"   # Handschrift aus Strichdaten lesen (Dienst handschrift-erkennen, MR-15)
    STIMME = "stimme"
    STIMME_KLONEN = "stimme_klonen"
    SPRECHER_ERKENNEN = "sprecher_erkennen"
    SPRECHER_TRENNEN = "sprecher_trennen"
    STIMME_ENTFERNEN = "stimme_entfernen"   # Aufnahme in Stimme und Rest (Musik, Geräusche) zerlegen (TV-25)
    MUSIK = "musik"
    WERKZEUG = "werkzeug"
    TON = "ton"                       # Tonarbeit ohne Modell (wandeln, messen, mischen): rechnet auf dem Mac
    VEKTORSUCHE = "vektorsuche"       # Vektorspeicher: Abschnitte nach Bedeutung suchen und ablegen (Fundus, HELF-521); lädt wie ein Modell
    NACHBEWERTEN = "nachbewerten"     # Treffer einer Suche zur Frage neu ordnen (Reranker, Fundus, HELF-542); lädt wie ein Modell
    MEDIEN = "medien"                 # ffmpeg für die Apps ohne Modell: umwandeln, schneiden, Standbilder; rechnet auf dem Mac (MR-19)


class Eignung(str, Enum):
    """Wofür ein Modell oder Dienst besonders taugt, über seine Fähigkeiten hinaus (Selbstauskunft, PROTOKOLL 4.8 der Leitstelle)."""

    DENKEN = "denken"                 # schließt schrittweise; für schwierige Fragen, dauert länger
    PROGRAMMIEREN = "programmieren"
    LANGE_TEXTE = "lange_texte"       # großer Kontext (ab 100 000 Token)
    SCHNELL = "schnell"               # kurze Wartezeit, auch auf Kosten der Tiefe
    GRUENDLICH = "gruendlich"         # beste Ergebnisse, auch auf Kosten der Zeit


class Auftragsart(str, Enum):
    """Was die App über einen Auftrag sagt (LS-24): ein einzelner, kleiner Auftrag oder Teil einer Massenaufgabe. Masse
    kommt nach jeder Einzelarbeit und rechnet nur auf einem Mac, auf dem gerade nichts anderes läuft oder wartet."""

    EINZEL = "einzel"
    MASSE = "masse"


class Prioritaet(IntEnum):
    HINTERGRUND = 0
    NORMAL = 1
    HOCH = 2
    DRINGEND = 3


class Zone(str, Enum):
    HEIM = "heim"
    FERN = "fern"
    EXTERN = "extern"


class Auftragszustand(str, Enum):
    EINGEREIHT = "eingereiht"
    WARTET_SPEICHER = "wartet_speicher"
    WARTET_RUHE = "wartet_ruhe"       # Arbeit "nur bei Ruhe": wartet, bis keine andere Arbeit läuft oder wartet (Regelwerk)
    ZUGETEILT = "zugeteilt"
    LAEUFT = "laeuft"
    PAUSIERT = "pausiert"
    FERTIG = "fertig"
    ABGEBROCHEN = "abgebrochen"
    FEHLGESCHLAGEN = "fehlgeschlagen"
    ABGELEHNT = "abgelehnt"


OFFENE_ZUSTAENDE = frozenset({Auftragszustand.EINGEREIHT, Auftragszustand.WARTET_SPEICHER, Auftragszustand.WARTET_RUHE, Auftragszustand.ZUGETEILT,
                              Auftragszustand.LAEUFT, Auftragszustand.PAUSIERT})
WARTENDE_ZUSTAENDE = frozenset({Auftragszustand.EINGEREIHT, Auftragszustand.WARTET_SPEICHER, Auftragszustand.WARTET_RUHE})


class Modellzustand(str, Enum):
    FREI = "frei"          # heruntergeladen, nicht im Speicher
    LAEDT = "laedt"
    GELADEN = "geladen"
    RECHNET = "rechnet"


IM_SPEICHER = frozenset({Modellzustand.LAEDT, Modellzustand.GELADEN, Modellzustand.RECHNET})


class Speicherdruck(str, Enum):
    """Speicherdruck des Systems (auf dem Mac kern.memorystatus_vm_pressure_level), wie die Aktivitätsanzeige ihn zeigt."""

    NORMAL = "normal"
    WARNUNG = "warnung"               # das System komprimiert und lagert aus
    KRITISCH = "kritisch"             # das System beendet bald Programme


class Grenzquelle(str, Enum):
    """Woher die Grenze kommt, die das Budget eines Rechners bestimmt (LS-38)."""

    SPEICHER = "speicher"             # Gesamtspeicher minus Reserve (oder was System und Programme belegen)
    FEST = "fest"                     # festes Budget des Rechners, von Hand gesetzt
    GRAFIK_GEMESSEN = "grafik_gemessen"   # Grafikgrenze, vom Maschinenraum gemessen, minus Grafikreserve
    GRAFIK_ANTEIL = "grafik_anteil"   # ohne Messung: vorsichtiger Anteil des Speichers als Grafikgrenze, minus Grafikreserve
    GRAFIK_KEINE = "grafik_keine"     # keine Grafikgrenze: der Rechner teilt Speicher und Grafik nicht (laut Maschinenraum), oder
                                      # ohne Messung gilt das feste Budget, das ein Mensch gesetzt hat


class Dienstzustand(str, Enum):
    BEREIT = "bereit"
    AUS = "aus"                       # installiert, läuft nicht
    STARTET = "startet"
    PAUSIERT = "pausiert"
    NICHT_ERREICHBAR = "nicht_erreichbar"
    AUSFALL = "ausfall"               # antwortet seit mehreren Prüfungen nicht; geprüft wird in wachsenden Abständen
    SCHLAEFT = "schlaeft"             # sein Rechner schläft: keine Prüfung, kein Fehlschlag, bis er wach ist


class Knotenzustand(str, Enum):
    ERREICHBAR = "erreichbar"         # mindestens ein Dienst antwortet
    NICHT_ERREICHBAR = "nicht_erreichbar"
    SCHLAEFT = "schlaeft"             # hat sich beim Einschlafen abgemeldet; Aufträge warten in den Apps, bis er wach ist


class Betriebsmodus(str, Enum):
    NORMAL = "normal"
    AUSLAUFEN = "auslaufen"
    HALT = "halt"


class Lage(str, Enum):
    RUHIG = "ruhig"
    ANGESPANNT = "angespannt"
    ENGPASS = "engpass"


class Massnahmenart(str, Enum):
    UMLEITEN = "umleiten"
    LEERLAUF_RAEUMEN = "leerlauf_raeumen"
    VORWAERMEN = "vorwaermen"
    ALTERNATIVE_AUSWEICHEN = "kette_ausweichen"   # Wert bleibt: er steht in gespeicherten Regelwerken (szenarien_an) und Maßnahmen
    EXTERN_AUSWEICHEN = "extern_ausweichen"
    UMVERTEILEN = "umverteilen"
    VERLAGERN = "verlagern"
    DOPPEL_AUFLOESEN = "doppel_aufloesen"
    HINTERGRUND_LAGE = "hintergrund_lage"
    WEITERE_INSTANZ = "weitere_instanz"
    EINBETTUNG_VERSTAERKEN = "einbettung_verstaerken"
    EINBETTUNG_ZURUECKBAUEN = "einbettung_zurueckbauen"
    LAEUFER_OHNE_AUFTRAG = "laeufer_ohne_auftrag"
    HINTERGRUND_RECHNERLAST = "hintergrund_rechnerlast"
    LEERLAUF_ENTLADEN = "leerlauf_entladen"


#: Szenarien, die ab Werk aus sind (die übrigen sind an); gilt auch für ein gespeichertes Regelwerk, das sie nicht kennt
SZENARIEN_AB_WERK_AUS = frozenset({Massnahmenart.LAEUFER_OHNE_AUFTRAG})


# Rolle eines Prozesses des Modell-Läufers, wie der Maschinenraum sie misst (knoten.last, PROTOKOLL 4.2). Ohne Docstring:
# das Schema muss dem Spiegel im Maschinenraum gleichen (Test test_protokoll_von_agent_und_kern_ist_deckungsgleich).
class Laeuferrolle(str, Enum):
    HAUPT = "haupt"                   # lauscht am Port des Läufers; wird nie beendet
    ARBEITER = "arbeiter"             # hat eine Modelldatei offen oder eine Bibliothek eines Rechenwerks geladen: eine geladene Instanz
    SONSTIG = "sonstig"               # alles andere im Baum des Läufers, etwa das Fenster


class Hintergrundstufe(str, Enum):
    """Was Hintergrundarbeit auf einem Rechner darf, nach der Fremdlast (Regel "Hintergrund bei Rechnerlast")."""

    FREI = "frei"                     # wie immer
    GEDROSSELT = "gedrosselt"         # nur die Grundinstanz einer Familie, keine weitere
    ANGEHALTEN = "angehalten"         # nichts Neues; der Rechner gehört gerade dem Menschen


class Massnahmenzustand(str, Enum):
    GEPLANT = "geplant"
    AUSGEFUEHRT = "ausgefuehrt"
    GEPRUEFT_OHNE_AKTION = "geprueft_ohne_aktion"
    NICHT_AUSGELOEST = "nicht_ausgeloest"
    RUECKGAENGIG = "rueckgaengig"
    GESPERRT = "gesperrt"


class Automatik(str, Enum):
    AUS = "aus"
    VORSCHLAGEN = "vorschlagen"
    SELBST = "selbst"


WORT: dict[str, str] = {
    "text": "Text", "einbettung": "Einbettung", "uebersetzen": "Übersetzen", "einordnen": "Einordnen", "hoeren": "Hören",
    "bild_beschreiben": "Bild beschreiben", "bild_erzeugen": "Bild erzeugen", "bild_bearbeiten": "Bild bearbeiten", "bild_erkennen": "Bild erkennen", "handschrift_erkennen": "Handschrift erkennen", "stimme": "Stimme", "stimme_klonen": "Stimmklon", "sprecher_erkennen": "Sprecher erkennen",
    "sprecher_trennen": "Sprecher trennen", "stimme_entfernen": "Stimme entfernen", "musik": "Musik", "werkzeug": "Werkzeuge", "ton": "Ton bearbeiten", "vektorsuche": "Vektorsuche", "nachbewerten": "Nachbewerten", "medien": "Medien umwandeln",
    "eingereiht": "Eingereiht", "wartet_speicher": "Wartet auf Speicher", "wartet_ruhe": "Wartet auf Ruhe", "zugeteilt": "Zugeteilt", "laeuft": "Läuft", "pausiert": "Pausiert",
    "fertig": "Fertig", "abgebrochen": "Abgebrochen", "fehlgeschlagen": "Fehlgeschlagen", "abgelehnt": "Abgelehnt",
    "umleiten": "Umleiten", "leerlauf_raeumen": "Leerlauf räumen", "vorwaermen": "Vorwärmen", "kette_ausweichen": "Auf Alternative ausweichen",
    "extern_ausweichen": "Extern ausweichen", "umverteilen": "Umverteilen", "verlagern": "Verlagern", "doppel_aufloesen": "Doppel auflösen",
    "hintergrund_lage": "Hintergrund bei Lage", "weitere_instanz": "Weitere Instanz",
    "einbettung_verstaerken": "Einbettung verstärken", "einbettung_zurueckbauen": "Einbettung zurückbauen",
    "laeufer_ohne_auftrag": "Läufer ohne Auftrag", "hintergrund_rechnerlast": "Hintergrund bei Rechnerlast",
    "leerlauf_entladen": "Entladen nach Leerlauf",
    "bereit": "Bereit", "aus": "Aus", "startet": "Startet", "nicht_erreichbar": "Nicht erreichbar", "ausfall": "Ausfall", "schlaeft": "Schläft", "erreichbar": "Erreichbar",
    "leerlauf": "nach Leerlauf", "angefordert": "von Hand",
    "denken": "Denkt schrittweise", "programmieren": "Programmieren", "lange_texte": "Lange Texte", "schnell": "Schnell", "gruendlich": "Gründlich",
}
