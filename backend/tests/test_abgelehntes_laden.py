"""Ein abgelehntes Laden ist kein Laden (HELF-552).

Vorfall vom 23.12.2026, 15:42 Uhr: Qwen4 35B (59,8 GB) sollte auf den großen Mac. Die Leitstelle entlud Qwen3 Next 80B, der
Speicher reichte gemessen trotzdem nicht, das Laden wurde abgelehnt. 16 Sekunden später sollte auch Muse Glimmer 1.5 weichen:
Das abgelehnte Laden zählte als Laden, der zweite Versuch galt als Flattern, und beide Modelle waren 30 Minuten gesperrt. Im
Wartegrund stand davon nichts. Alles gemockt."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass

from leitstelle.kern.modelle import Modell
from leitstelle.kern.umschichter import Umschichter
from leitstelle.kern.werte import Auftragszustand as Z, Faehigkeit as F, Modellzustand
from leitstelle.simulation.welt import Welt

from leitstelle.protokoll.knoten import Messwerte

from conftest import gesperrt
from schein.agent import ScheinAgent
from schein.laeufer import Lage, ScheinModell, schein_laeufer
from schein.server import laufend
from test_grafikgrenze import GROSS, _anmeldung, _einrichten, _gib, geladen, grosser_mac
from test_schlaf import _warte_bis, leitstelle

NEXT, MUSE, QWEN4 = "next", "muse", "qwen4"
GB = {NEXT: ("Qwen3 Next 80B", 45.8), MUSE: ("Muse Glimmer 1.5", 16.2), QWEN4: ("Qwen4 35B A3B", 59.8)}


@dataclass
class KnapperMac(Welt):
    """Nach dem Entladen ist gemessen weniger frei als geplant: Der Läufer lehnt das erste Laden von Qwen4 ab."""

    ablehnungen: int = 1

    def modell_laden(self, modell: str) -> None:
        if modell != QWEN4 or self.ablehnungen == 0:
            return super().modell_laden(modell)
        self.ablehnungen -= 1
        v, m = self.verbund, self.verbund.modelle[modell]
        v.knoten[GROSS].budget_fest_gb = 74.0                                # mit Muse Glimmer daneben fehlen 2 GB
        m.ladesperre_bis_s, m.ladesperre_grund = v.zeit_s + 5, "zu wenig Speicher"
        self.leitstelle.umschichter.ladung_beendet(m.familie, GROSS, gelungen=False)
        for a in v.auftraege.values():
            if a.modell == modell and a.zustand == Z.ZUGETEILT:
                a.zustand, a.dienst, a.modell, a.knoten = Z.EINGEREIHT, None, None, None


def vorfall(**regeln) -> KnapperMac:
    v = grosser_mac(bedarfsfrist_s=0, fenster_s=600, ruhezeit_s=1800, **regeln)
    v.modelle = {k: Modell(kennung=k, name=n, dienst="laeufer", familie=k, faehigkeiten={F.TEXT}, gb=gb, parameter_mrd=30) for k, (n, gb) in GB.items()}
    geladen(v, NEXT, MUSE, vor_s=100)
    return KnapperMac(verbund=v)


def test_zweiter_versuch_nach_ablehnung_ist_kein_flattern():
    w = vorfall()
    a = w.auftrag("app", F.TEXT, laufzeit_s=5, festes_modell=QWEN4)
    w.laufen(200)
    v = w.verbund
    assert w.ablehnungen == 0, "das erste Laden wurde abgelehnt"
    assert not [m for m in gesperrt(w) if "Flattern" in m.grund], "ein abgelehntes Laden ist kein Hin und Her"
    assert v.modelle[NEXT].zustand == Modellzustand.FREI and v.modelle[MUSE].zustand == Modellzustand.FREI
    assert v.auftraege[a.kennung].zustand == Z.FERTIG


def im_wechsel(**regeln) -> KnapperMac:
    """Qwen4, Next und wieder Qwen4: jedes Laden gelingt, nebeneinander passen sie nicht."""
    w = vorfall(**regeln)
    w.ablehnungen = 0
    w.verbund.knoten[GROSS].budget_fest_gb = 74.0
    for i, modell in enumerate((QWEN4, NEXT, QWEN4)):
        w.auftrag("app", F.TEXT, laufzeit_s=5, zeit_s=10 + i * 80, festes_modell=modell)
    return w


def test_echtes_hin_und_her_bleibt_gesperrt_und_steht_im_wartegrund():
    """Gelingt das Laden und muss Qwen4 gleich wieder weichen, ist der nächste Wechsel im Fenster Flattern. Der wartende
    Auftrag sagt, dass und wie lange umladen gesperrt ist."""
    w = im_wechsel(max_massnahmen_je_fenster=50)
    v = w.verbund
    w.laufen(200)
    assert any("Flattern erkannt" in m.grund for m in gesperrt(w))
    wartend = [a for a in v.auftraege.values() if a.zustand == Z.WARTET_SPEICHER]
    assert wartend and all("Umladen ist nach Hin und Her noch " in a.begruendung and a.begruendung.endswith("min gesperrt") for a in wartend), \
        [a.begruendung for a in wartend]
    w.laufen(2000)
    assert all(a.zustand == Z.FERTIG for a in v.auftraege.values()), "nach der Ruhezeit kommt jeder dran"


def test_hoechstzahl_steht_im_wartegrund():
    w = im_wechsel(max_massnahmen_je_fenster=6)
    w.laufen(200)
    wartend = [a for a in w.verbund.auftraege.values() if a.zustand == Z.WARTET_SPEICHER]
    assert [a.begruendung for a in wartend] == ["passt nach Entladen von Qwen3 Next 80B (45,8 GB). "
                                               "Umladen pausiert: Höchstzahl von 6 Maßnahmen in 10 min erreicht"]


def test_nur_das_gescheiterte_laden_wird_vergessen():
    u = Umschichter([])
    u.merke_bewegung("laden", QWEN4, GROSS, 10)
    u.ladung_beendet(QWEN4, GROSS, gelungen=True)
    u.ladung_beendet(QWEN4, GROSS, gelungen=False)                           # ein Laden von Hand, das scheitert: nie gemerkt
    assert u.bewegungen == [(10, f"laden:{QWEN4}@{GROSS}")]
    u.merke_bewegung("entladen", QWEN4, GROSS, 20)
    u.merke_bewegung("laden", QWEN4, GROSS, 30)
    u.ladung_beendet(QWEN4, GROSS, gelungen=False)
    assert u.bewegungen == [(10, f"laden:{QWEN4}@{GROSS}"), (20, f"entladen:{QWEN4}@{GROSS}")]


async def test_im_betrieb_zaehlt_nur_das_gelungene_laden(tmp_path):
    """Der echte Betrieb mit Schein-Läufer: Der Läufer lehnt das erste Laden ab, der zweite Versuch gelingt. Gemerkt bleibt
    genau ein Laden, und nichts ist gesperrt."""
    lage = Lage(modelle={"qwen4": ScheinModell("qwen4", "Qwen4 35B A3B", gb=_gib(59.8), params="35B")}, speicher_gb=_gib(50.0))
    async with laufend(schein_laeufer(lage)) as laeufer_url, leitstelle(tmp_path) as (app, url, c):
        knoten, schluessel, anw = await _einrichten(tmp_path, c, url, laeufer_url)
        agent = ScheinAgent(url, schluessel, dienste=[], anmeldung=_anmeldung(96.0),
                            messwerte=Messwerte(speicher_gesamt_gb=128, speicher_belegt_gb=20, grafik_belegt_gb=5))
        await agent.verbinden()
        umschichter = app.state.betrieb.kern.umschichter
        try:
            anfrage = asyncio.create_task(anw.post("/chat/completions", json={"model": "qwen4", "messages": []}))

            async def abgelehnt():
                return any(m["ladesperre_grund"] for m in (await c.get("/api/lage")).json()["modelle"])
            await _warte_bis(abgelehnt, 20)
            assert not [b for _, b in umschichter.bewegungen if b.startswith("laden:")], "die Ablehnung ist vergessen"
            lage.speicher_gb = _gib(100.0)
            r = await asyncio.wait_for(anfrage, 40)
            assert r.status_code == 200, r.text
            assert [b for _, b in umschichter.bewegungen if b.startswith("laden:")] == [f"laden:qwen4@{knoten}"]
            assert umschichter.sperren == {} and umschichter.offene_ladungen == {}
        finally:
            await agent.beenden()
            await anw.aclose()
