// Erzeugt aus den Pydantic-Modellen des Kerns (npm run typen). Nicht von Hand ändern.

/**
 * This interface was referenced by `Leitstelle`'s JSON-Schema
 * via the `definition` "Betriebsmodus".
 */
export type Betriebsmodus = 'normal' | 'auslaufen' | 'halt';
/**
 * This interface was referenced by `Leitstelle`'s JSON-Schema
 * via the `definition` "Lage".
 */
export type Lage = 'ruhig' | 'angespannt' | 'engpass';
/**
 * This interface was referenced by `Leitstelle`'s JSON-Schema
 * via the `definition` "Automatik".
 */
export type Automatik = 'aus' | 'vorschlagen' | 'selbst';
export type Automatik1 = 'aus' | 'vorschlagen' | 'selbst';
/**
 * This interface was referenced by `Leitstelle`'s JSON-Schema
 * via the `definition` "Faehigkeit".
 */
export type Faehigkeit =
  | 'text'
  | 'einbettung'
  | 'uebersetzen'
  | 'einordnen'
  | 'hoeren'
  | 'bild_beschreiben'
  | 'bild_erzeugen'
  | 'bild_bearbeiten'
  | 'bild_erkennen'
  | 'handschrift_erkennen'
  | 'stimme'
  | 'stimme_klonen'
  | 'sprecher_erkennen'
  | 'sprecher_trennen'
  | 'stimme_entfernen'
  | 'musik'
  | 'werkzeug'
  | 'ton'
  | 'vektorsuche'
  | 'nachbewerten'
  | 'medien';
export type Prioritaet = 0 | 1 | 2 | 3;
/**
 * This interface was referenced by `Leitstelle`'s JSON-Schema
 * via the `definition` "Zone".
 */
export type Zone = 'heim' | 'fern' | 'extern';
/**
 * This interface was referenced by `Leitstelle`'s JSON-Schema
 * via the `definition` "Knotenzustand".
 */
export type Knotenzustand = 'erreichbar' | 'nicht_erreichbar' | 'schlaeft';
/**
 * Speicherdruck des Systems (auf dem Mac kern.memorystatus_vm_pressure_level), wie die Aktivitätsanzeige ihn zeigt.
 *
 * This interface was referenced by `Leitstelle`'s JSON-Schema
 * via the `definition` "Speicherdruck".
 */
export type Speicherdruck = 'normal' | 'warnung' | 'kritisch';
/**
 * This interface was referenced by `Leitstelle`'s JSON-Schema
 * via the `definition` "Fremdart".
 */
export type Fremdart = 'laeufer' | 'speicher';
/**
 * This interface was referenced by `Leitstelle`'s JSON-Schema
 * via the `definition` "Fremddeutung".
 */
export type Fremddeutung = 'umgehung' | 'rechner_der_leitstelle' | 'leitstelle_direkt';
/**
 * This interface was referenced by `Leitstelle`'s JSON-Schema
 * via the `definition` "Laeuferrolle".
 */
export type Laeuferrolle = 'haupt' | 'arbeiter' | 'sonstig';
/**
 * Was Hintergrundarbeit auf einem Rechner darf, nach der Fremdlast (Regel "Hintergrund bei Rechnerlast").
 *
 * This interface was referenced by `Leitstelle`'s JSON-Schema
 * via the `definition` "Hintergrundstufe".
 */
export type Hintergrundstufe = 'frei' | 'gedrosselt' | 'angehalten';
/**
 * Woher die Grenze kommt, die das Budget eines Rechners bestimmt (LS-38).
 *
 * This interface was referenced by `Leitstelle`'s JSON-Schema
 * via the `definition` "Grenzquelle".
 */
export type Grenzquelle = 'speicher' | 'fest' | 'grafik_gemessen' | 'grafik_anteil' | 'grafik_keine';
/**
 * This interface was referenced by `Leitstelle`'s JSON-Schema
 * via the `definition` "Dienstzustand".
 */
export type Dienstzustand = 'bereit' | 'aus' | 'startet' | 'pausiert' | 'nicht_erreichbar' | 'ausfall' | 'schlaeft';
/**
 * This interface was referenced by `Leitstelle`'s JSON-Schema
 * via the `definition` "Modellzustand".
 */
export type Modellzustand = 'frei' | 'laedt' | 'geladen' | 'rechnet';
/**
 * Wofür ein Modell oder Dienst besonders taugt, über seine Fähigkeiten hinaus (Selbstauskunft, PROTOKOLL 4.8 der Leitstelle).
 *
 * This interface was referenced by `Leitstelle`'s JSON-Schema
 * via the `definition` "Eignung".
 */
export type Eignung = 'denken' | 'programmieren' | 'lange_texte' | 'schnell' | 'gruendlich';
export type Zone1 = 'heim' | 'fern' | 'extern';
/**
 * This interface was referenced by `Leitstelle`'s JSON-Schema
 * via the `definition` "Quelle".
 */
export type Quelle = 'dienst' | 'hand' | 'gemessen' | 'abgeleitet';
/**
 * This interface was referenced by `Leitstelle`'s JSON-Schema
 * via the `definition` "Auftragszustand".
 */
export type Auftragszustand =
  | 'eingereiht'
  | 'wartet_speicher'
  | 'wartet_ruhe'
  | 'zugeteilt'
  | 'laeuft'
  | 'pausiert'
  | 'fertig'
  | 'abgebrochen'
  | 'fehlgeschlagen'
  | 'abgelehnt';
/**
 * Was die App über einen Auftrag sagt (LS-24): ein einzelner, kleiner Auftrag oder Teil einer Massenaufgabe. Masse
 * kommt nach jeder Einzelarbeit und rechnet nur auf einem Mac, auf dem gerade nichts anderes läuft oder wartet.
 */
export type Auftragsart = 'einzel' | 'masse';
/**
 * This interface was referenced by `Leitstelle`'s JSON-Schema
 * via the `definition` "Massnahmenart".
 */
export type Massnahmenart =
  | 'umleiten'
  | 'leerlauf_raeumen'
  | 'vorwaermen'
  | 'kette_ausweichen'
  | 'extern_ausweichen'
  | 'umverteilen'
  | 'verlagern'
  | 'doppel_aufloesen'
  | 'hintergrund_lage'
  | 'weitere_instanz'
  | 'einbettung_verstaerken'
  | 'einbettung_zurueckbauen'
  | 'laeufer_ohne_auftrag'
  | 'hintergrund_rechnerlast'
  | 'leerlauf_entladen';
/**
 * This interface was referenced by `Leitstelle`'s JSON-Schema
 * via the `definition` "Massnahmenzustand".
 */
export type Massnahmenzustand = 'geplant' | 'ausgefuehrt' | 'geprueft_ohne_aktion' | 'nicht_ausgeloest' | 'rueckgaengig' | 'gesperrt';
/**
 * This interface was referenced by `Leitstelle`'s JSON-Schema
 * via the `definition` "Prioritaet".
 */
export type Prioritaet1 = 0 | 1 | 2 | 3;
/**
 * Wie die Leitstelle mit einem Dienst spricht. Neue Arten kommen mit neuen Adaptern dazu.
 *
 * This interface was referenced by `Leitstelle`'s JSON-Schema
 * via the `definition` "Adapterart".
 */
export type Adapterart = 'openai_kompatibel' | 'extern_openai' | 'agent';
export type Zone2 = 'heim' | 'fern' | 'extern';
/**
 * This interface was referenced by `Leitstelle`'s JSON-Schema
 * via the `definition` "Richtung".
 */
export type Richtung = 'laden' | 'entladen';
export type Ausgang = 'ok' | 'abgelehnt' | 'gescheitert' | 'von_aussen';
/**
 * This interface was referenced by `Leitstelle`'s JSON-Schema
 * via the `definition` "Regelgruppe".
 */
export type Regelgruppe = 'selbststeuerung' | 'speicher' | 'ausweichen' | 'hintergrund' | 'ruhe' | 'einbettung' | 'last' | 'vorrang';
/**
 * This interface was referenced by `Leitstelle`'s JSON-Schema
 * via the `definition` "Einheit".
 */
export type Einheit =
  | 'sekunden'
  | 'gb'
  | 'milliarden'
  | 'prozent'
  | 'punkte'
  | 'prozent_kern'
  | 'anteil'
  | 'anzahl'
  | 'faktor'
  | 'schalter'
  | 'wahl'
  | 'mehrfach'
  | 'rang';
/**
 * This interface was referenced by `Leitstelle`'s JSON-Schema
 * via the `definition` "Probenausgang".
 */
export type Probenausgang = 'belegt' | 'nicht_belegt' | 'unklar';
export type Zone3 = 'heim' | 'fern' | 'extern';
export type Prioritaet2 = 0 | 1 | 2 | 3;
/**
 * Was die App über einen Auftrag sagt (LS-24): ein einzelner, kleiner Auftrag oder Teil einer Massenaufgabe. Masse
 * kommt nach jeder Einzelarbeit und rechnet nur auf einem Mac, auf dem gerade nichts anderes läuft oder wartet.
 *
 * This interface was referenced by `Leitstelle`'s JSON-Schema
 * via the `definition` "Auftragsart".
 */
export type Auftragsart1 = 'einzel' | 'masse';
/**
 * This interface was referenced by `Leitstelle`'s JSON-Schema
 * via the `definition` "Ausgang".
 */
export type Ausgang1 = 'ok' | 'abgelehnt' | 'gescheitert' | 'von_aussen';

export interface Leitstelle {
  Lagebild?: Lagebild;
  AuftragEintrag?: AuftragEintrag;
  Massnahme?: Massnahme;
  Erkennung?: Erkennung;
  Freigabe?: Freigabe;
  KnotenEintrag?: KnotenEintrag;
  PruefEintrag?: PruefEintrag;
  Kennzahlen?: Kennzahlen;
  Umschlag?: Umschlag;
  Bewegung?: Bewegung;
  RegelwerkSicht?: RegelwerkSicht;
  Probenergebnis?: Probenergebnis;
  KnotenDaten?: KnotenDaten;
  DienstDaten?: DienstDaten;
  DienstAenderung?: DienstAenderung;
  AnwendungDaten?: AnwendungDaten;
  SteckbriefEintrag?: SteckbriefEintrag;
  RuhezeitEintrag?: RuhezeitEintrag;
  RegelwerkAenderung?: RegelwerkAenderung;
}
/**
 * This interface was referenced by `Leitstelle`'s JSON-Schema
 * via the `definition` "Lagebild".
 */
export interface Lagebild {
  version: string;
  zeit_s: number;
  modus: Betriebsmodus;
  hintergrund_erlaubt: boolean;
  lage: Lage;
  lage_grund: string;
  automatik: Automatik;
  regelwerk: Regelwerk;
  knoten: KnotenSicht[];
  dienste: DienstSicht[];
  modelle: ModellSicht[];
  auftraege: AuftragSicht[];
  anwendungen: AnwendungSicht[];
  pruefung: PruefungSicht | null;
  uebersetzer: UebersetzerSicht | null;
  massnahmen: Massnahme[];
  meldungen: Meldung[];
}
/**
 * Alle Werte der Selbststeuerung; Bedeutung und Grenzen je Wert im `Regelwert` daneben.
 *
 * This interface was referenced by `Leitstelle`'s JSON-Schema
 * via the `definition` "Regelwerk".
 */
export interface Regelwerk {
  automatik: Automatik1;
  gewinnfaktor: number;
  max_massnahmen_je_fenster: number;
  fenster_s: number;
  ruhezeit_s: number;
  max_umleitungen_je_auftrag: number;
  umschichter_takt_s: number;
  budget_reserve_gb: number;
  grafik_reserve_anteil: number;
  grafik_reserve_gb: number;
  grafik_anteil_ohne_messung: number;
  speicher_rest_gb: number;
  notbremse_ab_prozent: number;
  messung_gilt_s: number;
  ladefrist_s: number;
  bedarfsfrist_s: number;
  entladen_nach_s: number;
  halten_hoechstens_s: number;
  arbeit_frist_s: number;
  arbeit_ab_anfragen: number;
  speicher_warnschwelle: number;
  extern_schwelle_s: number;
  hintergrund_spaetestens_s: number;
  rangfolge: {
    [k: string]: number;
  };
  vorrang_faehigkeiten: Faehigkeit[];
  vorrang_nachlauf_s: number;
  pruefung_durchlass: Faehigkeit[];
  pruefung_hoechstens_s: number;
  ruhe_faehigkeiten: Faehigkeit[];
  ruhe_bis_prioritaet: Prioritaet;
  ruhe_ab_s: number;
  einbettung_andrang_s: number;
  einbettung_schonfrist_s: number;
  einbettung_ruhe_s: number;
  laeufer_schwelle_prozent: number;
  laeufer_frist_s: number;
  last_frist_s: number;
  last_drosseln_ab_prozent: number;
  last_anhalten_ab_prozent: number;
  last_abstand_prozent: number;
  docker_drosseln_ab_prozent: number;
  akku_stopp_prozent: number;
  akku_frei_ab_prozent: number;
  docker_anhalten_ab_prozent: number;
  szenarien_an: {
    [k: string]: boolean;
  };
}
/**
 * This interface was referenced by `Leitstelle`'s JSON-Schema
 * via the `definition` "KnotenSicht".
 */
export interface KnotenSicht {
  kennung: string;
  name: string;
  adresse: string;
  zone: Zone;
  speicher_gb: number;
  system_gb: number;
  budget_gb: number;
  geladen_gb: number;
  frei_gb: number;
  belegt_anteil: number;
  erreichbar: boolean;
  zustand: Knotenzustand;
  schlaeft_seit_s: number | null;
  budget_fest_gb: number | null;
  hintergrund_von: number | null;
  hintergrund_bis: number | null;
  bevorzugt_fuer: Faehigkeit[];
  akku_gesperrt: boolean;
  akku_probe: number | null;
  hintergrund_lage: string;
  agent: AgentSicht;
  fremde: FremdeSicht;
  last: LastSicht;
  speicherlage: Speicherlage;
}
/**
 * Knoten-Agent: Schlüssel vergeben, verbunden, und was er zuletzt gemessen hat.
 *
 * This interface was referenced by `Leitstelle`'s JSON-Schema
 * via the `definition` "AgentSicht".
 */
export interface AgentSicht {
  schluessel: boolean;
  verbunden: boolean;
  seit_s: number | null;
  betriebssystem: string | null;
  version: string | null;
  messwege: string[];
  messzeit_s: number | null;
  messwerte: Messwerte | null;
}
/**
 * `knoten.messwerte`: im Takt des Agenten.
 *
 * This interface was referenced by `Leitstelle`'s JSON-Schema
 * via the `definition` "leitstelle__protokoll__knoten__Messwerte".
 */
export interface Messwerte {
  speicher_gesamt_gb: number;
  speicher_belegt_gb: number;
  swap_belegt_gb?: number | null;
  swap_gesamt_gb?: number | null;
  cpu_prozent?: number | null;
  last_1m?: number | null;
  platte_frei_gb?: number | null;
  platte_gesamt_gb?: number | null;
  grafik_prozent?: number | null;
  temperatur_c?: number | null;
  leistung_w?: number | null;
  akku?: Akku | null;
  grafik_belegt_gb?: number | null;
  speicherdruck?: Speicherdruck | null;
}
/**
 * Akku eines tragbaren Rechners (in `knoten.messwerte`); fehlt bei Rechnern ohne Akku. Fehlende Angaben sind None.
 *
 * This interface was referenced by `Leitstelle`'s JSON-Schema
 * via the `definition` "Akku".
 */
export interface Akku {
  prozent: number;
  netzteil: boolean;
  laedt: boolean;
  rest_min?: number | null;
  kapazitaet_prozent?: number | null;
  zyklen?: number | null;
}
/**
 * Am Leitstand vorbei (`knoten.fremde`): ohne verbundenen Maschinenraum oder ohne seine Beobachtung nicht beobachtet.
 *
 * This interface was referenced by `Leitstelle`'s JSON-Schema
 * via the `definition` "FremdeSicht".
 */
export interface FremdeSicht {
  beobachtet: boolean;
  zugriffe: FremdzugriffSicht[];
  umgehungen: number;
}
/**
 * Ein Zugriff am Leitstand vorbei, wie der Maschinenraum ihn meldet, mit der Deutung der Leitstelle.
 *
 * This interface was referenced by `Leitstelle`'s JSON-Schema
 * via the `definition` "FremdzugriffSicht".
 */
export interface FremdzugriffSicht {
  art: Fremdart;
  wer: string;
  pid: number | null;
  befehl: string;
  ordner: string;
  verbindungen: number;
  gb: number | null;
  vom_rechner_der_leitstelle: boolean;
  deutung: Fremddeutung;
}
/**
 * Last von Läufer, Apps, Rechner und Docker-Rechner (`knoten.last`) und was die Leitstelle daraus macht (ZUSAMMENSPIEL Z6).
 *
 * This interface was referenced by `Leitstelle`'s JSON-Schema
 * via the `definition` "LastSicht".
 */
export interface LastSicht {
  gemeldet: boolean;
  gemessen: boolean;
  kerne: number | null;
  fremd_prozent: number | null;
  fremd_mittel_prozent: number | null;
  laeufer: LaeuferprozessSicht[];
  auftraege: number;
  zuletzt_s: number | null;
  umgehungen: string[];
  stufe: Hintergrundstufe;
  stufe_grund: string;
  stufe_seit_s: number | null;
  apps: AppsSicht | null;
  docker: DockerSicht | null;
}
/**
 * Ein Prozess des Modell-Läufers, wie der Maschinenraum ihn misst, mit dem Befund der Leitstelle.
 *
 * This interface was referenced by `Leitstelle`'s JSON-Schema
 * via the `definition` "LaeuferprozessSicht".
 */
export interface LaeuferprozessSicht {
  pid: number;
  name: string;
  rolle: Laeuferrolle;
  modelldatei: string;
  cpu_prozent: number | null;
  gb: number | null;
  ohne_auftrag_seit_s: number | null;
  beenden_s: number | null;
}
/**
 * Apps des Stellwerks auf dem Rechner (`knoten.last.apps`, Maschinenraum ab 0.17.0 mit eingetragenem Stellwerk).
 *
 * This interface was referenced by `Leitstelle`'s JSON-Schema
 * via the `definition` "AppsSicht".
 */
export interface AppsSicht {
  gemessen: boolean;
  meldung: string;
  teile: AppTeilSicht[];
  gb: number;
}
/**
 * Ein laufender nativer Teil einer App des Stellwerks: vom Stellwerk gestartet, kein KI-Dienst.
 *
 * This interface was referenced by `Leitstelle`'s JSON-Schema
 * via the `definition` "AppTeilSicht".
 */
export interface AppTeilSicht {
  app: string;
  app_name: string;
  teil: string;
  name: string;
  pids: number[];
  cpu_prozent: number | null;
  gb: number | null;
}
/**
 * Der Docker-Rechner eines Rechners (`knoten.last.docker`, Maschinenraum ab 0.16.0) und die Docker-Last daraus.
 *
 * This interface was referenced by `Leitstelle`'s JSON-Schema
 * via the `definition` "DockerSicht".
 */
export interface DockerSicht {
  gemessen: boolean;
  kerne: number | null;
  speicher_gb: number | null;
  container: ContainerSicht[];
  last_prozent: number | null;
  last_mittel_prozent: number | null;
}
/**
 * Ein laufender Container im Docker-Rechner, mit der Zuordnung der Leitstelle.
 *
 * This interface was referenced by `Leitstelle`'s JSON-Schema
 * via the `definition` "ContainerSicht".
 */
export interface ContainerSicht {
  name: string;
  projekt: string;
  cpu_prozent: number | null;
  gb: number | null;
  anwendung: string | null;
  hintergrund: boolean;
}
/**
 * This interface was referenced by `Leitstelle`'s JSON-Schema
 * via the `definition` "Speicherlage".
 */
export interface Speicherlage {
  budget: Budget;
  geladen_gb: number;
  entladen_offen_gb: number;
  frei_rechnerisch_gb: number;
  echt: Echtlage | null;
  frei_gb: number;
  bindet: string;
}
/**
 * Was Modelle auf einem Rechner zusammen belegen dürfen, und woher die Grenze kommt.
 *
 * This interface was referenced by `Leitstelle`'s JSON-Schema
 * via the `definition` "Budget".
 */
export interface Budget {
  gb: number;
  quelle: Grenzquelle;
  text: string;
  speicher_gb: number;
  speicher_quelle: Grenzquelle;
  grafik_grenze_gb: number | null;
  grafik_quelle: Grenzquelle;
  grafik_reserve_gb: number | null;
  grafik_gb: number | null;
}
/**
 * Die echte Sicht aus einer gültigen Messung.
 *
 * This interface was referenced by `Leitstelle`'s JSON-Schema
 * via the `definition` "Echtlage".
 */
export interface Echtlage {
  alter_s: number;
  frei_speicher_gb: number;
  frei_grafik_gb: number | null;
  frei_fest_gb: number | null;
  wachstum_gb: number;
  nachzutragen_gb: number;
  gutschrift_gb: number;
  druck: Speicherdruck | null;
  notfall?: string | null;
}
/**
 * This interface was referenced by `Leitstelle`'s JSON-Schema
 * via the `definition` "DienstSicht".
 */
export interface DienstSicht {
  kennung: string;
  name: string;
  art: string;
  adresse: string;
  knoten: string | null;
  extern: boolean;
  zustand: Dienstzustand;
  steuerbar: boolean;
  meldung: string;
  plaetze: number;
  zugang: boolean;
  anfragen_je_minute: number | null;
  token_ein_je_minute: number | null;
  token_aus_je_minute: number | null;
  nutzung: Nutzung;
  frei_in_s: number;
  frei_grund: string;
  gesperrt_bis_s: number | null;
  fehlschlaege: number;
  naechste_pruefung_s: number | null;
  abgleich_s: number | null;
  abgleich_vorgabe_s: number | null;
  einbettung_instanzen: number;
  einbettung_spielraum_gb: number;
  aenderbar: string[];
}
/**
 * Anfragen und Token im gleitenden Fenster; Token offener Anfragen sind geschätzt.
 *
 * This interface was referenced by `Leitstelle`'s JSON-Schema
 * via the `definition` "Nutzung".
 */
export interface Nutzung {
  anfragen: number;
  token_ein: number;
  token_aus: number;
  geschaetzt: boolean;
}
/**
 * This interface was referenced by `Leitstelle`'s JSON-Schema
 * via the `definition` "ModellSicht".
 */
export interface ModellSicht {
  kennung: string;
  name: string;
  aufgabe: string;
  familie: string;
  dienst: string;
  knoten: string | null;
  faehigkeiten: Faehigkeit[];
  gb: number;
  gb_jetzt: number | null;
  parameter_mrd: number;
  zustand: Modellzustand;
  geschuetzt: boolean;
  geladen_seit_s: number | null;
  letzte_nutzung_s: number | null;
  auftraege_aktiv: number;
  belegt: number;
  plaetze: number;
  nutzung: Nutzung;
  gehalten_von: string | null;
  steckbrief: Steckbrief;
  instanzen_hoechstens: number;
  zusatz: boolean;
  ladesperre_bis_s: number | null;
  ladesperre_grund: string;
  sperre: string | null;
  fehlt: string | null;
  zu_gross: string | null;
  ruhezeit_s: number;
  ruhezeit_eigen: boolean;
}
/**
 * This interface was referenced by `Leitstelle`'s JSON-Schema
 * via the `definition` "Steckbrief".
 */
export interface Steckbrief {
  zweck?: string;
  eignung?: Eignung[];
  sprachen?: string[];
  faehigkeiten?: Faehigkeit[];
  kontext?: number | null;
  parameter_mrd?: number | null;
  parameter_aktiv_mrd?: number | null;
  quantisierung?: string | null;
  zone?: Zone1;
  anfragen_je_minute?: number | null;
  token_ein_je_minute?: number | null;
  token_aus_je_minute?: number | null;
  geprueft?: Faehigkeitsprobe[];
  bild?: Bildsteckbrief | null;
  gemessen?: Messwerte1;
  herkunft?: {
    [k: string]: Quelle;
  };
}
/**
 * Eine Fähigkeit, die die Leitstelle mit einer kleinen Aufgabe geprüft hat (von Hand ausgelöst, Quelle gemessen).
 *
 * This interface was referenced by `Leitstelle`'s JSON-Schema
 * via the `definition` "Faehigkeitsprobe".
 */
export interface Faehigkeitsprobe {
  faehigkeit: Faehigkeit;
  belegt: boolean;
  zeit_s: number;
  meldung: string;
}
/**
 * Was ein Bildmodell annimmt, wie sein Dienst es selbst sagt (übliches Bildformat: `GET /v1/models`, Feld `steckbrief`
 * des Modelleintrags). Die Leitstelle liest ihn nach jedem Start des Dienstes, hält ihn über Neustarts und prüft damit
 * Anfragen, bevor sie den Dienst erreichen.
 *
 * This interface was referenced by `Leitstelle`'s JSON-Schema
 * via the `definition` "Bildsteckbrief".
 */
export interface Bildsteckbrief {
  modell: string;
  name: string;
  aliase?: string[];
  kann_bearbeiten?: boolean;
  vorlagen_max?: number | null;
  vorlagen_min?: number;
  groessen?: Groessenregel | null;
  schritte?: Schrittregel | null;
  anzahl_max?: number | null;
  beschreibung_max_token?: number | null;
  textkodierer?: string | null;
  lizenz?: string | null;
  lizenz_hinweis?: string | null;
  parameter_mrd?: number | null;
  quantisierung?: string | null;
  aufgaben?: {
    [k: string]: Aufgabenvorlage;
  };
  abgerufen_s?: number;
}
/**
 * Welche Bildgrößen ein Bildmodell annimmt: Kanten im Raster, je Kante und für die Fläche eine Grenze.
 *
 * This interface was referenced by `Leitstelle`'s JSON-Schema
 * via the `definition` "Groessenregel".
 */
export interface Groessenregel {
  raster: number;
  kante_min: number;
  kante_max: number;
  pixel_min: number;
  pixel_max: number;
  vorgabe: string;
  empfohlen?: string[];
}
/**
 * Wie viele Schritte ein Bildmodell rechnen kann und wie viele es ohne Angabe rechnet.
 *
 * This interface was referenced by `Leitstelle`'s JSON-Schema
 * via the `definition` "Schrittregel".
 */
export interface Schrittregel {
  vorgabe: number;
  kleinste: number;
  groesste: number;
}
/**
 * Wie ein Bildmodell eine Aufgabe (anweisen, entfernen, fuellen, erweitern) als Anweisung bekommt, wie sein Dienst
 * es sagt: fester Text mit dem Platzhalter `{wunsch}` für die Worte des Nutzers, die Sprache, in die der Wunsch
 * übersetzt wird, und die Signalfarbe der markierten Fläche. Die Leitstelle reicht das nur weiter; zusammensetzen tut
 * die Anwendung.
 *
 * This interface was referenced by `Leitstelle`'s JSON-Schema
 * via the `definition` "Aufgabenvorlage".
 */
export interface Aufgabenvorlage {
  anweisung: string;
  ohne_wunsch?: string | null;
  sprache: string;
  signalfarbe?: [unknown, unknown, unknown] | null;
  beispiel?: Aufgabenbeispiel | null;
}
/**
 * Was ein Bildmodell an einem festen Motiv macht (Portfolio des Bildwerks, ATL-45 des Ateliers): Vorher und Nachher als
 * kleine Bilder (data-URL), dazu die Dauer im Dienst beim Rechnen. Zum Vergleichen der Modelle; die Leitstelle reicht
 * es nur weiter (LS-25).
 *
 * This interface was referenced by `Leitstelle`'s JSON-Schema
 * via the `definition` "Aufgabenbeispiel".
 */
export interface Aufgabenbeispiel {
  motiv?: string;
  ausgang?: string | null;
  vorher: string;
  nachher: string;
  dauer_s?: number | null;
}
/**
 * Aus den jüngsten fertigen Aufträgen des Modells (Mittelwerte als Median, Ladezeit als gleitender Mittelwert).
 *
 * This interface was referenced by `Leitstelle`'s JSON-Schema
 * via the `definition` "leitstelle__protokoll__steckbrief__Messwerte".
 */
export interface Messwerte1 {
  auftraege?: number;
  rechenzeit_s?: number | null;
  erstes_stueck_s?: number | null;
  token_je_s?: number | null;
  ladezeit_s?: number | null;
}
/**
 * This interface was referenced by `Leitstelle`'s JSON-Schema
 * via the `definition` "AuftragSicht".
 */
export interface AuftragSicht {
  kennung: string;
  anwendung: string;
  faehigkeit: Faehigkeit;
  prioritaet: number;
  titel: string;
  zustand: Auftragszustand;
  begruendung: string;
  modell: string | null;
  familie_wunsch: string | null;
  dienst: string | null;
  knoten: string | null;
  extern: boolean;
  eingang_s: number;
  start_s: number | null;
  voraussichtlich_s: number | null;
  umgeleitet: number;
  auslaufend: boolean;
  art: Auftragsart;
  wichtig: boolean;
  schritte: Schritt[];
}
/**
 * Ein Eintrag der Zeitleiste eines Auftrags: Zustand und Begründung, wie die Leitstelle sie sah.
 *
 * This interface was referenced by `Leitstelle`'s JSON-Schema
 * via the `definition` "Schritt".
 */
export interface Schritt {
  zeit_s: number;
  zustand: Auftragszustand;
  text: string;
}
/**
 * This interface was referenced by `Leitstelle`'s JSON-Schema
 * via the `definition` "AnwendungSicht".
 */
export interface AnwendungSicht {
  kennung: string;
  name: string;
  prioritaet: number;
  faehigkeiten: Faehigkeit[];
  zonen: Zone[];
  extern_erlaubt: boolean;
  gleichzeitig: number;
  docker_projekte: string[];
  bildarchiv: boolean;
  schleifenwaechter: boolean;
  gesperrt: boolean;
  sperrgrund: string;
  angelegt_s: number;
}
/**
 * Offenes Prüffenster (LS-20): wer durchkommt, bis wann, Probewerte.
 *
 * This interface was referenced by `Leitstelle`'s JSON-Schema
 * via the `definition` "PruefungSicht".
 */
export interface PruefungSicht {
  anwendung: string;
  anwendung_kennung: string;
  seit_s: number;
  bis_s: number;
  grund: string;
  durchlass: Faehigkeit[];
  akku_probe: {
    [k: string]: number;
  };
}
/**
 * Der Anschluss in der Oberfläche.
 *
 * This interface was referenced by `Leitstelle`'s JSON-Schema
 * via the `definition` "UebersetzerSicht".
 */
export interface UebersetzerSicht {
  adresse: string;
  zustand: Dienstzustand;
  meldung?: string;
  version?: string;
  texte?: number;
  platte_mb?: number;
}
/**
 * This interface was referenced by `Leitstelle`'s JSON-Schema
 * via the `definition` "Massnahme".
 */
export interface Massnahme {
  kennung: string;
  art: Massnahmenart;
  zustand: Massnahmenzustand;
  regel: string;
  zeit_s: number;
  grund: string;
  gewinn_s: number;
  aufwand_s: number;
  schritte: string[];
  auftraege: string[];
  knoten: string | null;
  modell: string | null;
  richtung: string | null;
  bewegungen: string[];
}
/**
 * This interface was referenced by `Leitstelle`'s JSON-Schema
 * via the `definition` "Meldung".
 */
export interface Meldung {
  zeit_s: number;
  text: string;
}
/**
 * This interface was referenced by `Leitstelle`'s JSON-Schema
 * via the `definition` "AuftragEintrag".
 */
export interface AuftragEintrag {
  kennung: string;
  anwendung: string;
  faehigkeit: Faehigkeit;
  prioritaet: Prioritaet1;
  titel: string;
  zustand: Auftragszustand;
  grund: string | null;
  begruendung: string;
  festes_modell: string | null;
  familie: string | null;
  modell_name: string | null;
  dienst: string | null;
  knoten: string | null;
  extern: boolean;
  umgeleitet: number;
  eingang_s: number;
  start_s: number | null;
  ende_s: number | null;
  erstes_stueck_s: number | null;
  token_ein: number | null;
  token_aus: number | null;
  teilergebnis_zeichen: number;
  weg: string;
  schritte: Schritt[];
  arbeit: string | null;
}
/**
 * This interface was referenced by `Leitstelle`'s JSON-Schema
 * via the `definition` "Erkennung".
 */
export interface Erkennung {
  erreichbar: boolean;
  steuerbar: boolean;
  meldung: string;
  art: Adapterart;
  adresse: string;
  rechnername: string | null;
  knoten_vorschlag: string | null;
  name_vorschlag: string;
  modelle: ModellBericht[];
}
/**
 * This interface was referenced by `Leitstelle`'s JSON-Schema
 * via the `definition` "ModellBericht".
 */
export interface ModellBericht {
  schluessel: string;
  name: string;
  aufgabe: string;
  faehigkeiten: Faehigkeit[];
  gb: number;
  parameter_mrd: number | null;
  geladen: boolean;
  instanzen: string[];
  plaetze: number | null;
  plaetze_je_anwendung: number | null;
  kontext: number | null;
  einbettung: boolean;
  gb_jetzt: number | null;
  schutz: boolean | null;
  aktiv: boolean;
  selbstauskunft: Selbstauskunft;
  familie: string | null;
  instanzen_hoechstens: number;
  sperre: string | null;
  fehlt: string | null;
}
/**
 * Was ein Dienst über sich oder sein Modell sagt (PROTOKOLL 4.8): wofür er gemacht ist. Leer heißt: sagt nichts.
 *
 * This interface was referenced by `Leitstelle`'s JSON-Schema
 * via the `definition` "Selbstauskunft".
 */
export interface Selbstauskunft {
  zweck?: string;
  eignung?: Eignung[];
  sprachen?: string[];
  quantisierung?: string | null;
}
/**
 * Eine Zeile der Vorschau "Speicher freigeben".
 *
 * This interface was referenced by `Leitstelle`'s JSON-Schema
 * via the `definition` "Freigabe".
 */
export interface Freigabe {
  modell: string;
  name: string;
  gb: number;
  darf: boolean;
  grund: string;
}
/**
 * This interface was referenced by `Leitstelle`'s JSON-Schema
 * via the `definition` "KnotenEintrag".
 */
export interface KnotenEintrag {
  kennung: string;
  name: string;
  adresse: string;
  zone: Zone2;
  speicher_gb: number;
  system_gb: number;
  budget_fest_gb: number | null;
  hintergrund_von: number | null;
  hintergrund_bis: number | null;
  bevorzugt_fuer: Faehigkeit[];
  agent_fingerabdruck: string | null;
  agent_geheim: string | null;
}
/**
 * This interface was referenced by `Leitstelle`'s JSON-Schema
 * via the `definition` "PruefEintrag".
 */
export interface PruefEintrag {
  zeit_s: number;
  wer: string;
  was: string;
  gegenstand: string;
}
/**
 * Abgeschlossene Aufträge in einem Zeitraum (Übersicht: heute).
 *
 * This interface was referenced by `Leitstelle`'s JSON-Schema
 * via the `definition` "Kennzahlen".
 */
export interface Kennzahlen {
  ab_s: number;
  fertig: number;
  fehler: number;
  abgebrochen: number;
  abgelehnt: number;
  wartezeit_mittel_s: number | null;
  erstes_stueck_mittel_s: number | null;
}
/**
 * This interface was referenced by `Leitstelle`'s JSON-Schema
 * via the `definition` "Umschlag".
 */
export interface Umschlag {
  protokoll: string;
  art: string;
  id: string;
  zeit: string;
  von: string;
  an: string;
  bezug: string | null;
  nutzlast: {
    [k: string]: unknown;
  };
}
/**
 * Ein Laden oder Entladen als Rohdatum, damit sich Fristen und Regeln aus dem Verlauf einstellen lassen
 * (ZUSAMMENSPIEL Z2). `zeit_s` ist der Beginn beim Dienst, `dauer_s` bis zur Antwort.
 *
 * This interface was referenced by `Leitstelle`'s JSON-Schema
 * via the `definition` "Bewegung".
 */
export interface Bewegung {
  zeit_s: number;
  richtung: Richtung;
  familie: string;
  name: string;
  knoten: string | null;
  gb: number;
  dauer_s: number;
  ausgang: Ausgang;
  meldung: string;
}
/**
 * Alle Gruppen mit ihren Maßnahmen und Werten, je mit Vorgabe ab Werk und Grenzen für Änderungen von Hand.
 *
 * This interface was referenced by `Leitstelle`'s JSON-Schema
 * via the `definition` "RegelwerkSicht".
 */
export interface RegelwerkSicht {
  gruppen: RegelgruppeSicht[];
}
/**
 * This interface was referenced by `Leitstelle`'s JSON-Schema
 * via the `definition` "RegelgruppeSicht".
 */
export interface RegelgruppeSicht {
  gruppe: Regelgruppe;
  titel: string;
  erklaerung: string;
  szenarien: SzenarioSicht[];
  werte: RegelwertSicht[];
}
/**
 * This interface was referenced by `Leitstelle`'s JSON-Schema
 * via the `definition` "SzenarioSicht".
 */
export interface SzenarioSicht {
  art: Massnahmenart;
  titel: string;
  erklaerung: string;
  an: boolean;
  vorgabe: boolean;
}
/**
 * This interface was referenced by `Leitstelle`'s JSON-Schema
 * via the `definition` "RegelwertSicht".
 */
export interface RegelwertSicht {
  feld: string;
  titel: string;
  erklaerung: string;
  einheit: Einheit;
  wert:
    | boolean
    | number
    | string
    | string[]
    | {
        [k: string]: number;
      };
  vorgabe:
    | boolean
    | number
    | string
    | string[]
    | {
        [k: string]: number;
      };
  min: number | null;
  max: number | null;
  schritt: number | null;
  wahl: Wahl[];
  szenario: Massnahmenart | null;
}
/**
 * This interface was referenced by `Leitstelle`'s JSON-Schema
 * via the `definition` "Wahl".
 */
export interface Wahl {
  wert: string | number;
  wort: string;
}
/**
 * This interface was referenced by `Leitstelle`'s JSON-Schema
 * via the `definition` "Probenergebnis".
 */
export interface Probenergebnis {
  familie: string;
  name: string;
  faehigkeit: Faehigkeit;
  ausgang: Probenausgang;
  meldung: string;
}
/**
 * This interface was referenced by `Leitstelle`'s JSON-Schema
 * via the `definition` "KnotenDaten".
 */
export interface KnotenDaten {
  name: string;
  adresse: string;
  speicher_gb: number;
  zone?: Zone3;
  system_gb?: number;
  budget_fest_gb?: number | null;
  hintergrund_von?: number | null;
  hintergrund_bis?: number | null;
  bevorzugt_fuer?: Faehigkeit[] | null;
}
/**
 * This interface was referenced by `Leitstelle`'s JSON-Schema
 * via the `definition` "DienstDaten".
 */
export interface DienstDaten {
  adresse: string;
  name?: string | null;
  zugang?: string | null;
  knoten?: string | null;
  neuer_knoten?: KnotenDaten | null;
  extern?: boolean;
  plaetze?: number;
  anfragen_je_minute?: number | null;
  token_ein_je_minute?: number | null;
  token_aus_je_minute?: number | null;
  abgleich_s?: number | null;
  einbettung_instanzen?: number;
  einbettung_spielraum_gb?: number;
}
/**
 * Was sich an einem Dienst von Hand ändern lässt. None lässt ein Feld, wie es ist; ein Wert gleich dem bisherigen
 * gilt nicht als Änderung. Welche Felder je Art überhaupt einstellbar sind, sagt `AENDERBAR`.
 *
 * This interface was referenced by `Leitstelle`'s JSON-Schema
 * via the `definition` "DienstAenderung".
 */
export interface DienstAenderung {
  name?: string | null;
  adresse?: string | null;
  zugang?: string | null;
  plaetze?: number | null;
  anfragen_je_minute?: number | null;
  token_ein_je_minute?: number | null;
  token_aus_je_minute?: number | null;
  abgleich_s?: number | null;
  einbettung_instanzen?: number | null;
  einbettung_spielraum_gb?: number | null;
}
/**
 * This interface was referenced by `Leitstelle`'s JSON-Schema
 * via the `definition` "AnwendungDaten".
 */
export interface AnwendungDaten {
  name: string;
  prioritaet?: Prioritaet2;
  faehigkeiten?: Faehigkeit[];
  zonen?: Zone[];
  extern_erlaubt?: boolean;
  gleichzeitig?: number;
  /**
   * ein Bildarchiv: holt erzeugte Bilder anderer Anwendungen ab (Bildablage, PROTOKOLL 6.3); fehlt die Angabe, bleibt es beim Ändern, wie es war
   */
  bildarchiv?: boolean | null;
  /**
   * Antwortströme auf Satzschleifen prüfen und abbrechen; aus für Anwendungen, bei denen Wiederholung richtig ist (Übersetzen von Daten); fehlt die Angabe, bleibt es beim Ändern, wie es war
   */
  schleifenwaechter?: boolean | null;
  /**
   * ihre Container im Docker-Rechner eines Rechners: Compose-Projekte oder Containernamen; deren Last zählt nicht, solange sie Hintergrundarbeit hat
   *
   * @maxItems 32
   */
  docker_projekte?: string[];
}
/**
 * Von Hand eingetragen, was ein Dienst nicht selbst über ein Modell sagt (PROTOKOLL 4.8); gilt je Modellfamilie
 * und geht der Auskunft des Dienstes vor. Leere Felder lassen die Auskunft des Dienstes stehen.
 *
 * This interface was referenced by `Leitstelle`'s JSON-Schema
 * via the `definition` "SteckbriefEintrag".
 */
export interface SteckbriefEintrag {
  familie: string;
  zweck?: string;
  eignung?: Eignung[];
  sprachen?: string[];
  parameter_aktiv_mrd?: number | null;
}
/**
 * Eigene Ruhezeit einer Modellfamilie (HELF-521): so lange nach dem letzten Auftrag bleibt sie geladen, statt "Entladen
 * nach" aus dem Regelwerk. Ohne Sekunden gilt wieder die Vorgabe des Regelwerks.
 *
 * This interface was referenced by `Leitstelle`'s JSON-Schema
 * via the `definition` "RuhezeitEintrag".
 */
export interface RuhezeitEintrag {
  familie: string;
  sekunden?: number | null;
}
/**
 * Von Hand: einzelne Werte und Schalter; was fehlt, bleibt.
 *
 * This interface was referenced by `Leitstelle`'s JSON-Schema
 * via the `definition` "RegelwerkAenderung".
 */
export interface RegelwerkAenderung {
  werte?: {
    [k: string]:
      | boolean
      | number
      | string
      | string[]
      | {
          [k: string]: number;
        };
  };
  szenarien_an?: {
    [k: string]: boolean;
  };
}
