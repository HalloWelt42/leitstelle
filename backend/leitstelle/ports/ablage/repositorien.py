"""Repositorien je Aggregat. Niemand spricht an ihnen vorbei mit der Datenbank.

Jede Methode öffnet ihre eigene kurze Sitzung; gelesen wird vollständig, bevor geschrieben wird.
"""

from __future__ import annotations

from sqlalchemy import delete, func, select

from ...kern.messungen import Messwerk, Mittel
from ...kern.modelle import Massnahme, Regelwerk
from ...kern.werte import Auftragszustand, Faehigkeit, Massnahmenart, Massnahmenzustand, OFFENE_ZUSTAENDE, Prioritaet, Zone
from ...protokoll.steckbrief import Bildsteckbrief
from .datenbank import Datenbank
from .eintraege import (AliasEintrag, AnwendungEintrag, AuftragEintrag, BetriebEinstellung, Bewegung, DienstEintrag, FaehigkeitsprobeEintrag, Kennzahlen,
                        KnotenEintrag, PruefEintrag, Schlafstand, SteckbriefEintrag, BildablageEintrag)
from .tabellen import (
    AliasTabelle,
    AnwendungTabelle,
    AuftragTabelle,
    BewegungTabelle,
    BildablageTabelle,
    BildsteckbriefTabelle,
    FaehigkeitsprobeTabelle,
    RuhezeitTabelle,
    SteckbriefTabelle,
    DienstTabelle,
    EinstellungTabelle,
    KnotenTabelle,
    MassnahmeTabelle,
    MessungTabelle,
    PruefTabelle,
)


def _felder(zeile, *namen: str) -> dict:
    return {n: getattr(zeile, n) for n in namen}


class KnotenAblage:
    FELDER = ("kennung", "name", "adresse", "zone", "speicher_gb", "system_gb", "budget_fest_gb", "hintergrund_von", "hintergrund_bis",
              "bevorzugt_fuer", "agent_fingerabdruck", "agent_geheim")

    def __init__(self, db: Datenbank) -> None:
        self.db = db

    async def alle(self) -> list[KnotenEintrag]:
        async with self.db.sitzung() as s:
            zeilen = (await s.scalars(select(KnotenTabelle).order_by(KnotenTabelle.name))).all()
            return [KnotenEintrag(**_felder(z, *self.FELDER)) for z in zeilen]

    async def speichern(self, k: KnotenEintrag) -> None:
        async with self.db.sitzung() as s, s.begin():
            await s.merge(KnotenTabelle(**k.model_dump(mode="json")))

    async def loeschen(self, kennung: str) -> None:
        async with self.db.sitzung() as s, s.begin():
            await s.execute(delete(KnotenTabelle).where(KnotenTabelle.kennung == kennung))


class DienstAblage:
    FELDER = tuple(DienstEintrag.model_fields)

    def __init__(self, db: Datenbank) -> None:
        self.db = db

    async def alle(self) -> list[DienstEintrag]:
        async with self.db.sitzung() as s:
            zeilen = (await s.scalars(select(DienstTabelle).order_by(DienstTabelle.name))).all()
            return [DienstEintrag(**_felder(z, *self.FELDER)) for z in zeilen]

    async def speichern(self, d: DienstEintrag) -> None:
        async with self.db.sitzung() as s, s.begin():
            await s.merge(DienstTabelle(**d.model_dump(mode="json")))

    async def loeschen(self, kennung: str) -> None:
        async with self.db.sitzung() as s, s.begin():
            await s.execute(delete(DienstTabelle).where(DienstTabelle.kennung == kennung))


class AnwendungAblage:
    def __init__(self, db: Datenbank) -> None:
        self.db = db

    @staticmethod
    def _eintrag(z: AnwendungTabelle) -> AnwendungEintrag:
        return AnwendungEintrag(
            kennung=z.kennung, name=z.name, schluessel_fingerabdruck=z.schluessel_fingerabdruck, schluessel_geheim=z.schluessel_geheim,
            prioritaet=Prioritaet(z.prioritaet), faehigkeiten={Faehigkeit(f) for f in z.faehigkeiten}, zonen={Zone(x) for x in z.zonen},
            extern_erlaubt=z.extern_erlaubt, gleichzeitig=z.gleichzeitig,
            docker_projekte=list(z.docker_projekte or []), bildarchiv=bool(z.bildarchiv),
            schleifenwaechter=bool(z.schleifenwaechter), gesperrt=z.gesperrt, sperrgrund=z.sperrgrund, angelegt_s=z.angelegt_s)

    async def alle(self) -> list[AnwendungEintrag]:
        async with self.db.sitzung() as s:
            return [self._eintrag(z) for z in (await s.scalars(select(AnwendungTabelle).order_by(AnwendungTabelle.name))).all()]

    async def speichern(self, a: AnwendungEintrag) -> None:
        daten = a.model_dump(mode="json")
        daten["prioritaet"] = int(a.prioritaet)
        daten["faehigkeiten"] = sorted(f.value for f in a.faehigkeiten)
        daten["zonen"] = sorted(z.value for z in a.zonen)
        async with self.db.sitzung() as s, s.begin():
            await s.merge(AnwendungTabelle(**daten))

    async def loeschen(self, kennung: str) -> None:
        async with self.db.sitzung() as s, s.begin():
            await s.execute(delete(AnwendungTabelle).where(AnwendungTabelle.kennung == kennung))


class AliasAblage:
    def __init__(self, db: Datenbank) -> None:
        self.db = db

    async def alle(self) -> list[AliasEintrag]:
        async with self.db.sitzung() as s:
            return [AliasEintrag(alias=z.alias, familie=z.familie) for z in (await s.scalars(select(AliasTabelle))).all()]

    async def speichern(self, a: AliasEintrag) -> None:
        async with self.db.sitzung() as s, s.begin():
            await s.merge(AliasTabelle(alias=a.alias, familie=a.familie))

    async def loeschen(self, alias: str) -> None:
        async with self.db.sitzung() as s, s.begin():
            await s.execute(delete(AliasTabelle).where(AliasTabelle.alias == alias))


class SteckbriefAblage:
    def __init__(self, db: Datenbank) -> None:
        self.db = db

    async def alle(self) -> list[SteckbriefEintrag]:
        async with self.db.sitzung() as s:
            return [SteckbriefEintrag(familie=z.familie, zweck=z.zweck, eignung=list(z.eignung), sprachen=list(z.sprachen),
                                      parameter_aktiv_mrd=z.parameter_aktiv_mrd)
                    for z in (await s.scalars(select(SteckbriefTabelle))).all()]

    async def speichern(self, e: SteckbriefEintrag) -> None:
        async with self.db.sitzung() as s, s.begin():
            await s.merge(SteckbriefTabelle(**e.model_dump(mode="json")))

    async def loeschen(self, familie: str) -> None:
        async with self.db.sitzung() as s, s.begin():
            await s.execute(delete(SteckbriefTabelle).where(SteckbriefTabelle.familie == familie))


class RuhezeitAblage:
    """Eigene Ruhezeiten je Modellfamilie (HELF-521)."""

    def __init__(self, db: Datenbank) -> None:
        self.db = db

    async def alle(self) -> dict[str, float]:
        async with self.db.sitzung() as s:
            return {z.familie: z.sekunden for z in (await s.scalars(select(RuhezeitTabelle))).all()}

    async def setzen(self, familie: str, sekunden: float | None) -> None:
        async with self.db.sitzung() as s, s.begin():
            if sekunden is None:
                await s.execute(delete(RuhezeitTabelle).where(RuhezeitTabelle.familie == familie))
            else:
                await s.merge(RuhezeitTabelle(familie=familie, sekunden=sekunden))


class ProbenAblage:
    """Fähigkeitsproben: je Familie und Fähigkeit das letzte Ergebnis."""

    FELDER = tuple(FaehigkeitsprobeEintrag.model_fields)

    def __init__(self, db: Datenbank) -> None:
        self.db = db

    async def alle(self) -> list[FaehigkeitsprobeEintrag]:
        async with self.db.sitzung() as s:
            return [FaehigkeitsprobeEintrag(**_felder(z, *self.FELDER)) for z in (await s.scalars(select(FaehigkeitsprobeTabelle))).all()]

    async def speichern(self, e: FaehigkeitsprobeEintrag) -> None:
        async with self.db.sitzung() as s, s.begin():
            await s.merge(FaehigkeitsprobeTabelle(**e.model_dump(mode="json")))


class BildsteckbriefAblage:
    """Bild-Steckbriefe: je Familie der zuletzt vom Dienst gelesene."""

    def __init__(self, db: Datenbank) -> None:
        self.db = db

    async def alle(self) -> dict[str, Bildsteckbrief]:
        async with self.db.sitzung() as s:
            return {z.familie: Bildsteckbrief.model_validate(z.steckbrief) for z in (await s.scalars(select(BildsteckbriefTabelle))).all()}

    async def speichern(self, familie: str, steckbrief: Bildsteckbrief) -> None:
        async with self.db.sitzung() as s, s.begin():
            await s.merge(BildsteckbriefTabelle(familie=familie, steckbrief=steckbrief.model_dump(mode="json")))


class BildablageAblage:
    """Erzeugte Bilder, die auf die Abholung warten; nur die Angaben, die Dateien liegen im Datenordner."""

    FELDER = ("kennung", "anwendung", "auftrag", "familie", "beschreibung", "seed", "breite", "hoehe", "schritte", "nummer", "bytes", "erzeugt_s")

    def __init__(self, db: Datenbank) -> None:
        self.db = db

    async def speichern(self, e: BildablageEintrag) -> None:
        async with self.db.sitzung() as s, s.begin():
            s.add(BildablageTabelle(**e.model_dump()))

    async def aelteste(self, anzahl: int) -> list[BildablageEintrag]:
        async with self.db.sitzung() as s:
            zeilen = (await s.scalars(select(BildablageTabelle).order_by(BildablageTabelle.erzeugt_s).limit(anzahl))).all()
            return [BildablageEintrag(**_felder(z, *self.FELDER)) for z in zeilen]

    async def holen(self, kennung: str) -> BildablageEintrag | None:
        async with self.db.sitzung() as s:
            z = await s.get(BildablageTabelle, kennung)
            return BildablageEintrag(**_felder(z, *self.FELDER)) if z else None

    async def summe(self) -> tuple[int, int]:
        """(Anzahl, Bytes) aller wartenden Bilder."""
        async with self.db.sitzung() as s:
            anzahl, bytes_ = (await s.execute(select(func.count(), func.coalesce(func.sum(BildablageTabelle.bytes), 0)))).one()
            return int(anzahl), int(bytes_)

    async def loeschen(self, kennung: str) -> None:
        async with self.db.sitzung() as s, s.begin():
            await s.execute(delete(BildablageTabelle).where(BildablageTabelle.kennung == kennung))


class AuftragAblage:
    FELDER = tuple(AuftragEintrag.model_fields)

    def __init__(self, db: Datenbank) -> None:
        self.db = db

    @classmethod
    def _eintrag(cls, z: AuftragTabelle) -> AuftragEintrag:
        return AuftragEintrag(**_felder(z, *cls.FELDER))

    async def speichern(self, a: AuftragEintrag) -> None:
        daten = a.model_dump(mode="json")
        daten["prioritaet"] = int(a.prioritaet)
        async with self.db.sitzung() as s, s.begin():
            await s.merge(AuftragTabelle(**daten))

    async def holen(self, kennung: str) -> AuftragEintrag | None:
        async with self.db.sitzung() as s:
            z = await s.get(AuftragTabelle, kennung)
            return self._eintrag(z) if z else None

    async def seite(self, ab: int = 0, anzahl: int = 50, anwendung: str | None = None, zustand: Auftragszustand | None = None) -> tuple[list[AuftragEintrag], int]:
        """Neueste zuerst, seitenweise, mit Gesamtzahl für die Anzeige."""
        bedingung = []
        if anwendung:
            bedingung.append(AuftragTabelle.anwendung == anwendung)
        if zustand:
            bedingung.append(AuftragTabelle.zustand == zustand.value)
        async with self.db.sitzung() as s:
            gesamt = await s.scalar(select(func.count()).select_from(AuftragTabelle).where(*bedingung)) or 0
            zeilen = (await s.scalars(select(AuftragTabelle).where(*bedingung).order_by(AuftragTabelle.eingang_s.desc()).offset(ab).limit(anzahl))).all()
            return [self._eintrag(z) for z in zeilen], gesamt

    async def fertige_mit_familie(self, anzahl: int = 2000) -> list[AuftragEintrag]:
        """Die jüngsten fertigen Aufträge mit bekanntem Modell: Grundlage der Messwerte im Steckbrief."""
        async with self.db.sitzung() as s:
            zeilen = (await s.scalars(select(AuftragTabelle).where(AuftragTabelle.zustand == Auftragszustand.FERTIG.value,
                                                                    AuftragTabelle.familie.is_not(None), AuftragTabelle.start_s.is_not(None))
                                      .order_by(AuftragTabelle.eingang_s.desc()).limit(anzahl))).all()
            return [self._eintrag(z) for z in zeilen]

    async def kennzahlen(self, ab_s: float) -> Kennzahlen:
        """Abgeschlossene Aufträge seit `ab_s`: Anzahl je Ausgang, mittlere Wartezeit und Zeit bis zum ersten Stück."""
        # die Zustände stehen da, damit der Index ix_auftraege_ende trägt; ohne sie liest SQLite alle Aufträge
        beendet = [z.value for z in (Auftragszustand.FERTIG, Auftragszustand.FEHLGESCHLAGEN, Auftragszustand.ABGEBROCHEN, Auftragszustand.ABGELEHNT)]
        async with self.db.sitzung() as s:
            zeilen = (await s.execute(select(AuftragTabelle.zustand, func.count(), func.avg(AuftragTabelle.start_s - AuftragTabelle.eingang_s),
                                             func.avg(AuftragTabelle.erstes_stueck_s))
                                      .where(AuftragTabelle.zustand.in_(beendet), AuftragTabelle.ende_s >= ab_s).group_by(AuftragTabelle.zustand))).all()
        k = Kennzahlen(ab_s=ab_s)
        for zustand, anzahl, warten, erstes in zeilen:
            if zustand == Auftragszustand.FERTIG.value:
                k.fertig, k.wartezeit_mittel_s, k.erstes_stueck_mittel_s = anzahl, warten, erstes
            elif zustand == Auftragszustand.FEHLGESCHLAGEN.value:
                k.fehler = anzahl
            elif zustand == Auftragszustand.ABGEBROCHEN.value:
                k.abgebrochen = anzahl
            elif zustand == Auftragszustand.ABGELEHNT.value:
                k.abgelehnt = anzahl
        return k

    async def offene_als_abgebrochen(self, ende_s: float) -> int:
        """Nach einem Neustart: was offen war, hat keine Verbindung mehr. Gibt die Zahl zurück."""
        offen = [z.value for z in OFFENE_ZUSTAENDE]
        async with self.db.sitzung() as s, s.begin():
            zeilen = (await s.scalars(select(AuftragTabelle).where(AuftragTabelle.zustand.in_(offen)))).all()
            for z in zeilen:
                z.zustand = Auftragszustand.ABGEBROCHEN.value
                z.grund = "neustart"
                z.begruendung = "Die Leitstelle wurde neu gestartet; die Verbindung der Anwendung bestand nicht mehr."
                z.ende_s = ende_s
            return len(zeilen)


class MassnahmenAblage:
    def __init__(self, db: Datenbank) -> None:
        self.db = db

    async def speichern(self, m: Massnahme) -> None:
        daten = m.model_dump(mode="json", exclude={"bewegungen"})
        async with self.db.sitzung() as s, s.begin():
            await s.merge(MassnahmeTabelle(**daten))

    async def neueste(self, anzahl: int = 50, ab: int = 0) -> tuple[list[Massnahme], int]:
        async with self.db.sitzung() as s:
            gesamt = await s.scalar(select(func.count()).select_from(MassnahmeTabelle)) or 0
            zeilen = (await s.scalars(select(MassnahmeTabelle).order_by(MassnahmeTabelle.zeit_s.desc()).offset(ab).limit(anzahl))).all()
            return [Massnahme(kennung=z.kennung, art=Massnahmenart(z.art), zustand=Massnahmenzustand(z.zustand), regel=z.regel, zeit_s=z.zeit_s, grund=z.grund,
                              gewinn_s=z.gewinn_s, aufwand_s=z.aufwand_s, schritte=list(z.schritte), auftraege=list(z.auftraege), knoten=z.knoten,
                              modell=z.modell, richtung=z.richtung) for z in zeilen], gesamt


class MessAblage:
    """Messwerk dauerhaft: je Art und Schlüssel der gleitende Mittelwert mit Anzahl."""

    ARTEN = ("ladezeiten", "startzeiten", "laufzeiten")

    def __init__(self, db: Datenbank) -> None:
        self.db = db
        self._stand: dict[tuple[str, str], tuple[float, int]] = {}   # was in der Datenbank steht

    async def laden(self) -> Messwerk:
        mw = Messwerk()
        async with self.db.sitzung() as s:
            for z in (await s.scalars(select(MessungTabelle))).all():
                if z.art in self.ARTEN:
                    getattr(mw, z.art)[z.schluessel] = Mittel(wert=z.wert, anzahl=z.anzahl)
                    self._stand[z.art, z.schluessel] = (z.wert, z.anzahl)
        return mw

    async def speichern(self, mw: Messwerk) -> None:
        """Schreibt nur, was sich seit dem letzten Mal geändert hat: jeder fertige Auftrag ändert einen Wert von über hundert,
        und alle neu zu schreiben hielt die Schreibfolge so auf, dass sie Minuten hinterherhing (HELF-542)."""
        neu = {(art, schluessel): (m.wert, m.anzahl) for art in self.ARTEN for schluessel, m in getattr(mw, art).items()
               if self._stand.get((art, schluessel)) != (m.wert, m.anzahl)}
        if not neu:
            return
        async with self.db.sitzung() as s, s.begin():
            for (art, schluessel), (wert, anzahl) in neu.items():
                await s.merge(MessungTabelle(art=art, schluessel=schluessel, wert=wert, anzahl=anzahl))
        self._stand |= neu


class EinstellungAblage:
    def __init__(self, db: Datenbank) -> None:
        self.db = db

    async def _lesen(self, schluessel: str) -> dict | None:
        async with self.db.sitzung() as s:
            z = await s.get(EinstellungTabelle, schluessel)
            return dict(z.wert) if z else None

    async def _schreiben(self, schluessel: str, wert: dict) -> None:
        async with self.db.sitzung() as s, s.begin():
            await s.merge(EinstellungTabelle(schluessel=schluessel, wert=wert))

    async def regelwerk(self) -> Regelwerk:
        """Vorgaben ab Werk, darüber was von Hand abweicht."""
        daten = await self._lesen("regelwerk")
        return Regelwerk.model_validate(daten) if daten else Regelwerk()

    async def regelwerk_speichern(self, r: Regelwerk) -> None:
        """Nur die Abweichungen von der Vorgabe: ein nie geänderter Wert folgt einer neuen Vorgabe einer späteren Fassung."""
        await self._schreiben("regelwerk", r.abweichungen())

    async def betrieb(self) -> BetriebEinstellung:
        daten = await self._lesen("betrieb")
        return BetriebEinstellung.model_validate(daten) if daten else BetriebEinstellung()

    async def betrieb_speichern(self, b: BetriebEinstellung) -> None:
        await self._schreiben("betrieb", b.model_dump(mode="json"))

    async def schlaf(self) -> Schlafstand:
        daten = await self._lesen("schlaf")
        return Schlafstand.model_validate(daten) if daten else Schlafstand()

    async def schlaf_speichern(self, s: Schlafstand) -> None:
        await self._schreiben("schlaf", s.model_dump(mode="json"))


class PruefAblage:
    def __init__(self, db: Datenbank) -> None:
        self.db = db

    async def anhaengen(self, e: PruefEintrag) -> None:
        async with self.db.sitzung() as s, s.begin():
            s.add(PruefTabelle(zeit_s=e.zeit_s, wer=e.wer, was=e.was, gegenstand=e.gegenstand))

    async def neueste(self, anzahl: int = 100) -> list[PruefEintrag]:
        async with self.db.sitzung() as s:
            zeilen = (await s.scalars(select(PruefTabelle).order_by(PruefTabelle.nummer.desc()).limit(anzahl))).all()
            return [PruefEintrag(zeit_s=z.zeit_s, wer=z.wer, was=z.was, gegenstand=z.gegenstand) for z in zeilen]


class BewegungsAblage:
    def __init__(self, db: Datenbank) -> None:
        self.db = db

    async def anhaengen(self, b: Bewegung) -> None:
        async with self.db.sitzung() as s, s.begin():
            s.add(BewegungTabelle(**b.model_dump(mode="json")))

    async def neueste(self, anzahl: int = 50, ab: int = 0) -> tuple[list[Bewegung], int]:
        async with self.db.sitzung() as s:
            gesamt = await s.scalar(select(func.count()).select_from(BewegungTabelle)) or 0
            zeilen = (await s.scalars(select(BewegungTabelle).order_by(BewegungTabelle.nummer.desc()).offset(ab).limit(anzahl))).all()
            return [Bewegung(**_felder(z, *Bewegung.model_fields)) for z in zeilen], gesamt


class Ablage:
    """Alle Repositorien über einer Datenbank."""

    def __init__(self, db: Datenbank) -> None:
        self.db = db
        self.knoten = KnotenAblage(db)
        self.dienste = DienstAblage(db)
        self.anwendungen = AnwendungAblage(db)
        self.aliasse = AliasAblage(db)
        self.auftraege = AuftragAblage(db)
        self.massnahmen = MassnahmenAblage(db)
        self.messungen = MessAblage(db)
        self.einstellungen = EinstellungAblage(db)
        self.pruefung = PruefAblage(db)
        self.bewegungen = BewegungsAblage(db)
        self.steckbriefe = SteckbriefAblage(db)
        self.ruhezeiten = RuhezeitAblage(db)
        self.proben = ProbenAblage(db)
        self.bildsteckbriefe = BildsteckbriefAblage(db)
        self.bildablage = BildablageAblage(db)
