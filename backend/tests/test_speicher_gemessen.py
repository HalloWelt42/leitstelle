"""Es zählt, was wirklich frei ist, und bevor der Speicher voll läuft, weicht ein Modell (HELF-724).

Anlass (26.12.2026): Am kleinen Mac schrumpfte das feste Budget von 22 auf 19,8 GB, weil der Verbrauch von System und
Programmen abgezogen wurde, und ruhende Modelle zählten mit ihrem Bedarf (17 GB) statt mit dem, was sie belegen (rund 7 GB).
Die Leitstelle sah 2,8 GB frei, gemessen waren es 11,5 GB."""

from __future__ import annotations

import asyncio

import pytest

from leitstelle.kern import speicherlage
from leitstelle.kern.modelle import Verbund
from leitstelle.kern.speicherlage import Speichermessung, budget, ladung_pruefen, notbremse_wahl, notfall
from leitstelle.kern.speicherplaner import planen
from leitstelle.kern.messungen import Messwerk
from leitstelle.kern.werte import Auftragszustand as Z, Faehigkeit as F, Modellzustand, Speicherdruck
from leitstelle.protokoll.knoten import Messwerte
from leitstelle.simulation.welt import Welt

from schein.agent import ScheinAgent
from schein.laeufer import schein_laeufer
from schein.server import laufend
from test_grafikgrenze import GROSS, _anmeldung, _einrichten, _vorfall_laeufer, geladen, grosser_mac, kleiner_mac
from test_schlaf import _warte_bis, leitstelle

KLEIN = "mac-klein"


def messen(v: Verbund, knoten: str, belegt: float, grafik: float | None = None, druck: Speicherdruck | None = None) -> None:
    v.knoten[knoten].messung = Speichermessung(zeit_s=v.zeit_s, gesamt_gb=v.knoten[knoten].speicher_gb, belegt_gb=belegt, grafik_belegt_gb=grafik, druck=druck)


# ── Budget und System ────────────────────────────────────────────────────
@pytest.mark.parametrize("system", [2.0, 12.2, 25.0])
def test_system_kuerzt_das_budget_nicht(system):
    """Mit Messung hängt das Budget nicht am Verbrauch von System und Programmen, weder das feste noch das gerechnete."""
    for v, kn in ((kleiner_mac(), KLEIN), (grosser_mac(), GROSS)):
        messen(v, kn, belegt=20)
        v.knoten[kn].system_gb = 6.0
        vorher = budget(v.knoten[kn], v.regelwerk)
        v.knoten[kn].system_gb = system
        assert budget(v.knoten[kn], v.regelwerk) == vorher


def test_ohne_messung_schuetzt_die_schaetzung_fuer_das_system():
    v = kleiner_mac()
    v.knoten[KLEIN].grafik_grenze_gemessen_gb = None
    v.knoten[KLEIN].system_gb = 25.0                          # niemand misst: die Schätzung ist die einzige Sicht
    assert v.budget_gb(KLEIN) == 7.0 and v.frei_gb(KLEIN) == 7.0


def test_ruhende_modelle_zaehlen_mit_dem_was_sie_belegen():
    """Der kleine Mac vom 26.12.: Sprachmodell mit 12 GB Bedarf ruht und belegt 3 GB, gemessen 19,2 GB belegt."""
    v = kleiner_mac()
    v.knoten[KLEIN].system_gb = 12.2
    geladen(v, "tts", "turbo", "hand", vor_s=100)
    for k, gb in (("tts", 3.0), ("turbo", 3.0), ("hand", 1.0)):
        v.modelle[k].gb_jetzt = gb
    messen(v, KLEIN, belegt=19.2, grafik=9.4)
    s = v.speicherlage(KLEIN)
    # Speicher 32 - 19,2 - 4 Toleranz = 8,8; Grafik 24,96 - 4 - 9,4 = 11,56; festes Budget 22 - 7 = 15: der Speicher bindet
    assert s.frei_gb == pytest.approx(8.8) and s.bindet == "gemessen" and s.echt.wachstum_gb == 0
    assert ladung_pruefen(v, "whisper").passt


def test_rechnendes_modell_behaelt_platz_zum_wachsen():
    """Dasselbe Modell rechnet: bis zu seinem Bedarf wächst es noch 9 GB, die dürfen nicht vergeben werden."""
    v = kleiner_mac()
    geladen(v, "tts", vor_s=100)
    v.modelle["tts"].gb_jetzt, v.modelle["tts"].zustand = 3.0, Modellzustand.RECHNET
    messen(v, KLEIN, belegt=15.0, grafik=6.0)
    s = v.speicherlage(KLEIN)
    assert s.echt.wachstum_gb == 9.0 and s.frei_gb == pytest.approx(32 - 15 - 4 - 9)
    assert not ladung_pruefen(v, "whisper").passt


def test_messung_unter_dem_bekannten_verspricht_keinen_platz():
    """Der Läufer hat den Speicher ruhender Modelle ausgelagert, die Messung zeigt 30 GB. Beim Rechnen holt er ihn zurück."""
    v = grosser_mac()
    geladen(v, "next80", "q36", "vl30", vor_s=100)            # 92 GB
    messen(v, GROSS, belegt=40, grafik=30)
    assert v.frei_gb(GROSS) == pytest.approx(88.32 - 92, abs=0.01) and not ladung_pruefen(v, "vl8").passt


def test_festes_budget_deckelt_was_modelle_wirklich_belegen():
    v = kleiner_mac()
    v.knoten[KLEIN].budget_fest_gb = 10.0
    geladen(v, "tts", vor_s=100)
    v.modelle["tts"].gb_jetzt = 5.0
    messen(v, KLEIN, belegt=10, grafik=5)
    p = ladung_pruefen(v, "whisper")
    assert v.frei_gb(KLEIN) == 5.0 and not p.passt and "im festen Budget sind 5,0 GB frei" in p.grund


def test_plan_rechnet_mit_dem_was_entladen_wirklich_bringt():
    """Ein ruhendes Modell mit 12 GB Bedarf belegt 3 GB: sein Entladen bringt 3 GB, nicht 12."""
    v = kleiner_mac()
    geladen(v, "tts", vor_s=1000)
    v.modelle["tts"].gb_jetzt = 3.0
    messen(v, KLEIN, belegt=20, grafik=14.0)                  # Grafik frei: 24,96 - 4 - 14 = 6,96
    assert planen(v, KLEIN, 9.0, Messwerk()).entladen == ["tts"]
    assert not planen(v, KLEIN, 14.0, Messwerk()).passt


# ── Notbremse: Wahl ──────────────────────────────────────────────────────
def voll(v: Verbund, belegt: float = 127.0, druck: Speicherdruck | None = None) -> None:
    messen(v, GROSS, belegt=belegt, grafik=90, druck=druck)


def test_notfall_ab_der_schwelle_oder_bei_kritischem_druck():
    v = grosser_mac()
    k = v.knoten[GROSS]
    assert notfall(v, k) is None                               # keine Messung
    voll(v, 120.0)
    assert notfall(v, k) is None
    voll(v)
    assert notfall(v, k) == "der Speicher ist zu 99 % belegt"
    voll(v, 100.0, Speicherdruck.WARNUNG)
    assert notfall(v, k) is None
    voll(v, 100.0, Speicherdruck.KRITISCH)
    assert notfall(v, k) == "das System meldet kritischen Speicherdruck"
    v.regelwerk.notbremse_ab_prozent = 0
    assert notfall(v, k) is None


def test_erst_das_kleinste_ungenutzte_das_reicht():
    v = grosser_mac()
    geladen(v, "next80", "q36", "vl30", "vl8", vor_s=1)        # eben benutzt: die Schonfrist zählt im Notfall nicht
    voll(v)                                                    # bis 94 % sind es 6,7 GB: das 8B mit 10 GB reicht
    assert notbremse_wahl(v, GROSS, lambda d: True).kennung == "vl8"
    v.modelle["vl8"].gb_jetzt = 1.0                            # bringt zu wenig: das nächstgrößere
    assert notbremse_wahl(v, GROSS, lambda d: True).kennung == "q36"


def test_reicht_keines_weicht_das_groesste_ungenutzte():
    v = grosser_mac()
    geladen(v, "vl8", "q36", vor_s=100)
    v.modelle["vl8"].gb_jetzt, v.modelle["q36"].gb_jetzt = 1.0, 2.0
    voll(v)
    assert notbremse_wahl(v, GROSS, lambda d: True).kennung == "q36"


def test_rechnendes_nur_wenn_kein_ungenutztes_da_ist():
    v = grosser_mac()
    geladen(v, "next80", "vl8", vor_s=100)
    v.modelle["vl8"].zustand = Modellzustand.RECHNET
    voll(v)
    assert notbremse_wahl(v, GROSS, lambda d: True).kennung == "next80"
    v.modelle["next80"].zustand = Modellzustand.RECHNET
    assert notbremse_wahl(v, GROSS, lambda d: True).kennung == "vl8"


def test_geschuetztes_und_fremdgesteuertes_bleibt():
    v = grosser_mac()
    geladen(v, "vl8", vor_s=100)
    voll(v)
    assert notbremse_wahl(v, GROSS, lambda d: False) is None
    v.modelle["vl8"].schutz_vorgabe = True
    assert notbremse_wahl(v, GROSS, lambda d: True) is None


def test_im_notfall_laedt_nichts():
    v = grosser_mac()
    v.regelwerk.speicher_rest_gb = 0.0
    v.modelle["vl8"].gb = 1.0                                  # passte in den Rest, darf aber nicht
    messen(v, GROSS, belegt=125, grafik=20)
    p = ladung_pruefen(v, "vl8")
    assert not p.passt and "der Speicher ist zu 98 % belegt" in p.grund


# ── Notbremse im Betrieb ─────────────────────────────────────────────────
def _laeufer_mit(*geladen_sind: str):
    """Der Läufer mit den Modellen des Vorfalls, geladen sind nur die genannten."""
    lage = _vorfall_laeufer()
    for k, m in lage.modelle.items():
        m.instanzen = [k] if k in geladen_sind else []
    return lage


async def test_notbremse_entlaedt_das_ungenutzte_sofort_und_nur_eines(tmp_path):
    lage = _laeufer_mit("qwen/qwen3-next-80b", "qwen/qwen3.6-35b-a3b")
    async with laufend(schein_laeufer(lage)) as laeufer_url, leitstelle(tmp_path) as (_app, url, c):
        _, schluessel, anw = await _einrichten(tmp_path, c, url, laeufer_url)
        await anw.aclose()
        agent = ScheinAgent(url, schluessel, dienste=[], anmeldung=_anmeldung(96.0),
                            messwerte=Messwerte(speicher_gesamt_gb=128, speicher_belegt_gb=80, grafik_belegt_gb=65))
        await agent.verbinden()
        try:
            async def bekannt():
                return sum(1 for m in (await c.get("/api/lage")).json()["modelle"] if m["zustand"] == "geladen") == 2
            await _warte_bis(bekannt)
            for _ in range(3):                                  # mehrere Meldungen, solange das Entladen nicht gemessen ist
                await agent._senden("knoten.messwerte", Messwerte(speicher_gesamt_gb=128, speicher_belegt_gb=127, grafik_belegt_gb=65))

            async def entladen():
                return lage.entladevorgaenge == ["qwen/qwen3.6-35b-a3b"]
            await _warte_bis(entladen, 5)
            await asyncio.sleep(speicherlage.MESSDAUER_S + 0.3)
            await agent._senden("knoten.messwerte", Messwerte(speicher_gesamt_gb=128, speicher_belegt_gb=108, grafik_belegt_gb=46))
            await asyncio.sleep(0.5)
            assert lage.entladevorgaenge == ["qwen/qwen3.6-35b-a3b"], "danach ist Luft: das 80B bleibt"
            meldungen = [m["text"] for m in (await c.get("/api/lage")).json()["meldungen"]]
            assert sum("Notbremse auf Großer Mac: der Speicher ist zu 99 % belegt; Qwen3.6 35B A3B" in m for m in meldungen) == 1, meldungen
        finally:
            await agent.beenden()


def test_begonnene_auftraege_zaehlen_als_rechnend():
    """Ein zugeteilter Auftrag hält das Modell schon: erst weicht ein wirklich ungenutztes, auch wenn es größer ist."""
    v = grosser_mac()
    geladen(v, "vl8", "next80", vor_s=1000)
    w = Welt.mit(v)
    a = w.auftrag("app", F.TEXT, laufzeit_s=500, festes_modell="vl8")
    w.laufen(8)
    assert v.auftraege[a.kennung].zustand == Z.LAEUFT
    voll(v)
    assert notbremse_wahl(v, GROSS, lambda d: True).kennung == "next80"


async def test_notbremse_bricht_den_auftrag_ab_wenn_nur_rechnendes_da_ist(tmp_path):
    """Das einzige Modell rechnet: der Auftrag endet mit Grund `speicher`, das Modell wird entladen, der Rechner überlebt."""
    lage = _laeufer_mit("qwen/qwen3-next-80b")
    lage.stuecke, lage.stueck_pause_s = 2000, 0.05
    async with laufend(schein_laeufer(lage)) as laeufer_url, leitstelle(tmp_path) as (_app, url, c):
        _, schluessel, anw = await _einrichten(tmp_path, c, url, laeufer_url)
        agent = ScheinAgent(url, schluessel, dienste=[], anmeldung=_anmeldung(96.0),
                            messwerte=Messwerte(speicher_gesamt_gb=128, speicher_belegt_gb=60, grafik_belegt_gb=46))
        await agent.verbinden()
        try:
            anfrage = asyncio.create_task(anw.post("/chat/completions", json={"model": "qwen/qwen3-next-80b", "stream": True, "messages": []}))

            async def rechnet():
                return any(a["zustand"] == "laeuft" for a in (await c.get("/api/lage")).json()["auftraege"])
            await _warte_bis(rechnet, 10)
            await agent._senden("knoten.messwerte", Messwerte(speicher_gesamt_gb=128, speicher_belegt_gb=127, grafik_belegt_gb=46))
            r = await asyncio.wait_for(anfrage, 10)
            assert "speicher" in r.text and "entlädt die Leitstelle Qwen3 Next 80B" in r.text, r.text[-400:]

            async def entladen():
                return lage.entladevorgaenge == ["qwen/qwen3-next-80b"]
            await _warte_bis(entladen, 5)
            assert lage.abgebrochen == 1 and lage.ladevorgaenge == []
        finally:
            await agent.beenden()
            await anw.aclose()
