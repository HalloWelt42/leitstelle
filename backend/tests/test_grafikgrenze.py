"""Was auf einem Rechner machbar ist, weiß und erzwingt die Leitstelle (LS-38).

Vorfall vom 03.12.2026: Der große Mac (M4 Max, 128 GB) stürzte im Grafiktreiber ab. Geladen waren Qwen3 Next 80B (41,8 GB),
Qwen3.6 35B A3B (19,0 GB) und Qwen3-VL-30B-A3B (31,2 GB), dann kam Qwen3-VL-8B (rund 10 GB) dazu: über 100 GB, die
empfohlene Arbeitsmenge der Grafik ist dort 96 GiB. Das Budget der Leitstelle war Speicher minus Reserve (rund 110 GB).

Hier: Budget aus Speicher und Grafikgrenze, die gemessene Lage als zweite Sicht, Entladen erst bestätigt und gemessen,
dann laden, und alle Ladewege durch dieselbe Prüfung. Kern im Schein-Verbund, der Betrieb mit Schein-Läufer und
Schein-Agent. Nichts Echtes wird berührt."""

from __future__ import annotations

import asyncio

import httpx

from leitstelle.kern import speicherlage
from leitstelle.kern.modelle import Anwendung, Dienst, Knoten, Modell, Regelwerk, Verbund
from leitstelle.kern.speicherlage import Entladung, Speichermessung, budget, ladung_pruefen, start_pruefen, zu_gross
from leitstelle.kern.werte import GIB, Auftragszustand as Z, Faehigkeit as F, Grenzquelle, Massnahmenart, Modellzustand, Speicherdruck, Zone
from leitstelle.protokoll.knoten import KnotenAnmeldung, Messwerte
from leitstelle.simulation.welt import Welt

from schein.agent import ScheinAgent
from schein.laeufer import Lage, ScheinModell, schein_laeufer
from schein.server import laufend
from test_schlaf import _warte_bis, leitstelle

GROSS = "mac-gross"
# Größen wie in /api/bewegungen vom 03.12.2026
MODELLE = {"next80": ("Qwen3 Next 80B", 41.8), "q36": ("Qwen3.6 35B A3B", 19.0), "vl30": ("Qwen3-VL-30B-A3B", 31.2), "vl8": ("Qwen3-VL-8B", 10.0)}


def grosser_mac(**regeln) -> Verbund:
    """Der große Mac: 128 GB, System 10 GB, Grafikgrenze gemessen 96 GiB, ein Läufer mit den vier Modellen des Vorfalls."""
    v = Verbund(regelwerk=Regelwerk(szenarien_an={Massnahmenart.LEERLAUF_ENTLADEN: False}, **regeln))
    v.knoten = {GROSS: Knoten(kennung=GROSS, name="Großer Mac", zone=Zone.HEIM, speicher_gb=128, system_gb=10, grafik_gemeinsam=True,
                              grafik_grenze_gemessen_gb=96.0)}
    v.dienste = {"laeufer": Dienst(kennung="laeufer", name="Läufer großer Mac", knoten=GROSS, art="openai_kompatibel",
                                   faehigkeiten={F.TEXT, F.BILD_BESCHREIBEN}, plaetze=2)}
    v.modelle = {k: Modell(kennung=k, name=n, dienst="laeufer", familie=k, faehigkeiten={F.TEXT, F.BILD_BESCHREIBEN}, gb=gb, parameter_mrd=8)
                 for k, (n, gb) in MODELLE.items()}
    v.anwendungen = {"app": Anwendung(kennung="app", name="App", faehigkeiten={F.TEXT, F.BILD_BESCHREIBEN}, gleichzeitig=8)}
    return v


def geladen(v: Verbund, *modelle: str, vor_s: float = 0.0) -> None:
    for k in modelle:
        m = v.modelle[k]
        m.zustand, m.geladen_seit_s, m.letzte_nutzung_s = Modellzustand.GELADEN, v.zeit_s - vor_s - 1, v.zeit_s - vor_s


# ── Budget und Grafikgrenze ──────────────────────────────────────────────
def test_budget_ist_das_kleinere_aus_speicher_und_grafikgrenze():
    v = grosser_mac()
    b = budget(v.knoten[GROSS], v.regelwerk)
    assert b.speicher_gb == 110.0 and b.grafik_grenze_gb == 96.0 and b.grafik_gb == 88.0
    assert b.gb == 88.0 and b.quelle == Grenzquelle.GRAFIK_GEMESSEN
    assert b.text == "Grafikgrenze 96,0 GB gemessen minus Grafikreserve 8,0 GB"
    assert v.budget_gb(GROSS) == 88.0 and v.frei_gb(GROSS) == 88.0


def test_festes_budget_unter_der_grafikgrenze_bindet():
    """Vorläufig im Betrieb: festes Budget 80 GB auf dem großen Mac. Liegt es unter Grafikgrenze minus Reserve, gilt es."""
    v = grosser_mac()
    v.knoten[GROSS].budget_fest_gb = 80.0
    b = budget(v.knoten[GROSS], v.regelwerk)
    assert (b.gb, b.quelle, b.text) == (80.0, Grenzquelle.FEST, "festes Budget 80,0 GB")
    v.knoten[GROSS].budget_fest_gb = 100.0
    assert budget(v.knoten[GROSS], v.regelwerk).gb == 88.0, "ein zu hohes festes Budget hebt die gemessene Grafikgrenze nicht auf"


def test_ohne_messung_ein_vorsichtiger_anteil_ausser_bei_festem_budget_oder_ohne_gemeinsame_grafik():
    v = grosser_mac()
    k = v.knoten[GROSS]
    k.grafik_grenze_gemessen_gb, k.grafik_gemeinsam = None, None          # noch nichts bekannt (Start der Leitstelle)
    b = budget(k, v.regelwerk)
    assert b.quelle == Grenzquelle.GRAFIK_ANTEIL and b.grafik_grenze_gb == 84.48 and b.gb == 76.48
    assert "ohne Messung 66 % des Speichers" in b.text
    k.grafik_gemeinsam = True                                            # Mac mit älterem Maschinenraum: ebenso
    assert budget(k, v.regelwerk).quelle == Grenzquelle.GRAFIK_ANTEIL
    k.grafik_gemeinsam = False                                           # Rechner ohne gemeinsamen Grafikspeicher
    b = budget(k, v.regelwerk)
    assert b.quelle == Grenzquelle.SPEICHER and b.grafik_grenze_gb is None and b.gb == 110.0
    k.grafik_gemeinsam, k.budget_fest_gb = None, 100.0                   # ein Mensch hat entschieden
    assert budget(k, v.regelwerk).gb == 100.0


def test_grafikreserve_und_anteil_sind_regelwerte():
    v = grosser_mac(grafik_reserve_gb=6.0)
    assert v.budget_gb(GROSS) == 90.0
    k = v.knoten[GROSS]
    k.grafik_grenze_gemessen_gb, k.grafik_gemeinsam = None, None
    v.regelwerk.grafik_anteil_ohne_messung = 0.75
    assert v.budget_gb(GROSS) == 90.0


# ── Zulassung: jede Ladung, beide Sichten ─────────────────────────────────
def test_absturzszenario_vl8_passt_nicht_neben_den_dreien():
    v = grosser_mac()
    geladen(v, "next80", "q36", "vl30")                                  # 92 GB, von außen geladen: schon über dem Budget
    p = ladung_pruefen(v, "vl8")
    assert not p.passt and not p.nie and p.fehlt_gb == 14.0
    assert p.grund.startswith("Qwen3-VL-8B braucht 10,0 GB, auf Großer Mac fehlen 14,0 GB; Budget 88,0 GB (Grafikgrenze 96,0 GB gemessen")
    assert "Qwen3 Next 80B 41,8 GB (ungenutzt)" in p.grund and "Qwen3-VL-30B-A3B 31,2 GB" in p.grund


def test_zu_grosses_modell_wird_nie_geladen_und_abgelehnt():
    v = grosser_mac()
    v.modelle["riese"] = Modell(kennung="riese", name="Riese 235B", dienst="laeufer", familie="riese", faehigkeiten={F.TEXT}, gb=120.0, parameter_mrd=235)
    assert zu_gross(v, v.modelle["riese"]).startswith("Riese 235B braucht 120,0 GB, auf Großer Mac dürfen Modelle zusammen höchstens 88,0 GB")
    p = ladung_pruefen(v, "riese")
    assert not p.passt and p.nie
    w = Welt.mit(v)
    a = w.auftrag("app", F.TEXT, festes_modell="riese")
    w.laufen(10)
    assert v.auftraege[a.kennung].zustand == Z.ABGELEHNT and v.auftraege[a.kennung].grund == "modell_passt_nicht"
    assert v.modelle["riese"].zustand == Modellzustand.FREI


def test_echte_sicht_sieht_fremden_grafikspeicher():
    """Rechnerisch passt VL-8B (40 GB frei), aber ein Programm außerhalb der Leitstelle hält 35 GB Grafikspeicher: die
    Messung ist strenger und gilt."""
    v = grosser_mac()
    geladen(v, "next80")
    v.knoten[GROSS].messung = Speichermessung(zeit_s=v.zeit_s, gesamt_gb=128, belegt_gb=90, grafik_belegt_gb=41.8 + 35 + 3)
    s = v.speicherlage(GROSS)
    assert s.frei_rechnerisch_gb == 46.2 and s.echt.frei_grafik_gb == 8.2 and s.frei_gb == 8.2 and s.bindet == "gemessen"
    p = ladung_pruefen(v, "vl8")
    assert not p.passt and "laut Messung vor 0 s sind unter der Grafikgrenze 8,2 GB frei" in p.grund


def test_speicherdruck_sperrt_jede_ladung():
    v = grosser_mac()
    v.knoten[GROSS].messung = Speichermessung(zeit_s=v.zeit_s, gesamt_gb=128, belegt_gb=40, grafik_belegt_gb=5, druck=Speicherdruck.WARNUNG)
    p = ladung_pruefen(v, "vl8")
    assert not p.passt and "das System meldet Speicherdruck (warnung)" in p.grund


def test_alte_messung_zaehlt_nicht_dann_gilt_das_budget():
    v = grosser_mac()
    v.knoten[GROSS].messung = Speichermessung(zeit_s=v.zeit_s, gesamt_gb=128, belegt_gb=127, grafik_belegt_gb=95)
    assert not ladung_pruefen(v, "vl8").passt
    v.zeit_s += v.regelwerk.messung_gilt_s + 1
    assert v.speicherlage(GROSS).echt is None and ladung_pruefen(v, "vl8").passt


def test_seit_der_messung_geladenes_zaehlt_dazu():
    """Die Messung kennt eine Ladung im Gang noch nicht: sie zählt obendrauf (sonst passen zwei schnelle Ladungen beide)."""
    v = grosser_mac()
    v.knoten[GROSS].messung = Speichermessung(zeit_s=v.zeit_s, gesamt_gb=128, belegt_gb=20, grafik_belegt_gb=10)
    v.modelle["vl30"].zustand, v.modelle["vl30"].geladen_seit_s = Modellzustand.LAEDT, v.zeit_s
    e = v.speicherlage(GROSS).echt
    assert e.nachzutragen_gb == 31.2 and e.frei_grafik_gb == 96 - 8 - 10 - 31.2


# ── Entladen: erst bestätigt und gemessen, dann laden ─────────────────────
def test_entladener_speicher_zaehlt_fuer_die_planung_aber_der_start_wartet():
    v = grosser_mac()
    k = v.knoten[GROSS]
    geladen(v, "next80", "q36", "vl30", vor_s=100)
    k.messung = Speichermessung(zeit_s=v.zeit_s, gesamt_gb=128, belegt_gb=102, grafik_belegt_gb=93)
    # die Leitstelle entlädt das 80B: für die Planung ist es frei (sonst entlüde sie für dieselbe Ladung immer mehr) ...
    v.modelle["next80"].zustand = Modellzustand.FREI
    k.entladungen.append(Entladung(modell="next80", name="Qwen3 Next 80B", gb=41.8, beginn_s=v.zeit_s, geladen_seit_s=v.zeit_s - 101))
    assert ladung_pruefen(v, "vl8").passt
    v.modelle["vl8"].zustand = Modellzustand.LAEDT
    # ... aber geladen wird erst, wenn das Entladen bestätigt ist
    s = start_pruefen(v, "vl8")
    assert not s.darf and s.warten and s.grund == "Qwen3-VL-8B wartet, bis Qwen3 Next 80B auf Großer Mac entladen ist"
    v.zeit_s += 2
    k.entladungen[0].ende_s = v.zeit_s                                   # bestätigt; die Messung ist noch von vorher
    s = start_pruefen(v, "vl8")
    assert not s.darf and s.warten and s.grund == "Qwen3-VL-8B wartet auf eine frische Messung von Großer Mac"
    v.zeit_s += 3                                                        # die nächste Messung zeigt den Speicher frei
    k.messung = Speichermessung(zeit_s=v.zeit_s, gesamt_gb=128, belegt_gb=60, grafik_belegt_gb=51)
    speicherlage.entladungen_aufraeumen(k)
    assert k.entladungen == [] and start_pruefen(v, "vl8").darf


def test_noch_nicht_freigegebener_speicher_haelt_den_start():
    """Das Entladen ist bestätigt, aber die Messung danach zeigt den Speicher noch belegt (der Läufer gibt ihn später
    frei): die Ladung beginnt nicht."""
    v = grosser_mac()
    k = v.knoten[GROSS]
    geladen(v, "q36", "vl30", vor_s=100)
    v.modelle["vl8"].zustand = Modellzustand.LAEDT
    k.messung = Speichermessung(zeit_s=v.zeit_s, gesamt_gb=128, belegt_gb=102, grafik_belegt_gb=93)   # 80B steckt noch darin
    s = start_pruefen(v, "vl8")
    assert not s.darf and not s.warten and "fehlen" in s.grund and "Grafikgrenze" in s.grund


def test_system_gb_rechnet_entladenes_und_ladendes_heraus():
    v = grosser_mac()
    k = v.knoten[GROSS]
    geladen(v, "q36", vor_s=100)
    k.entladungen.append(Entladung(modell="next80", name="Qwen3 Next 80B", gb=41.8, beginn_s=v.zeit_s, geladen_seit_s=v.zeit_s - 100))
    v.modelle["vl8"].zustand, v.modelle["vl8"].geladen_seit_s = Modellzustand.LAEDT, v.zeit_s
    m = Speichermessung(zeit_s=v.zeit_s, gesamt_gb=128, belegt_gb=10 + 19 + 41.8)
    assert speicherlage.system_gb(v, GROSS, m) == 10.0


# ── Schneller Wechsel im Kern: die Summe bleibt unter Grafikgrenze minus Reserve ──
def test_schneller_wechsel_bleibt_immer_unter_grafikgrenze_minus_reserve():
    """Die drei des Vorfalls sind geladen (von außen, über dem Budget); dann wechseln Aufträge schnell zwischen allen
    vier Modellen. Die Leitstelle lädt nur, wenn danach alles unter Grafikgrenze minus Reserve liegt; über dem Budget
    lädt sie nichts, bis genug entladen ist. Jeder Auftrag wird fertig (der Flatterschutz hält ein Modell höchstens die
    Ruhezeit lang)."""
    v = grosser_mac(bedarfsfrist_s=10, umschichter_takt_s=1, ruhezeit_s=60)
    geladen(v, "next80", "q36", "vl30")
    w = Welt.mit(v)
    reihe = ["vl8", "vl30", "q36", "vl8", "next80", "vl8", "vl30", "next80", "q36", "vl8"]
    auftraege = [w.auftrag("app", F.BILD_BESCHREIBEN, laufzeit_s=4, zeit_s=1 + i * 3, festes_modell=fam) for i, fam in enumerate(reihe)]
    grenze = v.knoten[GROSS].grafik_grenze_gemessen_gb - v.regelwerk.grafik_reserve_gb
    for _ in range(900):
        ladend_vorher = {k for k, m in v.modelle.items() if m.zustand == Modellzustand.LAEDT}
        w.schritt()
        neu = {k for k, m in v.modelle.items() if m.zustand == Modellzustand.LAEDT} - ladend_vorher
        if neu:
            assert v.geladen_gb(GROSS) <= grenze + 1e-6, f"Ladung {neu} über Grafikgrenze minus Reserve bei {v.zeit_s}: {v.geladen_gb(GROSS)}"
        if v.geladen_gb(GROSS) > grenze:
            assert not any(m.zustand == Modellzustand.LAEDT for m in v.modelle.values()), "über dem Budget lädt nichts"
    assert all(v.auftraege[a.kennung].zustand == Z.FERTIG for a in auftraege), [(a.festes_modell, v.auftraege[a.kennung].zustand) for a in auftraege]
    assert v.geladen_gb(GROSS) <= grenze


# ── Betrieb: Agent, Messung, Ladewege ─────────────────────────────────────
def _gib(gb: float) -> float:
    """Der Schein-Läufer meldet Größen in 10^9 Byte wie der echte; die Leitstelle rechnet in GiB."""
    return round(gb * GIB / 1e9, 3)


def _vorfall_laeufer() -> Lage:
    ms = [ScheinModell("qwen/qwen3-next-80b", "Qwen3 Next 80B", gb=_gib(41.8), params="80B", instanzen=["qwen/qwen3-next-80b"]),
          ScheinModell("qwen/qwen3.6-35b-a3b", "Qwen3.6 35B A3B", gb=_gib(19.0), params="35B", instanzen=["qwen/qwen3.6-35b-a3b"]),
          ScheinModell("qwen/qwen3-vl-30b-a3b", "Qwen3-VL-30B-A3B", gb=_gib(31.2), params="30B", vision=True, instanzen=["qwen/qwen3-vl-30b-a3b"]),
          ScheinModell("qwen/qwen3-vl-8b", "Qwen3-VL-8B", gb=_gib(10.0), params="8B", vision=True)]
    return Lage(modelle={m.schluessel: m for m in ms}, speicher_gb=400.0)   # der Läufer selbst lehnt nichts ab: nur die Leitstelle schützt


def _anmeldung(grafik: float | None, system: str = "Darwin 15.7.3", architektur: str = "arm64") -> KnotenAnmeldung:
    return KnotenAnmeldung(name="Großer Mac", betriebssystem=system, architektur=architektur, speicher_gb=128.0, agent_version="schein",
                           messwege=["speicher"], grafik_arbeitsmenge_gb=grafik)


async def _rechner(c: httpx.AsyncClient, knoten: str) -> dict:
    return next(k for k in (await c.get("/api/lage")).json()["knoten"] if k["kennung"] == knoten)


async def _einrichten(tmp_path, c: httpx.AsyncClient, url: str, laeufer_url: str) -> tuple[str, str, httpx.AsyncClient]:
    r = await c.post("/api/dienste", json={"adresse": laeufer_url, "plaetze": 2,
                                             "neuer_knoten": {"name": "Großer Mac", "adresse": "127.0.0.1", "speicher_gb": 128}})
    assert r.status_code == 200, r.text
    knoten = r.json()["knoten"]
    schluessel = (await c.post(f"/api/knoten/{knoten}/agent/schluessel/neu")).json()["schluessel"]
    r = await c.post("/api/anwendungen", json={"name": "Bilder", "faehigkeiten": ["text", "bild_beschreiben"]})
    anw = httpx.AsyncClient(base_url=url + "/v1", timeout=60, headers={"Authorization": f"Bearer {r.json()['schluessel']}"})
    return knoten, schluessel, anw


async def test_agent_ohne_feld_mac_vorsichtig_linux_ohne_grafikgrenze_mit_feld_gemessen(tmp_path):
    """Rückwärtsverträglich: ein älterer Maschinenraum meldet keine Grafikgrenze. Auf einem Mac mit Apple-Chip gilt dann der
    vorsichtige Anteil, auf Linux keine Grafikgrenze; ein neuer meldet sie, die Lage zeigt Budget und Herkunft."""
    async with laufend(schein_laeufer(_vorfall_laeufer())) as laeufer_url, leitstelle(tmp_path) as (_app, url, c):
        knoten, schluessel, anw = await _einrichten(tmp_path, c, url, laeufer_url)
        await anw.aclose()
        faelle = [(_anmeldung(None), "grafik_anteil", 76.48), (_anmeldung(None, "Linux 6.8", "aarch64"), "speicher", 110.0),
                  (_anmeldung(96.0), "grafik_gemessen", 88.0)]
        for anmeldung, quelle, gb in faelle:
            agent = ScheinAgent(url, schluessel, dienste=[], anmeldung=anmeldung, messwerte=Messwerte(speicher_gesamt_gb=128, speicher_belegt_gb=10))
            await agent.verbinden()

            async def da():
                return (await _rechner(c, knoten))["speicherlage"]["budget"]["quelle"] == quelle
            await _warte_bis(da)
            k = await _rechner(c, knoten)
            assert k["budget_gb"] == gb and k["speicherlage"]["budget"]["gb"] == gb, k["speicherlage"]
            await agent.beenden()
        lage = (await c.get("/api/lage")).json()
        assert any(m["text"].startswith("Budget auf Großer Mac: 88,0 GB (Grafikgrenze 96,0 GB gemessen") for m in lage["meldungen"])


async def test_vorfall_im_betrieb_vl8_wartet_bis_entladen_und_gemessen(tmp_path):
    """Die drei des Vorfalls sind im Läufer geladen, VL-8B wird angefordert. Die Leitstelle lädt es nicht daneben: sie
    räumt das ungenutzte 80B, wartet, bis das Entladen bestätigt ist und eine Messung danach den Platz zeigt, dann lädt sie.
    Im Läufer liegt nie mehr als Grafikgrenze minus Reserve."""
    regeln = Regelwerk(bedarfsfrist_s=0, umschichter_takt_s=0.5)
    from leitstelle.ports.ablage.datenbank import Datenbank
    from leitstelle.ports.ablage.repositorien import Ablage
    db = Datenbank(tmp_path / "leitstelle.sqlite")
    await db.oeffnen()
    await Ablage(db).einstellungen.regelwerk_speichern(regeln)
    await db.schliessen()
    lage = _vorfall_laeufer()
    async with laufend(schein_laeufer(lage)) as laeufer_url, leitstelle(tmp_path) as (_app, url, c):
        knoten, schluessel, anw = await _einrichten(tmp_path, c, url, laeufer_url)
        agent = ScheinAgent(url, schluessel, dienste=[], anmeldung=_anmeldung(96.0),
                            messwerte=Messwerte(speicher_gesamt_gb=128, speicher_belegt_gb=102, grafik_belegt_gb=93))
        await agent.verbinden()
        try:
            async def drei_bekannt():
                ms = (await c.get("/api/lage")).json()["modelle"]
                return sum(1 for m in ms if m["zustand"] == "geladen") == 3
            await _warte_bis(drei_bekannt)
            anfrage = asyncio.create_task(anw.post("/chat/completions", json={"model": "qwen/qwen3-vl-8b", "messages": []}))

            async def entladen():
                return lage.entladevorgaenge == ["qwen/qwen3-next-80b"]
            await _warte_bis(entladen, 20)
            await asyncio.sleep(1.0)
            assert lage.ladevorgaenge == [], "ohne Messung nach dem Entladen wird nicht geladen"
            assert not anfrage.done()
            # die nächste Messung zeigt den Speicher frei
            await agent._senden("knoten.messwerte", Messwerte(speicher_gesamt_gb=128, speicher_belegt_gb=60.2, grafik_belegt_gb=51.2))
            r = await asyncio.wait_for(anfrage, 20)
            assert r.status_code == 200, r.text
            assert lage.ladevorgaenge == ["qwen/qwen3-vl-8b"] and lage.belegt() <= _gib(88.0)
        finally:
            await agent.beenden()
            await anw.aclose()


async def test_laden_von_hand_geht_durch_dieselbe_pruefung(tmp_path):
    """Laden von Hand neben den dreien: ungenutzte weichen zuerst; ein Modell größer als das Budget lehnt sie mit Grund ab."""
    lage = _vorfall_laeufer()
    lage.modelle["riese"] = ScheinModell("riese", "Riese 235B", gb=_gib(120.0), params="235B")
    async with laufend(schein_laeufer(lage)) as laeufer_url, leitstelle(tmp_path) as (_app, url, c):
        knoten, schluessel, anw = await _einrichten(tmp_path, c, url, laeufer_url)
        await anw.aclose()
        agent = ScheinAgent(url, schluessel, dienste=[], anmeldung=_anmeldung(96.0),
                            messwerte=Messwerte(speicher_gesamt_gb=128, speicher_belegt_gb=40, grafik_belegt_gb=30))
        await agent.verbinden()
        try:
            async def bekannt():
                return any(m["familie"] == "riese" for m in (await c.get("/api/lage")).json()["modelle"])
            await _warte_bis(bekannt)
            modelle = {m["familie"]: m for m in (await c.get("/api/lage")).json()["modelle"]}
            assert modelle["riese"]["zu_gross"].startswith("Riese 235B braucht 120,0 GB, auf Großer Mac dürfen Modelle zusammen höchstens 88,0 GB")
            r = await c.post(f"/api/modelle/{modelle['riese']['kennung']}/laden")
            assert r.status_code == 503 and r.json()["grund"] == "modell_passt_nicht", r.text
            # VL-8B neben den dreien: sie wurden eben erst gesehen (Bedarfsfrist), nichts darf weichen; abgelehnt mit Grund
            r = await c.post(f"/api/modelle/{modelle['qwen/qwen3-vl-8b']['kennung']}/laden")
            assert r.status_code == 503, r.text
            grund = r.json()["begruendung"]
            assert grund.startswith("Qwen3-VL-8B braucht 10,0 GB, auf Großer Mac fehlen") and "Ungenutztes, das weichen dürfte, reicht nicht" in grund
            assert lage.ladevorgaenge == [] and lage.entladevorgaenge == []
        finally:
            await agent.beenden()
