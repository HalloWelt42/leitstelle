"""Zusammenbau des Kern-Dienstes: Ablage öffnen (Migrationen), Betrieb starten, Router und Oberfläche."""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from pathlib import Path

import httpx
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse

from .. import version
from ..fach.betrieb import Betrieb
from ..fach.ereignisse import Ereignisbus
from ..fach.verzeichnis import Verzeichnis
from ..fach.vermittlung import Vermittlung
from ..konfig import Konfig
from ..ports.ablage.datenbank import Datenbank
from ..ports.ablage.repositorien import Ablage
from ..ports.agenten import Agentenvermittlung
from ..ports.dienste import adapter_fabrik
from ..ports.tresor import Tresor
from ..ports.uebersetzer import Uebersetzer
from ..ports.uhr import Systemuhr, Uhr
from . import agent, fassade, kanal, uebersetzer, verwaltung


def _uebersetzer(konfig: Konfig, betrieb: Betrieb, transport: httpx.AsyncBaseTransport | None) -> Uebersetzer | None:
    datei = konfig.uebersetzer_schluessel
    if not konfig.uebersetzer_adresse:
        return None
    if not datei.is_file():
        logging.getLogger("leitstelle").warning("Übersetzer nicht angeschlossen: %s fehlt", datei)
        return None
    return Uebersetzer(konfig.uebersetzer_adresse, datei.read_text(encoding="utf-8").strip(), takt_s=konfig.uebersetzer_takt_s,
                       verbindung_s=konfig.verbindung_s, ca_datei=konfig.ca_datei, transport=transport, geaendert=betrieb.geaendert)


def erstellen(konfig: Konfig | None = None, uhr: Uhr | None = None, transport: httpx.AsyncBaseTransport | None = None, mit_takt: bool = True) -> FastAPI:
    konfig = konfig or Konfig()

    @asynccontextmanager
    async def lebenslauf(app: FastAPI):
        konfig.daten.mkdir(parents=True, exist_ok=True)
        db = Datenbank(konfig.datenbank)
        await db.oeffnen()
        bus = Ereignisbus()
        agenten = Agentenvermittlung()
        betrieb = Betrieb(Ablage(db), Tresor(konfig.tresor_schluessel), uhr or Systemuhr(), adapter_fabrik(konfig.verbindung_s, transport, agenten, konfig.ca_datei),
                          bus, konfig, agenten)
        app.state.konfig, app.state.bus, app.state.betrieb = konfig, bus, betrieb
        app.state.vermittlung = Vermittlung(betrieb, konfig)
        app.state.verzeichnis = Verzeichnis(betrieb)
        app.state.uebersetzer = betrieb.uebersetzer = _uebersetzer(konfig, betrieb, transport)
        await betrieb.starten(mit_schleife=mit_takt)
        if betrieb.uebersetzer:
            betrieb.uebersetzer.starten()
        logging.getLogger("leitstelle").info("Leitstelle %s bereit auf Port %s, Daten in %s", version(), konfig.port, konfig.daten)
        try:
            yield
        finally:
            if betrieb.uebersetzer:
                await betrieb.uebersetzer.beenden()
            await betrieb.beenden()
            await db.schliessen()

    app = FastAPI(title="Leitstelle", version=version(), lifespan=lebenslauf)

    @app.exception_handler(HTTPException)
    async def http_fehler(_request: Request, fehler: HTTPException):
        if isinstance(fehler.detail, dict):
            return JSONResponse(fehler.detail, status_code=fehler.status_code)
        return JSONResponse({"grund": "fehler", "begruendung": str(fehler.detail)}, status_code=fehler.status_code)

    @app.get("/gesundheit", include_in_schema=False)
    async def gesundheit():
        return {"zustand": "ok", "version": version()}

    app.include_router(fassade.router)
    app.include_router(uebersetzer.router)
    app.include_router(verwaltung.router)
    app.include_router(kanal.router)
    app.include_router(agent.router)
    _oberflaeche(app, konfig)
    return app


def _oberflaeche(app: FastAPI, konfig: Konfig) -> None:
    """Liefert die gebaute Oberfläche aus; unbekannte Pfade bekommen index.html (Router im Browser).
    HEAD wie GET, damit Prüfungen der Symbole und des Manifests (curl -I) dieselbe Antwort sehen."""
    wurzel = konfig.oberflaeche
    if wurzel is None or not (wurzel / "index.html").exists():
        return
    wurzel = wurzel.resolve()

    @app.api_route("/{pfad:path}", methods=["GET", "HEAD"], include_in_schema=False)
    async def seite(pfad: str, request: Request):
        if not konfig.erlaubt(request.client.host if request.client else None):
            return JSONResponse({"grund": "herkunft_nicht_erlaubt", "begruendung": "Nur aus dem Heimnetz oder über VPN erreichbar."}, status_code=403)
        datei = (wurzel / pfad).resolve()
        if pfad and datei.is_file() and Path(datei).is_relative_to(wurzel):
            kopf = {"Cache-Control": "public, max-age=604800, immutable"} if "/assets/" in f"/{pfad}" else {"Cache-Control": "no-cache"}
            return FileResponse(datei, headers=kopf)
        return FileResponse(wurzel / "index.html", headers={"Cache-Control": "no-cache"})
