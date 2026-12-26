"""Speicherplaner: passt ein Modell auf einen Knoten, und was müsste dafür weichen?

Reine Funktion über den Verbund. Geschützte, rechnende, zugeteilte und für wartende Aufträge oder
begonnene Arbeiten benötigte Modelle bleiben erhalten; wartende zählen nur, wenn sie gerade zugeteilt werden dürften
(Verbund.zuteilbare_wartende_auf_familie). Fristen richten sich nach Bedarf und Leerlauf.
Nur so viel freigeben wie nötig: zusätzliche Instanzen zuerst, danach nach Speicherbedarf.
Reserviert wird mindestens der Bedarf, bei höherem Ist-Verbrauch der gemessene Wert.
Der Plan ist zugleich die Vorschau ("Speicher freigeben").
"""

from __future__ import annotations

from pydantic import BaseModel, Field

from .messungen import Messwerk
from .modelle import Modell, Verbund
from .speicherlage import gewinn_gb
from .werte import Modellzustand
from .text import komma


class Speicherplan(BaseModel):
    knoten: str
    benoetigt_gb: float
    frei_gb: float
    passt: bool
    entladen: list[str] = Field(default_factory=list)       # Modellkennungen, größte zuerst
    frei_nach_s: float | None = None                         # wann es ohne Entladen passen würde
    blockiert_durch: list[str] = Field(default_factory=list)  # rechnende Modelle, die den Platz halten
    aufwand_s: float = 0.0                                   # Entladen plus Laden, aus Messung oder Schätzung
    begruendung: str = ""


def entladbar(verbund: Verbund, m: Modell, jetzt: float, nur_leerlauf: bool, leerlauf_grenze_s: float | None = None,
              fuer_arbeit: str | None = None, anforderung: bool = False) -> tuple[bool, str]:
    """Ob ein Modell weichen darf, mit Grund, warum nicht. `fuer_arbeit`: die Arbeit, für die Platz gebraucht wird.
    `anforderung`: ein Auftrag will jetzt rechnen (Zuteiler). Dann weicht ein Modell, das die Bedarfsfrist keinen Auftrag
    hatte (HELF-161). Größe und Art schützen nicht (LS-14), nur der Schutz des Dienstes."""
    r = verbund.regelwerk
    if m.zustand != Modellzustand.GELADEN or verbund.belegung(m.kennung):
        return False, "rechnet, lädt oder ist schon zugeteilt"
    if m.geschuetzt:
        return False, "vom Dienst geschützt (Maschinenraum: Leitstelle darf nicht anhalten)"
    knoten = verbund.dienste[m.dienst].knoten
    if any(a.wartet_auf_knoten in (None, knoten) for a in verbund.zuteilbare_wartende_auf_familie(m.familie)):
        return False, "ein Auftrag wartet darauf"     # wartet er auf einem anderen Rechner, hält er diese Kopie nicht
    if (w := verbund.arbeit_haelt(m.kennung, ausser=fuer_arbeit)) is not None:
        return False, f"die begonnene Arbeit {w.titel} nutzt es (zuletzt vor {jetzt - w.modelle[m.kennung]:.0f} s)"
    if anforderung:
        zuletzt = m.letzte_nutzung_s if m.letzte_nutzung_s is not None else m.geladen_seit_s
        if zuletzt is not None and jetzt - zuletzt < r.bedarfsfrist_s:
            return False, f"vor {jetzt - zuletzt:.0f} s zuletzt gebraucht (Bedarfsfrist {r.bedarfsfrist_s:.0f} s)"
    grenze = verbund.entladen_nach_s(m) if leerlauf_grenze_s is None else leerlauf_grenze_s
    if nur_leerlauf and m.letzte_nutzung_s is not None and jetzt - m.letzte_nutzung_s < grenze:
        return False, f"wurde vor {jetzt - m.letzte_nutzung_s:.0f} s zuletzt genutzt (Frist {grenze:.0f} s)"
    return True, "darf weichen"


def planen(verbund: Verbund, knoten: str, benoetigt_gb: float, messwerk: Messwerk, familie: str | None = None, nur_leerlauf: bool = False,
           leerlauf_grenze_s: float | None = None, fuer_arbeit: str | None = None, verschont: frozenset[str] = frozenset(),
           kleinste_zuerst: bool = False, anforderung: bool = False) -> Speicherplan:
    """Plant, ob benoetigt_gb auf dem Knoten Platz findet; entlädt nur so viel wie nötig, größte zuerst. `verschont`:
    Familien, die für diesen Plan nicht weichen; `kleinste_zuerst`: für kleinen Bedarf (Einbettungsinstanzen) weichen erst
    die kleinen ungenutzten Modelle, damit nicht ein großes für ein Gigabyte geht."""
    jetzt = verbund.zeit_s
    frei = verbund.frei_gb(knoten)
    ladezeit = messwerk.ladezeit(familie, knoten, benoetigt_gb).sekunden if familie else messwerk.ladezeit_schaetzung(benoetigt_gb)
    if benoetigt_gb <= frei:
        return Speicherplan(knoten=knoten, benoetigt_gb=benoetigt_gb, frei_gb=frei, passt=True, aufwand_s=ladezeit,
                            begruendung=f"{komma(benoetigt_gb)} GB passen, {komma(frei)} GB frei")
    # weitere Instanzen weichen vor allen anderen, dann die größten (ZUSAMMENSPIEL Z3)
    kandidaten = sorted((m for m in verbund.modelle_auf(knoten) if m.familie not in verschont
                         and entladbar(verbund, m, jetzt, nur_leerlauf, leerlauf_grenze_s, fuer_arbeit, anforderung)[0]),
                        key=lambda m: (m.zusatz, -gewinn_gb(verbund, m) if kleinste_zuerst else gewinn_gb(verbund, m)), reverse=True)
    entladen: list[str] = []
    gewonnen = 0.0
    for m in kandidaten:
        if frei + gewonnen >= benoetigt_gb:
            break
        entladen.append(m.kennung)
        gewonnen += gewinn_gb(verbund, m)
    if frei + gewonnen >= benoetigt_gb:
        namen = ", ".join(verbund.modelle[k].name for k in entladen)
        return Speicherplan(knoten=knoten, benoetigt_gb=benoetigt_gb, frei_gb=frei, passt=True, entladen=entladen,
                            aufwand_s=ladezeit + messwerk.entladezeit_s * len(entladen),
                            begruendung=f"passt nach Entladen von {namen} ({komma(gewonnen)} GB)")
    # Passt nicht: wann würde es? Wenn rechnende Modelle fertig sind und weichen könnten.
    rechnende = [m for m in verbund.modelle_auf(knoten) if m.im_speicher and verbund.belegung(m.kennung) and not m.geschuetzt]
    frei_nach = None
    blockiert = []
    freiwerdend = sorted((max((messwerk.rest_s(a.anwendung, a.faehigkeit.value, a.fortschritt_s)
                              for a in verbund.belegung(m.kennung)), default=0.0), m.kennung, m) for m in rechnende)
    nach_ende = frei + gewonnen
    for rest, _, m in freiwerdend:
        blockiert.append(m.kennung)
        nach_ende += gewinn_gb(verbund, m)
        if nach_ende >= benoetigt_gb:
            frei_nach = rest
            break
    gruende = "; ".join(f"{m.name}: {entladbar(verbund, m, jetzt, nur_leerlauf, leerlauf_grenze_s, fuer_arbeit, anforderung)[1]}" for m in verbund.modelle_auf(knoten) if m.im_speicher and m.kennung not in entladen)
    return Speicherplan(knoten=knoten, benoetigt_gb=benoetigt_gb, frei_gb=frei, passt=False, entladen=[], frei_nach_s=frei_nach, blockiert_durch=blockiert,
                        aufwand_s=ladezeit, begruendung=f"{komma(benoetigt_gb)} GB passen nicht neben {komma(verbund.geladen_gb(knoten))} GB ({komma(frei)} GB frei). {gruende}")
