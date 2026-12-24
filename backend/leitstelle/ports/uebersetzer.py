"""Anschluss des Übersetzers (UEB-2): der Dienst mit dem gemeinsamen Übersetzungsspeicher auf dem NAS.

Er ist kein Dienst des Verbunds: er rechnet nicht, belegt keinen Speicher und kennt keine Modelle. Er antwortet in
Millisekunden aus seinem Bestand; darum läuft ein Aufruf ohne Auftrag und ohne Warteschlange, auch bei Halt. Was ihm
fehlt, bestellt er als Anwendung "Übersetzer" über die Fassade; das sind dann gewöhnliche Aufträge.
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
from collections.abc import Callable
from pathlib import Path
from urllib.parse import quote

import httpx
from pydantic import BaseModel, ValidationError

from ..kern.werte import Dienstzustand
from .dienste import Durchleitung
from .dienste.laeufer import tls_kontext

logger = logging.getLogger("leitstelle.uebersetzer")

BASIS = "/api/v1/"
KOPF_ANWENDUNG, KOPF_PRIORITAET = "x-leitstelle-anwendung", "x-leitstelle-prioritaet"
MITNEHMEN = {"content-type", "accept"}      # mehr braucht der Übersetzer nicht; den Schlüssel der Anwendung bekommt er nie
#: Eine Nachfrage nach neuen Ergebnissen hält der Übersetzer bis zu 25 s offen; länger schweigt er nie
LESEN_S = 60.0


class UebersetzerFehler(Exception):
    """Der Übersetzer antwortet nicht oder lehnt die Leitstelle ab; der Text erklärt es."""


class _Bestand(BaseModel):
    texte: int = 0
    platte_mb: float = 0.0


class _Stand(BaseModel):
    fassung: str
    bestand: _Bestand = _Bestand()


class UebersetzerSicht(BaseModel):
    """Der Anschluss in der Oberfläche."""

    adresse: str
    zustand: Dienstzustand
    meldung: str = ""
    version: str = ""
    texte: int = 0                       # übersetzte Texte im Bestand
    platte_mb: float = 0.0


class Uebersetzer:
    def __init__(self, adresse: str, schluessel: str, *, takt_s: float = 30.0, verbindung_s: float = 10.0, ca_datei: Path | None = None,
                 transport: httpx.AsyncBaseTransport | None = None, geaendert: Callable[[], None] = lambda: None) -> None:
        self.sicht = UebersetzerSicht(adresse=adresse.rstrip("/"), zustand=Dienstzustand.NICHT_ERREICHBAR, meldung="noch nicht geprüft")
        self._takt_s, self._geaendert = takt_s, geaendert
        self._kopf = {"authorization": f"Bearer {schluessel}"}
        self._client = httpx.AsyncClient(timeout=httpx.Timeout(LESEN_S, connect=verbindung_s), transport=transport,
                                         verify=tls_kontext(ca_datei), limits=httpx.Limits(max_connections=200, max_keepalive_connections=40))
        self._wache: asyncio.Task[None] | None = None

    def starten(self) -> None:
        self._wache = asyncio.create_task(self._wachen(), name="uebersetzer-wache")

    async def beenden(self) -> None:
        if self._wache:
            self._wache.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await self._wache
        await self._client.aclose()

    async def _wachen(self) -> None:
        while True:
            await self.pruefen()
            await asyncio.sleep(self._takt_s)

    async def pruefen(self) -> UebersetzerSicht:
        """Fragt nach dem Stand, mit dem eigenen Schlüssel: so fällt auch ein ungültiger auf."""
        alt = self.sicht
        neu = alt.model_copy(update={"zustand": Dienstzustand.NICHT_ERREICHBAR})
        try:
            antwort = await self._client.get(f"{alt.adresse}{BASIS}stand", headers=self._kopf)
            if antwort.status_code == 200:
                s = _Stand.model_validate_json(antwort.content)
                neu = alt.model_copy(update={"zustand": Dienstzustand.BEREIT, "meldung": "", "version": s.fassung, "texte": s.bestand.texte,
                                             "platte_mb": s.bestand.platte_mb})
            else:
                neu.meldung = _absage(antwort)
        except (httpx.HTTPError, ValidationError) as f:
            neu.meldung = _stoerung(f)
        self._setzen(neu)
        return neu

    def _setzen(self, neu: UebersetzerSicht) -> None:
        if neu != self.sicht:
            if neu.zustand != self.sicht.zustand:
                logger.info("Übersetzer %s%s", neu.zustand.value, f": {neu.meldung}" if neu.meldung else "")
            self.sicht = neu
            self._geaendert()

    async def durchleiten(self, d: Durchleitung, anwendung: str, prioritaet: str) -> httpx.Response:
        """Reicht die Anfrage weiter, mit eigenem Schlüssel und dem Namen der Anwendung; Absagen des Übersetzers an die
        Anwendung (falsche Eingabe, kein Recht) kommen unverändert zurück."""
        kopf = {k: w for k, w in d.kopf.items() if k.lower() in MITNEHMEN}
        kopf |= self._kopf | {KOPF_ANWENDUNG: quote(anwendung, safe=""), KOPF_PRIORITAET: prioritaet}
        url = httpx.URL(f"{self.sicht.adresse}{BASIS}{quote(d.pfad, safe='/')}", query=d.abfrage.encode())
        try:
            antwort = await self._client.request(d.methode, url, headers=kopf, content=d.inhalt)
        except httpx.HTTPError as f:
            self._setzen(self.sicht.model_copy(update={"zustand": Dienstzustand.NICHT_ERREICHBAR, "meldung": _stoerung(f)}))
            raise UebersetzerFehler(f"Der Übersetzer antwortet nicht ({_stoerung(f)})") from f
        if antwort.status_code == 401 or antwort.status_code >= 500:   # betrifft die Leitstelle, nicht die Anwendung
            self._setzen(self.sicht.model_copy(update={"zustand": Dienstzustand.NICHT_ERREICHBAR, "meldung": _absage(antwort)}))
            raise UebersetzerFehler(f"Der Übersetzer lehnt ab: {_absage(antwort)}")
        if self.sicht.zustand != Dienstzustand.BEREIT:
            self._setzen(self.sicht.model_copy(update={"zustand": Dienstzustand.BEREIT, "meldung": ""}))
        return antwort


def _absage(antwort: httpx.Response) -> str:
    try:
        grund = antwort.json().get("detail")
    except (ValueError, AttributeError):
        grund = None
    return grund[:200] if isinstance(grund, str) and grund else f"Antwort {antwort.status_code}"


def _stoerung(f: Exception) -> str:
    if isinstance(f, ValidationError):
        return "unter der Adresse antwortet kein Übersetzer"
    return f"{type(f).__name__} {f}".strip()[:200]
