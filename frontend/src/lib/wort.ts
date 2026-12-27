// Wörter, Symbole und Farben zu den Schlüsseln des Kerns. Gedruckt wird nie ein Schlüssel.
import type {
  Auftragszustand, Betriebsmodus, Bildsteckbrief, Dienstzustand, Eignung, Faehigkeit, Fremdart, Fremddeutung, Grenzquelle, Hintergrundstufe, KnotenSicht,
  Knotenzustand, Laeuferrolle, Lage, Massnahmenart, Massnahmenzustand, Modellzustand, Probenausgang, Quelle, Steckbrief, Zone,
} from './typen.gen';
import { komma, zahl } from './format';

/** Woher das Budget eines Rechners kommt (LS-38): kurz hinter der Zahl, die ganze Rechnung steht im Hinweis. */
export const GRENZE: Record<Grenzquelle, string> = {
  speicher: '', fest: ' (fest)', grafik_gemessen: ' (Grafikgrenze)', grafik_anteil: ' (Grafik geschätzt)', grafik_keine: '',
};

export const FAEHIGKEIT: Record<Faehigkeit, { wort: string; symbol: string; farbe: string; klasse: string }> = {
  text: { wort: 'Text', symbol: 'fa-comment-dots', farbe: 'var(--himmel)', klasse: 'text' },
  einbettung: { wort: 'Einbettung', symbol: 'fa-diagram-project', farbe: 'var(--petrol)', klasse: 'einbettung' },
  uebersetzen: { wort: 'Übersetzen', symbol: 'fa-language', farbe: 'var(--tuerkis)', klasse: 'uebersetzen' },
  einordnen: { wort: 'Einordnen', symbol: 'fa-tags', farbe: 'var(--himmel)', klasse: 'text' },
  hoeren: { wort: 'Hören', symbol: 'fa-ear-listen', farbe: 'var(--minze)', klasse: 'hoeren' },
  bild_beschreiben: { wort: 'Bild beschreiben', symbol: 'fa-image', farbe: 'var(--flieder)', klasse: 'bild' },
  bild_erzeugen: { wort: 'Bild erzeugen', symbol: 'fa-palette', farbe: 'var(--flieder)', klasse: 'bild' },
  bild_bearbeiten: { wort: 'Bild bearbeiten', symbol: 'fa-wand-magic-sparkles', farbe: 'var(--flieder)', klasse: 'bild' },
  bild_erkennen: { wort: 'Bild erkennen', symbol: 'fa-expand', farbe: 'var(--flieder)', klasse: 'bild' },
  handschrift_erkennen: { wort: 'Handschrift erkennen', symbol: 'fa-pen-nib', farbe: 'var(--flieder)', klasse: 'bild' },
  stimme: { wort: 'Stimme', symbol: 'fa-microphone-lines', farbe: 'var(--rose)', klasse: 'stimme' },
  stimme_klonen: { wort: 'Stimmklon', symbol: 'fa-clone', farbe: 'var(--rose)', klasse: 'stimme' },
  sprecher_erkennen: { wort: 'Sprecher erkennen', symbol: 'fa-fingerprint', farbe: 'var(--minze)', klasse: 'hoeren' },
  sprecher_trennen: { wort: 'Sprecher trennen', symbol: 'fa-people-arrows', farbe: 'var(--minze)', klasse: 'hoeren' },
  stimme_entfernen: { wort: 'Stimme entfernen', symbol: 'fa-layer-group', farbe: 'var(--minze)', klasse: 'hoeren' },
  musik: { wort: 'Musik', symbol: 'fa-music', farbe: 'var(--violett)', klasse: 'musik' },
  werkzeug: { wort: 'Werkzeuge', symbol: 'fa-screwdriver-wrench', farbe: 'var(--sand)', klasse: 'werkzeug' },
  ton: { wort: 'Ton bearbeiten', symbol: 'fa-wave-square', farbe: 'var(--minze)', klasse: 'hoeren' },
  vektorsuche: { wort: 'Vektorsuche', symbol: 'fa-database', farbe: 'var(--petrol)', klasse: 'einbettung' },
  nachbewerten: { wort: 'Nachbewerten', symbol: 'fa-arrow-down-wide-short', farbe: 'var(--petrol)', klasse: 'einbettung' },
  medien: { wort: 'Medien umwandeln', symbol: 'fa-film', farbe: 'var(--sand)', klasse: 'werkzeug' },
};

/** Hauptfähigkeit eines Modells für Farbe und Symbol: Bild vor Einbettung vor Text */
export function hauptfaehigkeit(f: Faehigkeit[]): Faehigkeit {
  for (const k of ['bild_beschreiben', 'einbettung', 'hoeren', 'stimme', 'musik', 'text'] as Faehigkeit[]) if (f.includes(k)) return k;
  return f[0] ?? 'text';
}

type Zustandsbild = { wort: string; symbol: string; klasse: string };

export const AUFTRAGSZUSTAND: Record<Auftragszustand, Zustandsbild> = {
  eingereiht: { wort: 'Wartet', symbol: 'fa-hourglass-half', klasse: 'wartet' },
  wartet_speicher: { wort: 'Wartet auf Speicher', symbol: 'fa-memory', klasse: 'wartet' },
  wartet_ruhe: { wort: 'Wartet auf Ruhe', symbol: 'fa-moon', klasse: 'wartet' },
  zugeteilt: { wort: 'Zugeteilt', symbol: 'fa-arrow-right-to-bracket', klasse: 'wartet' },
  laeuft: { wort: 'Läuft', symbol: 'fa-circle-play', klasse: 'laeuft' },
  pausiert: { wort: 'Pausiert', symbol: 'fa-circle-pause', klasse: 'pausiert' },
  fertig: { wort: 'Fertig', symbol: 'fa-check', klasse: 'fertig' },
  abgebrochen: { wort: 'Abgebrochen', symbol: 'fa-ban', klasse: 'aus' },
  fehlgeschlagen: { wort: 'Fehler', symbol: 'fa-triangle-exclamation', klasse: 'fehler' },
  abgelehnt: { wort: 'Abgelehnt', symbol: 'fa-circle-xmark', klasse: 'fehler' },
};

export const MODELLZUSTAND: Record<Modellzustand, Zustandsbild> = {
  frei: { wort: 'Nicht geladen', symbol: 'fa-circle', klasse: 'aus' },
  laedt: { wort: 'Lädt', symbol: 'fa-rotate', klasse: 'wartet' },
  geladen: { wort: 'Geladen', symbol: 'fa-circle-check', klasse: 'fertig' },
  rechnet: { wort: 'Rechnet', symbol: 'fa-gear', klasse: 'laeuft' },
};

export const DIENSTZUSTAND: Record<Dienstzustand, Zustandsbild> = {
  bereit: { wort: 'Bereit', symbol: 'fa-circle', klasse: 'fertig' },
  aus: { wort: 'Aus', symbol: 'fa-power-off', klasse: 'aus' },
  startet: { wort: 'Startet', symbol: 'fa-rotate', klasse: 'wartet' },
  pausiert: { wort: 'Pausiert', symbol: 'fa-circle-pause', klasse: 'pausiert' },
  nicht_erreichbar: { wort: 'Nicht erreichbar', symbol: 'fa-circle-xmark', klasse: 'fehler' },
  ausfall: { wort: 'Ausfall', symbol: 'fa-plug-circle-xmark', klasse: 'fehler' },
  schlaeft: { wort: 'Schläft', symbol: 'fa-moon', klasse: 'wartet' },
};

/** Ein schlafender Rechner ist kein Ausfall: Aufträge warten in den Apps, bis er wach ist. satz: klein im Satz */
export const KNOTENZUSTAND: Record<Knotenzustand, Zustandsbild & { satz: string }> = {
  erreichbar: { wort: 'Erreichbar', satz: 'erreichbar', symbol: 'fa-circle', klasse: 'fertig' },
  nicht_erreichbar: { wort: 'Nicht erreichbar', satz: 'nicht erreichbar', symbol: 'fa-circle-xmark', klasse: 'fehler' },
  schlaeft: { wort: 'Schläft', satz: 'schläft', symbol: 'fa-moon', klasse: 'wartet' },
};

/** Zustand eines Rechners. Eine Leitstelle vor 0.18 kennt das Feld nicht (Entwicklungsserver gegen den Pi): dann zählt erreichbar */
export const knotenzustand = (k: KnotenSicht): Knotenzustand => k.zustand ?? (k.erreichbar ? 'erreichbar' : 'nicht_erreichbar');

/** Zugriffe am Leitstand vorbei (knoten.fremde): was der Maschinenraum sieht */
export const FREMDART: Record<Fremdart, { wort: string; symbol: string }> = {
  laeufer: { wort: 'Verbindung zum Läufer', symbol: 'fa-plug' },
  speicher: { wort: 'Speicher', symbol: 'fa-memory' },
};

/** Wie die Leitstelle einen Zugriff deutet (welche zählen, sagt der Kern in fremde.umgehungen) */
export const FREMDDEUTUNG: Record<Fremddeutung, string> = {
  umgehung: 'am Leitstand vorbei',
  rechner_der_leitstelle: 'anderes Programm auf dem Rechner der Leitstelle',
  leitstelle_direkt: 'vermutlich die Leitstelle selbst (direkter Weg)',
};

export const EIGNUNG: Record<Eignung, string> = {
  denken: 'Denkt schrittweise', programmieren: 'Programmieren', lange_texte: 'Lange Texte', schnell: 'Schnell', gruendlich: 'Gründlich',
};

/** Ausgang einer Fähigkeitsprobe (von Hand am externen Dienst) */
export const PROBENAUSGANG: Record<Probenausgang, string> = { belegt: 'belegt', nicht_belegt: 'nicht belegt', unklar: 'unklar' };

/** Parameter eines Modells: gesamt und je Schritt aktiv (Mischmodelle) */
export function parameterText(s: Steckbrief): string {
  const g = s.parameter_mrd, a = s.parameter_aktiv_mrd;
  if (!g) return 'Größe unbekannt';
  return a && a < g ? `${zahl(g)} Milliarden, davon ${zahl(a)} aktiv` : `${zahl(g)} Milliarden`;
}

/** Art eines Modells externer Anbieter im Vergleich (Steckbrief: Eignung schnell oder gründlich, vom Kern abgeleitet oder von Hand) */
export function art(s: Steckbrief): { wort: string; satz: string } | null {
  const g = zahl(s.parameter_mrd), a = zahl(s.parameter_aktiv_mrd);
  if (s.eignung?.includes('schnell')) return { wort: 'schnell', satz: `Mischmodell: ${a} von ${g} Milliarden Parametern je Schritt aktiv; für kurze Aufgaben` };
  if (s.eignung?.includes('gruendlich')) return { wort: 'gründlich', satz: `dicht: alle ${g} Milliarden Parameter je Schritt aktiv; für lange Texte und schwierige Fragen` };
  return null;
}

/** Was ein Bildmodell annimmt (Bild-Steckbrief, wie sein Dienst ihn sagt): je Angabe ein kurzes Stück für die Zeile und
 *  ein Satz für den Schwebetext. Nur, was das Modell kann. */
export function bildregeln(b: Bildsteckbrief): { text: string; titel: string }[] {
  const teile: { text: string; titel: string }[] = [];
  const namen = [b.modell, ...(b.aliase ?? [])].filter((n) => n && n !== b.name);
  const ueber = [b.textkodierer ? `Textkodierer ${b.textkodierer}` : '', b.quantisierung ? `Quantisierung ${b.quantisierung}` : '',
                 b.beschreibung_max_token ? `Beschreibungen bis ${zahl(b.beschreibung_max_token)} Token` : ''].filter(Boolean);
  teile.push({ text: b.name, titel: `Bildmodell des Dienstes${namen.length ? `; als model gilt auch ${namen.join(', ')}` : ''}${ueber.length ? `. ${ueber.join(', ')}` : ''}` });
  const g = b.groessen;
  // Kanten wie in Bildgrößen üblich ohne Tausenderpunkt (2048, nicht 2.048)
  if (g) teile.push({ text: `${g.kante_min} bis ${g.kante_max} Pixel`,
                      titel: `Breite und Höhe je ${g.kante_min} bis ${g.kante_max} Pixel, durch ${g.raster} teilbar; Fläche ${komma(g.pixel_min / 1e6, 2)} bis `
                        + `${komma(g.pixel_max / 1e6, 2)} Megapixel; ohne Angabe ${g.vorgabe}${g.empfohlen?.length ? `; am besten ${g.empfohlen.join(', ')}` : ''}` });
  const s = b.schritte;
  if (s) teile.push({ text: `${zahl(s.kleinste)} bis ${zahl(s.groesste)} Schritte`, titel: `Schritte je Bild ${zahl(s.kleinste)} bis ${zahl(s.groesste)}; ohne Angabe ${zahl(s.vorgabe)}` });
  if (b.anzahl_max) teile.push({ text: `bis ${b.anzahl_max} ${b.anzahl_max === 1 ? 'Bild' : 'Bilder'}`, titel: 'Bilder je Anfrage' });
  if (b.kann_bearbeiten) teile.push({ text: 'Bearbeiten', titel: 'Nimmt eine Bildvorlage an und bearbeitet sie' });
  if (b.lizenz) teile.push({ text: b.lizenz, titel: 'Lizenz des Modells' });
  return teile;
}

export const QUELLE: Record<Quelle, string> = {
  dienst: 'sagt der Dienst', hand: 'von Hand eingetragen', gemessen: 'gemessen', abgeleitet: 'abgeleitet',
};

export const ZONE: Record<Zone, { wort: string; symbol: string }> = {
  heim: { wort: 'Heimnetz', symbol: 'fa-house' },
  fern: { wort: 'Über VPN', symbol: 'fa-shield-halved' },
  extern: { wort: 'Extern', symbol: 'fa-cloud' },
};

export const PRIORITAET: Record<number, { wort: string; klasse: string }> = {
  0: { wort: 'Hintergrund', klasse: 'hintergrund' },
  1: { wort: 'Normal', klasse: 'normal' },
  2: { wort: 'Hoch', klasse: 'hoch' },
  3: { wort: 'Dringend', klasse: 'dringend' },
};

export const LAGE: Record<Lage, { wort: string; klasse: string }> = {
  ruhig: { wort: 'Lage ruhig', klasse: 'ruhig' },
  angespannt: { wort: 'Lage angespannt', klasse: 'angespannt' },
  engpass: { wort: 'Engpass', klasse: 'engpass' },
};

export const MODUS: Record<Betriebsmodus, { wort: string; lage: string; satz: string }> = {
  normal: { wort: 'Normal', lage: '', satz: '' },
  auslaufen: { wort: 'Auslaufen', lage: 'Läuft aus', satz: 'Hauptregler auf Auslaufen: laufende Aufträge enden, nichts Neues wird gestartet.' },
  halt: { wort: 'Halt', lage: 'Gestoppt', satz: 'Hauptregler auf Halt: nichts wird gerechnet, neue Aufträge werden abgelehnt.' },
};

export const MASSNAHME: Record<Massnahmenart, { wort: string; symbol: string }> = {
  umleiten: { wort: 'Umgeleitet', symbol: 'fa-route' },
  leerlauf_raeumen: { wort: 'Leerlauf geräumt', symbol: 'fa-broom' },
  vorwaermen: { wort: 'Vorgewärmt', symbol: 'fa-fire' },
  kette_ausweichen: { wort: 'Auf Alternative ausgewichen', symbol: 'fa-shuffle' },
  extern_ausweichen: { wort: 'Extern ausgewichen', symbol: 'fa-cloud' },
  umverteilen: { wort: 'Umverteilt', symbol: 'fa-people-arrows' },
  verlagern: { wort: 'Verlagert', symbol: 'fa-moon' },
  doppel_aufloesen: { wort: 'Doppel aufgelöst', symbol: 'fa-clone' },
  hintergrund_lage: { wort: 'Hintergrund nach Lage', symbol: 'fa-layer-group' },
  weitere_instanz: { wort: 'Weitere Instanz', symbol: 'fa-clone' },
  einbettung_verstaerken: { wort: 'Einbettung verstärkt', symbol: 'fa-layer-group' },
  einbettung_zurueckbauen: { wort: 'Einbettung zurückgebaut', symbol: 'fa-compress' },
  laeufer_ohne_auftrag: { wort: 'Läufer-Prozess beendet', symbol: 'fa-microchip' },
  hintergrund_rechnerlast: { wort: 'Hintergrund nach Rechnerlast', symbol: 'fa-gauge-high' },
  leerlauf_entladen: { wort: 'Nach Leerlauf entladen', symbol: 'fa-eject' },
};

/** Prozesse des Modell-Läufers (knoten.last): Rolle, wie der Maschinenraum sie erkennt */
export const LAEUFERROLLE: Record<Laeuferrolle, { wort: string; erklaerung: string }> = {
  haupt: { wort: 'Hauptprozess', erklaerung: 'Lauscht am Port des Läufers; wird nie beendet' },
  arbeiter: { wort: 'Arbeiter', erklaerung: 'Hat eine Modelldatei offen: eine geladene Instanz' },
  sonstig: { wort: 'Sonstiges', erklaerung: 'Übrige Prozesse des Läufers, etwa das Fenster' },
};

/** Stufe des Hintergrunds je Rechner nach seiner Fremdlast (Regel "Hintergrund bei Rechnerlast") */
export const HINTERGRUNDSTUFE: Record<Hintergrundstufe, Zustandsbild & { satz: string }> = {
  frei: { wort: 'Frei', symbol: 'fa-circle-check', klasse: 'fertig', satz: 'Hintergrund darf alles' },
  gedrosselt: { wort: 'Gedrosselt', symbol: 'fa-gauge', klasse: 'pausiert', satz: 'Hintergrund bekommt nur die Grundinstanz einer Familie, keine weitere' },
  angehalten: { wort: 'Angehalten', symbol: 'fa-hand', klasse: 'fehler', satz: 'Hintergrund wird hier nicht zugeteilt; laufende Aufträge rechnen zu Ende' },
};

export const MASSNAHMENZUSTAND: Record<Massnahmenzustand, string> = {
  geplant: 'Vorschlag', ausgefuehrt: 'Ausgeführt', geprueft_ohne_aktion: 'Geprüft', nicht_ausgeloest: 'Nicht ausgelöst', rueckgaengig: 'Rückgängig', gesperrt: 'Gesperrt',
};

/** Gründe aus PROTOKOLL.md Abschnitt 7 */
export const GRUND: Record<string, string> = {
  nutzer: 'von Hand gestoppt', anwendung: 'Anwendung hat getrennt', halt: 'Hauptregler Halt', neustart: 'Neustart der Leitstelle',
  dienst_fehler: 'Fehler des Dienstes', dienst_nicht_erreichbar: 'Dienst nicht erreichbar', rechner_schlaeft: 'Rechner schläft', modell_passt_nicht: 'Modell passt nicht in den Speicher',
  kein_modell: 'Modell unbekannt', kein_dienst: 'kein passender Dienst', faehigkeit_nicht_erlaubt: 'Fähigkeit nicht erlaubt',
  zone_nicht_erlaubt: 'Zone nicht erlaubt', gesperrt: 'Anwendung gesperrt', kontingent: 'Kontingent erreicht', wartung: 'Wartung',
  eingabe: 'Anfrage passt nicht zum Modell', anderes_modell: 'Dienst hält ein anderes Modell', nicht_unterstuetzt: 'kann der Dienst nicht',
  dienst_nicht_bereit: 'Modell des Dienstes nicht bereit', abgebrochen: 'vom Dienst abgebrochen',
};
