"""Was auf einem Rechner machbar ist, weiß und erzwingt die Leitstelle (LS-38).

Vorfall vom 03.12.2026: Der große Mac (M4 Max, 128 GB) stürzte im Grafiktreiber ab. Geladen waren Qwen3 Next 80B (41,8 GB),
Qwen3.6 35B A3B (19,0 GB) und Qwen3-VL-30B-A3B (31,2 GB), dann kam Qwen3-VL-8B (rund 10 GB) dazu: über 100 GB, die
empfohlene Arbeitsmenge der Grafik ist dort 96 GiB. Das Budget der Leitstelle war Speicher minus Reserve (rund 110 GB).

Hier: Budget aus Speicher und Grafikgrenze, die gemessene Lage entscheidet (HELF-724), Entladen erst bestätigt und gemessen,
dann laden, und alle Ladewege durch dieselbe Prüfung. Kern im Schein-Verbund, der Betrieb mit Schein-Läufer und
Schein-Agent. Nichts Echtes wird berührt."""

from __future__ import annotations

import asyncio

import httpx

from leitstelle.kern import speicherlage
from leitstelle.kern.modelle import Anwendung, Dienst, Knoten, Modell, Regelwerk, Verbund
from leitstelle.kern.speicherlage import Entladung, Speichermessung, budget, grafik_reserve, ladung_pruefen, start_pruefen, zu_gross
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
    assert b.speicher_gb == 110.0 and b.grafik_grenze_gb == 96.0 and b.grafik_reserve_gb == 7.68 and b.grafik_gb == 88.32
    assert b.gb == 88.32 and b.quelle == Grenzquelle.GRAFIK_GEMESSEN
    assert b.text == "Grafikgrenze 96,0 GB gemessen minus Grafikreserve 7,7 GB"
    assert v.budget_gb(GROSS) == 88.32 and v.frei_gb(GROSS) == 88.32


def test_festes_budget_unter_der_grafikgrenze_bindet():
    """Vorläufig im Betrieb: festes Budget 80 GB auf dem großen Mac. Liegt es unter Grafikgrenze minus Reserve, gilt es."""
    v = grosser_mac()
    v.knoten[GROSS].budget_fest_gb = 80.0
    b = budget(v.knoten[GROSS], v.regelwerk)
    assert (b.gb, b.quelle, b.text) == (80.0, Grenzquelle.FEST, "festes Budget 80,0 GB")
    v.knoten[GROSS].budget_fest_gb = 100.0
    assert budget(v.knoten[GROSS], v.regelwerk).gb == 88.32, "ein zu hohes festes Budget hebt die gemessene Grafikgrenze nicht auf"


def test_ohne_messung_ein_vorsichtiger_anteil_ausser_bei_festem_budget_oder_ohne_gemeinsame_grafik():
    v = grosser_mac()
    k = v.knoten[GROSS]
    k.grafik_grenze_gemessen_gb, k.grafik_gemeinsam = None, None          # noch nichts bekannt (Start der Leitstelle)
    b = budget(k, v.regelwerk)
    assert b.quelle == Grenzquelle.GRAFIK_ANTEIL and b.grafik_grenze_gb == 84.48 and b.gb == 77.722
    assert "ohne Messung 66 % des Speichers" in b.text
    k.grafik_gemeinsam = True                                            # Mac mit älterem Maschinenraum: ebenso
    assert budget(k, v.regelwerk).quelle == Grenzquelle.GRAFIK_ANTEIL
    k.grafik_gemeinsam = False                                           # Rechner ohne gemeinsamen Grafikspeicher
    b = budget(k, v.regelwerk)
    assert b.quelle == Grenzquelle.SPEICHER and b.grafik_grenze_gb is None and b.gb == 110.0
    k.grafik_gemeinsam, k.budget_fest_gb = None, 100.0                   # ein Mensch hat entschieden
    assert budget(k, v.regelwerk).gb == 100.0


def test_grafikreserve_und_anteil_sind_regelwerte():
    v = grosser_mac(grafik_reserve_anteil=0.0625)
    assert v.budget_gb(GROSS) == 90.0
    k = v.knoten[GROSS]
    k.grafik_grenze_gemessen_gb, k.grafik_gemeinsam = None, None
    v.regelwerk.grafik_anteil_ohne_messung = 0.75
    assert v.budget_gb(GROSS) == 90.0
    v.regelwerk.grafik_reserve_gb = 10.0                                 # die Untergrenze gilt, wo der Anteil weniger ergäbe
    assert v.budget_gb(GROSS) == 86.0


def kleiner_mac(**regeln) -> Verbund:
    """Der kleine Mac (MacBook Pro M1 Max, 32 GB) wie am 03.12.2026 gemessen: Metal recommendedMaxWorkingSetSize 26800603136
    Byte (24,96 GiB), festes Budget 22 GB, System 5,6 GB; Grafikspeicher anderer Programme im Leerlauf 2,07 GB (ioreg)."""
    v = Verbund(regelwerk=Regelwerk(szenarien_an={Massnahmenart.LEERLAUF_ENTLADEN: False}, **regeln))
    v.knoten = {"mac-klein": Knoten(kennung="mac-klein", name="Kleiner Mac", zone=Zone.HEIM, speicher_gb=32, system_gb=5.6, budget_fest_gb=22,
                                    grafik_gemeinsam=True, grafik_grenze_gemessen_gb=round(26800603136 / GIB, 2))}
    v.dienste = {"dienste": Dienst(kennung="dienste", name="Dienste kleiner Mac", knoten="mac-klein", art="agent", faehigkeiten={F.TEXT}),
                 "laeufer": Dienst(kennung="laeufer", name="Läufer kleiner Mac", knoten="mac-klein", art="openai_kompatibel", faehigkeiten={F.TEXT})}
    groessen = {"q27": ("Qwen3.8 27B", "laeufer", 14.98), "whisper": ("Whisper Large V3", "dienste", 6.5),
                "turbo": ("Whisper Large V3 Turbo", "dienste", 3.0), "hand": ("Handschrifterkennung", "dienste", 1.0),
                "tts": ("Qwen3-TTS 1.7B Base", "dienste", 12.0)}
    v.modelle = {k: Modell(kennung=k, name=n, dienst=d, familie=k, faehigkeiten={F.TEXT}, gb=gb, parameter_mrd=1) for k, (n, d, gb) in groessen.items()}
    return v


def test_grafikreserve_auf_beiden_macs():
    """Die Reserve wächst mit der Grenze und hat eine Untergrenze. Großer Mac: 8 % von 96 GB = 7,68 GB, Budget 88,32 GB.
    Kleiner Mac: 8 % von 24,96 GB wären 2,0 GB, die Untergrenze 4 GB gilt: Budget 20,96 GB statt 16,96 GB mit fester 8-GB-Reserve
    (die dort ein Drittel der Grenze wäre) und knapp unter dem festen Budget von 22 GB, mit dem er bisher ohne Absturz lief.
    Auf beiden bleibt zwischen Budget und Grenze mehr frei, als die anderen Programme im Leerlauf an Grafikspeicher halten."""
    gross, klein = grosser_mac(), kleiner_mac()
    bg, bk = budget(gross.knoten[GROSS], gross.regelwerk), budget(klein.knoten["mac-klein"], klein.regelwerk)
    assert (bg.grafik_reserve_gb, bg.gb, bg.quelle) == (7.68, 88.32, Grenzquelle.GRAFIK_GEMESSEN)
    assert (bk.grafik_grenze_gb, bk.grafik_reserve_gb, bk.gb, bk.quelle) == (24.96, 4.0, 20.96, Grenzquelle.GRAFIK_GEMESSEN)
    assert bk.text == "Grafikgrenze 25,0 GB gemessen minus Grafikreserve 4,0 GB"
    assert bk.gb < 22.0 and 24.96 - bk.gb > 2.07 and 96 - bg.gb > 4.39       # 4,39 GiB: anderer Grafikspeicher am großen Mac (ioreg, Leerlauf)
    # Was dort zusammen laufen darf: Sprachmodell 27B mit Whisper Turbo und Handschrift ja, mit Whisper Large V3 nicht
    geladen(klein, "q27", "turbo")
    assert ladung_pruefen(klein, "hand").passt
    geladen(klein, "hand")
    assert not ladung_pruefen(klein, "whisper").passt
    # Absturzfall dort: über die Grenze kommt es auch mit dem gemessenen Grafikspeicher der anderen Programme nicht
    klein.knoten["mac-klein"].messung = Speichermessung(zeit_s=klein.zeit_s, gesamt_gb=32, belegt_gb=5.6 + 18.98, grafik_belegt_gb=2.07 + 18.98)
    p = ladung_pruefen(klein, "tts")
    assert not p.passt and "unter der Grafikgrenze" in p.grund


# ── Zulassung: jede Ladung, beide Sichten ─────────────────────────────────
def test_absturzszenario_vl8_passt_nicht_neben_den_dreien():
    v = grosser_mac()
    geladen(v, "next80", "q36", "vl30")                                  # 92 GB, von außen geladen: schon über dem Budget
    p = ladung_pruefen(v, "vl8")
    assert not p.passt and not p.nie and p.fehlt_gb == 13.68
    assert p.grund.startswith("Qwen3-VL-8B braucht 10,0 GB, auf Großer Mac fehlen 13,7 GB; Budget 88,3 GB (Grafikgrenze 96,0 GB gemessen")
    assert "Qwen3 Next 80B 41,8 GB (ungenutzt)" in p.grund and "Qwen3-VL-30B-A3B 31,2 GB" in p.grund


def test_zu_grosses_modell_wird_nie_geladen_und_abgelehnt():
    v = grosser_mac()
    v.modelle["riese"] = Modell(kennung="riese", name="Riese 235B", dienst="laeufer", familie="riese", faehigkeiten={F.TEXT}, gb=120.0, parameter_mrd=235)
    assert zu_gross(v, v.modelle["riese"]).startswith("Riese 235B braucht 120,0 GB, auf Großer Mac dürfen Modelle zusammen höchstens 88,3 GB")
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
    geladen(v, "next80", vor_s=10)
    v.knoten[GROSS].messung = Speichermessung(zeit_s=v.zeit_s, gesamt_gb=128, belegt_gb=90, grafik_belegt_gb=41.8 + 35 + 3)
    s = v.speicherlage(GROSS)
    assert s.frei_rechnerisch_gb == 46.52 and s.echt.frei_grafik_gb == 8.52 and s.frei_gb == 8.52 and s.bindet == "gemessen"
    p = ladung_pruefen(v, "vl8")
    assert not p.passt and "laut Messung vor 0 s sind unter der Grafikgrenze 8,5 GB frei" in p.grund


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
    assert e.nachzutragen_gb == 31.2 and e.frei_grafik_gb == round(96 - 7.68 - 10 - 31.2, 3)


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
    v.zeit_s += 1                                                        # eine Messung kurz danach kann noch davor genommen sein
    k.messung = Speichermessung(zeit_s=v.zeit_s, gesamt_gb=128, belegt_gb=102, grafik_belegt_gb=93)
    speicherlage.entladungen_aufraeumen(k)
    s = start_pruefen(v, "vl8")
    assert not s.darf and s.warten and s.grund == "Qwen3-VL-8B wartet auf eine frische Messung von Großer Mac"
    v.zeit_s += 2                                                        # die nächste Messung zeigt den Speicher frei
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


def test_system_nur_aus_ruhiger_messung():
    """Während einer Ladung steckt ein unbekannter Teil des Modells in der Messung, während eines Entladens noch ein Teil des
    entladenen. Würde das dem System zugerechnet, schrumpfte das Budget für die Dauer der Ladung um bis zur Modellgröße
    (der große Mac ohne festes Budget: System 37 GB, Budget aus dem Speicher 91 GB; mitten im Laden des 80B wären es
    nur noch 70 GB, und ungenutzte Modelle wichen umsonst). Nur eine ruhige Messung bestimmt das System."""
    v = grosser_mac()
    k = v.knoten[GROSS]
    geladen(v, "q36", vor_s=100)
    ruhig = Speichermessung(zeit_s=v.zeit_s, gesamt_gb=128, belegt_gb=37 + 19)
    assert speicherlage.ruhig(v, GROSS, ruhig) and speicherlage.system_gb(v, GROSS, ruhig) == 37.0
    v.modelle["next80"].zustand, v.modelle["next80"].geladen_seit_s = Modellzustand.LAEDT, v.zeit_s
    mitten = Speichermessung(zeit_s=v.zeit_s + 5, gesamt_gb=128, belegt_gb=37 + 19 + 21)     # die Hälfte des 80B ist schon da
    assert not speicherlage.ruhig(v, GROSS, mitten)
    v.zeit_s += 30                                                                            # geladen, Messung von vorher
    v.modelle["next80"].zustand, v.modelle["next80"].geladen_seit_s = Modellzustand.GELADEN, v.zeit_s
    assert not speicherlage.ruhig(v, GROSS, mitten)
    danach = Speichermessung(zeit_s=v.zeit_s + 5, gesamt_gb=128, belegt_gb=37 + 19 + 41.8)
    assert speicherlage.ruhig(v, GROSS, danach) and speicherlage.system_gb(v, GROSS, danach) == 37.0
    k.entladungen.append(Entladung(modell="q36", name="Qwen3.6 35B A3B", gb=19.0, beginn_s=v.zeit_s, geladen_seit_s=v.zeit_s - 130))
    assert not speicherlage.ruhig(v, GROSS, danach)


async def test_budget_bleibt_waehrend_einer_ladung_im_betrieb(tmp_path):
    """Im Betrieb: Messungen während einer Ladung ändern das System nicht; die echte Sicht nimmt sie trotzdem."""
    lage = _vorfall_laeufer()
    for m in lage.modelle.values():
        m.instanzen = []
    lage.ladezeit_s = 3.0
    async with laufend(schein_laeufer(lage)) as laeufer_url, leitstelle(tmp_path) as (_app, url, c):
        knoten, schluessel, anw = await _einrichten(tmp_path, c, url, laeufer_url)
        await anw.aclose()
        agent = ScheinAgent(url, schluessel, dienste=[], anmeldung=_anmeldung(96.0),
                            messwerte=Messwerte(speicher_gesamt_gb=128, speicher_belegt_gb=37, grafik_belegt_gb=4))
        await agent.verbinden()
        try:
            async def bekannt():
                return (await _rechner(c, knoten))["system_gb"] == 37.0 and len((await c.get("/api/lage")).json()["modelle"]) == 4
            await _warte_bis(bekannt)
            modelle = {m["familie"]: m for m in (await c.get("/api/lage")).json()["modelle"]}
            r = await c.post(f"/api/modelle/{modelle['qwen/qwen3-next-80b']['kennung']}/laden")
            assert r.status_code == 200, r.text
            await agent._senden("knoten.messwerte", Messwerte(speicher_gesamt_gb=128, speicher_belegt_gb=37 + 21, grafik_belegt_gb=4 + 21))

            async def gemessen():
                return (await _rechner(c, knoten))["speicherlage"]["echt"]["nachzutragen_gb"] > 0
            await _warte_bis(gemessen)
            k = await _rechner(c, knoten)
            assert k["system_gb"] == 37.0 and k["budget_gb"] == 88.32, k
        finally:
            await agent.beenden()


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
    grenze = v.knoten[GROSS].grafik_grenze_gemessen_gb - grafik_reserve(v.knoten[GROSS].grafik_grenze_gemessen_gb, v.regelwerk)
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
        faelle = [(_anmeldung(None), "grafik_anteil", 77.72), (_anmeldung(None, "Linux 6.8", "aarch64"), "speicher", 124.0),   # misst: nur die Toleranz (HELF-724)
                  (_anmeldung(96.0), "grafik_gemessen", 88.32)]
        for anmeldung, quelle, gb in faelle:
            agent = ScheinAgent(url, schluessel, dienste=[], anmeldung=anmeldung, messwerte=Messwerte(speicher_gesamt_gb=128, speicher_belegt_gb=10))
            await agent.verbinden()

            async def da():
                return (await _rechner(c, knoten))["speicherlage"]["budget"]["quelle"] == quelle
            await _warte_bis(da)
            k = await _rechner(c, knoten)
            assert k["budget_gb"] == gb and round(k["speicherlage"]["budget"]["gb"], 2) == gb, k["speicherlage"]
            await agent.beenden()
        lage = (await c.get("/api/lage")).json()
        assert any(m["text"].startswith("Budget auf Großer Mac: 88,3 GB (Grafikgrenze 96,0 GB gemessen") for m in lage["meldungen"])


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
            await asyncio.sleep(speicherlage.MESSDAUER_S + 0.5)
            assert lage.ladevorgaenge == [], "ohne Messung nach dem Entladen wird nicht geladen"
            assert not anfrage.done()
            # die nächste Messung zeigt den Speicher frei
            await agent._senden("knoten.messwerte", Messwerte(speicher_gesamt_gb=128, speicher_belegt_gb=60.2, grafik_belegt_gb=51.2))
            r = await asyncio.wait_for(anfrage, 20)
            assert r.status_code == 200, r.text
            assert lage.ladevorgaenge == ["qwen/qwen3-vl-8b"] and lage.belegt() <= _gib(88.32)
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
            assert modelle["riese"]["zu_gross"].startswith("Riese 235B braucht 120,0 GB, auf Großer Mac dürfen Modelle zusammen höchstens 88,3 GB")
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


# ── Gegenprüfung: Wege an der Prüfung vorbei ──────────────────────────────
def test_zwei_gleichzeitige_ladungen_zaehlen_einander():
    """Jede für sich passt, beide zusammen nicht: die zweite sieht die erste als ladend, rechnerisch und gemessen."""
    v = grosser_mac()
    geladen(v, "q36", vor_s=100)                                         # 19 GB; frei 69,32 GB
    assert ladung_pruefen(v, "next80").passt and ladung_pruefen(v, "vl30").passt
    v.modelle["next80"].zustand, v.modelle["next80"].geladen_seit_s = Modellzustand.LAEDT, v.zeit_s
    p = ladung_pruefen(v, "vl30")
    assert not p.passt and "Qwen3 Next 80B 41,8 GB (lädt)" in p.grund
    # Beide schon zugelassen (etwa aus einer Zeit mit mehr Platz): der Start der zweiten wartet nicht auf Glück
    v.modelle["vl30"].zustand, v.modelle["vl30"].geladen_seit_s = Modellzustand.LAEDT, v.zeit_s
    v.knoten[GROSS].messung = Speichermessung(zeit_s=v.zeit_s, gesamt_gb=128, belegt_gb=10 + 19, grafik_belegt_gb=4 + 19)
    assert not start_pruefen(v, "vl30").darf and not start_pruefen(v, "next80").darf


def test_ohne_messung_beginnt_auf_einem_rechner_mit_maschinenraum_keine_ladung():
    """Maschinenraum eingetragen, aber (noch) keine Messung: nach einem Neustart der Leitstelle oder wenn er getrennt ist.
    Dann kennt die Leitstelle nur, was sie selbst sieht; Dienste des Maschinenraums, die er noch nicht gemeldet hat, fehlen.
    Die Ladung wartet; ein Rechner ohne Maschinenraum lädt nach dem Budget allein."""
    v = grosser_mac()
    v.modelle["vl8"].zustand = Modellzustand.LAEDT
    assert start_pruefen(v, "vl8").darf
    v.knoten[GROSS].maschinenraum = True
    s = start_pruefen(v, "vl8")
    assert not s.darf and s.warten and s.grund == "Qwen3-VL-8B wartet auf die erste Messung des Maschinenraums von Großer Mac"
    v.knoten[GROSS].messung = Speichermessung(zeit_s=v.zeit_s, gesamt_gb=128, belegt_gb=20, grafik_belegt_gb=5)
    assert start_pruefen(v, "vl8").darf


async def test_zwei_ladungen_von_hand_gleichzeitig_nie_ueber_das_budget(tmp_path):
    """Zwei Ladungen von Hand im selben Augenblick, jede passt allein, zusammen nicht: eine lädt, die andere wird mit Grund
    abgelehnt; im Läufer liegt nie mehr als das Budget."""
    lage = _vorfall_laeufer()
    for k in ("qwen/qwen3-next-80b", "qwen/qwen3-vl-30b-a3b"):
        lage.modelle[k].instanzen = []
    lage.ladezeit_s = 0.5
    async with laufend(schein_laeufer(lage)) as laeufer_url, leitstelle(tmp_path) as (_app, url, c):
        knoten, schluessel, anw = await _einrichten(tmp_path, c, url, laeufer_url)
        await anw.aclose()
        agent = ScheinAgent(url, schluessel, dienste=[], anmeldung=_anmeldung(96.0),
                            messwerte=Messwerte(speicher_gesamt_gb=128, speicher_belegt_gb=10 + 19, grafik_belegt_gb=4 + 19))
        await agent.verbinden()
        try:
            async def bekannt():
                return len((await c.get("/api/lage")).json()["modelle"]) == 4
            await _warte_bis(bekannt)
            modelle = {m["familie"]: m["kennung"] for m in (await c.get("/api/lage")).json()["modelle"]}
            a, b = await asyncio.gather(c.post(f"/api/modelle/{modelle['qwen/qwen3-next-80b']}/laden"),
                                        c.post(f"/api/modelle/{modelle['qwen/qwen3-vl-30b-a3b']}/laden"))
            assert sorted([a.status_code, b.status_code]) == [200, 503], (a.text, b.text)
            abgelehnt = a if a.status_code == 503 else b
            assert "fehlen" in abgelehnt.json()["begruendung"] and "(lädt)" in abgelehnt.json()["begruendung"]

            async def geladen_eins():
                return len(lage.ladevorgaenge) == 1
            await _warte_bis(geladen_eins)
            assert lage.belegt_hoechst <= _gib(88.32)
        finally:
            await agent.beenden()


async def test_neustart_mit_geladenen_modellen_laedt_erst_nach_der_messung(tmp_path):
    """Neustart der Leitstelle: im Läufer liegt Qwen3.6 (19 GB), ein Dienst des Maschinenraums hält 44 GB Grafikspeicher (ein
    Bildmodell), der Maschinenraum hat sich noch nicht gemeldet. Rechnerisch passt das 80B (Budget ohne Messung 77,7 GB);
    geladen hätte es über 100 GB ergeben, wie beim Absturz. Die Ladung wartet auf die erste Messung, die zeigt den Platz
    nicht: es wird nicht geladen, mit verständlichem Grund."""
    regeln = Regelwerk(messung_gilt_s=5.0)
    from leitstelle.ports.ablage.datenbank import Datenbank
    from leitstelle.ports.ablage.repositorien import Ablage
    db = Datenbank(tmp_path / "leitstelle.sqlite")
    await db.oeffnen()
    await Ablage(db).einstellungen.regelwerk_speichern(regeln)
    await db.schliessen()
    lage = _vorfall_laeufer()
    for k in ("qwen/qwen3-next-80b", "qwen/qwen3-vl-30b-a3b"):
        lage.modelle[k].instanzen = []
    async with laufend(schein_laeufer(lage)) as laeufer_url:
        async with leitstelle(tmp_path) as (_app, url, c):           # erster Lauf: Rechner, Läufer, Schlüssel des Maschinenraums
            knoten, schluessel, anw = await _einrichten(tmp_path, c, url, laeufer_url)
            await anw.aclose()
        async with leitstelle(tmp_path) as (_app, url, c):           # Neustart, der Maschinenraum ist noch nicht da
            async def bekannt():
                ms = (await c.get("/api/lage")).json()["modelle"]
                return any(m["familie"] == "qwen/qwen3.6-35b-a3b" and m["zustand"] == "geladen" for m in ms)
            await _warte_bis(bekannt)
            k = await _rechner(c, knoten)
            assert k["budget_gb"] == 77.72 and k["frei_gb"] >= 41.8, "rechnerisch passt es"
            modelle = {m["familie"]: m["kennung"] for m in (await c.get("/api/lage")).json()["modelle"]}
            r = await c.post(f"/api/modelle/{modelle['qwen/qwen3-next-80b']}/laden")
            assert r.status_code == 200, r.text

            async def wartet():
                ms = (await c.get("/api/lage")).json()["modelle"]
                return any(m["familie"] == "qwen/qwen3-next-80b" and m["zustand"] == "laedt" for m in ms)
            await _warte_bis(wartet)
            await asyncio.sleep(1.0)
            assert lage.ladevorgaenge == [], "ohne Messung wird nicht geladen"
            agent = ScheinAgent(url, schluessel, dienste=[], anmeldung=_anmeldung(96.0),
                                messwerte=Messwerte(speicher_gesamt_gb=128, speicher_belegt_gb=10 + 19 + 44, grafik_belegt_gb=4 + 19 + 44))
            await agent.verbinden()
            try:
                async def zurueckgestellt():
                    return any("zurückgestellt" in m["text"] for m in (await c.get("/api/lage")).json()["meldungen"])
                await _warte_bis(zurueckgestellt)
                meldung = next(m["text"] for m in (await c.get("/api/lage")).json()["meldungen"] if "zurückgestellt" in m["text"])
                assert meldung.startswith("Die Ladeprüfung der Leitstelle hat das Laden von Qwen3 Next 80B zurückgestellt (Qwen3 Next 80B "
                                          "braucht 41,8 GB, auf Großer Mac fehlen"), meldung
                assert "unter der Grafikgrenze" in meldung
                assert lage.ladevorgaenge == []
            finally:
                await agent.beenden()


async def test_entladen_ohne_antwort_haelt_den_rechner_nicht_fest(tmp_path, monkeypatch):
    """Antwortet der Läufer beim Entladen nicht, gilt es nach der Ladefrist als gescheitert; eine Ladung auf dem Rechner
    wartet nicht länger als Frist und Messung, und die nächste Ladung ist danach nicht blockiert."""
    from leitstelle.fach import betrieb as betrieb_modul
    monkeypatch.setattr(betrieb_modul.Betrieb, "ladefrist_s", lambda self, modell: 1.0)
    regeln = Regelwerk(messung_gilt_s=5.0)
    from leitstelle.ports.ablage.datenbank import Datenbank
    from leitstelle.ports.ablage.repositorien import Ablage
    db = Datenbank(tmp_path / "leitstelle.sqlite")
    await db.oeffnen()
    await Ablage(db).einstellungen.regelwerk_speichern(regeln)
    await db.schliessen()
    lage = _vorfall_laeufer()
    lage.entladezeit_s = 60.0                                          # der Läufer antwortet beim Entladen nicht
    async with laufend(schein_laeufer(lage)) as laeufer_url, leitstelle(tmp_path) as (_app, url, c):
        knoten, schluessel, anw = await _einrichten(tmp_path, c, url, laeufer_url)
        await anw.aclose()
        agent = ScheinAgent(url, schluessel, dienste=[], anmeldung=_anmeldung(96.0),
                            messwerte=Messwerte(speicher_gesamt_gb=128, speicher_belegt_gb=102, grafik_belegt_gb=93))
        await agent.verbinden()
        try:
            async def drei():
                return sum(1 for m in (await c.get("/api/lage")).json()["modelle"] if m["zustand"] == "geladen") == 3
            await _warte_bis(drei)
            modelle = {m["familie"]: m["kennung"] for m in (await c.get("/api/lage")).json()["modelle"]}
            r = await c.post(f"/api/modelle/{modelle['qwen/qwen3-next-80b']}/entladen")
            assert r.status_code == 200, r.text
            beginn = asyncio.get_running_loop().time()
            r = await c.post(f"/api/modelle/{modelle['qwen/qwen3-vl-8b']}/laden")
            assert r.status_code == 200, r.text

            async def entladen_gescheitert():
                return any("Entladen von Qwen3 Next 80B dauerte länger als 1 s" in m["text"] for m in (await c.get("/api/lage")).json()["meldungen"])
            await _warte_bis(entladen_gescheitert, 5)
            assert (await _rechner(c, knoten))["speicherlage"]["entladen_offen_gb"] == 0

            async def zurueckgestellt():
                return any("zurückgestellt" in m["text"] for m in (await c.get("/api/lage")).json()["meldungen"])
            await _warte_bis(zurueckgestellt, 10)
            assert asyncio.get_running_loop().time() - beginn < 1.0 + 5.0 + 2.0, "höchstens Frist und Messung, nicht mehrfach"
            meldung = next(m["text"] for m in (await c.get("/api/lage")).json()["meldungen"] if "zurückgestellt" in m["text"])
            assert "wartet auf eine frische Messung von Großer Mac, länger als 5 s" in meldung, meldung
            assert lage.ladevorgaenge == []
            # die nächste Messung zeigt den Platz (der Läufer hat das 80B inzwischen hergegeben): die nächste Ladung geht
            # Bis dahin meldet der Läufer das 80B weiter: die Leitstelle führt es wieder als geladen (der wahre Stand)
            async def wieder_geladen():
                ms = (await c.get("/api/lage")).json()["modelle"]
                return any(m["familie"] == "qwen/qwen3-next-80b" and m["zustand"] == "geladen" for m in ms)
            await _warte_bis(wieder_geladen)
            lage.modelle["qwen/qwen3-next-80b"].instanzen = []

            async def frei_80b():
                ms = (await c.get("/api/lage")).json()["modelle"]
                return any(m["familie"] == "qwen/qwen3-next-80b" and m["zustand"] == "frei" for m in ms)
            await _warte_bis(frei_80b)
            await agent._senden("knoten.messwerte", Messwerte(speicher_gesamt_gb=128, speicher_belegt_gb=60.2, grafik_belegt_gb=51.2))
            r = await c.post(f"/api/modelle/{modelle['qwen/qwen3-vl-8b']}/laden")
            assert r.status_code == 200, r.text

            async def geladen_vl8():
                return lage.ladevorgaenge == ["qwen/qwen3-vl-8b"]
            await _warte_bis(geladen_vl8, 10)
        finally:
            await agent.beenden()


def test_messung_kurz_nach_einer_ladung_kann_sie_noch_nicht_enthalten():
    """Die Zeit einer Messung ist ihre Ankunft; genommen wurde sie kurz davor. Ein Modell, das in dieser Spanne fertig
    geladen wurde, zählt obendrauf, und die Messung bestimmt das System nicht (sonst zählte es dort doppelt oder gar nicht)."""
    v = grosser_mac()
    geladen(v, "q36", vor_s=100)
    v.modelle["next80"].zustand, v.modelle["next80"].geladen_seit_s = Modellzustand.GELADEN, v.zeit_s - 1.0
    m = Speichermessung(zeit_s=v.zeit_s, gesamt_gb=128, belegt_gb=10 + 19, grafik_belegt_gb=4 + 19)
    v.knoten[GROSS].messung = m
    assert v.speicherlage(GROSS).echt.nachzutragen_gb == 41.8 and not speicherlage.ruhig(v, GROSS, m)
    v.modelle["next80"].geladen_seit_s = v.zeit_s - speicherlage.MESSDAUER_S - 1
    assert v.speicherlage(GROSS).echt.nachzutragen_gb == 0 and speicherlage.ruhig(v, GROSS, m)
