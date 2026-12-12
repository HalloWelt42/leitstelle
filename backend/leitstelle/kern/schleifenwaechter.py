"""Schleifenwächter: erkennt im Antwortstrom eines Sprachmodells, dass derselbe Satzblock immer wieder von vorn kommt.

Lange Sitzungen bringen manche Modelle dazu, einen Block aus mehreren Sätzen endlos zu wiederholen, im Denken wie in der
Antwort (HELF-496). Der Wächter zerlegt die Ausgabe je Kanal (Denken, Antwort) in Sätze und merkt sich jeden Block aus
`block_saetze` aufeinanderfolgenden Sätzen mit dem Zeitpunkt. Kommt derselbe Block innerhalb von `fenster_s` mindestens
`wiederholungen`-mal und folgt jede Wiederholung dicht auf die vorige (höchstens `abstand_saetze` Sätze dazwischen),
ist es eine Schleife; Schleifen laufen Block an Block, verteilte Wiederholungen sind keine. Kurze Sätze (Klammern, Aufzählungszeichen, Zahlen) zählen nicht mit, und ein
einmal wiederholter Absatz bleibt erlaubt. Code zählt ebenfalls nicht: Entwürfe derselben Funktion kommen beim Nachdenken
oft mehrmals fast gleich vor und sind keine Schleife; die echten Schleifen sind Fließtext (gemessen an allen Antworten in
opencode: Code-Entwürfe 3- bis 5-mal, echte Schleifen 19- bis 171-mal).

Wiederholungen dürfen fachlich richtig sein, etwa beim Übersetzen von Daten mit gleichen Zeilen. Deshalb wacht der
Wächter nur für Anwendungen, die ihn ausdrücklich eingeschaltet haben (Recht `schleifenwaechter` der Anwendung).
"""

from __future__ import annotations

import re
from collections import defaultdict, deque
from collections.abc import Callable

from pydantic import BaseModel, Field

SATZGRENZE = re.compile(r"(?<=[.!?:;])\s+|\n+")
LEERRAUM = re.compile(r"\s+")
# Code statt Satz: Klammern und Zeichen, die in Fließtext kaum vorkommen, oder eine Zeile, die wie eine Anweisung beginnt
CODE = re.compile(r"[;{}]|==|=>|->|\w\(|\)\s*$|^\s*(def|return|import|from|const|let|var|if|elif|for|while|class|async|await)\b|^\s*[\w.\[\]\"']+\s*[+\-*/]?=\s")


class Schleifenregel(BaseModel):
    """Wann der Wächter eine Schleife sieht; einstellbar in der Konfiguration (`schleifenwaechter`)."""

    block_saetze: int = Field(default=3, ge=2, description="so viele aufeinanderfolgende Sätze bilden einen Block")
    wiederholungen: int = Field(default=3, ge=2, description="so oft muss derselbe Block vorkommen (das erste Mal mitgezählt)")
    fenster_s: float = Field(default=600.0, gt=0, description="innerhalb dieser Zeit müssen die Wiederholungen liegen")
    abstand_saetze: int = Field(default=20, ge=1, description="höchstens so viele Sätze von einer Wiederholung zur nächsten, sonst zählt es neu")
    satz_zeichen: int = Field(default=20, ge=1, description="kürzere Sätze zählen nicht mit (Klammern, Zahlen, Aufzählungszeichen)")


class Schleifenbefund(BaseModel):
    kanal: str                        # "denken" oder "antwort"
    anzahl: int                       # so oft kam der Block im Fenster
    block: list[str]                  # die Sätze des Blocks, wie sie zuletzt kamen

    def satz(self) -> str:
        bereich = "im Denken" if self.kanal == "denken" else "in der Antwort"
        return (f"Abgebrochen: Schleife. Das Modell hat {bereich} denselben Satzblock {self.anzahl}-mal wiederholt, "
                f"zuletzt: \"{' '.join(self.block)[:200]}\"")


class _Kanal:
    def __init__(self, laenge: int) -> None:
        self.rest = ""                                        # angefangener Satz, der noch kein Ende hat
        self.saetze: deque[str] = deque(maxlen=laenge)        # die letzten Sätze, normalisiert
        self.roh: deque[str] = deque(maxlen=laenge)           # dieselben Sätze, wie sie kamen
        self.bloecke: dict[tuple[str, ...], deque[tuple[float, int]]] = defaultdict(deque)   # je Block: Zeit und Satznummer
        self.gezaehlt = 0                                     # gezählte Sätze bisher


class Schleifenwaechter:
    def __init__(self, regel: Schleifenregel, uhr: Callable[[], float]) -> None:
        self.regel, self.uhr = regel, uhr
        self._kanaele: dict[str, _Kanal] = {}

    def aufnehmen(self, kanal: str, text: str) -> Schleifenbefund | None:
        """Ein Stück Ausgabe eines Kanals; liefert einen Befund, sobald eine Schleife erkannt ist."""
        k = self._kanaele.setdefault(kanal, _Kanal(self.regel.block_saetze))
        teile = SATZGRENZE.split(k.rest + text)
        k.rest = teile.pop()                                  # das letzte Stück kann noch weitergehen
        for roh in teile:
            if (befund := self._satz(kanal, k, roh)) is not None:
                return befund
        return None

    def _satz(self, kanal: str, k: _Kanal, roh: str) -> Schleifenbefund | None:
        satz = LEERRAUM.sub(" ", roh).strip().lower()
        if len(satz) < self.regel.satz_zeichen or CODE.search(satz):
            return None
        k.saetze.append(satz)
        k.roh.append(roh.strip())
        k.gezaehlt += 1
        if len(k.saetze) < self.regel.block_saetze:
            return None
        jetzt = self.uhr()
        vorkommen = k.bloecke[tuple(k.saetze)]
        if vorkommen and k.gezaehlt - vorkommen[-1][1] > self.regel.abstand_saetze:
            vorkommen.clear()                                 # zu weit weg: keine Schleife, es zählt neu
        vorkommen.append((jetzt, k.gezaehlt))
        while vorkommen and vorkommen[0][0] < jetzt - self.regel.fenster_s:
            vorkommen.popleft()
        if len(vorkommen) >= self.regel.wiederholungen:
            return Schleifenbefund(kanal=kanal, anzahl=len(vorkommen), block=list(k.roh))
        return None
