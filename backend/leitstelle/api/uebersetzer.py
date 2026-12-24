"""Übersetzen für alle Anwendungen: `/v1/uebersetzer/<pfad>` geht an den Übersetzer (PROTOKOLL 6.8).

Die Leitstelle prüft Schlüssel, Sperre und Recht der Anwendung und nennt dem Übersetzer ihren Namen und Vorrang. Ob
eine Übersetzung aus dem Bestand kommt oder die KI rechnet, entscheidet der Übersetzer.
"""

from __future__ import annotations

from fastapi import APIRouter, Request
from fastapi.responses import Response

from ..kern.werte import Faehigkeit
from ..ports.dienste import Durchleitung
from ..ports.uebersetzer import Uebersetzer, UebersetzerFehler
from .fassade import PRIORITAET_WORT, _anwendung, _prioritaet
from .gemeinsam import fehler_antwort

router = APIRouter()


@router.api_route("/v1/uebersetzer/{pfad:path}", methods=["GET", "POST", "DELETE"], name="uebersetzer")
async def uebersetzer(request: Request, pfad: str) -> Response:
    app = _anwendung(request)
    if app is None:
        return fehler_antwort(request, "unbekannter_schluessel", "Schlüssel fehlt oder ist unbekannt (Kopf Authorization: Bearer ...).")
    if app.gesperrt:
        return fehler_antwort(request, "gesperrt", app.sperrgrund or "Die Anwendung ist gesperrt.")
    if Faehigkeit.UEBERSETZEN not in app.faehigkeiten:
        return fehler_antwort(request, "faehigkeit_nicht_erlaubt", f"{app.name} darf nicht übersetzen (Fähigkeit Übersetzen fehlt).")
    dienst: Uebersetzer | None = request.app.state.uebersetzer
    if dienst is None:
        return fehler_antwort(request, "kein_dienst", "Der Übersetzer ist in der Leitstelle nicht eingerichtet.")
    if any(teil in ("", ".", "..") for teil in pfad.split("/")):
        return fehler_antwort(request, "eingabe", "Der Pfad ist ungültig.")
    vorrang = next(wort for wort, p in PRIORITAET_WORT.items() if p == _prioritaet(request, app))
    anfrage = Durchleitung(methode=request.method, pfad=pfad, abfrage=request.url.query, inhalt=await request.body(), kopf=dict(request.headers))
    try:
        antwort = await dienst.durchleiten(anfrage, app.name, vorrang)
    except UebersetzerFehler as f:
        return fehler_antwort(request, "dienst_nicht_erreichbar", str(f))
    return Response(antwort.content, status_code=antwort.status_code, media_type=antwort.headers.get("content-type"))
