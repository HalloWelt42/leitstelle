"""Entladen nach Leerlauf (Arbeitslogik 07.11.2026, LS-14): jedes Modell und jeder Dienst wird die Frist "Entladen nach"
(Vorgabe 60 s) nach dem letzten laufenden oder wartenden Auftrag entladen, auch kleine Modelle und die Einbettung; nur der
Schutz des Dienstes hält es. Szenarien S62 bis S67 aus docs/SZENARIEN.md."""

from leitstelle.kern.werte import Automatik, Faehigkeit as F, Massnahmenart as A, Massnahmenzustand as MZ, Modellzustand

from conftest import ausgefuehrt, welt_mit


def _genutzt(w, modell: str, vor_s: float = 0.0) -> None:
    """Modell geladen und vor `vor_s` zuletzt genutzt."""
    m = w.verbund.modelle[modell]
    m.zustand = Modellzustand.GELADEN
    m.geladen_seit_s = m.letzte_nutzung_s = w.verbund.zeit_s - vor_s


def test_s62_kleines_modell_und_einbettung_nach_der_frist_entladen():
    w = welt_mit(leerlauf_entladen=True)
    _genutzt(w, "bge@128")
    w.laufen(75)
    assert w.verbund.modelle["bge@128"].zustand == Modellzustand.FREI
    m = [x for x in ausgefuehrt(w, A.LEERLAUF_ENTLADEN) if x.modell == "bge-m3"]
    assert len(m) == 1 and "bge-m3 Einbettung auf Mac Studio entladen" in m[0].grund and "ohne Auftrag" in m[0].grund


def test_s63_vor_der_frist_bleibt_es():
    w = welt_mit(leerlauf_entladen=True)
    _genutzt(w, "bge@128")
    w.laufen(45)
    assert w.verbund.modelle["bge@128"].zustand == Modellzustand.GELADEN


def test_s64_wartender_auftrag_haelt_die_familie():
    """Ein Auftrag für bge-m3 wartet (Hintergrund am Hauptregler angehalten): das Modell bleibt, auch weit über die Frist."""
    from leitstelle.kern.werte import Auftragszustand as Z, Prioritaet as P
    w = welt_mit(leerlauf_entladen=True, ruhe_faehigkeiten=[])
    w.verbund.hintergrund_erlaubt = False
    _genutzt(w, "bge@128", vor_s=600)
    a = w.auftrag("fundus", F.EINBETTUNG, laufzeit_s=5, prioritaet=P.HINTERGRUND, festes_modell="bge-m3")
    w.laufen(90)
    assert w.verbund.auftraege[a.kennung].zustand == Z.EINGEREIHT
    assert w.verbund.modelle["bge@128"].zustand == Modellzustand.GELADEN


def test_s64b_frist_zaehlt_ab_dem_ende_des_letzten_auftrags():
    """Ein Auftrag rechnet 100 s auf bge-m3: solange bleibt es; entladen erst die Frist nach seinem Ende."""
    from leitstelle.kern.werte import Auftragszustand as Z
    w = welt_mit(leerlauf_entladen=True, ruhe_faehigkeiten=[])
    _genutzt(w, "bge@128")
    a = w.auftrag("fundus", F.EINBETTUNG, laufzeit_s=100, festes_modell="bge-m3")
    w.laufen(90)
    assert w.verbund.modelle["bge@128"].im_speicher
    w.laufen(50)
    assert w.verbund.auftraege[a.kennung].zustand == Z.FERTIG
    assert w.verbund.modelle["bge@128"].zustand == Modellzustand.GELADEN, "keine 60 s nach dem Ende"
    w.laufen(40)
    assert w.verbund.modelle["bge@128"].zustand == Modellzustand.FREI


def test_s65_schutz_des_dienstes_haelt_es():
    w = welt_mit(leerlauf_entladen=True)
    _genutzt(w, "bge@128", vor_s=600)
    w.verbund.modelle["bge@128"].schutz_vorgabe = True
    w.laufen(30)
    assert w.verbund.modelle["bge@128"].zustand == Modellzustand.GELADEN
    assert not [x for x in ausgefuehrt(w, A.LEERLAUF_ENTLADEN) if x.modell == "bge-m3"]


def test_s66_oft_gebraucht_ohne_flattersperre_und_ohne_hoechstzahl():
    """Dreimal im Fenster gebraucht und dreimal entladen: kein Flattern, keine Sperre, keine Höchstzahl; danach
    greifen Umschichtungen weiter (die Pflege verbraucht kein Kontingent)."""
    w = welt_mit(leerlauf_entladen=True, max_massnahmen_je_fenster=2)
    for _ in range(3):
        _genutzt(w, "bge@128")
        w.laufen(70)
        assert w.verbund.modelle["bge@128"].zustand == Modellzustand.FREI
    assert len([x for x in ausgefuehrt(w, A.LEERLAUF_ENTLADEN) if x.modell == "bge-m3"]) == 3
    assert not [m for m in w.verbund.massnahmen if m.zustand == MZ.GESPERRT and m.art == A.LEERLAUF_ENTLADEN]
    assert w.leitstelle.umschichter._im_fenster(w.verbund) == 0


def test_s67_vorschlagen_entlaedt_nichts():
    w = welt_mit(leerlauf_entladen=True, automatik=Automatik.VORSCHLAGEN)
    _genutzt(w, "bge@128")
    w.laufen(75)
    assert w.verbund.modelle["bge@128"].zustand == Modellzustand.GELADEN
    assert [m for m in w.verbund.massnahmen if m.art == A.LEERLAUF_ENTLADEN and m.zustand == MZ.GEPLANT]


# ── Mehr Zeit beantragen (HELF-265, Kopf X-Leitstelle-Halten) ───────────────────────────────────────────────────────────

def _auftrag_mit_halten(w, halten_s: float | None, anwendung: str = "fundus") -> None:
    w.auftrag(anwendung, F.EINBETTUNG, laufzeit_s=5, festes_modell="bge-m3", halten_s=halten_s)
    w.laufen(8)


def test_beantragte_zeit_haelt_das_modell_ueber_die_frist():
    w = welt_mit(leerlauf_entladen=True, ruhe_faehigkeiten=[])
    _genutzt(w, "bge@128")
    _auftrag_mit_halten(w, 300)
    w.laufen(250)
    assert w.verbund.modelle["bge@128"].zustand == Modellzustand.GELADEN
    w.laufen(80)
    assert w.verbund.modelle["bge@128"].zustand == Modellzustand.FREI, "die beantragte Zeit ist um"


def test_ohne_antrag_gilt_die_frist():
    w = welt_mit(leerlauf_entladen=True, ruhe_faehigkeiten=[])
    _genutzt(w, "bge@128")
    _auftrag_mit_halten(w, None)
    w.laufen(80)
    assert w.verbund.modelle["bge@128"].zustand == Modellzustand.FREI


def test_antrag_ist_gedeckelt_und_abschaltbar():
    for hoechstens, nach in ((120, 150), (0, 80)):
        w = welt_mit(leerlauf_entladen=True, ruhe_faehigkeiten=[], halten_hoechstens_s=hoechstens)
        _genutzt(w, "bge@128")
        _auftrag_mit_halten(w, 5000)
        w.laufen(nach)
        assert w.verbund.modelle["bge@128"].zustand == Modellzustand.FREI, hoechstens


def test_null_gibt_nur_den_eigenen_antrag_frei():
    w = welt_mit(leerlauf_entladen=True, ruhe_faehigkeiten=[])
    _genutzt(w, "bge@128")
    _auftrag_mit_halten(w, 300)
    _auftrag_mit_halten(w, 0)
    w.laufen(80)
    assert w.verbund.modelle["bge@128"].zustand == Modellzustand.FREI
    _genutzt(w, "bge@128")
    _auftrag_mit_halten(w, 300, "fundus")
    _auftrag_mit_halten(w, 0, "kiste")
    w.laufen(80)
    assert w.verbund.modelle["bge@128"].zustand == Modellzustand.GELADEN, "fundus hält es weiter"


def test_gehaltenes_weicht_wenn_ein_auftrag_den_platz_braucht():
    """Der Antrag gilt nur gegen das Entladen nach Leerlauf; entladbar fragt ihn nicht."""
    from leitstelle.kern.speicherplaner import entladbar
    w = welt_mit(leerlauf_entladen=True, ruhe_faehigkeiten=[])
    _genutzt(w, "bge@128")
    _auftrag_mit_halten(w, 600)
    w.laufen(90)
    m = w.verbund.modelle["bge@128"]
    assert m.gehalten(w.verbund.zeit_s)
    assert entladbar(w.verbund, m, w.verbund.zeit_s, nur_leerlauf=False, anforderung=True)[0]


def test_s67b_eigene_ruhezeit_des_modells_geht_der_vorgabe_vor():
    """HELF-521: eine eigene Ruhezeit (etwa für den Vektorspeicher) hält das Modell über "Entladen nach" hinaus und gibt es
    danach frei; andere Modelle bleiben bei der Vorgabe."""
    w = welt_mit(leerlauf_entladen=True)
    familie = w.verbund.modelle["bge@128"].familie
    w.verbund.ruhezeiten[familie] = 300.0
    _genutzt(w, "bge@128")
    w.laufen(120)
    assert w.verbund.modelle["bge@128"].zustand == Modellzustand.GELADEN, "60 s Vorgabe gilt nicht"
    w.laufen(200)
    assert w.verbund.modelle["bge@128"].zustand == Modellzustand.FREI, "nach 300 s freigegeben"


def test_s67c_ruhezeit_wirkt_auch_beim_freigeben_fuer_einen_wartenden():
    """Der Speicherplaner sieht dieselbe Ruhezeit: im Leerlauf darf ein Modell erst nach seiner eigenen Ruhezeit weichen."""
    from leitstelle.kern.speicherplaner import entladbar
    w = welt_mit(leerlauf_entladen=False)
    m = w.verbund.modelle["bge@128"]
    _genutzt(w, "bge@128", vor_s=120)
    assert entladbar(w.verbund, m, w.verbund.zeit_s, nur_leerlauf=True)[0]
    w.verbund.ruhezeiten[m.familie] = 600.0
    darf, grund = entladbar(w.verbund, m, w.verbund.zeit_s, nur_leerlauf=True)
    assert not darf and "Frist 600 s" in grund
