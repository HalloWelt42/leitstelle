"""Jeder Zweig jeder Vorlage: Umleiten, Leerlauf räumen, Vorwärmen, Auf Alternative ausweichen, Extern, Umverteilen,
Verlagern, Doppel, Hintergrund bei Lage. Szenarien S07, S09 bis S27 aus docs/SZENARIEN.md."""

import pytest

from leitstelle.kern.regeln import VORLAGEN, Kante, Knoten, Regelgraph, pruefen
from leitstelle.kern.werte import Auftragszustand as Z, Automatik, Dienstzustand, Faehigkeit as F, Massnahmenart as A, Massnahmenzustand as MZ, Modellzustand, Zone

from conftest import abschluesse, ausgefuehrt, entlade, gesperrt, lade, welt_mit


# ── Umleiten ─────────────────────────────────────────────────────────────

def test_s07_umleiten_mit_dienststart(welt):
    """Der Fall aus dem Entwurf: Bildauftrag wartet am Mac Studio, MacBook hat Platz, Dienst dort ist aus."""
    welt.auftrag("zusage", F.TEXT, laufzeit_s=60)
    k = welt.auftrag("kiste", F.BILD_BESCHREIBEN, laufzeit_s=8)
    welt.laufen_bis_fertig(200)
    v = welt.verbund
    a = v.auftraege[k.kennung]
    assert a.zustand == Z.FERTIG and a.knoten == "mac-32" and a.umgeleitet == 1
    assert welt.wartezeit(k.kennung) < 25, "deutlich schneller als auf das Textmodell zu warten"
    m = ausgefuehrt(welt, A.UMLEITEN)
    assert len(m) == 1 and m[0].gewinn_s >= 2 * m[0].aufwand_s
    assert "Umgeleitet nach MacBook" in m[0].grund
    assert v.dienste["laeufer-32"].zustand == Dienstzustand.BEREIT
    assert "laeufer-32" in welt.messwerk.startzeiten and "glm-4.6v@mac-32" in welt.messwerk.ladezeiten
    assert any(art == "auftrag.laeuft" and app == "kiste" for _, app, art, _ in welt.signale)


def test_s09_umleiten_kein_platz_anderswo():
    w = welt_mit()
    w.verbund.knoten["mac-32"].budget_fest_gb = 4.0
    w.auftrag("zusage", F.TEXT, laufzeit_s=60)
    k = w.auftrag("kiste", F.BILD_BESCHREIBEN, laufzeit_s=8)
    w.laufen(60)
    assert not ausgefuehrt(w, A.UMLEITEN)
    assert "weiter warten" in abschluesse(w, "umleiten")
    assert w.verbund.auftraege[k.kennung].zustand == Z.WARTET_SPEICHER


def test_s10_umleiten_zone_nicht_erlaubt():
    w = welt_mit()
    w.verbund.knoten["mac-32"].zone = Zone.FERN      # Kiste darf nur Heimnetz
    w.auftrag("zusage", F.TEXT, laufzeit_s=60)
    w.auftrag("kiste", F.BILD_BESCHREIBEN, laufzeit_s=8)
    w.laufen(60)
    assert not ausgefuehrt(w, A.UMLEITEN)
    assert "weiter warten" in abschluesse(w, "umleiten")


def test_s11_umleiten_dienst_nicht_installiert():
    w = welt_mit()
    w.verbund.dienste["laeufer-32"].installiert = False
    w.auftrag("zusage", F.TEXT, laufzeit_s=60)
    w.auftrag("kiste", F.BILD_BESCHREIBEN, laufzeit_s=8)
    w.laufen(60)
    assert not ausgefuehrt(w, A.UMLEITEN)
    assert "weiter warten" in abschluesse(w, "umleiten")


def test_s12_umleiten_gewinn_zu_klein():
    """Laden auf dem MacBook ist gemessen langsam (60 s), das Textmodell wird bald frei: warten lohnt mehr.
    Danach räumt die Leerlauf-Regel nach der Bedarfsfrist den Platz am Mac Studio."""
    w = welt_mit()
    w.messwerk.merke_laufzeit("zusage", "text", 12.0)
    w.messwerk.merke_ladezeit("glm-4.6v", "mac-32", 60.0)
    w.auftrag("zusage", F.TEXT, laufzeit_s=12)
    w.laufen(6)
    k = w.auftrag("kiste", F.BILD_BESCHREIBEN, laufzeit_s=8)
    w.laufen(30)
    assert not ausgefuehrt(w, A.UMLEITEN)
    assert "warten lohnt mehr" in abschluesse(w, "umleiten")
    w.laufen_bis_fertig(300)
    assert ausgefuehrt(w, A.LEERLAUF_RAEUMEN), "nach der Bedarfsfrist weicht das ungenutzte Textmodell"
    assert w.verbund.auftraege[k.kennung].zustand == Z.FERTIG and w.verbund.auftraege[k.kennung].knoten == "mac-128"


def test_s12b_umleiten_dienst_laeuft_schon():
    w = welt_mit()
    w.verbund.dienste["laeufer-32"].zustand = Dienstzustand.BEREIT
    w.auftrag("zusage", F.TEXT, laufzeit_s=60)
    k = w.auftrag("kiste", F.BILD_BESCHREIBEN, laufzeit_s=8)
    w.laufen(40)
    # Läuft der Dienst schon, nimmt bereits der Zuteiler das MacBook (Laden ohne Entladen); kein Dienststart nötig
    assert w.verbund.auftraege[k.kennung].knoten == "mac-32"
    assert not w.startvorgaenge and w.verbund.dienste["laeufer-32"].zustand == Dienstzustand.BEREIT
    assert all("dienst_starten" not in " ".join(m.schritte) for m in ausgefuehrt(w))


# ── Leerlauf räumen ──────────────────────────────────────────────────────

def test_s16_leerlauf_raeumen_bei_bedarf():
    w = welt_mit()
    w.verbund.knoten["mac-32"].budget_fest_gb = 4.0           # kein Ausweichen
    w.verbund.modelle["qwen80@128"].letzte_nutzung_s = -10000  # lange ungenutzt
    k = w.auftrag("kiste", F.BILD_BESCHREIBEN, laufzeit_s=5)
    w.laufen_bis_fertig(120)
    m = ausgefuehrt(w, A.LEERLAUF_RAEUMEN)
    assert len(m) == 1 and m[0].richtung == "entladen" and "Leerlauf geräumt" in m[0].grund
    v = w.verbund
    assert v.modelle["qwen80@128"].zustand == Modellzustand.FREI
    assert v.auftraege[k.kennung].zustand == Z.FERTIG and v.auftraege[k.kennung].knoten == "mac-128"


def test_s16b_leerlauf_raeumen_lohnt_nicht_wenn_platz_gleich_frei_wird():
    """Das rechnende Textmodell ist in wenigen Sekunden fertig; Räumen (Entladen und Laden) dauert länger:
    warten lohnt mehr. Sobald es fertig ist, räumt die Regel die ungenutzte Gemma-Kopie und der Auftrag läuft."""
    w = welt_mit()
    v = w.verbund
    v.knoten["mac-32"].budget_fest_gb = 4.0            # kein Ausweichen
    v.knoten["mac-128"].speicher_gb = 150.0            # Budget 118, 11 GB frei: GLM (11,8) passt erst, wenn Gemma (16,2) weicht
    v.knoten["mac-128"].grafik_grenze_gemessen_gb = 150.0   # die Grafikgrenze bindet hier nicht
    lade(w, "gemma@128")
    w.messwerk.merke_laufzeit("zusage", "text", 20.0)
    w.auftrag("zusage", F.TEXT, laufzeit_s=20)
    w.laufen(1)
    k = w.auftrag("kiste", F.BILD_BESCHREIBEN, laufzeit_s=5, festes_modell="glm-4.6v")
    w.laufen(14)
    assert "warten lohnt mehr" in abschluesse(w, "leerlauf_raeumen")
    assert not ausgefuehrt(w, A.LEERLAUF_RAEUMEN)
    w.laufen_bis_fertig(200)
    assert ausgefuehrt(w, A.LEERLAUF_RAEUMEN) and v.modelle["gemma@128"].zustand == Modellzustand.FREI
    assert v.modelle["qwen80@128"].zustand == Modellzustand.GELADEN, "das eben genutzte Textmodell bleibt (Bedarfsfrist)"
    assert v.auftraege[k.kennung].zustand == Z.FERTIG and v.auftraege[k.kennung].knoten == "mac-128"


def test_s17_leerlauf_nicht_bei_geschuetztem():
    w = welt_mit()
    w.verbund.knoten["mac-32"].budget_fest_gb = 4.0
    w.verbund.modelle["qwen80@128"].letzte_nutzung_s = -10000
    w.verbund.modelle["qwen80@128"].schutz_vorgabe = True      # der Dienst schützt es (LS-14: nur noch der Dienst schützt)
    w.auftrag("kiste", F.BILD_BESCHREIBEN, laufzeit_s=5)
    w.laufen(60)
    assert not ausgefuehrt(w, A.LEERLAUF_RAEUMEN)
    assert "kein Leerlauf, der weichen darf" in abschluesse(w, "leerlauf_raeumen")
    assert w.verbund.modelle["qwen80@128"].zustand != Modellzustand.FREI


def test_s18_frisch_geladen_weicht_ohne_verweildauer():
    """LS-14: keine Mindestverweildauer mehr; ein frisch geladenes, lange nicht genutztes Modell weicht für Wartende."""
    w = welt_mit()
    w.verbund.knoten["mac-32"].budget_fest_gb = 4.0
    w.verbund.modelle["qwen80@128"].letzte_nutzung_s = -10000
    w.verbund.modelle["qwen80@128"].geladen_seit_s = -30       # frisch geladen
    w.auftrag("kiste", F.BILD_BESCHREIBEN, laufzeit_s=5)
    w.laufen(60)
    assert ausgefuehrt(w, A.LEERLAUF_RAEUMEN)


def test_s19_leerlauf_nicht_bei_kuerzlicher_nutzung():
    w = welt_mit()
    w.verbund.knoten["mac-32"].budget_fest_gb = 4.0
    w.verbund.modelle["qwen80@128"].letzte_nutzung_s = -10     # gerade benutzt
    w.auftrag("kiste", F.BILD_BESCHREIBEN, laufzeit_s=5)
    w.laufen(30)
    assert not ausgefuehrt(w, A.LEERLAUF_RAEUMEN)
    assert w.verbund.modelle["qwen80@128"].zustand == Modellzustand.GELADEN, "innerhalb der Bedarfsfrist wird nichts entladen"


# ── Vorwärmen ────────────────────────────────────────────────────────────

def test_s20_vorwaermen_bei_angehaltenem_hintergrund():
    w = welt_mit()
    entlade(w, "qwen80@128")
    w.verbund.hintergrund_erlaubt = False                       # Schalter am Hauptregler
    # Hintergrund-Lage-Regel würde den Hintergrund bei ruhiger Lage wieder einschalten: abschalten
    w.verbund.regelwerk.szenarien_an[A.HINTERGRUND_LAGE] = False
    t = w.auftrag("tubevault", F.TEXT, laufzeit_s=5)
    w.laufen(10)
    v = w.verbund
    assert v.auftraege[t.kennung].zustand == Z.EINGEREIHT
    assert ausgefuehrt(w, A.VORWAERMEN), "Modell wird geladen, obwohl der Auftrag noch wartet"
    w.laufen(40)
    assert v.modelle["qwen80@128"].zustand == Modellzustand.GELADEN
    w.verbund.hintergrund_erlaubt = True
    w.laufen(6)
    assert v.auftraege[t.kennung].zustand == Z.LAEUFT, "startet sofort, nichts mehr zu laden"


def test_s21_vorwaermen_ohne_platz():
    w = welt_mit()
    w.verbund.hintergrund_erlaubt = False                       # Schalter am Hauptregler
    w.verbund.regelwerk.szenarien_an[A.HINTERGRUND_LAGE] = False
    w.verbund.knoten["mac-32"].budget_fest_gb = 4.0
    w.auftrag("bildschmiede", F.BILD_BESCHREIBEN, laufzeit_s=5)   # Gemma, nirgends geladen, Mac Studio voll
    w.laufen(20)
    assert not ausgefuehrt(w, A.VORWAERMEN)
    assert "kein Platz ohne Entladen" in abschluesse(w, "vorwaermen")


# ── Auf Alternative ausweichen ───────────────────────────────────────────

def test_s22_ausweichen_auf_geladene_alternative_der_app():
    """Zusage nennt das 80B, dahinter das kleine Modell. Der Zuteiler hält ihre Reihenfolge streng (das kleine ist
    geladen, wird aber nicht genommen, solange das 80B geht); wartet der Auftrag, weicht die Regel auf das kleine aus."""
    w = welt_mit()
    lade(w, "klein@128")
    w.auftrag("zusage", F.TEXT, laufzeit_s=90)
    w.laufen(6)
    z = w.auftrag("zusage", F.TEXT, laufzeit_s=5)
    assert (z.festes_modell, z.alternativen) == ("qwen-next-80b", ["qwen-4b"])
    w.laufen(4)                                                 # nächster Takt, noch keine 5 s gewartet
    v = w.verbund
    assert v.auftraege[z.kennung].zustand == Z.EINGEREIHT and v.auftraege[z.kennung].wartet_auf_familie == "qwen-next-80b"
    w.laufen(20)
    assert ausgefuehrt(w, A.ALTERNATIVE_AUSWEICHEN)
    assert v.auftraege[z.kennung].modell == "klein@128"


def test_s23_kein_ausweichen_ohne_alternative_der_app():
    w = welt_mit()
    lade(w, "klein@128")
    w.auftrag("zusage", F.TEXT, laufzeit_s=90)
    w.laufen(6)
    z = w.auftrag("zusage", F.TEXT, laufzeit_s=5, festes_modell="qwen-next-80b")
    w.laufen(20)
    assert not ausgefuehrt(w, A.ALTERNATIVE_AUSWEICHEN)
    assert "keine geladene Alternative" in abschluesse(w, "kette_ausweichen")
    assert w.verbund.auftraege[z.kennung].zustand == Z.EINGEREIHT


# ── Extern ausweichen ────────────────────────────────────────────────────

def test_s24_extern_ausweichen_ueber_schwelle():
    w = welt_mit(extern_schwelle_s=30)
    w.messwerk.merke_laufzeit("zusage", "text", 300.0)
    w.auftrag("zusage", F.TEXT, laufzeit_s=300)
    w.laufen(6)
    ohne = w.auftrag("fundus", F.TEXT, laufzeit_s=5, festes_modell="qwen-next-80b", alternativen=[])  # ohne ausdrückliche externe Modellwahl
    f = w.auftrag("fundus", F.TEXT, laufzeit_s=5, extern=["qwen-35b-extern"])
    w.laufen(20)
    v = w.verbund
    assert not v.auftraege[ohne.kennung].extern
    assert ausgefuehrt(w, A.EXTERN_AUSWEICHEN)
    assert v.auftraege[f.kennung].extern and v.auftraege[f.kennung].dienst == "extern-anbieter"
    w.laufen_bis_fertig(60)
    assert v.auftraege[f.kennung].zustand == Z.FERTIG


def test_s25_extern_nicht_erlaubt_und_unter_schwelle():
    w = welt_mit(extern_schwelle_s=30)
    w.messwerk.merke_laufzeit("zusage", "text", 300.0)
    w.auftrag("zusage", F.TEXT, laufzeit_s=300)
    w.laufen(6)
    k = w.auftrag("kiste", F.TEXT, laufzeit_s=5)          # darf nicht extern
    w.laufen(20)
    assert "Anwendung darf nicht extern" in abschluesse(w, "extern_ausweichen")
    assert not w.verbund.auftraege[k.kennung].extern
    # unter der Schwelle: Fundus wartet nur kurz
    w2 = welt_mit(extern_schwelle_s=120)
    w2.messwerk.merke_laufzeit("zusage", "text", 20.0)
    w2.auftrag("zusage", F.TEXT, laufzeit_s=20)
    w2.laufen(6)
    w2.auftrag("fundus", F.TEXT, laufzeit_s=5, extern=["qwen-35b-extern"])
    w2.laufen(10)
    assert "Wartezeit unter der Schwelle" in abschluesse(w2, "extern_ausweichen")
    assert not ausgefuehrt(w2, A.EXTERN_AUSWEICHEN)


def test_s25b_extern_kein_dienst():
    """Fundus darf extern und wartet lange, aber der externe Anbieter ist nicht erreichbar: der Zweig endet ohne Maßnahme."""
    w = welt_mit(extern_schwelle_s=30)
    w.verbund.dienste["extern-anbieter"].zustand = Dienstzustand.NICHT_ERREICHBAR
    w.messwerk.merke_laufzeit("zusage", "text", 300.0)
    w.auftrag("zusage", F.TEXT, laufzeit_s=300)
    w.laufen(6)
    f = w.auftrag("fundus", F.TEXT, laufzeit_s=5, extern=["qwen-35b-extern"])
    w.laufen(20)
    assert "kein externer Dienst" in abschluesse(w, "extern_ausweichen")
    assert not ausgefuehrt(w, A.EXTERN_AUSWEICHEN)
    assert w.verbund.auftraege[f.kennung].zustand == Z.EINGEREIHT and not w.verbund.auftraege[f.kennung].extern


# ── Umverteilen bei Ausfall ──────────────────────────────────────────────

def test_s26_umverteilen_bei_knotenausfall():
    w = welt_mit()
    w.auftrag("zusage", F.TEXT, laufzeit_s=60)
    k = w.auftrag("kiste", F.BILD_BESCHREIBEN, laufzeit_s=60)   # wird auf das MacBook umgeleitet
    w.laufen(30)
    v = w.verbund
    assert v.auftraege[k.kennung].zustand == Z.LAEUFT and v.auftraege[k.kennung].knoten == "mac-32"
    v.knoten["mac-32"].erreichbar = False
    w.laufen(10)
    assert ausgefuehrt(w, A.UMVERTEILEN)
    a = v.auftraege[k.kennung]
    assert a.zustand == Z.ABGEBROCHEN and a.teilergebnis
    assert any(art == "auftrag.abgebrochen" and n.get("teilergebnis") for _, _, art, n in w.signale)


# ── Verlagern im Zeitfenster ─────────────────────────────────────────────

def test_s27_verlagern_zeitfenster():
    w = welt_mit()
    w.verbund.stunde = 23
    w.laufen(6)
    assert w.verbund.hintergrund_knoten_bevorzugt == "mac-32"
    assert ausgefuehrt(w, A.VERLAGERN)
    w.verbund.stunde = 9
    w.laufen(6)
    assert w.verbund.hintergrund_knoten_bevorzugt is None



def test_s27b_ueberschneidende_fenster_zweier_rechner():
    """Zwei Rechner mit überschneidenden Fenstern: der Vorzug bleibt beim ersten, solange dessen Fenster gilt, statt im
    Takt hin und her zu springen (Prüfung auf einen zweiten Mac, 18.10.2026)."""
    w = welt_mit()
    w.verbund.knoten["mac-128"].hintergrund_fenster = (22, 6)
    w.verbund.stunde = 23
    w.laufen(60)
    assert len(ausgefuehrt(w, A.VERLAGERN)) == 1
    assert not gesperrt(w), "kein Flattern, das den Schleifenschutz auslöst"


# ── Doppel auflösen ──────────────────────────────────────────────────────

def test_s29_doppel_aufloesen_bei_bedarf():
    """Gemma liegt auf beiden Macs; auf dem MacBook wartet GLM auf Platz, Gemma dort ist ungenutzt: die Kopie weicht."""
    w = welt_mit()
    v = w.verbund
    v.dienste["laeufer-32"].zustand = Dienstzustand.BEREIT
    lade(w, "gemma@128")
    lade(w, "gemma@32")                               # MacBook: 16,2 + 1,5 belegt, Budget 24, frei 6,3
    v.knoten["mac-128"].budget_fest_gb = 4.0           # Mac Studio kann GLM nicht aufnehmen
    v.regelwerk.szenarien_an[A.LEERLAUF_RAEUMEN] = False   # sonst räumt die Leerlauf-Regel zuerst
    k = w.auftrag("kiste", F.BILD_BESCHREIBEN, laufzeit_s=5, festes_modell="glm-4.6v")
    w.laufen(20)
    m = ausgefuehrt(w, A.DOPPEL_AUFLOESEN)
    assert m and m[0].richtung == "entladen"
    assert v.modelle["gemma@32"].zustand == Modellzustand.FREI
    assert v.modelle["gemma@128"].zustand == Modellzustand.GELADEN, "die andere Kopie bleibt"
    w.laufen_bis_fertig(120)
    assert v.auftraege[k.kennung].zustand == Z.FERTIG and v.auftraege[k.kennung].knoten == "mac-32"


def test_s30_doppel_ohne_bedarf_bleibt():
    w = welt_mit()
    w.verbund.dienste["laeufer-32"].zustand = Dienstzustand.BEREIT
    lade(w, "gemma@128")
    lade(w, "gemma@32")
    w.laufen(20)
    assert not ausgefuehrt(w, A.DOPPEL_AUFLOESEN)
    assert "kein Bedarf, Kopie bleibt" in abschluesse(w, "doppel_aufloesen")
    # Schützt der Dienst beide Kopien, wird nie aufgelöst (die Größe schützt nicht mehr, LS-14)
    lade(w, "glm@128")
    lade(w, "glm@32")
    w.verbund.modelle["glm@128"].schutz_vorgabe = w.verbund.modelle["glm@32"].schutz_vorgabe = True
    w.laufen(10)
    assert "beide Kopien in Gebrauch oder geschützt" in abschluesse(w, "doppel_aufloesen")


# ── Hintergrund bei Lage ─────────────────────────────────────────────────

def test_s31_hintergrund_bei_angespannter_lage_angehalten_und_fortgesetzt():
    w = welt_mit()
    w.verbund.knoten["mac-32"].budget_fest_gb = 4.0
    w.verbund.regelwerk.szenarien_an[A.LEERLAUF_RAEUMEN] = False
    t = w.auftrag("tubevault", F.HOEREN, laufzeit_s=100)      # läuft auf txt2voice
    w.laufen(6)
    assert w.verbund.auftraege[t.kennung].zustand == Z.LAEUFT
    k = w.auftrag("kiste", F.BILD_BESCHREIBEN, laufzeit_s=5)   # wartet auf Speicher -> Lage angespannt
    w.laufen(6)
    assert w.verbund.knoten["mac-128"].hintergrund_lage_grund == "ein Auftrag wartet auf Speicher auf Mac Studio"
    assert not w.verbund.knoten["mac-32"].hintergrund_lage_grund, "der andere Rechner bleibt unberührt"
    assert w.verbund.auftraege[t.kennung].zustand == Z.PAUSIERT
    w.verbund.auftraege[k.kennung].zustand = Z.ABGEBROCHEN    # Lage wieder ruhig
    w.laufen(10)
    assert not w.verbund.knoten["mac-128"].hintergrund_lage_grund
    assert w.verbund.auftraege[t.kennung].zustand in (Z.ZUGETEILT, Z.LAEUFT)


def test_s31c_wartender_hintergrund_haelt_sich_nicht_selbst_an():
    """HELF-522: Wartet nur ein Hintergrundauftrag auf Speicher, hält die Regel den Hintergrund nicht an. Sonst bremste er sich
    selbst, die Regel flatterte im Takt zwischen Anhalten und Fortsetzen, verbrauchte die Höchstzahl der Maßnahmen und sperrte
    das Räumen, das ihm Platz schafft: der Auftrag hing, bis die Fairness-Frist ihn auf Normal hob (im Betrieb: LearningByTooling,
    20.12.2026)."""
    w = welt_mit()
    w.verbund.knoten["mac-32"].budget_fest_gb = 4.0
    z = w.auftrag("zusage", F.TEXT, laufzeit_s=60)              # hält das 80B im Speicher
    w.laufen(6)
    b = w.auftrag("bildschmiede", F.BILD_BESCHREIBEN, laufzeit_s=5)   # Hintergrund, wartet auf Speicher
    w.laufen(10)
    assert w.verbund.auftraege[b.kennung].zustand == Z.WARTET_SPEICHER
    assert not w.verbund.knoten["mac-128"].hintergrund_lage_grund, "nur Hintergrund wartet: nichts anzuhalten"
    w.laufen(200)
    assert w.verbund.auftraege[z.kennung].zustand == Z.FERTIG
    assert w.verbund.auftraege[b.kennung].zustand == Z.FERTIG, "nach dem Leerlauf des 80B geräumt und gerechnet"
    assert ausgefuehrt(w, A.LEERLAUF_RAEUMEN)
    assert not [m for m in gesperrt(w) if m.regel == "hintergrund_lage"], "kein Flattern bis zur Höchstzahl"


def test_s31d_angehaltener_hintergrund_haelt_kein_modell_fuer_wartenden_vordergrund():
    """Betrieb 22.12.2026: Brieftaube (Vordergrund) wartete über eine Stunde auf Speicher. Qwen3 Next 80B durfte weichen, blieb
    aber, weil "ein Auftrag wartet darauf": LearningByTooling, als Hintergrund angehalten, gerade weil Brieftaube wartete. Wer
    gerade gar nicht zugeteilt werden darf, hält sein Modell nicht gegen den Bedarf anderer. Der Vordergrund kommt zuerst, der
    Hintergrund danach, ohne Flattern."""
    w = welt_mit()
    v = w.verbund
    v.knoten["mac-32"].budget_fest_gb = 4.0
    v.modelle["qwen80@128"].letzte_nutzung_s = v.zeit_s          # eben gebraucht: weicht erst nach der Bedarfsfrist
    c = w.auftrag("codehilfe", F.TEXT, laufzeit_s=20, festes_modell="qwen-coder-next", alternativen=[])
    w.laufen(6)
    assert c.zustand == Z.WARTET_SPEICHER
    assert v.knoten["mac-128"].hintergrund_lage_grund
    t = w.auftrag("tubevault", F.TEXT, laufzeit_s=20)              # Hintergrund, will das 80B
    w.laufen(5)
    assert t.zustand == Z.EINGEREIHT and t.begruendung.startswith("Hintergrund auf Mac Studio angehalten")
    assert t.zuteilung_gesperrt and not v.zuteilbare_wartende_auf_familie("qwen-next-80b"), "angehalten: hält das 80B nicht gegen Bedarf"
    assert v.wartende_auf_familie("qwen-next-80b"), "gegen Leerlauf hält er es weiter (S64)"
    w.laufen(150)
    assert c.zustand == Z.FERTIG, "nach der Bedarfsfrist weicht das 80B für den Vordergrund"
    assert t.start_s is None or t.start_s >= c.ende_s, "der Hintergrund kommt erst danach"
    w.laufen_bis_fertig(400)
    assert t.zustand == Z.FERTIG
    wechsel = w.wechsel_je_familie_knoten()
    assert all(n <= 2 for n in wechsel.values()), f"kein Flattern: {wechsel}"
    assert not w.abgewiesen


def test_s99_enge_auf_einem_mac_bremst_den_anderen_nie():
    """Nutzer 07.11.2026: "Wenn zwei Rechner rechnen, sollte es nie die Entscheidung geben, den anderen zu unterbrechen;
    Auslastung zählt pro Rechner." Auf dem Mac Studio wartet ein Bild auf Speicher (Hintergrund dort angehalten); ein
    Hintergrundauftrag für das MacBook rechnet trotzdem sofort."""
    w = welt_mit()
    w.verbund.knoten["mac-32"].budget_fest_gb = 4.0
    w.verbund.regelwerk.szenarien_an[A.LEERLAUF_RAEUMEN] = False
    w.auftrag("tubevault", F.HOEREN, laufzeit_s=100)
    w.laufen(6)
    w.auftrag("kiste", F.BILD_BESCHREIBEN, laufzeit_s=5)
    w.laufen(6)
    assert w.verbund.knoten["mac-128"].hintergrund_lage_grund
    klein = w.auftrag("tubevault", F.HOEREN, laufzeit_s=5, festes_modell="whisper-mittel")
    w.laufen(10)
    x = w.verbund.auftraege[klein.kennung]
    assert x.knoten == "mac-32" and x.zustand == Z.FERTIG


# ── Automatik, Graphprüfung ──────────────────────────────────────────────

def test_s32_automatik_vorschlagen_plant_nur():
    w = welt_mit(automatik=Automatik.VORSCHLAGEN)
    w.auftrag("zusage", F.TEXT, laufzeit_s=60)
    k = w.auftrag("kiste", F.BILD_BESCHREIBEN, laufzeit_s=8)
    w.laufen(30)
    geplant = [m for m in w.verbund.massnahmen if m.zustand == MZ.GEPLANT and m.art == A.UMLEITEN]
    assert geplant and not ausgefuehrt(w)
    assert w.verbund.auftraege[k.kennung].zustand == Z.WARTET_SPEICHER


def test_s33_automatik_aus_wertet_nicht_aus():
    w = welt_mit(automatik=Automatik.AUS)
    w.auftrag("zusage", F.TEXT, laufzeit_s=60)
    w.auftrag("kiste", F.BILD_BESCHREIBEN, laufzeit_s=8)
    w.laufen(30)
    assert not w.verbund.massnahmen


def test_s41_graphpruefung_findet_fehler():
    for g in VORLAGEN:
        assert pruefen(g) == []
    g = Regelgraph(kennung="x", name="x", art=A.UMLEITEN, knoten=[
        Knoten(id="a", art="ausloeser", baustein="auftrag_wartet"),
        Knoten(id="p", art="pruefung", baustein="immer"),
        Knoten(id="k", art="aktion", baustein="melden"),
    ], kanten=[Kante(von="a", nach="p"), Kante(von="p", nach="k", port="ja"), Kante(von="k", nach="p")])
    fehler = pruefen(g)
    assert any("Zyklus" in f for f in fehler)
    assert any("ja und nein" in f for f in fehler)
    g2 = Regelgraph(kennung="y", name="y", art=A.UMLEITEN, knoten=[Knoten(id="a", art="ausloeser", baustein="gibt_es_nicht"), Knoten(id="e", art="ende")],
                    kanten=[Kante(von="a", nach="e")])
    assert any("unbekannter Baustein" in f for f in pruefen(g2))
    with pytest.raises(ValueError):
        from leitstelle.kern.regeln import auswerten
        from leitstelle.kern.messungen import Messwerk
        auswerten(g, welt_mit().verbund, Messwerk())



# ── Weitere Instanz (ZUSAMMENSPIEL Z3) ───────────────────────────────────

def test_weitere_instanz_bei_andrang():
    """Ein kleiner Dienst erlaubt zwei Instanzen und ist belegt; ein zweiter Auftrag wartet länger als die Schwelle:
    die Leitstelle startet die zweite Instanz, der Auftrag läuft dort. Mehr als die Höchstzahl gibt es nie."""
    w = welt_mit()
    v = w.verbund
    grund = v.modelle["whisperm@32"]
    grund.instanzen_hoechstens, grund.plaetze = 2, 1
    v.dienste["hoerer-32"].plaetze = 1
    w.messwerk.merke_laufzeit("rufzeichen", "hoeren", 300.0)
    erster = w.auftrag("rufzeichen", F.HOEREN, laufzeit_s=300, festes_modell="whisper-mittel")
    w.laufen(3)
    zweiter = w.auftrag("rufzeichen", F.HOEREN, laufzeit_s=10, festes_modell="whisper-mittel")
    dritter = w.auftrag("rufzeichen", F.HOEREN, laufzeit_s=10, festes_modell="whisper-mittel")
    w.laufen(60)
    assert ausgefuehrt(w, A.WEITERE_INSTANZ), abschluesse(w, "weitere_instanz")
    instanzen = v.instanzen("whisper-mittel", "mac-32")
    assert len(instanzen) == 2 and sum(m.zusatz for m in instanzen) == 1
    zusatz = next(m for m in instanzen if m.zusatz)
    w.laufen_bis_fertig(900)
    assert v.auftraege[zweiter.kennung].modell == zusatz.kennung or v.auftraege[dritter.kennung].modell == zusatz.kennung
    assert "alle 2 Instanzen laufen" in abschluesse(w, "weitere_instanz") or len(ausgefuehrt(w, A.WEITERE_INSTANZ)) == 1
    assert v.auftraege[erster.kennung].zustand == Z.FERTIG


def test_weitere_instanz_weicht_zuerst():
    """Bei Speichermangel weicht eine weitere Instanz vor allen anderen Modellen, auch vor größeren."""
    from leitstelle.kern.messungen import Messwerk
    from leitstelle.kern.speicherplaner import planen
    w = welt_mit()
    v = w.verbund
    grund = v.modelle["qwen80@128"]
    zusatz = grund.model_copy(update={"kennung": "kleiner.2@laeufer-128", "familie": "klein", "gb": 2.0, "zusatz": True,
                                      "parameter_mrd": 20})
    v.modelle[zusatz.kennung] = zusatz
    plan = planen(v, "mac-128", 11.8, Messwerk(), familie="glm-4.6v")
    assert plan.entladen[0] == zusatz.kennung


# ── Einbettung verstärken und zurückbauen (ZUSAMMENSPIEL Z5) ─────────────

def _einbettung_vorbereiten(hoechstens: int = 4):
    w = welt_mit()
    v = w.verbund
    v.modelle["bge@128"].instanzen_hoechstens = hoechstens
    v.anwendungen["fundus"].gleichzeitig = 8
    w.messwerk.merke_laufzeit("fundus", "einbettung", 30.0)
    return w, v


def test_einbettung_verstaerken_bei_andrang_und_zurueck_bei_ruhe():
    """Fünf Stapel warten auf die eine Instanz: die Leitstelle lädt in einer Maßnahme so viele weitere, wie warten, bis zur
    Höchstzahl; die Stapel verteilen sich. Nach der Ruhezeit baut sie die weiteren Instanzen zurück, die Grundinstanz bleibt."""
    w, v = _einbettung_vorbereiten(hoechstens=4)
    v.dienste["laeufer-128"].einbettung_spielraum_gb = 1.0     # 5,2 GB frei: drei weitere zu 1,1 GB passen
    auftraege = [w.auftrag("fundus", F.EINBETTUNG, laufzeit_s=30) for _ in range(5)]
    w.laufen(25)
    verstaerkt = ausgefuehrt(w, A.EINBETTUNG_VERSTAERKEN)
    assert len(verstaerkt) == 1, abschluesse(w, "einbettung_verstaerken")
    assert "3 weitere, dann 4 von höchstens 4" in verstaerkt[0].grund
    instanzen = v.instanzen("bge-m3", "mac-128")
    assert len(instanzen) == 4 and sum(m.zusatz for m in instanzen) == 3
    w.laufen_bis_fertig(600)
    assert all(v.auftraege[a.kennung].zustand == Z.FERTIG for a in auftraege)
    assert len({v.auftraege[a.kennung].modell for a in auftraege}) >= 3, "die Stapel liefen auf mehreren Instanzen"
    assert v.modelle["qwen80@128"].zustand == Modellzustand.GELADEN
    w.laufen(v.regelwerk.einbettung_ruhe_s + 30)
    assert ausgefuehrt(w, A.EINBETTUNG_ZURUECKBAUEN)
    im_speicher = [m for m in v.instanzen("bge-m3", "mac-128") if m.im_speicher]
    assert [m.kennung for m in im_speicher] == ["bge@128"]


def test_einbettung_verstaerken_entlaedt_ungenutzte_aber_nie_gespraechsmodell():
    """Zu wenig Platz: ein ungenutztes Bildmodell weicht, das Gesprächsmodell einer Anwendung nie."""
    w, v = _einbettung_vorbereiten(hoechstens=3)
    v.knoten["mac-128"].budget_fest_gb = 104.0          # frei: 104 - 84,7 - 1,1 - 16,2 = 2,0 GB
    gemma = v.modelle["gemma@128"]
    gemma.zustand, gemma.geladen_seit_s, gemma.letzte_nutzung_s = Modellzustand.GELADEN, -100000.0, -100000.0
    for _ in range(3):
        w.auftrag("fundus", F.EINBETTUNG, laufzeit_s=30)
    w.laufen(25)
    verstaerkt = ausgefuehrt(w, A.EINBETTUNG_VERSTAERKEN)
    assert len(verstaerkt) == 1 and "Gemma" in verstaerkt[0].grund
    assert gemma.zustand == Modellzustand.FREI and v.modelle["qwen80@128"].zustand == Modellzustand.GELADEN
    assert sum(m.zusatz and m.im_speicher for m in v.instanzen("bge-m3", "mac-128")) == 2


def test_einbettung_verstaerken_schont_kuerzlich_genutzte():
    """Ein Modell, das in der Schonfrist genutzt wurde, weicht nicht; ohne Platz bleibt es bei einer Instanz."""
    w, v = _einbettung_vorbereiten(hoechstens=3)
    v.knoten["mac-128"].budget_fest_gb = 104.0
    gemma = v.modelle["gemma@128"]
    gemma.zustand, gemma.geladen_seit_s, gemma.letzte_nutzung_s = Modellzustand.GELADEN, -100000.0, 0.0
    for _ in range(3):
        w.auftrag("fundus", F.EINBETTUNG, laufzeit_s=30)
    w.laufen(25)
    assert not ausgefuehrt(w, A.EINBETTUNG_VERSTAERKEN)
    assert "keine weitere Instanz möglich" in abschluesse(w, "einbettung_verstaerken")
    assert gemma.zustand == Modellzustand.GELADEN and v.modelle["qwen80@128"].zustand == Modellzustand.GELADEN


def test_einbettung_ohne_freigabe_bleibt_eine_instanz():
    """Höchstzahl 1 (Vorgabe eines Dienstes): nie eine weitere Instanz."""
    w, v = _einbettung_vorbereiten(hoechstens=1)
    for _ in range(4):
        w.auftrag("fundus", F.EINBETTUNG, laufzeit_s=30)
    w.laufen(60)
    assert not ausgefuehrt(w, A.EINBETTUNG_VERSTAERKEN)
    assert len(v.instanzen("bge-m3", "mac-128")) == 1


def test_einbettung_spielraum_begrenzt_die_zahl():
    """Mit dem Spielraum der Vorgabe (4 GB) passt bei 5,2 GB frei nur eine weitere Instanz, auch wenn mehr warten."""
    w, v = _einbettung_vorbereiten(hoechstens=8)
    for gebraucht in ("whisper@128", "xtts@128"):          # in der Schonfrist genutzt: weichen nicht für Einbettung
        v.modelle[gebraucht].letzte_nutzung_s = v.zeit_s
    for _ in range(6):
        w.auftrag("fundus", F.EINBETTUNG, laufzeit_s=30)
    w.laufen(25)
    verstaerkt = ausgefuehrt(w, A.EINBETTUNG_VERSTAERKEN)
    assert len(verstaerkt) == 1 and "1 weitere, dann 2 von höchstens 8" in verstaerkt[0].grund


def test_einbettung_zurueckbauen_in_schritten_ist_kein_flattern():
    """Weitere Instanzen werden nach und nach frei; jeder Rückbau ist eine eigene Maßnahme. Das ist kein Flattern: die
    Familie bleibt geladen. Am Ende ist nur die Grundinstanz übrig (gesehen 24.10.2026: der zweite Rückbau wurde als
    Flattern für 30 Minuten gesperrt)."""
    w, v = _einbettung_vorbereiten(hoechstens=4)
    grund = v.modelle["bge@128"]
    for n, zuletzt in ((2, -400.0), (3, 100.0), (4, 200.0)):
        z = grund.model_copy(update={"kennung": f"bge-m3.{n}@laeufer-128", "name": f"bge-m3 ({n})", "zusatz": True,
                                     "geladen_seit_s": -1000.0, "letzte_nutzung_s": zuletzt})
        v.modelle[z.kennung] = z
    w.laufen(v.regelwerk.einbettung_ruhe_s + 260)
    assert len(ausgefuehrt(w, A.EINBETTUNG_ZURUECKBAUEN)) == 3
    assert not [m for m in gesperrt(w) if m.art == A.EINBETTUNG_ZURUECKBAUEN]
    assert [m.kennung for m in v.instanzen("bge-m3", "mac-128") if m.im_speicher] == ["bge@128"]
