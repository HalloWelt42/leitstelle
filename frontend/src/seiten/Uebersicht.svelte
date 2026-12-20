<script lang="ts">
  import { api } from '../lib/api';
  import { dauer, uhrzeit } from '../lib/format';
  import { kanal } from '../lib/kanal.svelte';
  import { tun } from '../lib/meldung.svelte';
  import type { AuftragEintrag, AuftragSicht, Kennzahlen, Lagebild } from '../lib/typen.gen';
  import { weg } from '../lib/weg.svelte';
  import { AUFTRAGSZUSTAND, FAEHIGKEIT, HINTERGRUNDSTUFE, KNOTENZUSTAND, LAGE, MASSNAHME, PRIORITAET, knotenzustand } from '../lib/wort';
  import AnbieterModelle from '../teile/AnbieterModelle.svelte';
  import Laeuferlast from '../teile/Laeuferlast.svelte';
  import Netzbild from '../teile/Netzbild.svelte';
  import Speicherleiste from '../teile/Speicherleiste.svelte';
  import StoppDialog from '../teile/StoppDialog.svelte';
  import Zustand from '../teile/Zustand.svelte';

  let { bild }: { bild: Lagebild } = $props();

  let kennzahlen = $state<Kennzahlen | null>(null);
  let zuletzt = $state<AuftragEintrag[]>([]);
  const NACHLEUCHTEN_MS = 6000;
  let stoppen = $state<AuftragSicht | null>(null);
  let jetzt = $state(kanal.jetzt());

  // Tageskennzahlen beim Öffnen und nach jedem Auftragsende neu
  $effect(() => {
    kanal.verlaufStand;
    api.kennzahlen().then((k) => (kennzahlen = k)).catch(() => {});
    api.auftraege(0, 6).then((s) => (zuletzt = s.eintraege)).catch(() => {});
  });
  // Anwendungen mit Bewegung in den letzten Sekunden: das Netzbild lässt sie nachleuchten
  const kuerzlich = $derived(Object.fromEntries(Object.entries(kanal.aktivitaet).filter(([, b]) => (jetzt - kanal.versatz) * 1000 - b.zeit < NACHLEUCHTEN_MS)));
  $effect(() => {
    const t = setInterval(() => (jetzt = kanal.jetzt()), 1000);
    return () => clearInterval(t);
  });

  const laufend = $derived(bild.auftraege.filter((a) => a.zustand === 'laeuft'));
  const wartend = $derived(bild.auftraege.filter((a) => a.zustand !== 'laeuft'));
  const aufSpeicher = $derived(wartend.filter((a) => a.zustand === 'wartet_speicher').length);
  const aufRuhe = $derived(wartend.filter((a) => a.zustand === 'wartet_ruhe').length);
  const erreichbar = $derived(bild.knoten.filter((k) => k.erreichbar));
  const namen = (z: string) => bild.knoten.filter((k) => knotenzustand(k) === z).map((k) => k.name);
  const anwendung = (k: string) => bild.anwendungen.find((a) => a.kennung === k)?.name ?? 'unbekannt';
  const knotenName = (k: string | null) => bild.knoten.find((x) => x.kennung === k)?.name ?? (k ? 'Extern' : '');
  // Titel ohne den Namen der Anwendung davor: der steht klein daneben ("Fundus Schreibdienst: Einbetten Bücher")
  // Netzbild oben auf der Seite, von Anfang an offen (Entwurf 02); Zuklappen wird über Besuche hinweg gemerkt
  const NETZ_ZU = 'leitstelle.netzbild-zugeklappt';
  let netzOffen = $state(localStorage.getItem(NETZ_ZU) !== 'ja');
  const netzGeklappt = () => (netzOffen ? localStorage.removeItem(NETZ_ZU) : localStorage.setItem(NETZ_ZU, 'ja'));
  const ohneApp = (titel: string, app: string) => { const n = anwendung(app); return titel.startsWith(`${n}: `) ? titel.slice(n.length + 2) : titel; };
  // Modellname statt Kennung: das zugeteilte Modell, sonst das gewünschte nach seiner Familie
  const modellName = (a: AuftragSicht) => (a.modell ? bild.modelle.find((m) => m.kennung === a.modell)?.name ?? a.modell
    : a.familie_wunsch ? bild.modelle.find((m) => m.familie === a.familie_wunsch)?.name ?? a.familie_wunsch : '-');
  const lagesatz = $derived(bild.modus === 'normal' ? LAGE[bild.lage].wort : bild.modus === 'halt' ? 'Gestoppt' : 'Läuft aus');
  // Zugriffe am Leitstand vorbei: nur echte Umgehungen (die Leitstelle selbst auf dem direkten Weg zählt der Kern nicht mit)
  const vorbei = $derived(bild.knoten.filter((k) => k.fremde.umgehungen > 0));
  const umgehungen = $derived(vorbei.reduce((s, k) => s + k.fremde.umgehungen, 0));
  // Last des Läufers und des Rechners (ZUSAMMENSPIEL Z6): Arbeiter ohne Auftrag und gebremster Hintergrund je Rechner
  const mitLast = $derived(bild.knoten.filter((k) => k.last.gemeldet));
  const ohneAuftrag = $derived(bild.knoten.flatMap((k) => k.last.laeufer.filter((p) => p.ohne_auftrag_seit_s != null).map((p) => ({ k, p }))));
  const gebremst = $derived(bild.knoten.filter((k) => k.last.stufe !== 'frei'));
  // Externe Anbieter: ihre Modelle einzeln mit Art, Kontext, Plätzen und Nutzung im Fenster (beim Anbieter wird nichts geladen)
  const externe = $derived(bild.dienste.filter((d) => d.extern));
  const anbietermodelle = (d: string) => bild.modelle.filter((m) => m.dienst === d && !m.zusatz);
  const ausgefuehrt = $derived(bild.massnahmen.filter((m) => m.zustand === 'ausgefuehrt' || m.zustand === 'gesperrt' || m.zustand === 'geplant').slice(0, 6));

  function meldungsart(text: string): string {
    if (/nicht erreichbar|abgelehnt|gescheitert|Fehler/i.test(text)) return 'gefahr';
    if (/Hauptregler|entladen|Flattern|Speicher|Leitstand vorbei/i.test(text)) return 'warnung';
    if (/geladen in|gestartet in|wieder erreichbar|bereit|aufgewacht/i.test(text)) return 'erfolg';
    return '';
  }
</script>

<div class="seiteninhalt seite-uebersicht">
  <div class="rahmen-kopf">
    <div class="seitenkopf">
      <h1>Übersicht</h1>
      <div class="kennzahlen">
        <div class="kennzahl laeuft"><b>{laufend.length}</b><span>laufen</span></div>
        <div class="kennzahl wartet"><b>{wartend.length}</b><span>{wartend.length === 1 ? 'wartet' : 'warten'}</span>{#if aufSpeicher}<small>{aufSpeicher} auf Speicher</small>{/if}{#if aufRuhe}<small>{aufRuhe} auf Ruhe</small>{/if}</div>
        <div class="kennzahl erfolg"><b>{kennzahlen?.fertig ?? '-'}</b><span>heute fertig{kennzahlen?.wartezeit_mittel_s != null ? `, im Mittel ${dauer(kennzahlen.wartezeit_mittel_s)} gewartet` : ''}</span></div>
        <div class="kennzahl fehler"><b>{kennzahlen?.fehler ?? '-'}</b><span>Fehler heute</span>{#if kennzahlen?.abgebrochen}<small>{kennzahlen.abgebrochen} abgebrochen</small>{/if}</div>
        <div class="kennzahl"><b>{erreichbar.length}/{bild.knoten.length}</b><span>Knoten</span>
          {#if namen('nicht_erreichbar').length}<small>{namen('nicht_erreichbar').join(', ')} nicht erreichbar</small>{/if}
          {#if namen('schlaeft').length}<small>{namen('schlaeft').join(', ')} {namen('schlaeft').length === 1 ? 'schläft' : 'schlafen'}</small>{/if}</div>
      </div>
      <div class="aktionen">
        <button class="knopf" onclick={() => tun(() => api.hauptregler(bild.modus, !bild.hintergrund_erlaubt), bild.hintergrund_erlaubt ? 'Hintergrund angehalten' : 'Hintergrund läuft wieder')}
                title="Alle Aufträge der Priorität Hintergrund anhalten oder wieder laufen lassen; interaktive Anwendungen behalten Vorrang">
          <i class="fa-solid {bild.hintergrund_erlaubt ? 'fa-pause' : 'fa-play'}"></i> {bild.hintergrund_erlaubt ? 'Hintergrund anhalten' : 'Hintergrund fortsetzen'}</button>
      </div>
      {#if bild.lage !== 'ruhig' || bild.modus !== 'normal'}
        <span class="unterzeile lagezeile" title={bild.lage_grund}><b>{lagesatz}:</b> {bild.modus === 'normal' ? bild.lage_grund : bild.modus === 'halt' ? 'nichts wird gerechnet.' : 'laufende Aufträge enden, Neues wartet.'}</span>
      {/if}
    </div>
  </div>

  <div class="rollfeld">
    {#if umgehungen}
      <div class="hinweis warnung"><i class="fa-solid fa-user-secret"></i>
        <span><b>{umgehungen} {umgehungen === 1 ? 'Zugriff' : 'Zugriffe'} am Leitstand vorbei</b> auf {vorbei.map((k) => k.name).join(', ')}:
          Programme greifen auf Modelle zu, ohne über die Leitstelle zu gehen.</span>
        <span class="rechts"><a class="knopf klein" href={weg.pfad('knoten')} onclick={(e) => weg.klick(e, 'knoten')}
                                title="Unter Knoten steht je Rechner, wer, mit welchem Prozess und aus welchem Ordner">Ansehen</a></span></div>
    {/if}
    {#if ohneAuftrag.length}
      <div class="hinweis warnung"><i class="fa-solid fa-microchip"></i>
        <span><b>{ohneAuftrag.length} {ohneAuftrag.length === 1 ? 'Arbeiter des Läufers rechnet' : 'Arbeiter des Läufers rechnen'} ohne Auftrag</b>:
          {ohneAuftrag.map(({ k, p }) => `${p.name} auf ${k.name} seit ${dauer(bild.zeit_s - (p.ohne_auftrag_seit_s ?? bild.zeit_s))}`).join(', ')}.
          Die Leitstelle hat dort nichts rechnen lassen.</span>
        <span class="rechts"><a class="knopf klein" href={weg.pfad('knoten')} onclick={(e) => weg.klick(e, 'knoten')}
                                title="Unter Knoten steht je Rechner, welcher Prozess mit welchem Modell, und dort lässt er sich beenden">Ansehen</a></span></div>
    {/if}
    {#each gebremst as k (k.kennung)}
      <div class="hinweis"><i class="fa-solid {HINTERGRUNDSTUFE[k.last.stufe].symbol}"></i>
        <span><b>Hintergrund auf {k.name} {HINTERGRUNDSTUFE[k.last.stufe].wort.toLowerCase()}</b>: {k.last.stufe_grund}. {HINTERGRUNDSTUFE[k.last.stufe].satz}.</span></div>
    {/each}

    {#if bild.knoten.length === 0}
      <div class="leer"><i class="fa-solid fa-plug-circle-plus"></i><h2>Noch kein Anschluss</h2>
        <p>Richte den ersten Modell-Läufer ein: Adresse eingeben, die Leitstelle erkennt Modelle und Fähigkeiten selbst.</p>
        <a class="knopf haupt" href={weg.pfad('anschluss')} onclick={(e) => weg.klick(e, 'anschluss')}><i class="fa-solid fa-plus"></i> Anschluss hinzufügen</a></div>
    {:else}
      <section class="block">
        <details class="aufklapp netzbild" bind:open={netzOffen} ontoggle={netzGeklappt}>
          <summary><h2>Netzbild</h2><span class="rechts">wer gerade mit wem arbeitet
            <span class="netz-legende"><i class="strich laeuft"></i>rechnet <i class="strich wartet"></i>wartet · Farbe = Fähigkeit</span></span></summary>
          <div class="inhalt">{#if netzOffen}<Netzbild {bild} {kuerzlich} />{/if}</div>
        </details>
      </section>
      <section class="block">
        <div class="blockkopf"><h2>Speicher je Rechner</h2>
          <span class="rechts">{#each bild.knoten.filter((k) => !k.erreichbar) as k (k.kennung)}<span>{k.name} {KNOTENZUSTAND[knotenzustand(k)].satz}</span>{/each}
            <a href={weg.pfad('modelle')} onclick={(e) => weg.klick(e, 'modelle')}>zu den Modellen <i class="fa-solid fa-arrow-right"></i></a></span></div>
        <Speicherleiste knoten={erreichbar} modelle={bild.modelle} />
      </section>
    {/if}

    <div class="zwei-spalten">
      <div class="links">
        <section class="block">
          <div class="blockkopf"><h2>Läuft und wartet</h2>
            <span class="rechts"><a href={weg.pfad('auftraege')} onclick={(e) => weg.klick(e, 'auftraege')}>alle Aufträge <i class="fa-solid fa-arrow-right"></i></a></span></div>
          {#if laufend.length + wartend.length}
            <table class="dicht">
              <thead><tr><th>Auftrag</th><th>Modell</th><th>Rechner</th><th class="r">Seit</th><th>Priorität</th><th class="eng"></th></tr></thead>
              <tbody>
                {#each [...laufend, ...wartend] as a (a.kennung)}
                  {@const f = FAEHIGKEIT[a.faehigkeit]}
                  {@const laeuft = a.zustand === 'laeuft'}
                  <tr>
                    <td><span class="mit-symbol"><span class="fs" style:--fs-farbe={f.farbe} title={f.wort}><i class="fa-solid {f.symbol}"></i></span>
                      <span><a class="n titel" href={weg.pfad('auftraege', a.kennung)} onclick={(e) => weg.klick(e, 'auftraege', a.kennung)}>{ohneApp(a.titel, a.anwendung) || f.wort}</a><span class="neben">{anwendung(a.anwendung)}</span>
                      {#if a.umgeleitet}<i class="fa-solid fa-route leise" title="Von der Selbststeuerung umgeleitet"></i>{/if}</span></span></td>
                    <td>{modellName(a)}</td>
                    <td class="kein-umbruch">{knotenName(a.knoten) || '-'}</td>
                    <td class="r zahl">{dauer(jetzt - (laeuft ? (a.start_s ?? jetzt) : a.eingang_s))}</td>
                    <td>{#if laeuft}{PRIORITAET[a.prioritaet].wort}{:else}<span class="zst wartet zwei-zeilen" title={a.begruendung}>{AUFTRAGSZUSTAND[a.zustand].wort}{a.voraussichtlich_s != null ? `, etwa ${dauer(a.voraussichtlich_s)}` : ''}</span>{/if}</td>
                    <td class="tun-spalte"><button class="knopf ohne symbol klein gefahr" onclick={() => (stoppen = a)} title={laeuft ? 'Stoppen: auslaufen lassen oder sofort abbrechen' : 'Verwerfen: die Anwendung bekommt eine Abbruchnachricht'}>
                      <i class="fa-solid {laeuft ? 'fa-stop' : 'fa-xmark'}"></i></button></td>
                  </tr>
                {/each}
              </tbody>
            </table>
          {:else}
            <p class="satz leise">Gerade rechnet nichts. Aufträge erscheinen hier, sobald eine Anwendung über die Leitstelle anfragt.</p>
          {/if}
          <details class="aufklapp">
            <summary>Zuletzt fertig <span class="rechts">{zuletzt.length}</span></summary>
            <div class="inhalt">
              <table class="dicht">
                <tbody>
                  {#each zuletzt as e (e.kennung)}
                    {@const f = FAEHIGKEIT[e.faehigkeit]}
                    <tr><td><span class="mit-symbol"><span class="fs" style:--fs-farbe={f.farbe} title={f.wort}><i class="fa-solid {f.symbol}"></i></span>
                      <span><a class="n titel" href={weg.pfad('auftraege', e.kennung)} onclick={(ev) => weg.klick(ev, 'auftraege', e.kennung)}>{ohneApp(e.titel, e.anwendung) || f.wort}</a><span class="neben">{anwendung(e.anwendung)}</span></span></span></td>
                      <td>{e.modell_name ?? ''}</td><td><Zustand art="auftrag" wert={e.zustand} /></td>
                      <td class="r zahl">{uhrzeit(e.ende_s, true)}</td><td class="r zahl">{e.start_s && e.ende_s ? dauer(e.ende_s - e.start_s) : '-'}</td></tr>
                  {:else}
                    <tr><td class="unter">Noch nichts fertig.</td></tr>
                  {/each}
                </tbody>
              </table>
            </div>
          </details>
        </section>
      </div>

      <div class="rechts-spalte">
        {#if mitLast.length}
          <section class="block">
            <div class="blockkopf"><h2>Rechnerlast</h2></div>
            <div class="inhalt lastliste">{#each mitLast as k (k.kennung)}<Laeuferlast knoten={k} regelwerk={bild.regelwerk} jetzt={bild.zeit_s} knapp titel={k.name} />{/each}</div>
          </section>
        {/if}
        {#if externe.length}
          <section class="block">
            <div class="blockkopf"><h2>Externe Anbieter</h2><span class="rechts">rechnen beim Anbieter</span></div>
            <div class="inhalt lastliste">
              {#each externe as d (d.kennung)}
                <div class="anbieter-kopf"><b>{d.name}</b>{#if d.zustand !== 'bereit'}<Zustand art="dienst" wert={d.zustand} />{/if}</div>
                <AnbieterModelle dienst={d} modelle={anbietermodelle(d.kennung)} {jetzt} knapp />
              {/each}
            </div>
          </section>
        {/if}
        <section class="block">
          <div class="blockkopf"><h2>Maßnahmen</h2><span class="rechts">{bild.automatik === 'selbst' ? 'handelt selbst' : bild.automatik === 'vorschlagen' ? 'schlägt vor' : 'aus'}</span></div>
          <div class="inhalt meldungen">
            {#each ausgefuehrt as m (m.kennung)}
              <div class="m" class:warnung={m.zustand === 'gesperrt'} class:signal={m.zustand === 'ausgefuehrt'}>
                <span class="zeit zahl">{uhrzeit(m.zeit_s)}</span><i class="fa-solid {MASSNAHME[m.art].symbol}"></i>
                <span title={m.schritte.join(' > ')}>{m.zustand === 'gesperrt' ? 'Gesperrt: ' : m.zustand === 'geplant' ? 'Vorschlag: ' : ''}{m.grund || MASSNAHME[m.art].wort}</span></div>
            {:else}
              <p class="leise klein">Noch keine Maßnahme. Die Leitstelle schichtet um, sobald ein Auftrag wartet und es sich nach Messung lohnt.</p>
            {/each}
          </div>
        </section>
        <section class="block">
          <div class="blockkopf"><h2>Meldungen</h2><span class="rechts"><a href={weg.pfad('protokoll')} onclick={(e) => weg.klick(e, 'protokoll')}>Protokoll <i class="fa-solid fa-arrow-right"></i></a></span></div>
          <div class="inhalt meldungen">
            {#each bild.meldungen.slice(0, 8) as m, i (i)}
              <div class="m {meldungsart(m.text)}"><span class="zeit zahl">{uhrzeit(m.zeit_s)}</span><i class="fa-solid fa-circle-dot"></i><span>{m.text}</span></div>
            {:else}
              <p class="leise klein">Noch keine Meldungen.</p>
            {/each}
          </div>
        </section>
      </div>
    </div>

  </div>
</div>

{#if stoppen}<StoppDialog auftrag={stoppen} schliessen={() => (stoppen = null)} />{/if}

<style>
  .seite-uebersicht .rollfeld { display: flex; flex-direction: column; gap: var(--a4); }
  .seite-uebersicht :global(.block + .block) { margin-top: 0; }
  .lagezeile b { color: var(--warn); }
  .zwei-spalten { display: grid; grid-template-columns: minmax(0, 1.6fr) minmax(320px, 1fr); gap: var(--a4); align-items: start; }
  .rechts-spalte { display: flex; flex-direction: column; gap: var(--a4); min-width: 0; }
  .links { min-width: 0; }
  .lastliste { display: flex; flex-direction: column; gap: var(--a3); }
  .anbieter-kopf { display: flex; flex-wrap: wrap; align-items: center; gap: var(--a2); }
  .titel { color: var(--text); }
  .netzbild > summary h2 { margin: 0; font-size: var(--klein); text-transform: uppercase; letter-spacing: 0.06em; color: var(--text-2); font-weight: 700; }
  .netz-legende { display: inline-flex; align-items: center; gap: 6px; margin-left: var(--a3); color: var(--text-3); }
  .strich { display: inline-block; width: 22px; height: 2.5px; background: repeating-linear-gradient(90deg, var(--akzent) 0 6px, transparent 6px 10px); }
  .strich.wartet { background: repeating-linear-gradient(90deg, var(--himmel) 0 2.5px, transparent 2.5px 6px); }
  .seite-uebersicht :global(.meldungen .m) { padding-block: 4px; }
  @media (max-width: 1240px) { .zwei-spalten { grid-template-columns: minmax(0, 1fr); } }
</style>
