"""Kanal `/api/kanal` (WebSocket) für die Oberfläche: Umschläge des Protokolls in Echtzeit.

Beim Verbinden kommt sofort das Lagebild, danach jedes Ereignis und höchstens einmal je Sekunde ein
neues Lagebild, wenn sich etwas geändert hat. Anmeldung von Anwendungen über denselben Kanal folgt mit
dem Signalkanal (UMBAU Stufe 3); bis dahin wird Eingehendes gelesen und ignoriert.
"""

from __future__ import annotations

import asyncio
import contextlib
import time

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from ..fach.lagebild import lagebild
from ..protokoll.umschlag import umschlag

router = APIRouter()
LAGEBILD_TAKT_S = 1.0          # so oft geht das Lagebild höchstens hinaus; es ist groß, und jedes Ereignis ändert es


@router.websocket("/api/kanal")
async def kanal(ws: WebSocket) -> None:
    app = ws.app
    if not app.state.konfig.erlaubt(ws.client.host if ws.client else None):
        await ws.close(code=4403, reason="Nur aus dem Heimnetz oder über VPN")
        return
    await ws.accept()
    betrieb = app.state.betrieb
    q = app.state.bus.abonnieren()
    gesendet, zuletzt = -1, float("-inf")

    async def lesen() -> None:
        while True:
            await ws.receive_text()

    leser = asyncio.create_task(lesen())
    try:
        while not leser.done():
            warten = zuletzt + LAGEBILD_TAKT_S - time.monotonic()
            if betrieb.aenderung != gesendet and warten <= 0:
                gesendet, zuletzt, warten = betrieb.aenderung, time.monotonic(), LAGEBILD_TAKT_S
                await ws.send_text(umschlag("leitstelle.lagebild", lagebild(betrieb)).model_dump_json())
            try:
                u = await asyncio.wait_for(q.get(), timeout=warten if warten > 0 else LAGEBILD_TAKT_S)
            except TimeoutError:
                continue
            if u.art != "leitstelle.takt":
                await ws.send_text(u.model_dump_json())
    except (WebSocketDisconnect, RuntimeError):
        pass
    finally:
        app.state.bus.abmelden(q)
        leser.cancel()
        with contextlib.suppress(asyncio.CancelledError, WebSocketDisconnect, RuntimeError):
            await leser
