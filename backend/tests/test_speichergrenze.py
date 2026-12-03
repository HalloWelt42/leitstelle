"""Speichergrenze (LS-38) und Ladefrist (LS-37).

LS-38: Am 03.12.2026 stürzte der MacBook M4 Max 128 GB im Grafiktreiber ab, als 92 GB Modelle geladen waren und ein
weiteres dazukam; das Budget (Speicher minus System) ließ rund 100 GB zu. "Modelle höchstens" begrenzt seitdem die
Summe der Modelle je Rechner auf einen Anteil des Gesamtspeichers, auch neben einem festen Budget.
LS-37: Ein Laden, auf das der Läufer nie antwortet, ließ das Modell für immer auf "laedt" stehen.
"""

from __future__ import annotations

from leitstelle.fach import betrieb as betrieb_modul
from leitstelle.kern.messungen import Messwerk
from leitstelle.kern.modelle import Knoten
from leitstelle.kern.regelwerk import Regelwerk
from leitstelle.kern.speicherplaner import planen
from leitstelle.kern.werte import Modellzustand, Zone
from leitstelle.simulation.standard import standard_verbund

from test_ende_zu_ende import _sse, aufbau


def test_budget_hoechstens_anteil_auch_bei_festem_budget():
    k = Knoten(kennung="m", name="M4 Max", zone=Zone.HEIM, speicher_gb=128, system_gb=28.5)
    assert k.budget_gb(18.0) == 99.5                      # ohne Grenze: Speicher minus System
    assert round(k.budget_gb(18.0, 0.7), 1) == 89.6       # mit Grenze
    k.budget_fest_gb = 100.0
    assert round(k.budget_gb(18.0, 0.7), 1) == 89.6       # festes Budget darüber zählt nicht
    k.budget_fest_gb = 80.0
    assert k.budget_gb(18.0, 0.7) == 80.0                 # darunter gilt das feste


def test_absturzlage_vom_03_12_waere_nicht_geladen_worden():
    """80B und Qwen3.6 geladen und gerade genutzt, ein Bildmodell mit 31,2 GB soll dazu: mit der Grenze passt es nicht
    (warten), ohne Grenze hätte es gepasst."""
    for anteil, erwartet in ((1.0, True), (0.7, False)):
        v = standard_verbund(Regelwerk(modelle_anteil_hoechstens=anteil))
        k = v.knoten["mac-128"]
        k.system_gb, k.budget_fest_gb = 28.5, None
        for m in v.modelle_auf("mac-128"):
            m.zustand = Modellzustand.FREI
        geladen = [m for m in v.modelle_auf("mac-128")]
        gross, mittel = geladen[0], geladen[1]
        gross.gb, mittel.gb = 41.8, 19.0
        for m in (gross, mittel):
            m.zustand, m.geladen_seit_s, m.letzte_nutzung_s = Modellzustand.GELADEN, v.zeit_s, v.zeit_s
        plan = planen(v, "mac-128", 31.2, Messwerk(), anforderung=True)
        assert plan.passt is erwartet, plan.begruendung


async def test_laden_ohne_antwort_endet_nach_der_frist(tmp_path, monkeypatch):
    monkeypatch.setattr(betrieb_modul, "LADEPAUSEN_S", (0.2, 0.2, 0.2))
    monkeypatch.setattr(betrieb_modul.Betrieb, "ladefrist_s", lambda self, modell: 0.3)
    async with aufbau(tmp_path) as (c, anw, lage, app):
        lage.ladezeit_s = 30.0                              # der Läufer antwortet beim Laden nicht
        r = await anw.post("/chat/completions", json={"model": "google/gemma-4-26b-a4b-qat", "stream": True, "messages": []})
        fehler = _sse(r.text)[-1]["error"]
        assert fehler["code"] == "ladefrist" and "länger als" in fehler["message"], fehler
        lagebild = (await c.get("/api/lage")).json()
        gemma = next(m for m in lagebild["modelle"] if m["familie"] == "google/gemma-4-26b-a4b-qat")
        assert gemma["zustand"] == "frei", "nicht mehr für immer auf laedt"
        assert any("Laden dauerte länger als" in m["text"] for m in lagebild["meldungen"])
