"""Ladefrist (LS-37): Ein Laden, auf das der Läufer nie antwortet, ließ das Modell für immer auf "laedt" stehen."""

from __future__ import annotations

from leitstelle.fach import betrieb as betrieb_modul

from test_ende_zu_ende import _sse, aufbau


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
