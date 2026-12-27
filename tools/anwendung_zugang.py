#!/usr/bin/env python3
"""Zugang einer Anwendung in der Leitstelle anlegen, ohne den Schlüssel anzuzeigen: er geht nur in eine Datei mit den
Rechten 600 (wie app_zugang der Kellerwolke). Gibt es die Anwendung schon, wird ihr Schlüssel übernommen; fehlende
Fähigkeiten kommen dazu, weggenommen wird nichts. Spricht die Verwaltung der Leitstelle an (nur aus dem Heimnetz); steht
sie hinter der Anmeldung (LS-43), weist es sich mit dem App-Schlüssel aus VERWALTUNG_SCHLUESSEL aus.

    python3 tools/anwendung_zugang.py --name Helfer-Probe --faehigkeiten musik --datei ~/.config/leitstelle/helfer-probe.schluessel
"""

from __future__ import annotations

import argparse
import json
import os
import ssl
import subprocess
import sys
import urllib.request
from pathlib import Path

VORGABE_ADRESSE = "https://192.168.178.49:8531"
VERWALTUNG_SCHLUESSEL = Path.home() / ".config" / "leitstelle" / "verwaltung.schluessel"


def tls_pruefung() -> ssl.SSLContext:
    """Prüft gegen die Hausstelle (mkcert) zusätzlich zu den üblichen Stellen; die Leitstelle gibt es nur über HTTPS."""
    kontext = ssl.create_default_context()
    wurzel = subprocess.run(["mkcert", "-CAROOT"], capture_output=True, text=True, check=False).stdout.strip()
    if wurzel and (Path(wurzel) / "rootCA.pem").is_file():
        kontext.load_verify_locations(cafile=str(Path(wurzel) / "rootCA.pem"))
    return kontext


def verwaltungskopf() -> dict[str, str]:
    """Der Ausweis für die Verwaltung (App-Schlüssel der Kellerwolke); leer, wenn es die Datei nicht gibt."""
    if not VERWALTUNG_SCHLUESSEL.is_file():
        return {}
    return {"Authorization": f"Bearer {VERWALTUNG_SCHLUESSEL.read_text(encoding='utf-8').strip()}"}


def anfrage(adresse: str, methode: str, pfad: str, daten: dict | None = None) -> dict:
    koerper = json.dumps(daten).encode() if daten is not None else None
    r = urllib.request.Request(f"{adresse}{pfad}", data=koerper, method=methode, headers={"Content-Type": "application/json", **verwaltungskopf()})
    with urllib.request.urlopen(r, timeout=20, context=tls_pruefung()) as antwort:
        return json.load(antwort)


def main() -> int:
    teiler = argparse.ArgumentParser(description="Zugang einer Anwendung in der Leitstelle, Schlüssel nur in eine Datei")
    teiler.add_argument("--name", required=True)
    teiler.add_argument("--faehigkeiten", required=True, help="durch Komma getrennt, etwa musik oder text,einbettung")
    teiler.add_argument("--datei", required=True, type=Path)
    teiler.add_argument("--bildarchiv", action="store_true", help="die Anwendung ist ein Bildarchiv (holt erzeugte Bilder ab, PROTOKOLL 6.3)")
    teiler.add_argument("--adresse", default=os.environ.get("LEITSTELLE_ADRESSE", VORGABE_ADRESSE))
    a = teiler.parse_args()
    erklaert = sorted({f.strip() for f in a.faehigkeiten.split(",") if f.strip()})
    anwendungen = anfrage(a.adresse, "GET", "/api/lage").get("anwendungen", [])
    vorhanden = next((x for x in anwendungen if x["name"].lower() == a.name.lower()), None)
    if vorhanden is None:
        schluessel = anfrage(a.adresse, "POST", "/api/anwendungen", {"name": a.name, "faehigkeiten": erklaert, "bildarchiv": a.bildarchiv})["schluessel"]
        was = f"angelegt ({', '.join(erklaert)})"
    else:
        fehlen = set(erklaert) - set(vorhanden["faehigkeiten"])
        archiv_neu = a.bildarchiv and not vorhanden.get("bildarchiv")
        if fehlen or archiv_neu:
            daten = {k: vorhanden[k] for k in ("name", "prioritaet", "zonen", "extern_erlaubt", "gleichzeitig", "docker_projekte")}
            anfrage(a.adresse, "PUT", f"/api/anwendungen/{vorhanden['kennung']}",
                    {**daten, "faehigkeiten": sorted(set(vorhanden["faehigkeiten"]) | fehlen), **({"bildarchiv": True} if archiv_neu else {})})
        schluessel = anfrage(a.adresse, "POST", f"/api/anwendungen/{vorhanden['kennung']}/schluessel")["schluessel"]
        was = "vorhanden, Schlüssel übernommen" + (f", Fähigkeiten dazu: {', '.join(sorted(fehlen))}" if fehlen else "")
    datei = a.datei.expanduser()
    datei.parent.mkdir(parents=True, exist_ok=True)
    alt = os.umask(0o077)
    try:
        datei.write_text(schluessel + "\n", encoding="utf-8")
    finally:
        os.umask(alt)
    os.chmod(datei, 0o600)
    print(f"Leitstelle: {a.name} {was}; Schlüssel in {datei} (600)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
