"""Übersetzen für alle Anwendungen: Rechte, Name und Vorrang, Durchreichen ohne Auftrag, Ausfall (PROTOKOLL 6.8)."""

from __future__ import annotations

import json
from contextlib import asynccontextmanager
from urllib.parse import unquote

import httpx
import pytest

from leitstelle.api.app import erstellen
from leitstelle.konfig import Konfig

ADRESSE = "https://uebersetzer.test"
STAND = {"fassung": "v1.2.3", "bereit": True, "bestand": {"texte": 42, "fassungen": 50, "quellen": 3, "platte_mb": 1.5}}


class ScheinUebersetzer:
    def __init__(self) -> None:
        self.anfragen: list[httpx.Request] = []
        self.weg = False
        self.status, self.koerper = 200, {"treffer": [], "fehlt": [1]}

    def __call__(self, anfrage: httpx.Request) -> httpx.Response:
        if self.weg:
            raise httpx.ConnectError("weg", request=anfrage)
        if anfrage.headers.get("authorization") != "Bearer kw_app_probe":
            return httpx.Response(401, json={"detail": "Der App-Schlüssel gilt nicht"})
        if anfrage.url.path == "/api/v1/stand":
            return httpx.Response(200, json=STAND)
        self.anfragen.append(anfrage)
        return httpx.Response(self.status, json=self.koerper)


@asynccontextmanager
async def aufbau(tmp_path, schein: ScheinUebersetzer, *, schluessel: str | None = "kw_app_probe\n", **konfig):
    if schluessel is not None:
        (tmp_path / "uebersetzer.schluessel").write_text(schluessel)
    app = erstellen(Konfig(**{"daten": tmp_path, "oberflaeche": None, "uebersetzer_adresse": ADRESSE} | konfig),
                    transport=httpx.MockTransport(schein), mit_takt=False)
    async with app.router.lifespan_context(app):
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://kern") as c:
            yield c, app


async def _anwendung(c: httpx.AsyncClient, name: str = "BücherFreunde", **daten) -> dict[str, str]:
    r = await c.post("/api/anwendungen", json={"name": name} | daten)
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['schluessel']}"}


async def test_durchreichen_mit_name_und_vorrang_ohne_auftrag(tmp_path):
    schein = ScheinUebersetzer()
    async with aufbau(tmp_path, schein) as (c, app):
        kopf = await _anwendung(c, prioritaet=1)
        r = await c.post("/v1/uebersetzer/uebersetzungen/abrufen?x=1", headers=kopf | {"X-Leitstelle-Prioritaet": "dringend"}, json={"a": "ü"})
        assert r.status_code == 200 and r.json() == schein.koerper
        a = schein.anfragen[0]
        assert str(a.url) == f"{ADRESSE}/api/v1/uebersetzungen/abrufen?x=1" and json.loads(a.content) == {"a": "ü"}
        assert unquote(a.headers["x-leitstelle-anwendung"]) == "BücherFreunde"
        assert a.headers["x-leitstelle-prioritaet"] == "normal", "heben darf die Anwendung ihren Vorrang nicht"
        assert a.headers["authorization"] == "Bearer kw_app_probe", "der Schlüssel der Anwendung bleibt in der Leitstelle"
        assert (await c.get("/api/lage")).json()["auftraege"] == []


async def test_name_laesst_sich_nicht_vortaeuschen(tmp_path):
    schein = ScheinUebersetzer()
    async with aufbau(tmp_path, schein) as (c, _):
        kopf = await _anwendung(c, "Klartext")
        await c.get("/v1/uebersetzer/quellen", headers=kopf | {"X-Leitstelle-Anwendung": "Leitstelle"})
        assert schein.anfragen[0].headers.get_list("x-leitstelle-anwendung") == ["Klartext"]


async def test_nur_mit_schluessel_und_recht(tmp_path):
    schein = ScheinUebersetzer()
    async with aufbau(tmp_path, schein) as (c, _):
        assert (await c.get("/v1/uebersetzer/quellen")).status_code == 401
        ohne = await _anwendung(c, "Nur Text", faehigkeiten=["text"])
        r = await c.get("/v1/uebersetzer/quellen", headers=ohne)
        assert r.status_code == 403 and r.json()["error"]["code"] == "faehigkeit_nicht_erlaubt"
        assert not schein.anfragen


async def test_auch_bei_halt(tmp_path):
    schein = ScheinUebersetzer()
    async with aufbau(tmp_path, schein) as (c, app):
        kopf = await _anwendung(c)
        app.state.betrieb.verbund.betriebsmodus = "halt"
        assert (await c.post("/v1/uebersetzer/uebersetzungen/abrufen", headers=kopf, json={})).status_code == 200


@pytest.mark.parametrize("status", [403, 404, 413, 422])
async def test_absagen_an_die_anwendung_bleiben_wie_sie_sind(tmp_path, status):
    schein = ScheinUebersetzer()
    schein.status, schein.koerper = status, {"detail": "so nicht"}
    async with aufbau(tmp_path, schein) as (c, app):
        await app.state.uebersetzer.pruefen()
        r = await c.post("/v1/uebersetzer/loeschen", headers=await _anwendung(c), json={})
        assert (r.status_code, r.json()) == (status, {"detail": "so nicht"})
        assert app.state.uebersetzer.sicht.zustand == "bereit"


@pytest.mark.parametrize("pfad", ["../stand", "a/../../stand", "%2e%2e/stand", "a//b"])
async def test_pfad_bleibt_in_der_schnittstelle(tmp_path, pfad):
    schein = ScheinUebersetzer()
    async with aufbau(tmp_path, schein) as (c, _):
        r = await c.get(httpx.URL("http://kern/v1/uebersetzer/").copy_with(raw_path=f"/v1/uebersetzer/{pfad}".encode()), headers=await _anwendung(c))
        assert r.status_code in (400, 404) and not schein.anfragen     # 404: schon der Aufrufer hat ".." aufgelöst


async def test_ausfall_zeigt_sich_und_erholt_sich(tmp_path):
    schein = ScheinUebersetzer()
    async with aufbau(tmp_path, schein) as (c, app):
        kopf = await _anwendung(c)
        await app.state.uebersetzer.pruefen()
        u = (await c.get("/api/lage")).json()["uebersetzer"]
        assert (u["zustand"], u["version"], u["texte"], u["adresse"]) == ("bereit", "v1.2.3", 42, ADRESSE)
        schein.weg = True
        r = await c.get("/v1/uebersetzer/quellen", headers=kopf)
        assert r.status_code == 503 and r.json()["error"]["code"] == "dienst_nicht_erreichbar"
        assert (await c.get("/api/lage")).json()["uebersetzer"]["zustand"] == "nicht_erreichbar"
        schein.weg = False
        assert (await c.get("/v1/uebersetzer/quellen", headers=kopf)).status_code == 200
        assert app.state.uebersetzer.sicht.zustand == "bereit"


async def test_falscher_schluessel_der_leitstelle_nennt_den_grund(tmp_path):
    async with aufbau(tmp_path, ScheinUebersetzer(), schluessel="kw_app_falsch") as (c, app):
        sicht = await app.state.uebersetzer.pruefen()
        assert sicht.zustand == "nicht_erreichbar" and "gilt nicht" in sicht.meldung
        assert (await c.get("/v1/uebersetzer/quellen", headers=await _anwendung(c))).status_code == 503


@pytest.mark.parametrize("fehlt", ["adresse", "schluessel"])
async def test_nicht_eingerichtet(tmp_path, fehlt):
    weg = {"uebersetzer_adresse": ""} if fehlt == "adresse" else {"schluessel": None}
    async with aufbau(tmp_path, ScheinUebersetzer(), **weg) as (c, app):
        assert app.state.uebersetzer is None and (await c.get("/api/lage")).json()["uebersetzer"] is None
        r = await c.get("/v1/uebersetzer/quellen", headers=await _anwendung(c))
        assert r.status_code == 503 and r.json()["error"]["code"] == "kein_dienst"
