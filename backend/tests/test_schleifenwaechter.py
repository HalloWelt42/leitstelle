"""Schleifenwächter (HELF-496): ein Modell, das denselben Satzblock immer wieder von vorn ausgibt, wird abgebrochen, sobald
der Block innerhalb des Fensters mindestens dreimal kam; nur für Anwendungen, die ihn eingeschaltet haben, denn beim
Übersetzen von Daten ist Wiederholung richtig."""

from __future__ import annotations

import httpx

from leitstelle.kern.schleifenwaechter import Schleifenregel, Schleifenwaechter

from test_ende_zu_ende import _sse, _warte_bis, _zustand, aufbau

BLOCK = ("Ich prüfe jetzt die Formel für die Fläche des Kreises. Dafür brauche ich zuerst den Radius aus der Aufgabe. "
         "Danach setze ich den Wert ein und rechne das Ergebnis aus. Das Ergebnis schreibe ich in das Kapitel. ")


class Uhr:
    def __init__(self) -> None:
        self.t = 0.0

    def __call__(self) -> float:
        return self.t


def _waechter(uhr: Uhr | None = None, **regel) -> Schleifenwaechter:
    return Schleifenwaechter(Schleifenregel(**regel), uhr or Uhr())


def _stueckweise(w: Schleifenwaechter, text: str, kanal: str = "denken", groesse: int = 7):
    for i in range(0, len(text), groesse):
        if (befund := w.aufnehmen(kanal, text[i:i + groesse])) is not None:
            return befund
    return None


def test_dreimal_derselbe_block_ist_eine_schleife():
    befund = _stueckweise(_waechter(), BLOCK * 3 + "Ich prüfe")
    assert befund is not None and befund.anzahl == 3 and befund.kanal == "denken"
    assert "Schleife" in befund.satz() and "Radius" in befund.satz()


def test_zweimal_ist_noch_keine_schleife():
    assert _stueckweise(_waechter(), BLOCK * 2 + "Jetzt geht es mit dem nächsten Kapitel weiter, ganz ohne Wiederholung. ") is None


def test_wiederholungen_ausserhalb_des_fensters_zaehlen_nicht():
    uhr = Uhr()
    w = _waechter(uhr)
    for _ in range(4):
        assert _stueckweise(w, BLOCK) is None
        uhr.t += 400                  # Abstand größer als das halbe Fenster: nie drei im Fenster von 600 s
    uhr2 = Uhr()
    w2 = _waechter(uhr2)
    for i in range(3):
        befund = _stueckweise(w2, BLOCK)
        uhr2.t += 100
    assert befund is not None


def test_verteilte_wiederholungen_sind_keine_schleife():
    zwischen = "".join(f"Zwischendurch rechne ich Aufgabe Nummer {i} ganz in Ruhe aus. " for i in range(25))
    assert _stueckweise(_waechter(), (BLOCK + zwischen) * 3) is None
    assert _stueckweise(_waechter(), BLOCK + zwischen[:200] + ". " + BLOCK + BLOCK) is not None


def test_kurze_saetze_und_aufzaehlungen_zaehlen_nicht():
    assert _stueckweise(_waechter(), "- ja.\n- nein.\n}\n" * 20, kanal="antwort") is None


def test_code_entwuerfe_zaehlen_nicht():
    entwurf = ("const variable = isVariable;\nif (axis && variable) {\n  weight = Math.min(axis.max, Math.max(axis.min, weight));\n}\n"
               "zeilen.append(\"\\subsection*{\" + kz.titel + \"}\")\nfor klasse_nr in sorted(LEHRPLAN):\n")
    assert _stueckweise(_waechter(), entwurf * 5) is None


def test_kanaele_werden_getrennt_gezaehlt():
    w = _waechter()
    assert _stueckweise(w, BLOCK * 2, kanal="denken") is None
    assert _stueckweise(w, BLOCK, kanal="antwort") is None


async def test_strom_mit_schleife_bricht_nur_mit_eingeschaltetem_waechter_ab(tmp_path):
    async with aufbau(tmp_path) as (c, anw, lage, _):
        lage.texte = [BLOCK] * 40
        anfrage = {"model": "qwen/qwen3-next-80b", "stream": True, "messages": [{"role": "user", "content": "Kapitel schreiben"}]}

        # aus (Vorgabe): Wiederholung geht unverändert durch, etwa beim Übersetzen von Daten
        r = await anw.post("/chat/completions", json=anfrage)
        teile = _sse(r.text)
        assert "".join(t["choices"][0]["delta"].get("content", "") for t in teile if t.get("choices")) == BLOCK * 40
        await _warte_bis(lambda: _zustand(c, r.headers["x-leitstelle-auftrag"], "fertig"))

        # eingeschaltet: Abbruch beim dritten Block, die Anwendung bekommt einen Fehler mit Grund `schleife`
        app = next(a for a in (await c.get("/api/lage")).json()["anwendungen"] if a["name"] == "Codehilfe")
        assert app["schleifenwaechter"] is False
        aenderung = {k: app[k] for k in ("name", "prioritaet", "faehigkeiten", "zonen", "extern_erlaubt", "gleichzeitig", "docker_projekte")}
        r = await c.put(f"/api/anwendungen/{app['kennung']}", json={**aenderung, "schleifenwaechter": True})
        assert r.status_code == 200, r.text
        r = await anw.post("/chat/completions", json=anfrage)
        teile = _sse(r.text)
        text = "".join(t["choices"][0]["delta"].get("content", "") for t in teile if t.get("choices"))
        assert text.count("Radius") == 2                                   # der dritte Block geht nicht mehr hinaus
        assert teile[-1]["error"]["code"] == "schleife" and r.text.rstrip().endswith("data: [DONE]")
        auftrag = r.headers["x-leitstelle-auftrag"]
        await _warte_bis(lambda: _zustand(c, auftrag, "abgebrochen"))
        e = (await c.get(f"/api/auftraege/{auftrag}")).json()
        assert e["grund"] == "schleife" and "dreimal" not in e["begruendung"] and "3-mal" in e["begruendung"]
        await _warte_bis(lambda: _ruhig(lage))

        # beim Ändern ohne Angabe bleibt der Wächter, wie er war
        r = await c.put(f"/api/anwendungen/{app['kennung']}", json=aenderung)
        assert r.status_code == 200, r.text
        app = next(a for a in (await c.get("/api/lage")).json()["anwendungen"] if a["name"] == "Codehilfe")
        assert app["schleifenwaechter"] is True


async def _ruhig(lage) -> bool:
    return lage.gleichzeitig == 0
