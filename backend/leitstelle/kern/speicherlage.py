"""Speicherlage eines Rechners: was Modelle dort zusammen belegen dürfen und was gerade wirklich frei ist (LS-38).

Auslöser war ein Absturz im Grafiktreiber des großen Mac: die Leitstelle rechnete mit Gesamtspeicher minus Reserve
(rund 110 GB), die empfohlene Arbeitsmenge der Grafik liegt aber bei 96 GiB, und beim schnellen Wechsel zählte Speicher,
der beim Entladen noch nicht freigegeben war, schon als frei. Es entscheidet, was wirklich frei ist (HELF-724):

- Gemessen: Wo der Maschinenraum misst, zählt allein die letzte Messung (belegter Speicher, belegter Grafikspeicher aller
  Programme, Speicherdruck), abzüglich einer kleinen Toleranz, dessen, was seit der Messung geladen wurde oder lädt, und
  dessen, um was rechnende Modelle bis zu ihrem Bedarf noch wachsen. Sie sieht auch, was die Leitstelle nicht kennt:
  fremde Programme, von außen geladene Modelle, noch nicht freigegebenen Speicher. Zeigt sie weniger, als die bekannten
  Modelle selbst belegen, gilt das Höhere. Ein Bedarf, den ein ruhendes Modell gerade nicht belegt, sperrt nichts.
- Rechnerisch: nur ohne gültige Messung. Das Budget minus dem Bedarf aller geladenen und ladenden Modelle, höchstens was
  neben der Schätzung für System und Programme übrig ist.

Das Budget ist die Höchstmenge für alle Modelle zusammen: die Grafikgrenze minus Grafikreserve, der Speicher minus Toleranz
(ohne Messung minus Reserve oder System) oder ein festes Budget, das ein Mensch gesetzt hat; das Kleinste gilt. Auf einem
Rechner, der misst, hängt es nie davon ab, was System und Programme gerade belegen. Die Grafikgrenze misst der Maschinenraum; ohne
Messung gilt ein vorsichtiger Anteil des Speichers. Die Grafikreserve ist ein Anteil der Grenze mit einer Untergrenze: was
beim Rechnen über die Modelldateien hinaus wächst, wächst mit dem Geladenen.

Ein Modell, das entladen wird, ist für die Planung schon frei (sonst entlüde sie für dieselbe Ladung immer mehr); die
Ladung selbst startet aber erst, wenn das Entladen bestätigt ist und eine Messung danach den Platz zeigt
(`start_pruefen`). Auf einem Rechner mit eingetragenem Maschinenraum beginnt ohne gültige Messung keine Ladung, auch
nicht nach einem Neustart der Leitstelle oder wenn der Maschinenraum getrennt ist: dann fehlt die Sicht auf alles, was
die Leitstelle nicht selbst geladen hat. Reine Funktionen über den Verbund; die Zeit ist `verbund.zeit_s`.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import TYPE_CHECKING

from pydantic import BaseModel

from .text import aufzaehlung, komma
from .werte import Faehigkeit, Grenzquelle, Modellzustand, Speicherdruck

if TYPE_CHECKING:
    from .modelle import Knoten, Modell, Verbund
    from .regelwerk import Regelwerk

DRUCK_SPERRT = frozenset({Speicherdruck.WARNUNG, Speicherdruck.KRITISCH})
# So lange vor ihrer Ankunft in der Leitstelle kann eine Messung genommen sein (Speicher, ioreg, Senden; gemessen unter
# 0,1 s). Was in dieser Spanne geladen oder entladen wurde, gilt als nicht sicher in ihr: geladen zählt obendrauf, entladen
# braucht eine spätere Messung. Die Zeit einer Messung ist ihre Ankunft, weil die Uhren von Mac und Leitstelle abweichen.
MESSDAUER_S = 2.0


class Speichermessung(BaseModel):
    """Die letzte Messung des Maschinenraums eines Rechners, so weit die Ladeprüfung sie braucht."""

    zeit_s: float                     # angekommen in der Leitstelle; genommen bis zu MESSDAUER_S früher
    gesamt_gb: float
    belegt_gb: float
    grafik_belegt_gb: float | None = None   # None: der Maschinenraum misst es nicht (kein Mac, ältere Fassung)
    druck: Speicherdruck | None = None


class Entladung(BaseModel):
    """Ein Modell, das die Leitstelle entlädt: sein Speicher gilt erst als frei, wenn das Entladen bestätigt ist und eine
    spätere Messung ihn zeigt."""

    modell: str
    name: str
    gb: float
    beginn_s: float
    geladen_seit_s: float | None = None   # seit dann geladen; nur was vor einer Messung geladen war, steckt in ihr
    ende_s: float | None = None           # bestätigt (oder gescheitert; dann zeigt der Abgleich den wahren Stand)

    @property
    def offen(self) -> bool:
        return self.ende_s is None


class Budget(BaseModel):
    """Was Modelle auf einem Rechner zusammen belegen dürfen, und woher die Grenze kommt."""

    gb: float
    quelle: Grenzquelle               # die Grenze, die bindet
    text: str                         # für Menschen: "Grafikgrenze 96,0 GB gemessen minus Grafikreserve 8,0 GB"
    speicher_gb: float                # Speicher minus Toleranz (ohne Messung: Reserve oder System) oder festes Budget
    speicher_quelle: Grenzquelle
    grafik_grenze_gb: float | None    # None: keine Grafikgrenze (siehe grafik_grenze)
    grafik_quelle: Grenzquelle
    grafik_reserve_gb: float | None   # Grafikreserve zu dieser Grenze (Anteil, mindestens die Untergrenze)
    grafik_gb: float | None           # Grafikgrenze minus Grafikreserve


class Echtlage(BaseModel):
    """Die echte Sicht aus einer gültigen Messung."""

    alter_s: float
    frei_speicher_gb: float           # Speicher frei laut Messung, minus Toleranz, Nachzutragendem und Wachstum
    frei_grafik_gb: float | None      # Grafikgrenze minus Grafikreserve minus belegtem Grafikspeicher, Nachzutragendem und Wachstum
    frei_fest_gb: float | None        # festes Budget minus dem, was Modelle wirklich belegen; None: keines gesetzt
    wachstum_gb: float                # so viel wachsen rechnende Modelle noch bis zu ihrem Bedarf
    nachzutragen_gb: float            # seit der Messung geladen oder ladend: steckt noch nicht in ihr
    gutschrift_gb: float              # entladen, steckt aber noch in der Messung
    druck: Speicherdruck | None
    notfall: str | None = None        # der Speicher läuft voll (Notbremse): bis das vorbei ist, lädt nichts

    @property
    def frei_gb(self) -> float:
        """Was echt frei ist; bei Speicherdruck und im Notfall nichts."""
        frei = min(g for g in (self.frei_speicher_gb, self.frei_grafik_gb, self.frei_fest_gb) if g is not None)
        return min(frei, 0.0) if self.druck in DRUCK_SPERRT or self.notfall else frei


class Speicherlage(BaseModel):
    budget: Budget
    geladen_gb: float                 # Bedarf aller Modelle im Speicher: geladen, rechnend, ladend
    entladen_offen_gb: float          # wird gerade entladen, noch nicht bestätigt
    frei_rechnerisch_gb: float
    echt: Echtlage | None             # None: keine gültige Messung (kein Maschinenraum, zu alt)
    frei_gb: float                    # gemessen, mit Gutschrift für Speicher, der gerade freigegeben wird; ohne Messung rechnerisch
    bindet: str                       # "gemessen" oder (ohne gültige Messung) "rechnerisch"


class Ladepruefung(BaseModel):
    """Darf ein Modell auf seinem Rechner geladen werden (Zulassung, für jeden Weg dieselbe)?"""

    passt: bool
    nie: bool = False                 # größer als das Budget allein: wird dort nie geladen
    fehlt_gb: float = 0.0
    grund: str = ""


class Startpruefung(BaseModel):
    """Darf eine zugelassene Ladung jetzt wirklich beginnen?"""

    darf: bool
    warten: bool = False              # noch nicht: Entladen läuft oder die Messung danach fehlt
    grund: str = ""


# ── Budget ───────────────────────────────────────────────────────────────
def grafik_grenze(k: Knoten, r: Regelwerk) -> tuple[float | None, Grenzquelle]:
    """Grafikgrenze des Rechners (None: keine). Gemessen gilt immer. Ohne Messung keine, wenn der Maschinenraum einen
    Rechner meldet, der Speicher und Grafik nicht teilt, oder wenn ein Mensch ein festes Budget gesetzt hat (er hat
    entschieden, was der Rechner verträgt); sonst vorsichtig ein Anteil des Speichers (Mac mit älterem Maschinenraum,
    oder noch nichts bekannt, etwa gleich nach dem Start der Leitstelle)."""
    if k.grafik_grenze_gemessen_gb is not None:
        return k.grafik_grenze_gemessen_gb, Grenzquelle.GRAFIK_GEMESSEN
    if k.grafik_gemeinsam is False or k.budget_fest_gb is not None:
        return None, Grenzquelle.GRAFIK_KEINE
    return k.speicher_gb * r.grafik_anteil_ohne_messung, Grenzquelle.GRAFIK_ANTEIL


GRAFIK_WOHER = {Grenzquelle.GRAFIK_GEMESSEN: "gemessen"}


def grafik_reserve(grenze_gb: float, r: Regelwerk) -> float:
    """Was unter der Grafikgrenze frei bleibt: ein Anteil der Grenze, mindestens die Untergrenze. Auf dem großen Mac
    (96 GB) 7,68 GB, auf dem kleinen (24,96 GB) die Untergrenze 4 GB."""
    return max(r.grafik_reserve_gb, r.grafik_reserve_anteil * grenze_gb)


def misst(k: Knoten) -> bool:
    """Misst der Maschinenraum des Rechners den Speicher? Dann entscheidet die Messung, und das Budget kennt kein System."""
    return k.messung is not None or k.maschinenraum


def budget(k: Knoten, r: Regelwerk) -> Budget:
    """Speicher, den Modelle zusammen höchstens belegen dürfen: das Kleinere aus Speicher und Grafik. Wo gemessen wird, ist
    es fest: was System und Programme belegen, steckt schon in der Messung und wird hier nicht noch einmal abgezogen."""
    if k.budget_fest_gb is not None:
        speicher = max(0.0, min(k.budget_fest_gb, k.speicher_gb if misst(k) else k.speicher_gb - k.system_gb))
        speicher_quelle, speicher_text = Grenzquelle.FEST, f"festes Budget {komma(speicher)} GB"
    elif misst(k):
        speicher, speicher_quelle = max(0.0, k.speicher_gb - r.speicher_rest_gb), Grenzquelle.SPEICHER
        speicher_text = f"Speicher {komma(k.speicher_gb)} GB minus Toleranz {komma(r.speicher_rest_gb)} GB"
    else:
        abzug = max(r.budget_reserve_gb, k.system_gb)
        speicher = max(0.0, k.speicher_gb - abzug)
        speicher_quelle = Grenzquelle.SPEICHER
        wofuer = "Reserve" if r.budget_reserve_gb >= k.system_gb else "belegt von System und Programmen"
        speicher_text = f"Speicher {komma(k.speicher_gb)} GB minus {wofuer} {komma(abzug)} GB"
    grenze, grafik_quelle = grafik_grenze(k, r)
    gb, quelle, text = speicher, speicher_quelle, speicher_text
    grafik = reserve = None
    if grenze is not None:
        reserve = grafik_reserve(grenze, r)
        grafik = max(0.0, grenze - reserve)
        woher = GRAFIK_WOHER.get(grafik_quelle, f"ohne Messung {r.grafik_anteil_ohne_messung * 100:.0f} % des Speichers")
        if grafik < speicher:
            gb, quelle = grafik, grafik_quelle
            text = f"Grafikgrenze {komma(grenze)} GB {woher} minus Grafikreserve {komma(reserve)} GB"
    return Budget(gb=round(gb, 3), quelle=quelle, text=text, speicher_gb=round(speicher, 3), speicher_quelle=speicher_quelle,
                  grafik_grenze_gb=round(grenze, 3) if grenze is not None else None, grafik_quelle=grafik_quelle,
                  grafik_reserve_gb=round(reserve, 3) if reserve is not None else None, grafik_gb=round(grafik, 3) if grafik is not None else None)


# ── Lage ─────────────────────────────────────────────────────────────────
def _nachzutragen_gb(v: Verbund, knoten: str, messung: Speichermessung, ausser: str | None) -> float:
    """Was seit der Messung geladen wurde oder gerade lädt: steckt (noch nicht ganz) in ihr."""
    return sum(m.speicherbedarf_gb for m in v.modelle_auf(knoten) if m.kennung != ausser and m.im_speicher and _nach_messung(m, messung))


def _nach_messung(m: Modell, messung: Speichermessung) -> bool:
    return m.zustand == Modellzustand.LAEDT or (m.geladen_seit_s is not None and m.geladen_seit_s > messung.zeit_s - MESSDAUER_S)


def _in_messung(v: Verbund, knoten: str, messung: Speichermessung, ausser: str | None) -> list[Modell]:
    """Modelle im Speicher, die ganz in der Messung stecken."""
    return [m for m in v.modelle_auf(knoten) if m.im_speicher and m.kennung != ausser and not _nach_messung(m, messung)]


def wachstum_gb(v: Verbund, m: Modell) -> float:
    """Um was ein rechnendes Modell bis zu seinem Bedarf noch wächst; ein ruhendes wächst nicht."""
    rechnet = m.zustand == Modellzustand.RECHNET or bool(v.belegung(m.kennung))
    return max(0.0, m.gb - m.belegt_gb) if rechnet else 0.0


def gewinn_gb(v: Verbund, m: Modell) -> float:
    """Was das Entladen des Modells in der Sicht freigibt, die gerade gilt: gemessen das wirklich Belegte (und was es noch
    gewachsen wäre), rechnerisch den Bedarf."""
    knoten = v.dienste[m.dienst].knoten
    if knoten in v.knoten and messung_gueltig(v, v.knoten[knoten]):
        return m.belegt_gb + wachstum_gb(v, m)
    return m.speicherbedarf_gb


def _gutschrift_gb(k: Knoten, messung: Speichermessung) -> float:
    """Entladener Speicher, der in der Messung noch steckt (bei der Messung geladen, danach erst bestätigt frei)."""
    return sum(e.gb for e in k.entladungen if (e.offen or e.ende_s > messung.zeit_s - MESSDAUER_S)
               and (e.geladen_seit_s is None or e.geladen_seit_s <= messung.zeit_s - MESSDAUER_S))


def messung_gueltig(v: Verbund, k: Knoten) -> bool:
    m = k.messung
    return m is not None and v.zeit_s - m.zeit_s <= v.regelwerk.messung_gilt_s


def echtlage(v: Verbund, knoten: str, ausser: str | None = None, mit_gutschrift: bool = False) -> Echtlage | None:
    """Die echte Sicht aus der letzten Messung; None, wenn es keine gültige gibt. `mit_gutschrift` (Planung): Speicher, der
    gerade freigegeben wird, gilt schon als frei. Weniger, als die bekannten Modelle selbst belegen, zählt nie als belegt:
    ein Läufer kann Speicher ruhender Modelle auslagern und holt ihn beim Rechnen zurück."""
    k = v.knoten[knoten]
    m, r = k.messung, v.regelwerk
    if m is None or not messung_gueltig(v, k):
        return None
    nach = _nachzutragen_gb(v, knoten, m, ausser)
    darin = _in_messung(v, knoten, m, ausser)
    wachstum = sum(wachstum_gb(v, x) for x in darin)
    dazu = nach + wachstum
    gutschrift = _gutschrift_gb(k, m)
    abzug = gutschrift if mit_gutschrift else 0.0
    modelle = sum(x.belegt_gb for x in darin)
    frei_speicher = m.gesamt_gb - max(m.belegt_gb - abzug, modelle) - r.speicher_rest_gb - dazu
    frei_grafik = None
    grenze, _ = grafik_grenze(k, r)
    if m.grafik_belegt_gb is not None and grenze is not None:
        auf_grafik = sum(x.belegt_gb for x in darin if Faehigkeit.VEKTORSUCHE not in x.faehigkeiten)   # ein Vektorspeicher hält nur Daten
        frei_grafik = grenze - grafik_reserve(grenze, r) - max(m.grafik_belegt_gb - abzug, auf_grafik) - dazu
    frei_fest = k.budget_fest_gb - modelle - dazu if k.budget_fest_gb is not None else None
    return Echtlage(alter_s=round(v.zeit_s - m.zeit_s, 1), frei_speicher_gb=round(frei_speicher, 3),
                    frei_grafik_gb=round(frei_grafik, 3) if frei_grafik is not None else None,
                    frei_fest_gb=round(frei_fest, 3) if frei_fest is not None else None, wachstum_gb=round(wachstum, 3),
                    nachzutragen_gb=round(nach, 3), gutschrift_gb=round(gutschrift, 3), druck=m.druck, notfall=notfall(v, k))


def verplant_gb(v: Verbund, knoten: str, ausser: str | None = None) -> float:
    return sum(m.speicherbedarf_gb for m in v.modelle_auf(knoten) if m.im_speicher and m.kennung != ausser)


def _rechnerisch_gb(k: Knoten, b: Budget, geladen_gb: float) -> float:
    """Ohne Messung frei: Budget minus Bedarf, höchstens was neben der Schätzung für das System übrig ist."""
    return min(b.gb, k.speicher_gb - k.system_gb) - geladen_gb


def lage(v: Verbund, knoten: str, ausser: str | None = None) -> Speicherlage:
    """Was auf dem Rechner frei ist: gemessen, ohne gültige Messung rechnerisch. `ausser`: dieses Modell zählt nicht mit (es
    soll gerade geladen werden)."""
    k = v.knoten[knoten]
    b = budget(k, v.regelwerk)
    geladen = verplant_gb(v, knoten, ausser)
    rechnerisch = _rechnerisch_gb(k, b, geladen)
    echt = echtlage(v, knoten, ausser)
    frei, bindet = rechnerisch, "rechnerisch"
    if (geplant := echtlage(v, knoten, ausser, mit_gutschrift=True)) is not None:
        frei, bindet = geplant.frei_gb, "gemessen"
    return Speicherlage(budget=b, geladen_gb=round(geladen, 3), entladen_offen_gb=round(sum(e.gb for e in k.entladungen if e.offen), 3),
                        frei_rechnerisch_gb=round(rechnerisch, 3), echt=echt, frei_gb=round(frei, 3), bindet=bindet)


# ── Notbremse ────────────────────────────────────────────────────────────
NOTBREMSE_LUFT_PROZENT = 3.0              # so weit unter die Schwelle soll das Entladen den Speicher bringen


def notfall(v: Verbund, k: Knoten) -> str | None:
    """Läuft der Speicher des Rechners voll? Grund für Menschen, sonst None."""
    m, ab = k.messung, v.regelwerk.notbremse_ab_prozent
    if m is None or ab <= 0 or m.gesamt_gb <= 0 or not messung_gueltig(v, k):
        return None
    if m.druck == Speicherdruck.KRITISCH:
        return "das System meldet kritischen Speicherdruck"
    belegt = m.belegt_gb / m.gesamt_gb * 100
    return f"der Speicher ist zu {belegt:.0f} % belegt" if belegt >= ab else None


def notbremse_wahl(v: Verbund, knoten: str, steuerbar: Callable[[str], bool]) -> Modell | None:
    """Welches Modell im Notfall weicht: erst ungenutzte, dann rechnende; darunter das kleinste, das genug Luft schafft, sonst
    das größte. Schonfristen, begonnene Arbeit und Wartende zählen hier nicht, nur der Schutz des Dienstes und ob die Leitstelle ihn steuert (`steuerbar` je Dienst)."""
    m = v.knoten[knoten].messung
    if m is None:
        return None
    ziel = m.gesamt_gb * (v.regelwerk.notbremse_ab_prozent - NOTBREMSE_LUFT_PROZENT) / 100
    # bei kritischem Druck unter der Schwelle sagt die Messung nicht, wie viel fehlt: dann soll es wenigstens diese Luft sein
    noetig = max(m.belegt_gb - ziel, m.gesamt_gb * NOTBREMSE_LUFT_PROZENT / 100)
    moeglich = [x for x in v.modelle_auf(knoten) if x.zustand in (Modellzustand.GELADEN, Modellzustand.RECHNET) and not x.geschuetzt
               and steuerbar(x.dienst)]
    for rechnend in (False, True):
        wahl = [x for x in moeglich if (x.zustand == Modellzustand.RECHNET or bool(v.belegung(x.kennung))) == rechnend]
        if wahl:
            reicht = [x for x in wahl if x.belegt_gb >= noetig]
            return min(reicht, key=lambda x: (x.belegt_gb, x.kennung)) if reicht else max(wahl, key=lambda x: (x.belegt_gb, x.kennung))
    return None


# ── Prüfungen ────────────────────────────────────────────────────────────
def belegt_text(v: Verbund, knoten: str, ausser: str | None = None) -> str:
    """Was auf dem Rechner Speicher hält, für Meldungen: "Qwen3 Next 80B 41,8 GB (rechnet), ..."."""
    zustand = {Modellzustand.LAEDT: "lädt", Modellzustand.RECHNET: "rechnet", Modellzustand.GELADEN: "ungenutzt"}
    teile = [f"{m.name} {komma(gewinn_gb(v, m))} GB ({'rechnet' if v.belegung(m.kennung) else zustand[m.zustand]})"
             for m in sorted(v.modelle_auf(knoten), key=lambda x: -gewinn_gb(v, x)) if m.im_speicher and m.kennung != ausser]
    teile += [f"{e.name} {komma(e.gb)} GB (wird entladen)" for e in v.knoten[knoten].entladungen if e.offen]
    return aufzaehlung(teile) if teile else "nichts"


def _echt_text(echt: Echtlage) -> str:
    if echt.notfall:
        return echt.notfall
    if echt.druck in DRUCK_SPERRT:
        return f"das System meldet Speicherdruck ({echt.druck.value})"
    if echt.frei_fest_gb is not None and echt.frei_fest_gb <= echt.frei_gb:
        return f"im festen Budget sind {komma(max(0.0, echt.frei_fest_gb))} GB frei"
    if echt.frei_grafik_gb is not None and echt.frei_grafik_gb <= echt.frei_speicher_gb:
        return f"laut Messung vor {komma(echt.alter_s, 0)} s sind unter der Grafikgrenze {komma(max(0.0, echt.frei_grafik_gb))} GB frei"
    return f"laut Messung vor {komma(echt.alter_s, 0)} s sind {komma(max(0.0, echt.frei_speicher_gb))} GB Speicher frei"


def zu_gross(v: Verbund, m: Modell) -> str | None:
    """Warum das Modell auf seinem Rechner nie geladen wird (größer als das Budget allein); None, wenn es passen kann."""
    knoten = v.dienste[m.dienst].knoten if m.dienst in v.dienste else None
    if knoten not in v.knoten or m.im_speicher:
        return None
    k = v.knoten[knoten]
    b = budget(k, v.regelwerk)
    if m.gb <= b.gb:
        return None
    return (f"{m.name} braucht {komma(m.gb)} GB, auf {k.name} dürfen Modelle zusammen höchstens {komma(b.gb)} GB belegen "
            f"({b.text}); es wird dort nicht geladen")


def ladung_pruefen(v: Verbund, modell: str) -> Ladepruefung:
    """Zulassung einer Ladung, für jeden Weg dieselbe (Aufträge, Regeln, von Hand): passt das Modell neben das Belegte?
    Speicher, der gerade entladen wird, zählt hier schon als frei; den Start hält `start_pruefen` zurück."""
    m = v.modelle[modell]
    knoten = v.dienste[m.dienst].knoten
    if knoten not in v.knoten:
        return Ladepruefung(passt=True)              # externer Anbieter: kein Speicher der Leitstelle
    if (warum := zu_gross(v, m)) is not None:
        return Ladepruefung(passt=False, nie=True, fehlt_gb=round(m.gb - budget(v.knoten[knoten], v.regelwerk).gb, 2), grund=warum)
    s = lage(v, knoten, ausser=modell)
    if m.gb <= s.frei_gb:
        return Ladepruefung(passt=True)
    fehlt = m.gb - s.frei_gb
    k = v.knoten[knoten]
    sicht = _echt_text(s.echt) if s.bindet == "gemessen" and s.echt is not None else f"Budget {komma(s.budget.gb)} GB ({s.budget.text})"
    return Ladepruefung(passt=False, fehlt_gb=round(fehlt, 2),
                        grund=f"{m.name} braucht {komma(m.gb)} GB, auf {k.name} fehlen {komma(fehlt)} GB; {sicht}; belegt: {belegt_text(v, knoten, modell)}")


def start_pruefen(v: Verbund, modell: str) -> Startpruefung:
    """Darf die zugelassene Ladung jetzt beginnen? Erst wenn alles Entladen auf dem Rechner bestätigt ist und, wo der
    Maschinenraum misst oder eingetragen ist, eine gültige Messung danach den Platz zeigt; ohne Gutschrift und mit dem
    Speicherdruck. Ohne Messung auf einem Rechner mit Maschinenraum (Neustart der Leitstelle, Maschinenraum getrennt)
    sähe die Leitstelle nur, was sie selbst kennt, nicht Dienste, die der Maschinenraum noch nicht gemeldet hat."""
    m = v.modelle[modell]
    knoten = v.dienste[m.dienst].knoten
    if knoten not in v.knoten:
        return Startpruefung(darf=True)
    k = v.knoten[knoten]
    if offen := [e.name for e in k.entladungen if e.offen]:
        return Startpruefung(darf=False, warten=True, grund=f"{m.name} wartet, bis {aufzaehlung(offen)} auf {k.name} entladen ist")
    if k.messung is None and k.maschinenraum:
        return Startpruefung(darf=False, warten=True, grund=f"{m.name} wartet auf die erste Messung des Maschinenraums von {k.name}")
    if k.messung is not None:
        spaeter = max((e.ende_s for e in k.entladungen if e.ende_s is not None), default=None)
        if not messung_gueltig(v, k) or (spaeter is not None and k.messung.zeit_s - MESSDAUER_S < spaeter):
            return Startpruefung(darf=False, warten=True, grund=f"{m.name} wartet auf eine frische Messung von {k.name}")
    b = budget(k, v.regelwerk)
    rechnerisch = _rechnerisch_gb(k, b, verplant_gb(v, knoten, ausser=modell))
    echt = echtlage(v, knoten, ausser=modell)
    if echt is None and m.gb > rechnerisch:
        return Startpruefung(darf=False, grund=f"{m.name} braucht {komma(m.gb)} GB, auf {k.name} sind nur {komma(max(0.0, rechnerisch))} GB "
                                               f"frei (Budget {komma(b.gb)} GB, {b.text}); belegt: {belegt_text(v, knoten, modell)}")
    if echt is not None and m.gb > echt.frei_gb:
        fehlt = m.gb - max(0.0, echt.frei_gb)
        return Startpruefung(darf=False, grund=f"{m.name} braucht {komma(m.gb)} GB, auf {k.name} fehlen {komma(fehlt)} GB: {_echt_text(echt)}; "
                                               f"belegt: {belegt_text(v, knoten, modell)}")
    return Startpruefung(darf=True)


def ruhig(v: Verbund, knoten: str, messung: Speichermessung) -> bool:
    """Zeigt die Messung einen ruhigen Rechner: nichts lädt, nichts wurde seit ihr geladen, nichts Entladenes steckt noch
    darin? Nur dann bestimmt sie, was System und andere Programme belegen. Während einer Ladung steckt ein unbekannter Teil
    des Modells in der Messung; ihn dem System zuzurechnen, ließe das Budget für die Dauer der Ladung um bis zur
    Modellgröße schrumpfen (und ungenutzte Modelle unnötig weichen). Die echte Sicht nimmt jede Messung, vorsichtig."""
    k = v.knoten[knoten]
    return (not any(m.zustand == Modellzustand.LAEDT for m in v.modelle_auf(knoten))
            and _nachzutragen_gb(v, knoten, messung, None) == 0 and _gutschrift_gb(k, messung) == 0
            and not any(e.offen for e in k.entladungen))


def system_gb(v: Verbund, knoten: str, messung: Speichermessung) -> float:
    """Was System und andere Programme laut einer ruhigen Messung (`ruhig`) belegen: belegt minus der bekannten Modelle."""
    return round(max(0.0, messung.belegt_gb - v.belegt_bekannt_gb(knoten)), 2)


def entladungen_aufraeumen(k: Knoten) -> None:
    """Bestätigte Entladungen, die eine spätere Messung schon zeigt, sind erledigt; ohne Messung gleich nach der Bestätigung."""
    m = k.messung
    k.entladungen = [e for e in k.entladungen if e.offen or (m is not None and e.ende_s > m.zeit_s - MESSDAUER_S)]
