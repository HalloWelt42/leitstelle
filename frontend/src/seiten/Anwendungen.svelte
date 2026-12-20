<script lang="ts">
  import { api } from '../lib/api';
  import { arbeit } from '../lib/arbeit.svelte';
  import { uhrzeit } from '../lib/format';
  import { meldungen, tun } from '../lib/meldung.svelte';
  import type { AnwendungDaten, Faehigkeit as F, Lagebild, Prioritaet, Zone } from '../lib/typen.gen';
  import { weg } from '../lib/weg.svelte';
  import { FAEHIGKEIT, PRIORITAET } from '../lib/wort';
  import Faehigkeiten from '../teile/Faehigkeiten.svelte';

  let { bild }: { bild: Lagebild } = $props();

  const ALLE = Object.keys(FAEHIGKEIT) as F[];
  const leer = (): AnwendungDaten => ({ name: '', prioritaet: 1, faehigkeiten: ['text', 'einbettung', 'uebersetzen', 'einordnen', 'bild_beschreiben', 'werkzeug'], zonen: ['heim'], extern_erlaubt: false, gleichzeitig: 4, docker_projekte: [], bildarchiv: false, schleifenwaechter: false });

  let entwurf = $state<AnwendungDaten>(leer());
  let neuerSchluessel = $state<{ name: string; schluessel: string } | null>(null);
  let schluessel = $state<string | null>(null);
  let frage = $state<'neu' | 'sperren' | 'loeschen' | null>(null);
  let sperrgrund = $state('');
  // Entwurf, wie er gefüllt oder zuletzt gespeichert wurde; weicht er ab, ist die Bearbeitung offen
  let ausgang = $state(JSON.stringify(leer()));
  arbeit.bearbeitung(() => neuerSchluessel !== null || JSON.stringify(entwurf) !== ausgang);

  const gewaehlt = $derived(weg.teil && weg.teil !== 'neu' ? bild.anwendungen.find((a) => a.kennung === weg.teil) ?? null : null);
  const anlegen = $derived(weg.teil === 'neu');
  const basis = `${location.origin}/v1`;

  // Beim Wechsel der Auswahl den Entwurf aus der gewählten Anwendung füllen
  let fuerKennung = $state<string | null>(null);
  $effect(() => {
    const g = gewaehlt;
    const neu = anlegen;
    const k = g?.kennung ?? (neu ? 'neu' : null);
    if (k === fuerKennung) return;
    fuerKennung = k;
    schluessel = null;
    frage = null;
    const fuellung = g ? { name: g.name, prioritaet: g.prioritaet as Prioritaet, faehigkeiten: [...g.faehigkeiten], zonen: g.zonen.filter((z) => z !== 'extern'),
                           extern_erlaubt: g.extern_erlaubt, gleichzeitig: g.gleichzeitig,
                           docker_projekte: [...g.docker_projekte], bildarchiv: g.bildarchiv,
                           schleifenwaechter: g.schleifenwaechter } : leer();
    entwurf = fuellung;
    ausgang = JSON.stringify(fuellung);
  });

  // Docker-Projekte als Text mit Kommas; übernommen beim Verlassen des Felds (sonst verschluckte das Teilen das Komma beim Tippen)
  const teilen = (text: string) => [...new Set(text.split(',').map((t) => t.trim()).filter(Boolean))];

  function umschalten<T>(liste: T[], wert: T): T[] {
    return liste.includes(wert) ? liste.filter((x) => x !== wert) : [...liste, wert];
  }

  async function speichern() {
    if (anlegen) {
      const r = await tun(() => api.anwendungAnlegen(entwurf), 'Anwendung angelegt');
      if (r) { neuerSchluessel = { name: r.name, schluessel: r.schluessel }; weg.gehe('anwendungen', r.kennung, true); }
    } else if (gewaehlt) {
      if (await tun(() => api.anwendungAendern(gewaehlt.kennung, entwurf), 'Gespeichert')) ausgang = JSON.stringify(entwurf);
    }
  }

  async function aufdecken() {
    if (!gewaehlt) return;
    if (schluessel) { schluessel = null; return; }
    schluessel = (await tun(() => api.schluesselZeigen(gewaehlt.kennung)))?.schluessel ?? null;
  }

  async function kopieren(text: string) {
    try { await navigator.clipboard.writeText(text); meldungen.zeigen('Kopiert'); } catch { meldungen.zeigen('Kopieren ging nicht; bitte markieren und kopieren', 'hinweis'); }
  }

  async function kopierenSchluessel() {
    if (!gewaehlt) return;
    const s = schluessel ?? (await tun(() => api.schluesselZeigen(gewaehlt.kennung)))?.schluessel;
    if (s) kopieren(s);
  }

  async function neuErzeugen() {
    if (!gewaehlt) return;
    const r = await tun(() => api.schluesselNeu(gewaehlt.kennung), 'Neuer Schlüssel erzeugt; der alte gilt nicht mehr');
    if (r) { schluessel = r.schluessel; frage = null; }
  }

  // Liste: Sicht (alle, aktiv, extern, gesperrt) und Suche; Last je Anwendung aus den offenen Aufträgen
  let sicht = $state<'alle' | 'aktiv' | 'extern' | 'gesperrt'>('alle');
  let suche = $state('');
  const last = (k: string) => ({ laufen: bild.auftraege.filter((x) => x.anwendung === k && x.zustand === 'laeuft').length,
                                 warten: bild.auftraege.filter((x) => x.anwendung === k && x.zustand !== 'laeuft').length });
  const aktiv = $derived(bild.anwendungen.filter((a) => bild.auftraege.some((x) => x.anwendung === a.kennung)));
  const gesperrt = $derived(bild.anwendungen.filter((a) => a.gesperrt));
  const liste = $derived((sicht === 'aktiv' ? aktiv : sicht === 'extern' ? bild.anwendungen.filter((a) => a.extern_erlaubt) : sicht === 'gesperrt' ? gesperrt : bild.anwendungen)
    .filter((a) => !suche.trim() || a.name.toLowerCase().includes(suche.trim().toLowerCase())));
  const ZONE: Record<string, string> = { heim: 'Heimnetz', fern: 'Über VPN' };
</script>

<div class="seiteninhalt seite-anwendungen">
  <div class="rahmen-kopf">
    <div class="seitenkopf">
      <h1>Anwendungen</h1>
      <div class="kennzahlen">
      <div class="kennzahl"><b>{bild.anwendungen.length}</b><span>Anwendungen</span></div>
      <div class="kennzahl"><b>{bild.anwendungen.filter((a) => a.extern_erlaubt).length}</b><span>dürfen extern</span></div>
      {#if bild.anwendungen.some((a) => a.gesperrt)}<div class="kennzahl fehler"><b>{bild.anwendungen.filter((a) => a.gesperrt).length}</b><span>gesperrt</span></div>{/if}
    </div>
      <div class="aktionen">
        <a class="knopf haupt" href={weg.pfad('anwendungen', 'neu')} onclick={(e) => weg.klick(e, 'anwendungen', 'neu')}
           title="Neue Anwendung anlegen: Name und Rechte; der Schlüssel wird erzeugt"><i class="fa-solid fa-plus"></i> Anwendung anlegen</a>
      </div>
    </div>
    
  </div>

  <div class="rollfeld">
    {#if neuerSchluessel && gewaehlt}
        <div class="hinweis warnung schluessel-neu" style="margin-bottom: var(--a3)"><i class="fa-solid fa-key"></i>
          <span>Schlüssel für <b>{neuerSchluessel.name}</b>: <code>{neuerSchluessel.schluessel}</code>. Er bleibt hier unter dem Auge abrufbar.</span>
          <button class="knopf klein" onclick={() => neuerSchluessel && kopieren(neuerSchluessel.schluessel)}><i class="fa-solid fa-copy"></i> Kopieren</button>
          <button class="knopf klein ohne" onclick={() => (neuerSchluessel = null)}>Schließen</button></div>
      {/if}

    {#if anlegen}
      <section class="block anlegen">{@render bearbeiten()}</section>
    {/if}
    {#if bild.anwendungen.length}
      <section class="block">
        <div class="blockkopf">
          <div class="filter">
            <button class="chip" class:aktiv={sicht === 'alle'} onclick={() => (sicht = 'alle')}>Alle <span class="zahl">{bild.anwendungen.length}</span></button>
            <button class="chip" class:aktiv={sicht === 'aktiv'} onclick={() => (sicht = 'aktiv')} title="Mit laufenden oder wartenden Aufträgen">Aktiv <span class="zahl">{aktiv.length}</span></button>
            <button class="chip" class:aktiv={sicht === 'extern'} onclick={() => (sicht = 'extern')}>Extern erlaubt <span class="zahl">{bild.anwendungen.filter((x) => x.extern_erlaubt).length}</span></button>
            {#if gesperrt.length}<button class="chip" class:aktiv={sicht === 'gesperrt'} onclick={() => (sicht = 'gesperrt')}>Gesperrt <span class="zahl">{gesperrt.length}</span></button>{/if}
          </div>
          <span class="rechts"><label class="suche"><i class="fa-solid fa-magnifying-glass"></i><input class="eingabe kurz" placeholder="Anwendung suchen" bind:value={suche} /></label></span>
        </div>
        <table class="dicht">
          <thead><tr><th class="eng"></th><th>Anwendung</th><th>Zustand</th><th>Fähigkeiten</th><th>Priorität</th><th>Zonen</th><th class="r">Angelegt</th></tr></thead>
          <tbody>
            {#each liste as a (a.kennung)}
              {@const offen = gewaehlt?.kennung === a.kennung}
              {@const l = last(a.kennung)}
              <tr class="eintrag" class:offen onclick={() => weg.gehe('anwendungen', offen ? null : a.kennung, true)}>
                <td class="eng"><i class="fa-solid fa-chevron-right pfeil"></i></td>
                <td><a class="n" href={weg.pfad('anwendungen', a.kennung)} onclick={(e) => { e.stopPropagation(); weg.klick(e, 'anwendungen', offen ? null : a.kennung); }}>{a.name}</a></td>
                <td>{#if a.gesperrt}<span class="zst fehler" title={a.sperrgrund}>gesperrt</span>
                  {:else if l.laufen}<span class="zst laeuft">rechnet{l.laufen > 1 ? ` ${l.laufen}` : ''}{l.warten ? ` · ${l.warten} warten` : ''}</span>
                  {:else if l.warten}<span class="zst wartet">{l.warten} {l.warten === 1 ? 'wartet' : 'warten'}</span>
                  {:else}<span class="zst aus">frei</span>{/if}</td>
                <td><Faehigkeiten liste={a.faehigkeiten.filter((f) => f !== 'uebersetzen' && f !== 'werkzeug')} /></td>
                <td>{PRIORITAET[a.prioritaet].wort}</td>
                <td>{#if a.extern_erlaubt}<span class="extern">Extern</span>{', '}{/if}{a.zonen.filter((z) => z !== 'extern').map((z) => ZONE[z]).join(', ')}</td>
                <td class="r zahl unter">{uhrzeit(a.angelegt_s)}</td>
              </tr>
              {#if offen}
                <tr class="detail"><td colspan="7"><div class="anw-detail">{@render bearbeiten()}{@render zugangKarte()}</div></td></tr>
              {/if}
            {:else}
              <tr><td colspan="7" class="unter">Keine Anwendung passt.</td></tr>
            {/each}
          </tbody>
        </table>
      </section>
    {:else}
      <div class="leer"><i class="fa-solid fa-cubes"></i><h2>Noch keine Anwendung</h2>
        <p>Jede Anwendung bekommt einen eigenen Schlüssel. Programme, die nur die gewöhnliche OpenAI-Schnittstelle kennen, stellen nur Adresse und Schlüssel um.</p>
        <a class="knopf haupt" href={weg.pfad('anwendungen', 'neu')} onclick={(e) => weg.klick(e, 'anwendungen', 'neu')}><i class="fa-solid fa-plus"></i> Anwendung anlegen</a></div>
    {/if}
  </div>
</div>

{#snippet bearbeiten()}
        <div class="karte">
          <h3><i class="fa-solid {anlegen ? 'fa-plus' : 'fa-cube'}"></i>{anlegen ? 'Neue Anwendung' : gewaehlt?.name}
            {#if gewaehlt?.gesperrt}<span class="rechts zustand fehler"><i class="fa-solid fa-ban"></i>Gesperrt: {gewaehlt.sperrgrund}</span>{/if}</h3>
          <div class="feldreihe">
            <label class="feld-l"><span>Name</span><input class="eingabe" bind:value={entwurf.name} placeholder="zum Beispiel Codehilfe" /></label>
            <label class="feld-l"><span>Gleichzeitig höchstens <small>weitere Aufträge werden eingereiht</small></span><input class="eingabe" type="number" min="1" max="64" bind:value={entwurf.gleichzeitig} /></label>
          </div>
          <div class="etikett" style="margin-top: var(--a4)">Priorität (Vorgabe)</div>
          <span class="stufen" title="Gilt für jeden Auftrag dieser Anwendung; der Kopf X-Leitstelle-Prioritaet darf sie je Aufruf nur absenken">
            {#each [0, 1, 2, 3] as p (p)}<button class:an={entwurf.prioritaet === p} onclick={() => (entwurf.prioritaet = p as Prioritaet)}>{PRIORITAET[p].wort}</button>{/each}
          </span>
          <div class="etikett" style="margin-top: var(--a4)">Fähigkeiten</div>
          <div class="filter" style="margin: 6px 0 0">
            {#each ALLE as f (f)}
              <button class="chip" class:aktiv={entwurf.faehigkeiten?.includes(f)} onclick={() => (entwurf.faehigkeiten = umschalten(entwurf.faehigkeiten ?? [], f))}
                      title="{FAEHIGKEIT[f].wort} {entwurf.faehigkeiten?.includes(f) ? 'erlaubt; abwählen lehnt solche Aufträge ab' : 'nicht erlaubt'}"><i class="fa-solid {FAEHIGKEIT[f].symbol}"></i> {FAEHIGKEIT[f].wort}</button>
            {/each}
          </div>
          <div class="etikett" style="margin-top: var(--a4)">Zonen</div>
          <div class="filter" style="margin: 6px 0 0">
            <button class="chip aktiv" disabled title="Heimnetz ist immer erlaubt"><i class="fa-solid fa-house"></i> Heimnetz</button>
            <button class="chip" class:aktiv={entwurf.zonen?.includes('fern')} onclick={() => (entwurf.zonen = umschalten(entwurf.zonen ?? [], 'fern' as Zone))}
                    title="Rechner über VPN dürfen rechnen"><i class="fa-solid fa-shield-halved"></i> Über VPN</button>
            <button class="chip" class:aktiv={entwurf.extern_erlaubt} onclick={() => (entwurf.extern_erlaubt = !entwurf.extern_erlaubt)}
                    title="Externe Anbieter dürfen rechnen; Daten verlassen dann das Heimnetz"><i class="fa-solid fa-cloud"></i> Extern</button>
          </div>

          <div class="etikett" style="margin-top: var(--a4)">Rechte</div>
          <div class="filter" style="margin: 6px 0 0">
            <button class="chip" class:aktiv={entwurf.bildarchiv} onclick={() => (entwurf.bildarchiv = !entwurf.bildarchiv)}
                    title="Ein Bildarchiv: holt jedes Bild ab, das eine andere Anwendung erzeugt (Bildablage, PROTOKOLL 6.3)"><i class="fa-solid fa-box-archive"></i> Bildarchiv</button>
            <button class="chip" class:aktiv={entwurf.schleifenwaechter} onclick={() => (entwurf.schleifenwaechter = !entwurf.schleifenwaechter)}
                    title="Bricht eine Antwort ab, wenn das Modell denselben Satzblock mehrmals hintereinander wiederholt. Aus lassen, wenn Wiederholung richtig ist, etwa beim Übersetzen von Daten"><i class="fa-solid fa-rotate"></i> Schleifenwächter</button>
          </div>

          <label class="feld-l" style="margin-top: var(--a4)"><span>Docker-Projekte <small>ihre Container im Docker-Rechner eines Rechners:
            Compose-Projekte oder Containernamen, mit Komma getrennt. Hat die Anwendung Hintergrundarbeit, zählt deren Last nicht zur Docker-Last
            (sonst bremste sich die Leitstelle an der eigenen Arbeit)</small></span>
            <input class="eingabe" value={(entwurf.docker_projekte ?? []).join(', ')} placeholder="zum Beispiel fundus"
                   onchange={(e) => (entwurf.docker_projekte = teilen(e.currentTarget.value))} /></label>

          <div class="tun" style="margin-top: var(--a4); display: flex; gap: var(--a2); flex-wrap: wrap">
            <button class="knopf haupt" onclick={speichern} disabled={!entwurf.name.trim()}><i class="fa-solid fa-floppy-disk"></i> {anlegen ? 'Anlegen und Schlüssel erzeugen' : 'Speichern'}</button>
            {#if gewaehlt}
              {#if gewaehlt.gesperrt}<button class="knopf" onclick={() => tun(() => api.freigeben(gewaehlt.kennung), 'Freigegeben')}><i class="fa-solid fa-unlock"></i> Freigeben</button>
              {:else}<button class="knopf gefahr" onclick={() => (frage = 'sperren')} title="Nimmt nichts mehr an; laufende Aufträge enden"><i class="fa-solid fa-ban"></i> Sperren</button>{/if}
              <button class="knopf ohne gefahr" onclick={() => (frage = 'loeschen')} title="Anwendung entfernen; der Schlüssel gilt dann nicht mehr"><i class="fa-solid fa-trash"></i></button>
            {/if}
          </div>
          {#if frage === 'sperren' && gewaehlt}
            <div class="bestaetigen"><i class="fa-solid fa-ban"></i><span>{gewaehlt.name} sperren? Neue Aufrufe bekommen 429 mit Grund.</span>
              <input class="eingabe" style="height: 34px" placeholder="Grund" bind:value={sperrgrund} />
              <div class="rechts"><button class="knopf klein ohne" onclick={() => (frage = null)}>Abbrechen</button>
                <button class="knopf klein gefahr-voll" onclick={async () => { if (await tun(() => api.sperren(gewaehlt.kennung, sperrgrund), 'Gesperrt')) { frage = null; sperrgrund = ''; } }}>Ja, sperren</button></div></div>
          {/if}
          {#if frage === 'loeschen' && gewaehlt}
            <div class="bestaetigen"><i class="fa-solid fa-trash"></i><span>{gewaehlt.name} entfernen? Der Schlüssel gilt sofort nicht mehr; der Verlauf bleibt.</span>
              <div class="rechts"><button class="knopf klein ohne" onclick={() => (frage = null)}>Abbrechen</button>
                <button class="knopf klein gefahr-voll" onclick={async () => { if (await tun(() => api.anwendungLoeschen(gewaehlt.kennung), 'Entfernt')) weg.gehe('anwendungen', null, true); }}>Ja, entfernen</button></div></div>
          {/if}
        </div>

{/snippet}

{#snippet zugangKarte()}
{#if gewaehlt}
          <div class="karte">
            <h3><i class="fa-solid fa-key"></i>Zugang <span class="rechts">Schlüssel als Bearer</span></h3>
            <div class="zugang-zeile">
              <div class="bez">Schlüssel<small>stabil, bis du ihn neu erzeugst</small></div>
              <div class="schluessel">
                <span class="wert zahl">{schluessel ?? '•••••••••••••••••••••••••••'}</span>
                <button class="knopf symbol" onclick={aufdecken} title="Schlüssel aufdecken; steht im Prüfprotokoll"><i class="fa-solid {schluessel ? 'fa-eye-slash' : 'fa-eye'}"></i></button>
                <button class="knopf" onclick={kopierenSchluessel} title="Kopiert den vollen Schlüssel"><i class="fa-solid fa-copy"></i> Kopieren</button>
                <button class="knopf warnung" onclick={() => (frage = 'neu')} title="Bestätigen nötig; danach gilt nur noch der neue"><i class="fa-solid fa-rotate"></i> Neu erzeugen</button>
              </div>
            </div>
            {#if frage === 'neu'}
              <div class="bestaetigen"><i class="fa-solid fa-triangle-exclamation"></i>
                <div class="text"><b>Neu erzeugen?</b><span> Der alte Schlüssel gilt sofort nicht mehr; {gewaehlt.name} braucht den neuen.</span></div>
                <div class="rechts"><button class="knopf klein ohne" onclick={() => (frage = null)}>Abbrechen</button>
                  <button class="knopf klein gefahr-voll" onclick={neuErzeugen}><i class="fa-solid fa-rotate"></i> Ja, neu erzeugen</button></div></div>
            {/if}
            <div class="etikett" style="margin-top: var(--a4)">Einbau (Stufe 1, nur die gewöhnliche Schnittstelle)</div>
            <div class="einbau"><code>Basisadresse {basis}</code><button class="knopf ohne symbol klein" onclick={() => kopieren(basis)} title="Basisadresse kopieren"><i class="fa-solid fa-copy"></i></button></div>
            <div class="einbau"><code>Authorization: Bearer &lt;Schlüssel&gt;</code></div>
            <p class="leise klein" style="margin-top: var(--a2)">Jede Anfrage nennt ihr Modell (Name darf bleiben, wie er ist); weitere in eigener Reihenfolge als <code>alternativen</code>. Ohne Modell lehnt die Leitstelle ab, sie wählt keins. Lese-Zeitgrenzen in der Anwendung entfernen; während des Wartens kommen Kommentarzeilen.</p>
          </div>
{/if}
{/snippet}

<style>
  .anw-detail { display: grid; grid-template-columns: minmax(0, 1.4fr) minmax(0, 1fr); gap: var(--a3); padding: var(--a2) 0; cursor: auto; }
  .anw-detail :global(.karte) { margin: 0; }
  .anlegen { padding: var(--a3); }
  .extern { color: var(--gefahr); }
  .suche { display: inline-flex; align-items: center; gap: var(--a2); color: var(--text-3); }
  @media (max-width: 1100px) { .anw-detail { grid-template-columns: minmax(0, 1fr); } }
</style>
