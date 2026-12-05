#!/usr/bin/env python3
"""Leitet aus den Quellen in frontend/public den Symbolsatz für Browser-Tabs, Startbildschirm und PWA ab.

Quellen (HELF-347, Entwurf "Funkmast", Herkunft 00_Private/Entwürfe/App-Symbole/Leitstelle 2026-12-05):
  symbol.svg                   Graphitblau randlos, Gittermast mit Bernsteinwellen (Startbildschirm, installierte App)
  symbol-maskierbar.svg        dasselbe, Motiv in der sicheren Zone (purpose maskable)
  symbol-frei.svg              das Motiv freigestellt: Marke in Kopf und Telefonansicht (Kopf.svelte, Mobil.svelte)
  favicon.svg                  flaches Tab-Symbol, Mast mit einer Welle je Seite randlos auf dem 64er-Raster
  favicon-16.svg               dasselbe pixelgenau auf das 16er-Raster gezeichnet
Erzeugt in frontend/public:
  favicon.ico (16, 32, 48), favicon-16.png, favicon-32.png   Tab, 16 aus favicon-16.svg
  icon-192.png, icon-512.png                    aus symbol.svg, deckend (purpose any; iOS 18 nimmt für den
                                                Startbildschirm diese aus dem Manifest und zeigt mit durchsichtigen
                                                Ecken kein Symbol; die Ecken rundet das Gerät selbst)
  icon-maskable-192.png, icon-maskable-512.png  aus symbol-maskierbar.svg (purpose maskable)
  icon-frei-512.png                             aus symbol-frei.svg, durchsichtig, mittig auf Quadrat
  apple-touch-icon.png                          180, aus symbol.svg, deckend

Das iPhone bekommt sein Symbol eingebettet: nach "vite build" macht symbol-einbetten.mjs des Appkerns das
apple-touch-icon und die Manifest-Symbole zu data:-Adressen.

Die Bilder liegen im Repo und werden nie zur Laufzeit erzeugt. Nach einer Änderung an einer Quelle neu erzeugen:
  python3 tools/symbole.py
Braucht cairosvg (mit der Cairo-Bibliothek, auf dem Mac aus Homebrew) und Pillow, nur auf dem Rechner, der die
Bilder erzeugt.
"""

from __future__ import annotations

import io
from pathlib import Path

import cairosvg
from PIL import Image

OEFFENTLICH = Path(__file__).resolve().parent.parent / "frontend" / "public"


def lies(name: str) -> bytes:
    return (OEFFENTLICH / name).read_bytes()


def rastern(svg: bytes, breite: int, hoehe: int | None = None) -> Image.Image:
    png = cairosvg.svg2png(bytestring=svg, output_width=breite, output_height=hoehe or breite)
    return Image.open(io.BytesIO(png)).convert("RGBA")


def quadratisch(svg: bytes, groesse: int) -> Image.Image:
    """Freigestelltes Bild in seinem Seitenverhältnis mittig auf eine durchsichtige quadratische Fläche."""
    probe = Image.open(io.BytesIO(cairosvg.svg2png(bytestring=svg)))   # natürliche Größe aus width und height
    massstab = groesse / max(probe.size)
    bild = rastern(svg, round(probe.width * massstab), round(probe.height * massstab))
    flaeche = Image.new("RGBA", (groesse, groesse), (0, 0, 0, 0))
    flaeche.alpha_composite(bild, ((groesse - bild.width) // 2, (groesse - bild.height) // 2))
    return flaeche


def speichern(bild: Image.Image, name: str) -> None:
    bild.save(OEFFENTLICH / name, optimize=True)


def main() -> None:
    symbol, maskierbar, tab = lies("symbol.svg"), lies("symbol-maskierbar.svg"), lies("favicon.svg")

    ico = [rastern(tab, 48), rastern(tab, 32), rastern(lies("favicon-16.svg"), 16)]
    ico[0].save(OEFFENTLICH / "favicon.ico", sizes=[(16, 16), (32, 32), (48, 48)], append_images=ico[1:])
    speichern(ico[1], "favicon-32.png")
    speichern(ico[2], "favicon-16.png")
    for groesse in (192, 512):
        speichern(rastern(symbol, groesse).convert("RGB"), f"icon-{groesse}.png")
        speichern(rastern(maskierbar, groesse).convert("RGB"), f"icon-maskable-{groesse}.png")
    speichern(quadratisch(lies("symbol-frei.svg"), 512), "icon-frei-512.png")
    speichern(rastern(symbol, 180).convert("RGB"), "apple-touch-icon.png")   # iOS füllt Durchsichtiges sonst schwarz
    print(f"Symbolsatz erzeugt in {OEFFENTLICH}")


if __name__ == "__main__":
    main()
