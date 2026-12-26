<script lang="ts">
  import { api, type FreigabePlan } from '../lib/api';
  import { dauer, gb, uhrzeit, zahl } from '../lib/format';
  import { kanal } from '../lib/kanal.svelte';
  import { tun } from '../lib/meldung.svelte';
  import { belegtGb } from '../lib/speicher';
  import type { Eignung, Lagebild, ModellSicht } from '../lib/typen.gen';
  import { EIGNUNG, FAEHIGKEIT, MODELLZUSTAND, QUELLE, bildregeln, parameterText } from '../lib/wort';
  import { weg } from '../lib/weg.svelte';
  import Dialog from '../teile/Dialog.svelte';
  import Faehigkeiten from '../teile/Faehigkeiten.svelte';
  import Speicherleiste from '../teile/Speicherleiste.svelte';

  let { bild }: { bild: Lagebild } = $props();

  // Filter: alle, im Speicher, ein Rechner (Kennung) oder extern; dazu die Suche im Namen
  let filter = $state<string>('alle');
  let suche = $state('');
  let offen = $state<string | null>(null);
  let frage = $state<{ modell: ModellSicht; laden: boolean } | null>(null);
  let freigabeOffen = $state(false);
  let freigabeKnoten = $state<string | null>(null);
  let plan = $state<FreigabePlan | null>(null);
  let ruhezeitMin = $state<number | null>(null);
  let jetzt = $state(kanal.jetzt());
  // Steckbrief von Hand: leere Felder lassen die Auskunft des Dienstes stehen (PROTOKOLL 4.8)
  let steckbrief = $state<{ kennung: string; familie: string; zweck: string; eignung: Eignung[]; sprachen: string; aktiv: number | null } | null>(null);
  const EIGNUNGEN = Object.keys(EIGNUNG) as Eignung[];
  const vonHand = (m: ModellSicht, feld: string) => m.steckbrief.herkunft?.[feld] === 'hand';

  $effect(() => {
    const t = setInterval(() => (jetzt = kanal.jetzt()), 5000);
    return () => clearInterval(t);
  });

  const knotenName = (k: string | null) => bild.knoten.find((x) => x.kennung === k)?.name ?? 'Extern';
  const dienst = (k: string) => bild.dienste.find((d) => d.kennung === k);
  const extern = (m: ModellSicht) => !!dienst(m.dienst)?.extern;
  const steuerbar = (m: ModellSicht) => !!dienst(m.dienst)?.steuerbar && !extern(m);
  const programm = (m: ModellSicht) => dienst(m.dienst)?.art === 'agent';
  const imSpeicher = $derived(bild.modelle.filter((m) => m.zustand !== 'frei' && !extern(m)));
  const rechnen = $derived(bild.modelle.filter((m) => m.zustand === 'rechnet'));
  const geschuetzt = $derived(bild.modelle.filter((m) => m.geschuetzt));
  const gesperrt = $derived(bild.modelle.filter((m) => m.ladesperre_bis_s && m.ladesperre_bis_s > jetzt));
  const knotenMit = $derived(bild.knoten.filter((k) => bild.modelle.some((m) => m.knoten === k.kennung && !extern(m))));
  const hatExtern = $derived(bild.dienste.some((d) => d.extern));
  const wartenAuf = (m: ModellSicht) => bild.auftraege.filter((a) => a.zustand !== 'laeuft' && a.familie_wunsch === m.familie).length;
  const nutzer = (m: ModellSicht) => [...new Set(bild.auftraege.filter((a) => a.zustand === 'laeuft' && a.modell === m.kennung).map((a) => a.anwendung))];
  const gesperrtBis = (m: ModellSicht) => { const b = dienst(m.dienst)?.gesperrt_bis_s; return b != null && b > jetzt ? b : null; };

  const passt = (m: ModellSicht) =>
    (filter === 'alle' || (filter === 'speicher' ? m.zustand !== 'frei' && !extern(m) : filter === 'extern' ? extern(m) : m.knoten === filter && !extern(m)))
    && (!suche.trim() || `${m.name} ${m.aufgabe} ${m.familie}`.toLowerCase().includes(suche.trim().toLowerCase()));
  // Gruppen je Rechner, Externe zuletzt; im Speicher zuerst, dann nach Größe
  const gruppen = $derived.by(() => {
    const ordnen = (l: ModellSicht[]) => [...l].sort((a, b) => Number(a.zustand === 'frei') - Number(b.zustand === 'frei') || b.gb - a.gb);
    const liste = knotenMit.map((k) => ({ kennung: k.kennung, name: k.name, alle: bild.modelle.filter((m) => m.knoten === k.kennung && !extern(m)) }));
    if (hatExtern) liste.push({ kennung: 'extern', name: 'Extern', alle: bild.modelle.filter(extern) });
    return liste.map((g) => ({ ...g, sichtbar: ordnen(g.alle.filter(passt)) })).filter((g) => g.sichtbar.length);
  });
  // Name des Dienstes mit seinem Rechner, ohne ihn doppelt zu nennen ("Dienste auf MacBook 32 GB")
  const dienstText = (m: ModellSicht) => {
    const name = dienst(m.dienst)?.name ?? m.dienst;
    const wo = knotenName(m.knoten);
    return extern(m) || name.includes(wo) ? name : `${name} auf ${wo}`;
  };
  const budgetVon = (kennung: string) => bild.knoten.find((k) => k.kennung === kennung)?.budget_gb ?? 0;

  function gemessen(m: ModellSicht): string {
    const g = m.steckbrief.gemessen;
    if (!g || (!g.auftraege && g.ladezeit_s == null)) return 'noch nichts gemessen';
    return [g.ladezeit_s != null ? `Laden ${zahl(g.ladezeit_s)} s` : '', g.rechenzeit_s != null ? `Rechenzeit ${zahl(g.rechenzeit_s)} s` : '',
            g.erstes_stueck_s != null ? `erstes Stück nach ${zahl(g.erstes_stueck_s)} s` : '', g.token_je_s != null ? `${zahl(g.token_je_s)} Token je Sekunde` : '',
            g.auftraege ? `aus ${g.auftraege} Aufträgen` : ''].filter(Boolean).join(', ');
  }

  // Sprachen eines Modells kurz (HELF-150): wenige ausgeschrieben, viele als Zahl mit Deutsch und Englisch vorn
  function sprachenKurz(liste: string[]): string {
    if (liste.length <= 6) return liste.join(', ');
    const vorn = ['de', 'en'].filter((k) => liste.includes(k));
    return `${liste.length} Sprachen${vorn.length ? `, darunter ${vorn.join(', ')}` : ''}`;
  }

  function herkunft(m: ModellSicht): string {
    const FELD: Record<string, string> = { parameter_mrd: 'Parameter', parameter_aktiv_mrd: 'Aktive Parameter', geprueft: 'Fähigkeitsprobe' };
    return Object.entries(m.steckbrief.herkunft ?? {}).map(([feld, q]) => `${FELD[feld] ?? feld[0].toUpperCase() + feld.slice(1)}: ${QUELLE[q]}`).join(' · ');
  }

  // Zustand als ein Wort mit dem, was gerade daran hängt (wer rechnet, wie lange schon geladen)
  function zustand(m: ModellSicht): { klasse: string; text: string; titel: string } {
    if (extern(m)) {
      const bis = gesperrtBis(m);
      return bis ? { klasse: 'wartet', text: `gesperrt bis ${uhrzeit(bis, true)}`, titel: 'Nach Überlast (429 oder 5xx) wartet die Leitstelle bis zum Ende der Sperre' }
        : { klasse: m.zustand === 'rechnet' ? 'laeuft' : 'fertig', text: m.zustand === 'rechnet' ? 'rechnet beim Anbieter' : 'beim Anbieter bereit', titel: 'Der Anbieter lädt seine Modelle selbst' };
    }
    const wer = nutzer(m);
    const bild_ = MODELLZUSTAND[m.zustand];
    if (m.zustand === 'rechnet') return { klasse: 'laeuft', text: `rechnet${wer.length ? ` · ${wer.join(', ')}` : ''}`, titel: `${m.auftraege_aktiv} ${m.auftraege_aktiv === 1 ? 'Auftrag läuft' : 'Aufträge laufen'}` };
    if (m.zustand === 'geladen') return { klasse: 'fertig', text: m.letzte_nutzung_s ? `geladen · zuletzt ${kurz(jetzt - m.letzte_nutzung_s)}` : 'geladen', titel: m.geladen_seit_s ? `geladen seit ${uhrzeit(m.geladen_seit_s)}` : '' };
    if (m.zustand === 'laedt') return { klasse: 'wartet', text: programm(m) ? 'startet' : 'lädt', titel: '' };
    const warten = wartenAuf(m);
    return { klasse: 'aus', text: warten ? `nicht geladen · ${warten} ${warten === 1 ? 'wartet' : 'warten'}` : bild_.wort.toLowerCase(), titel: '' };
  }

  // Kurze Zeitangabe für dichte Zeilen: gerade, vor 5 min, vor 2 h
  const kurz = (s: number) => (s < 60 ? 'gerade' : s < 3600 ? `vor ${Math.round(s / 60)} min` : `vor ${Math.round(s / 3600)} h`);

  // Ruhezeit: so lange ohne Auftrag, bis die Leitstelle das Modell freigibt (je Modell einstellbar, sonst die Vorgabe)
  function ruhezeit(m: ModellSicht): { text: string; titel: string } {
    if (extern(m)) return { text: '-', titel: 'Beim Anbieter wird nichts geladen' };
    if (!steuerbar(m)) return { text: 'lädt selbst', titel: 'Dieser Dienst lädt selbst; die Leitstelle steuert seinen Speicher nicht' };
    const wert = m.ruhezeit_eigen ? dauer(m.ruhezeit_s) : `Vorgabe ${dauer(m.ruhezeit_s)}`;
    if (m.geschuetzt) return { text: `${wert} · geschützt`, titel: 'Geschützt: die Leitstelle gibt es nie von selbst frei' };
    if (m.zustand === 'geladen' && m.letzte_nutzung_s) {
      const rest = m.ruhezeit_s - (jetzt - m.letzte_nutzung_s);
      return { text: rest > 0 ? `${wert} · frei in ${dauer(rest)}` : `${wert} · darf weichen`, titel: 'Ohne Auftrag gibt die Leitstelle es nach der Ruhezeit frei' };
    }
    return { text: wert, titel: 'Ohne Auftrag gibt die Leitstelle es nach dieser Zeit frei' };
  }

  function umschalten(m: ModellSicht) {
    offen = offen === m.kennung ? null : m.kennung;
    ruhezeitMin = m.ruhezeit_eigen ? Math.round((m.ruhezeit_s / 60) * 10) / 10 : null;
    steckbrief = null;
  }

  async function ruhezeitSpeichern(m: ModellSicht, vorgabe = false) {
    const sekunden = vorgabe || !ruhezeitMin ? null : Math.round(ruhezeitMin * 60);
    if (await tun(() => api.ruhezeitSetzen({ familie: m.familie, sekunden }), sekunden ? `Ruhezeit ${dauer(sekunden)} für ${m.name}` : `${m.name}: Vorgabe gilt`)) {
      if (vorgabe) ruhezeitMin = null;
    }
  }

  function steckbriefBeginnen(m: ModellSicht) {
    const s = m.steckbrief;
    steckbrief = { kennung: m.kennung, familie: m.familie, zweck: vonHand(m, 'zweck') ? s.zweck ?? '' : '', eignung: vonHand(m, 'eignung') ? [...(s.eignung ?? [])] : [],
                   sprachen: vonHand(m, 'sprachen') ? (s.sprachen ?? []).join(', ') : '', aktiv: vonHand(m, 'parameter_aktiv_mrd') ? s.parameter_aktiv_mrd ?? null : null };
  }

  async function steckbriefSpeichern(leeren = false) {
    if (!steckbrief) return;
    const e = leeren ? { familie: steckbrief.familie, zweck: '', eignung: [], sprachen: [], parameter_aktiv_mrd: null }
      : { familie: steckbrief.familie, zweck: steckbrief.zweck.trim(), eignung: steckbrief.eignung,
          sprachen: steckbrief.sprachen.split(/[\s,]+/).map((x) => x.trim().toLowerCase()).filter(Boolean), parameter_aktiv_mrd: steckbrief.aktiv || null };
    if (await tun(() => api.steckbriefSetzen(e), leeren ? 'Eintrag von Hand entfernt' : 'Steckbrief gespeichert')) steckbrief = null;
  }

  // "Speicher freigeben" aus der Übersicht: /modelle/freigeben öffnet die Vorschau für den vollsten Rechner
  $effect(() => {
    if (weg.teil === 'freigeben' && !freigabeOffen) {
      const k = [...bild.knoten].filter((x) => x.erreichbar).sort((a, b) => b.belegt_anteil - a.belegt_anteil)[0];
      freigabeOffen = true;
      if (k) vorschau(k.kennung);
    }
  });

  async function vorschau(knoten: string) {
    freigabeKnoten = knoten;
    plan = (await tun(() => api.speicherFreigeben(knoten, true))) ?? null;
  }

  function freigabeSchliessen() {
    freigabeOffen = false;
    plan = null;
    freigabeKnoten = null;
    if (weg.teil === 'freigeben') weg.gehe('modelle', null, true);
  }

  async function freigeben() {
    if (!freigabeKnoten || !plan) return;
    const r = await tun(() => api.speicherFreigeben(freigabeKnoten!, false), `${gb(plan.frei_gb)} auf ${knotenName(freigabeKnoten)} werden freigegeben`);
    if (r) freigabeSchliessen();
  }

  // Ein Wortpaar für alles im Speicher (HELF-521): Modelle, Vektorspeicher und Programme werden geladen und freigegeben
  async function bestaetigt() {
    if (!frage) return;
    const { modell, laden } = frage;
    const r = await tun(() => (laden ? api.modellLaden(modell.kennung) : api.modellEntladen(modell.kennung)), `${modell.name} wird ${laden ? 'geladen' : 'freigegeben'}`);
    if (r !== undefined) frage = null;
  }
</script>

{#snippet knopf(m: ModellSicht)}
  {#if extern(m) || !steuerbar(m)}<span class="unter">{extern(m) ? 'beim Anbieter' : 'lädt selbst'}</span>
  {:else if programm(m) && m.geschuetzt && m.zustand !== 'frei'}<span class="unter" title="Laut Dienstdatei darf die Leitstelle ihn nicht freigeben; das geht nur im Maschinenraum des Rechners">nur im Maschinenraum</span>
  {:else if (m.sperre || m.fehlt) && m.zustand === 'frei'}<button class="knopf klein" disabled title={m.sperre ? 'Im Maschinenraum gesperrt: lädt erst, wenn die Sperre dort aufgehoben ist' : 'Das Modell fehlt beim Dienst'}>Laden</button>
  {:else if m.zustand === 'rechnet' || m.zustand === 'laedt'}<button class="knopf klein" disabled title="Rechnet oder lädt gerade; erst danach möglich">Freigeben</button>
  {:else if m.zustand === 'geladen'}<button class="knopf klein" onclick={(e) => { e.stopPropagation(); frage = { modell: m, laden: false }; }} title="Freigeben: gibt {gb(belegtGb(m))} frei">Freigeben</button>
  {:else}<button class="knopf klein" onclick={(e) => { e.stopPropagation(); frage = { modell: m, laden: true }; }} title="Laden: belegt {gb(m.gb)} auf {knotenName(m.knoten)}">Laden</button>{/if}
{/snippet}

<div class="seiteninhalt seite-modelle">
  <div class="rahmen-kopf">
    <div class="seitenkopf">
      <h1>Modelle</h1>
      <div class="kennzahlen">
        <div class="kennzahl"><b>{bild.modelle.length}</b><span>Modelle auf {bild.dienste.length} Diensten</span></div>
        <div class="kennzahl erfolg"><b>{imSpeicher.length}</b><span>im Speicher, {gb(imSpeicher.reduce((s, m) => s + belegtGb(m), 0))}</span></div>
        <div class="kennzahl laeuft"><b>{rechnen.length}</b><span>rechnen</span></div>
        <div class="kennzahl" title="Geschützte weichen nie von selbst"><b>{geschuetzt.length}</b><span>geschützt</span></div>
        {#if gesperrt.length}<div class="kennzahl wartet" title="Der Dienst hat das Laden abgelehnt; neuer Versuch nach einer Pause"><b>{gesperrt.length}</b><span>Laden abgelehnt</span></div>{/if}
      </div>
      <div class="aktionen"><button class="knopf" onclick={() => { freigabeOffen = true; const k = [...bild.knoten].filter((x) => x.erreichbar).sort((a, b) => b.belegt_anteil - a.belegt_anteil)[0]; if (k) vorschau(k.kennung); }}
        title="Gibt auf einem Rechner alles frei, was weichen darf; erst die Vorschau, dann die Bestätigung"><i class="fa-solid fa-broom"></i> Speicher freigeben</button></div>
    </div>
  </div>

  <div class="rollfeld">
    {#if knotenMit.length}
      <section class="block">
        <div class="blockkopf"><h2>Speicher je Rechner</h2><span class="rechts">Budget: so viel dürfen Modelle belegen</span></div>
        <Speicherleiste knoten={knotenMit} modelle={bild.modelle} />
      </section>
    {/if}

    <section class="block tabellen-raum">
      <div class="blockkopf">
        <div class="filter" style="margin: 0">
          <button class="chip" class:aktiv={filter === 'alle'} onclick={() => (filter = 'alle')}>Alle <span class="zaehler">{bild.modelle.length}</span></button>
          <button class="chip" class:aktiv={filter === 'speicher'} onclick={() => (filter = 'speicher')}>Im Speicher <span class="zaehler">{imSpeicher.length}</span></button>
          {#each knotenMit as k (k.kennung)}
            <button class="chip" class:aktiv={filter === k.kennung} onclick={() => (filter = k.kennung)}>{k.name} <span class="zaehler">{bild.modelle.filter((m) => m.knoten === k.kennung && !extern(m)).length}</span></button>
          {/each}
          {#if hatExtern}<button class="chip" class:aktiv={filter === 'extern'} onclick={() => (filter = 'extern')}>Extern</button>{/if}
        </div>
        <div class="rechts"><input class="eingabe suche" type="search" placeholder="Modell suchen" bind:value={suche} aria-label="Modell suchen" /></div>
      </div>
      {#if bild.modelle.length}
        <table class="dicht">
          <thead><tr><th class="eng"></th><th>Modell</th><th class="eng">Fähigkeit</th><th class="r eng">Größe</th><th>Zustand</th><th>Ruhezeit</th><th class="eng"></th></tr></thead>
          <tbody>
            {#each gruppen as g (g.kennung)}
              {@const geladen = g.alle.filter((m) => m.zustand !== 'frei')}
              <tr class="gruppe"><td colspan="7"><b>{g.name}</b>{g.alle.length} Modelle{#if g.kennung !== 'extern'} · {geladen.length} im Speicher · {gb(geladen.reduce((s, m) => s + belegtGb(m), 0))}{/if}</td></tr>
              {#each g.sichtbar as m (m.kennung)}
                {@const z = zustand(m)}
                {@const r = ruhezeit(m)}
                <tr class="eintrag" class:offen={offen === m.kennung} onclick={() => umschalten(m)}>
                  <td class="pfeil"><i class="fa-solid {offen === m.kennung ? 'fa-chevron-down' : 'fa-chevron-right'}"></i></td>
                  <td><span class="n">{m.name}</span><span class="neben">{programm(m) ? (m.aufgabe || dienst(m.dienst)?.name) : parameterText(m.steckbrief) || m.aufgabe}</span>
                    {#if m.geschuetzt}<i class="fa-solid fa-shield-halved schutz" title="Geschützt: die Leitstelle gibt es nie von selbst frei; von Hand geht es"></i>{/if}
                    {#if m.sperre || m.fehlt}<i class="fa-solid fa-ban" style="color: var(--gefahr); margin-left: 6px" title={m.sperre ? `gesperrt: ${m.sperre}` : `Modell fehlt: ${m.fehlt}`}></i>{/if}</td>
                  <td><Faehigkeiten liste={m.faehigkeiten.filter((f) => f !== 'uebersetzen' && f !== 'werkzeug')} /></td>
                  <td class="r"><span class="zahl">{extern(m) || !m.gb ? '-' : gb(m.gb)}</span>{#if !extern(m) && m.gb}<span class="mini" title="Anteil am Budget des Rechners"><span style:width="{Math.min(100, (m.gb / Math.max(budgetVon(m.knoten ?? ''), 1)) * 100)}%"></span></span>{/if}</td>
                  <td><span class="zst {z.klasse}" title={z.titel}>{z.text}</span></td>
                  <td class="unter" title={r.titel}>{r.text}</td>
                  <td class="tun-spalte">{@render knopf(m)}</td>
                </tr>
                {#if offen === m.kennung}
                  <tr class="detail"><td colspan="7">
                    <div class="detailraster">
                      <div><span class="et">Dienst</span>{dienstText(m)}
                        {#if programm(m)}<div class="unter">Programm im Maschinenraum{m.instanzen_hoechstens > 1 ? `, bis zu ${m.instanzen_hoechstens} Instanzen` : ''}</div>
                        {:else if m.instanzen_hoechstens > 1}<div class="unter">bis zu {m.instanzen_hoechstens} Instanzen bei Andrang</div>{/if}
                        {#if m.zusatz}<div class="unter">weitere Instanz, weicht zuerst</div>{/if}
                        {#if m.plaetze > 1}<div class="unter">{m.plaetze} Plätze, {m.belegt} belegt</div>{/if}</div>
                      <div><span class="et">Speicher</span>{#if extern(m)}rechnet beim Anbieter{:else}Bedarf <span class="zahl">{gb(m.gb)}</span>{#if m.gb_jetzt != null}, jetzt <span class="zahl">{gb(m.gb_jetzt)}</span>{/if}{/if}
                        {#if m.zu_gross}<div class="unter" style="color: var(--warn)">{m.zu_gross}</div>{/if}</div>
                      {#if steuerbar(m)}
                        <div><span class="et">Ruhezeit</span>
                          <label class="feld-l zeile-feld"><input class="eingabe kurz" type="number" min="0.5" step="0.5" bind:value={ruhezeitMin} placeholder={m.ruhezeit_s ? String(Math.round(m.ruhezeit_s / 6) / 10) : ''} aria-label="Ruhezeit in Minuten" onclick={(e) => e.stopPropagation()} />
                            <span>min ohne Auftrag, dann freigeben</span></label>
                          <div class="tun" style="margin-top: var(--a2)"><button class="knopf klein" onclick={() => ruhezeitSpeichern(m)} disabled={!ruhezeitMin}>Übernehmen</button>
                            {#if m.ruhezeit_eigen}<button class="knopf klein ohne" onclick={() => ruhezeitSpeichern(m, true)}>Vorgabe</button>{/if}</div>
                          <div class="unter">{m.ruhezeit_eigen ? 'eigene Ruhezeit' : 'leer: Vorgabe "Entladen nach"'} ({dauer(m.ruhezeit_s)})</div></div>
                      {/if}
                      <div><span class="et">Gemessen</span>{gemessen(m)}
                        {#each m.steckbrief.geprueft ?? [] as p (p.faehigkeit)}<div class="unter" title={p.meldung}>{FAEHIGKEIT[p.faehigkeit].wort} {p.belegt ? 'belegt' : 'nicht belegt'}, geprüft {uhrzeit(p.zeit_s)}</div>{/each}</div>
                      <div><span class="et">Steckbrief</span>
                        <div title={herkunft(m)}>{#if m.steckbrief.zweck}<span>{m.steckbrief.zweck}</span>{:else}<span class="unter">kein Zweck angegeben</span>{/if}</div>
                        {#each m.steckbrief.eignung ?? [] as e (e)}<span class="stichwort">{EIGNUNG[e]}</span>{/each}
                        {#if m.steckbrief.sprachen?.length}<span class="stichwort" title={`Sprachen: ${m.steckbrief.sprachen.join(', ')}`}>{sprachenKurz(m.steckbrief.sprachen)}</span>{/if}
                        {#if m.steckbrief.bild}{#each bildregeln(m.steckbrief.bild) as t (t.text)}<span class="stichwort" title={t.titel}>{t.text}</span>{/each}{/if}
                        <div><button class="knopf klein ohne" onclick={() => steckbriefBeginnen(m)} title="Wofür das Modell gemacht ist; geht der Auskunft des Dienstes vor"><i class="fa-solid fa-pen"></i> Ergänzen</button></div></div>
                      {#if m.sperre || m.fehlt || (m.ladesperre_bis_s && m.ladesperre_bis_s > jetzt) || m.gehalten_von}
                        <div><span class="et">Hinweis</span>
                          {#if m.sperre}<div style="color: var(--gefahr)">Im Maschinenraum gesperrt: {m.sperre}</div>{/if}
                          {#if m.fehlt}<div style="color: var(--gefahr)">Modell fehlt: {m.fehlt}</div>{/if}
                          {#if m.ladesperre_bis_s && m.ladesperre_bis_s > jetzt}<div class="akzent">Laden abgelehnt: {m.ladesperre_grund}</div>{/if}
                          {#if m.gehalten_von}<div>bleibt für {m.gehalten_von}</div>{/if}</div>
                      {/if}
                    </div>
                    {#if steckbrief?.kennung === m.kennung}
                      <div class="feldreihe">
                        <label class="feld-l"><span>Zweck <small>{vonHand(m, 'zweck') ? 'von Hand' : m.steckbrief.zweck ? 'leer lässt die Auskunft des Dienstes' : 'der Dienst sagt nichts'}</small></span>
                          <input class="eingabe" bind:value={steckbrief.zweck} maxlength="300" placeholder={vonHand(m, 'zweck') ? '' : m.steckbrief.zweck || 'wofür das Modell gemacht ist, ein Satz'} /></label>
                        <label class="feld-l"><span>Sprachen <small>Kürzel, etwa de, en</small></span><input class="eingabe" bind:value={steckbrief.sprachen} placeholder={(m.steckbrief.sprachen ?? []).join(', ')} /></label>
                        {#if m.parameter_mrd}<label class="feld-l"><span>Aktive Parameter <small>Milliarden je Schritt, für Mischmodelle; leer: {m.steckbrief.parameter_aktiv_mrd != null && !vonHand(m, 'parameter_aktiv_mrd') ? `abgeleitet ${zahl(m.steckbrief.parameter_aktiv_mrd)}` : 'aus dem Namen'}</small></span>
                          <input class="eingabe" type="number" min="0.1" step="0.1" bind:value={steckbrief.aktiv} /></label>{/if}
                      </div>
                      <div class="feld-l" style="margin-top: var(--a3)"><span>Eignung <small>{steckbrief.eignung.length ? 'ersetzt die Angabe des Dienstes' : 'keine gewählt: es gilt die Angabe des Dienstes'}</small></span>
                        <div class="filter">{#each EIGNUNGEN as e (e)}<button class="chip" class:aktiv={steckbrief.eignung.includes(e)}
                          onclick={() => (steckbrief!.eignung = steckbrief!.eignung.includes(e) ? steckbrief!.eignung.filter((x) => x !== e) : [...steckbrief!.eignung, e])}>{EIGNUNG[e]}</button>{/each}</div></div>
                      <div class="tun">
                        <button class="knopf haupt" onclick={() => steckbriefSpeichern()}><i class="fa-solid fa-floppy-disk"></i> Speichern</button>
                        {#if Object.values(m.steckbrief.herkunft ?? {}).includes('hand')}<button class="knopf ohne" onclick={() => steckbriefSpeichern(true)} title="Nur noch die Auskunft des Dienstes">Eintrag von Hand entfernen</button>{/if}
                        <button class="knopf ohne" onclick={() => (steckbrief = null)}>Abbrechen</button></div>
                    {/if}
                  </td></tr>
                {/if}
                {#if frage?.modell.kennung === m.kennung}
                  {@const warten = wartenAuf(m)}
                  <tr class="detail"><td colspan="7">
                    <div class="bestaetigen">
                      <i class="fa-solid fa-triangle-exclamation"></i>
                      <span>{frage.laden ? `${m.name} jetzt laden? Belegt etwa ${gb(m.gb)} auf ${knotenName(m.knoten)}; passt es nicht, lehnt der Dienst ab.`
                        : `${m.name} freigeben? Gibt etwa ${gb(belegtGb(m))} frei.${programm(m) ? ' Wer ihn gerade nutzt, verliert die Verbindung.' : ''}${m.geschuetzt ? ' Geschützt; von Hand geht es trotzdem.' : ''}${warten ? ` ${warten} ${warten === 1 ? 'Auftrag wartet' : 'Aufträge warten'} darauf und muss neu laden.` : ''}`}</span>
                      <div class="rechts"><button class="knopf klein ohne" onclick={() => (frage = null)}>Abbrechen</button>
                        <button class="knopf klein {frage.laden ? 'haupt' : 'gefahr-voll'}" onclick={bestaetigt}>{frage.laden ? 'Ja, laden' : 'Ja, freigeben'}</button></div>
                    </div>
                  </td></tr>
                {/if}
              {/each}
            {:else}
              <tr><td colspan="7" class="unter">Kein Modell passt zu Filter und Suche.</td></tr>
            {/each}
          </tbody>
        </table>
      {:else}
        <div class="leer"><i class="fa-solid fa-brain"></i><h2>Noch keine Modelle</h2><p>Modelle erscheinen, sobald ein Dienst angeschlossen ist; die Leitstelle liest sie dort selbst aus.</p>
          <a class="knopf haupt" href={weg.pfad('anschluss')} onclick={(e) => weg.klick(e, 'anschluss')}><i class="fa-solid fa-plus"></i> Anschluss hinzufügen</a></div>
      {/if}
    </section>
  </div>
</div>

{#if freigabeOffen}
  <Dialog titel="Speicher freigeben" symbol="fa-broom" schliessen={freigabeSchliessen}>
    <p class="satz">Gibt auf einem Rechner alles frei, was weichen darf: geladen, ohne Auftrag, nicht geschützt, Mindestverweildauer vorbei, und niemand wartet darauf.</p>
    <div class="filter" style="margin: var(--a3) 0 0">
      {#each bild.knoten.filter((k) => k.erreichbar) as k (k.kennung)}
        <button class="chip" class:aktiv={freigabeKnoten === k.kennung} onclick={() => vorschau(k.kennung)} title="Vorschau für {k.name}; nichts wird verändert">{k.name}</button>
      {/each}
    </div>
    {#if plan && freigabeKnoten}
      <div class="pruefung">
        {#each plan.plan as f (f.modell)}
          <div class="p"><div><b>{f.name}</b><div class="g">{f.darf ? 'wird freigegeben' : `bleibt: ${f.grund}`}</div></div><span class="zahl" class:akzent={f.darf}>{gb(f.gb)}</span></div>
        {:else}
          <div class="p"><div><b>Nichts im Speicher</b><div class="g">Auf {knotenName(freigabeKnoten)} ist nichts geladen.</div></div></div>
        {/each}
      </div>
    {/if}
    {#snippet knoepfe()}
      <button class="knopf ohne" onclick={freigabeSchliessen}>Schließen</button>
      <button class="knopf haupt" disabled={!plan || plan.frei_gb <= 0} onclick={freigeben}><i class="fa-solid fa-broom"></i> {plan && plan.frei_gb > 0 ? `${gb(plan.frei_gb)} freigeben` : 'Nichts darf weichen'}</button>
    {/snippet}
  </Dialog>
{/if}

<style>
  .seite-modelle .rollfeld { display: flex; flex-direction: column; gap: var(--a4); }
  .seite-modelle .block + .block { margin-top: 0; }
  i.schutz { color: var(--text-3); margin-left: 6px; font-size: 12px; }
  .bestaetigen { display: flex; }
</style>
