"""HTTPS über den Vorschaltdienst: Herkunft aus X-Forwarded-For nur vom eingestellten Vorschaltdienst; ohne Anmeldung
gehen nur die Wege der Programme durch (LS-43); das Prüfprotokoll nennt das angemeldete Konto."""

from __future__ import annotations

import re
from fnmatch import fnmatchcase
from pathlib import Path
from types import SimpleNamespace

import httpx
from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import PlainTextResponse
from starlette.routing import Route
from uvicorn.middleware.proxy_headers import ProxyHeadersMiddleware

from leitstelle.__main__ import serveroptionen
from leitstelle.api import agent, fassade, kanal, uebersetzer, verwaltung
from leitstelle.api.gemeinsam import KONTO_KOPF, wer
from leitstelle.konfig import Konfig

VORNE = "10.201.53.2"
CADDYFILE = Path(__file__).resolve().parents[2] / "deploy" / "Caddyfile"


def _herkunft(request: Request) -> PlainTextResponse:
    return PlainTextResponse(request.client.host if request.client else "")


def _wie_im_betrieb(konfig: Konfig):
    """Die App so verpackt, wie uvicorn sie mit den Serveroptionen der Konfig startet."""
    app = Starlette(routes=[Route("/", _herkunft)])
    optionen = serveroptionen(konfig)
    if not optionen["proxy_headers"]:
        return app
    return ProxyHeadersMiddleware(app, trusted_hosts=optionen["forwarded_allow_ips"])


async def _abfragen(app, absender: str, kopf: dict[str, str]) -> str:
    transport = httpx.ASGITransport(app=app, client=(absender, 40000))
    async with httpx.AsyncClient(transport=transport, base_url="http://kern") as c:
        return (await c.get("/", headers=kopf)).text


def test_ruhende_verbindungen_halten_laenger_als_beim_vorschaltdienst():
    """LS-42: Caddy hält sie 120 s; schließt der Kern früher, endet eine Anfrage im falschen Moment mit 502."""
    assert serveroptionen(Konfig())["timeout_keep_alive"] > 120


def test_ohne_vorschaltung_zaehlt_der_kopf_nie():
    assert serveroptionen(Konfig())["proxy_headers"] is False


async def test_vom_vorschaltdienst_gilt_der_echte_aufrufer():
    app = _wie_im_betrieb(Konfig(vorschaltung=[VORNE]))
    assert await _abfragen(app, VORNE, {"X-Forwarded-For": "192.168.178.45"}) == "192.168.178.45"


async def test_anderer_absender_kann_seine_herkunft_nicht_behaupten():
    app = _wie_im_betrieb(Konfig(vorschaltung=[VORNE]))
    assert await _abfragen(app, "203.0.113.9", {"X-Forwarded-For": "192.168.178.45"}) == "203.0.113.9"
    assert not Konfig(vorschaltung=[VORNE]).erlaubt("203.0.113.9")


def _ohne_anmeldung() -> list[str]:
    """Die Muster, die der Vorschaltdienst ohne Anmeldung zum Kern lässt."""
    zeilen = re.findall(r"^\s*@(?:programme|symbole) path (.+)$", CADDYFILE.read_text(encoding="utf-8"), re.MULTILINE)
    assert len(zeilen) == 2
    return [muster for zeile in zeilen for muster in zeile.split()]


def _frei(pfad: str) -> bool:
    return any(fnmatchcase(pfad.lower(), muster) for muster in _ohne_anmeldung())


def _pfade(router) -> set[str]:
    return {re.sub(r"\{[^}]+\}", "x", r.path) for r in router.routes}


def test_verwaltung_und_kanal_nur_mit_anmeldung():
    pfade = _pfade(verwaltung.router) | _pfade(kanal.router)
    assert len(pfade) > 20 and "/api/lage" in pfade and "/api/kanal" in pfade
    assert [p for p in sorted(pfade | {"/", "/index.html", "/assets/index-abc.js"}) if _frei(p)] == []


def test_wege_der_programme_ohne_anmeldung():
    pfade = _pfade(fassade.router) | _pfade(agent.router) | _pfade(uebersetzer.router) | {"/gesundheit"}
    assert [p for p in sorted(pfade) if not _frei(p)] == []


def _anfrage(konfig: Konfig, kopf: dict[str, str]) -> Request:
    app = SimpleNamespace(state=SimpleNamespace(konfig=konfig))
    return Request({"type": "http", "app": app, "client": ("192.168.1.20", 40000),
                    "headers": [(k.lower().encode(), w.encode()) for k, w in kopf.items()]})


def test_pruefprotokoll_nennt_konto_und_herkunft():
    hinter = Konfig(vorschaltung=[VORNE])
    assert wer(_anfrage(hinter, {KONTO_KOPF: "J%C3%B6rg"})) == "oberflaeche Jörg (192.168.1.20)"
    assert wer(_anfrage(hinter, {})) == "oberflaeche 192.168.1.20"
    assert len(wer(_anfrage(hinter, {KONTO_KOPF: "x" * 500}))) <= 120


def test_konto_ohne_vorschaltdienst_zaehlt_nicht():
    assert wer(_anfrage(Konfig(), {KONTO_KOPF: "admin"})) == "oberflaeche 192.168.1.20"
