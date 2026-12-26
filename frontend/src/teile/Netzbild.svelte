<script lang="ts">
  // Netzbild nach Entwurf 02 (HELF-521): Anwendungen mit Auftrag links als Zeilen, die Leitstelle mit Zahlen und
  // Warteschlange in der Mitte, rechts je Rechner die geladenen Modelle mit Speicherbalken. Gerade Leitungen mit runden
  // Ecken und eigener senkrechter Spur je Auftrag, an den Karten abgemessen (so passen sie zu jeder Schriftgröße).
  // Laufend: fließende Striche bis zum Modell; wartend: Punkte bis in die Leitstelle. Die übrigen Anwendungen stehen
  // gesammelt darunter.
  import { dauer, gb } from '../lib/format';
  import { belegtGb, systemteile } from '../lib/speicher';
  import type { AuftragSicht, Faehigkeit, Lagebild, ModellSicht } from '../lib/typen.gen';
  import { AUFTRAGSZUSTAND, FAEHIGKEIT, KNOTENZUSTAND, knotenzustand } from '../lib/wort';

  // kuerzlich: Anwendungen mit einer Auftragsbewegung in den letzten Sekunden (aus dem Kanal). Kurze Aufträge sind
  // fertig, bevor ein Lagebild sie als laufend zeigt; sie stehen so trotzdem kurz als rechnend da.
  type Bewegung = { knoten: string | null; extern: boolean; faehigkeit: string };
  let { bild, kuerzlich = {} }: { bild: Lagebild; kuerzlich?: Record<string, Bewegung> } = $props();

  const SPUR = 12, ECKE = 8;
  type Zeile = { app: string; name: string; faehigkeit: Faehigkeit; laeuft: boolean; seit: number; modell: string | null; knoten: string | null; grund: string };

  // je Anwendung der wichtigste offene Auftrag (laufend vor wartend), sonst die kürzliche Bewegung
  const zeilen = $derived.by(() => {
    const jeApp = new Map<string, AuftragSicht>();
    for (const a of bild.auftraege) { const b = jeApp.get(a.anwendung); if (!b || (a.zustand === 'laeuft' && b.zustand !== 'laeuft')) jeApp.set(a.anwendung, a); }
    const name = (k: string) => bild.anwendungen.find((x) => x.kennung === k)?.name ?? k;
    const liste: Zeile[] = [...jeApp.values()].map((a) => ({
      app: a.anwendung, name: name(a.anwendung), faehigkeit: a.faehigkeit, laeuft: a.zustand === 'laeuft',
      seit: a.zustand === 'laeuft' ? (a.start_s ?? a.eingang_s) : a.eingang_s, modell: a.modell, knoten: a.knoten, grund: a.begruendung || AUFTRAGSZUSTAND[a.zustand].wort,
    }));
    for (const [app, b] of Object.entries(kuerzlich)) {
      if (!jeApp.has(app)) liste.push({ app, name: name(app), faehigkeit: b.faehigkeit as Faehigkeit, laeuft: true, seit: bild.zeit_s, modell: null, knoten: b.knoten, grund: '' });
    }
    return liste.sort((x, y) => Number(y.laeuft) - Number(x.laeuft) || x.seit - y.seit);
  });
  const wartend = $derived(zeilen.filter((z) => !z.laeuft));
  const ruhend = $derived(bild.anwendungen.filter((a) => !zeilen.some((z) => z.app === a.kennung)).sort((x, y) => x.name.localeCompare(y.name, 'de')));
  const massnahmen = $derived(bild.massnahmen.filter((m) => m.zustand === 'ausgefuehrt').length);

  // Rechner mit ihren geladenen Modellen; externe Anbieter als eigene Karte
  const geladen = (k: string) => bild.modelle.filter((m) => m.knoten === k && m.zustand !== 'frei').sort((x, y) => belegtGb(y) - belegtGb(x));
  const rechner = $derived(bild.knoten.map((k) => ({ k, modelle: geladen(k.kennung), teile: systemteile(k) })));
  const extern = $derived(bild.dienste.filter((d) => d.extern));
  const farbe = (m: ModellSicht) => FAEHIGKEIT[m.faehigkeiten[0] ?? 'text'].farbe;
  const anteil = (g: number, gesamt: number) => `${Math.min(100, (g / Math.max(gesamt, 0.1)) * 100).toFixed(2)}%`;
  // Modell eines laufenden Auftrags: das zugeteilte (der Auftrag nennt es mit Namen) auf seinem Rechner, sonst ein
  // rechnendes seiner Fähigkeit auf diesem Rechner
  const modellVon = (z: Zeile) => {
    const aufDemRechner = bild.modelle.filter((m) => m.zustand !== 'frei' && (!z.knoten || m.knoten === z.knoten));
    return (aufDemRechner.find((m) => z.modell && (m.name === z.modell || m.kennung === z.modell))
      ?? aufDemRechner.find((m) => m.zustand === 'rechnet' && m.faehigkeiten.includes(z.faehigkeit)))?.kennung ?? null;
  };

  // Leitungen: nach jedem Zeichnen der Karten an deren Lage abgemessen
  let netz: HTMLDivElement;
  let leitungen = $state<{ d: string; art: string; farbe?: string }[]>([]);
  let punkte = $state<{ x: number; y: number; farbe: string; r: number }[]>([]);
  let groesse = $state({ b: 0, h: 0 });

  function winkel(p: [number, number][]): string {
    let d = `M${p[0][0]},${p[0][1]}`;
    for (let i = 1; i < p.length - 1; i++) {
      const [x0, y0] = p[i - 1], [x1, y1] = p[i], [x2, y2] = p[i + 1];
      const r = Math.min(ECKE, ...[Math.abs(y1 - y0), Math.abs(x1 - x0), Math.abs(x2 - x1), Math.abs(y2 - y1)].filter((v) => v > 0).map((v) => v / 2));
      d += ` L${x1 - Math.sign(x1 - x0) * r},${y1 - Math.sign(y1 - y0) * r} Q${x1},${y1} ${x1 + Math.sign(x2 - x1) * r},${y1 + Math.sign(y2 - y1) * r}`;
    }
    const e = p[p.length - 1];
    return `${d} L${e[0]},${e[1]}`;
  }

  // Senkrechte Spuren ohne Kreuzung: absteigende Leitungen von oben nach unten von der Zielseite her, aufsteigende umgekehrt
  type L = { y0: number; y1: number; x?: number };
  function spuren(liste: L[], von: number, bis: number) {
    const ab = liste.filter((l) => l.y1 > l.y0 + 1).sort((p, q) => p.y0 - q.y0);
    const auf = liste.filter((l) => l.y1 < l.y0 - 1).sort((p, q) => q.y0 - p.y0);
    const alle = [...ab, ...auf];
    const breite = Math.min((bis - von) * 0.7, Math.max(0, alle.length - 1) * SPUR), start = (von + bis) / 2 + breite / 2;
    alle.forEach((l, k) => (l.x = start - (alle.length > 1 ? (k * breite) / (alle.length - 1) : 0)));
  }
  const pfad = (x0: number, x1: number, l: L) =>
    Math.abs(l.y1 - l.y0) <= 1 || l.x === undefined ? `M${x0},${l.y0} L${x1},${l.y0}` : winkel([[x0, l.y0], [l.x, l.y0], [l.x, l.y1], [x1, l.y1]]);

  function zeichnen() {
    if (!netz) return;
    const o = netz.getBoundingClientRect();
    const box = (el: Element | null) => { const b = el?.getBoundingClientRect(); return b ? { l: b.left - o.left, r: b.right - o.left, t: b.top - o.top, b: b.bottom - o.top, m: (b.top + b.bottom) / 2 - o.top } : null; };
    const mitte = box(netz.querySelector('[data-mitte]'));
    if (!mitte) return;
    const klemme = (y: number) => Math.max(mitte.t + 18, Math.min(mitte.b - 18, y));
    const frei = (y: number, belegt: number[]) => { for (let d = 0; d < 400; d += 10) for (const v of [y + d, y - d]) { const k = klemme(v); if (!belegt.some((b) => Math.abs(b - k) < 10)) return k; } return klemme(y); };
    const neueLeitungen: typeof leitungen = [], neuePunkte: typeof punkte = [];

    // links: je Anwendung mit Auftrag eine Leitung auf ihrer Höhe in die Leitstelle
    const appR = box(netz.querySelector('[data-app]'))?.r ?? 0;
    const belegtL: number[] = [];
    const links = zeilen.map((z, i) => { const y0 = box(netz.querySelector(`[data-app="${i}"]`))?.m ?? 0; const y1 = frei(y0, belegtL); belegtL.push(y1); return { z, y0, y1 } as L & { z: Zeile }; });
    spuren(links, appR, mitte.l);
    for (const l of links) {
      const f = FAEHIGKEIT[l.z.faehigkeit].farbe;
      neueLeitungen.push({ d: pfad(appR, mitte.l, l), art: l.z.laeuft ? 'laeuft' : 'wartet', farbe: f });
      neuePunkte.push({ x: appR, y: l.y0, farbe: f, r: 3 });
    }
    // darunter: die ruhenden Anwendungen, eine leise Leitung senkrecht hinauf
    const ru = box(netz.querySelector('[data-ruhend]'));
    if (ru) { const xm = (mitte.l + mitte.r) / 2; neueLeitungen.push({ d: `M${xm},${ru.t} L${xm},${mitte.b}`, art: 'leise' }); }

    // rechts: laufende Aufträge auf derselben Höhe weiter bis zu ihrem Modell; Rechner ohne Spur bekommen eine leise Leitung
    const reL = box(netz.querySelector('[data-rechner]'))?.l ?? mitte.r;
    const rechts: (L & { f: string })[] = [];
    const mitSpur = new Set<string>();
    for (const l of links) {
      if (!l.z.laeuft) continue;
      const m = modellVon(l.z);
      const ziel = m ? box(netz.querySelector(`[data-modell="${CSS.escape(m)}"]`)) : null;
      if (!ziel) continue;
      rechts.push({ y0: l.y1, y1: ziel.m, f: FAEHIGKEIT[l.z.faehigkeit].farbe });
      const k = bild.modelle.find((x) => x.kennung === m)?.knoten;
      if (k) mitSpur.add(k);
    }
    const belegtR = rechts.map((l) => l.y0);
    const grund: (L & { leise: boolean })[] = [];
    for (const el of netz.querySelectorAll<HTMLElement>('[data-rechner]')) {
      if (mitSpur.has(el.dataset.rechner ?? '')) continue;
      const t = (box(el)?.t ?? 0) + 20, y0 = frei(t, belegtR);
      belegtR.push(y0);
      grund.push({ y0, y1: t, leise: el.dataset.aus === 'ja' });
    }
    spuren([...rechts, ...grund], mitte.r, reL);
    for (const l of grund) neueLeitungen.push({ d: pfad(mitte.r, reL, l), art: l.leise ? 'leise' : 'grund' });
    for (const l of rechts) {
      neueLeitungen.push({ d: pfad(mitte.r, reL, l), art: 'laeuft', farbe: l.f });
      neuePunkte.push({ x: reL, y: l.y1, farbe: l.f, r: 3.5 });
    }
    leitungen = neueLeitungen;
    punkte = neuePunkte;
    groesse = { b: o.width, h: o.height };
  }

  // neu zeichnen, wenn sich das Lagebild oder die Größe ändert (Fenster, Schriftgröße, Aufklappen)
  $effect(() => {
    void zeilen; void rechner; void ruhend;
    queueMicrotask(zeichnen);
  });
  $effect(() => {
    const beobachter = new ResizeObserver(() => zeichnen());
    beobachter.observe(netz);
    return () => beobachter.disconnect();
  });
</script>

<div class="netzfeld" bind:this={netz}>
  <svg width={groesse.b} height={groesse.h} aria-hidden="true">
    {#each leitungen as l, i (i)}
      <path class="l {l.art}" d={l.d} style:--f={l.farbe}></path>
    {/each}
    {#each punkte as p, i (i)}
      <circle cx={p.x} cy={p.y} r={p.r} fill={p.farbe}></circle>
    {/each}
  </svg>

  <div class="links">
    <div class="spalte-kopf">Anwendungen</div>
    {#each zeilen as z, i (z.app)}
      {@const f = FAEHIGKEIT[z.faehigkeit]}
      <div class="app" data-app={i} title="{z.name}: {z.laeuft ? 'rechnet' : z.grund}">
        <span class="fs" style:--fs-farbe={f.farbe}><i class="fa-solid {f.symbol}"></i></span><b>{z.name}</b>
        <span class="was" class:laeuft={z.laeuft}>{z.laeuft ? 'rechnet' : 'wartet'} {dauer(Math.max(0, bild.zeit_s - z.seit))}</span>
      </div>
    {:else}
      <div class="leise klein">Gerade keine Anwendung mit Auftrag.</div>
    {/each}
  </div>

  <div class="mitte-spalte">
    <div class="spalte-kopf">Vermittlung</div>
    <div class="mitte" data-mitte>
      <h3><i class="fa-solid fa-tower-broadcast"></i>Leitstelle</h3>
      <div class="drei">
        <div class="laeuft"><b>{bild.auftraege.filter((a) => a.zustand === 'laeuft').length}</b><span>laufen</span></div>
        <div class="wartet"><b>{bild.auftraege.filter((a) => a.zustand !== 'laeuft').length}</b><span>warten</span></div>
        <div><b>{massnahmen}</b><span>Maßnahmen</span></div>
      </div>
      {#if wartend.length}
        <div class="schlange"><span class="k">Warteschlange</span>
          {#each wartend.slice(0, 6) as z, i (z.app)}
            <div title={z.grund}><span class="nr">{i + 1}</span><b>{z.name}</b><span class="grund">{z.grund}</span></div>
          {/each}
          {#if wartend.length > 6}<div class="leise">und {wartend.length - 6} weitere</div>{/if}
        </div>
      {/if}
    </div>
  </div>

  <div class="rechts">
    <div class="spalte-kopf">Rechner</div>
    {#each rechner as { k, modelle, teile } (k.kennung)}
      {@const summe = modelle.reduce((s, m) => s + belegtGb(m), 0)}
      <div class="rechner" class:aus={!k.erreichbar} data-rechner={k.kennung} data-aus={k.erreichbar ? 'nein' : 'ja'}>
        <div class="kopfz"><b>{k.name}</b><span class="neben">{k.erreichbar ? gb(k.speicher_gb) : KNOTENZUSTAND[knotenzustand(k)].wort}</span></div>
        {#if k.erreichbar}
          <div class="sp" title="{k.name}: {gb(k.speicher_gb)}">
            {#each modelle as m (m.kennung)}<span style:width={anteil(belegtGb(m), k.speicher_gb)} style:background={farbe(m)} title="{m.name} {gb(belegtGb(m))}"></span>{/each}
            {#if teile.apps > 0}<span class="apps" style:width={anteil(teile.apps, k.speicher_gb)} title="Apps {gb(teile.apps)}"></span>{/if}
            <span class="system" style:width={anteil(teile.rest, k.speicher_gb)} title="System {gb(teile.rest)}"></span>
          </div>
          <div class="sp-zahlen"><span>Modelle <b>{gb(summe)}</b></span>{#if teile.apps > 0}<span>Apps <b>{gb(teile.apps)}</b></span>{/if}<span>System <b>{gb(teile.rest)}</b></span>
            <span class="frei"><b>{gb(Math.max(0, k.speicher_gb - summe - k.system_gb))}</b> frei</span></div>
          {#each modelle as m (m.kennung)}
            {@const f = FAEHIGKEIT[m.faehigkeiten[0] ?? 'text']}
            <div class="m" data-modell={m.kennung}>
              <span class="fs" style:--fs-farbe={f.farbe}><i class="fa-solid {f.symbol}"></i></span><span class="mn">{m.name}</span>
              <span class="mini"><i style:width={`max(3px, ${anteil(belegtGb(m), k.speicher_gb)})`} style:background={f.farbe}></i></span>
              <span class="g">{gb(belegtGb(m))}</span>
              <span class="zst {m.zustand === 'rechnet' ? 'laeuft' : m.zustand === 'laedt' ? 'wartet' : 'fertig'}">{m.zustand === 'rechnet' ? 'rechnet' : m.zustand === 'laedt' ? 'lädt' : 'geladen'}</span>
            </div>
          {:else}
            <div class="m leer">nichts geladen</div>
          {/each}
        {/if}
      </div>
    {/each}
    {#if extern.length}
      <div class="rechner" data-rechner="extern" data-aus="ja">
        <div class="kopfz"><b>Extern</b><span class="neben">Anbieter im Internet</span></div>
        {#each extern as d (d.kennung)}
          <div class="m"><span class="fs" style:--fs-farbe="var(--koralle)"><i class="fa-solid fa-cloud"></i></span><span class="mn">{d.name}</span>
            <span class="zst {d.zustand === 'bereit' ? 'fertig' : 'fehler'}">{d.zustand === 'bereit' ? 'bereit' : 'gestört'}</span></div>
        {/each}
      </div>
    {/if}
  </div>

  {#if ruhend.length}
    <div class="unten">
      <div class="ruhend" data-ruhend><span class="titel">{ruhend.length} weitere bereit, ohne Auftrag</span>
        <span class="namen">{#each ruhend as a (a.kennung)}<span class:gesperrt={a.gesperrt} title={a.gesperrt ? `gesperrt: ${a.sperrgrund}` : undefined}>{a.name}</span>{/each}</span></div>
    </div>
  {/if}
</div>

<style>
  .netzfeld { position: relative; display: grid; align-items: start; padding: var(--a2) 0 var(--a2);
          grid-template-columns: minmax(200px, 0.95fr) minmax(40px, 0.35fr) minmax(250px, 0.95fr) minmax(50px, 0.4fr) minmax(300px, 1.3fr); }
  svg { position: absolute; inset: 0; overflow: visible; pointer-events: none; }
  .spalte-kopf { font-size: var(--marke); text-transform: uppercase; letter-spacing: 0.08em; color: var(--text-3); font-weight: 700; margin-bottom: 6px; }
  .links { grid-column: 1; display: flex; flex-direction: column; gap: 6px; min-width: 0; }
  .mitte-spalte { grid-column: 3; display: flex; flex-direction: column; min-width: 0; }
  .rechts { grid-column: 5; display: flex; flex-direction: column; gap: 10px; min-width: 0; }
  .unten { grid-column: 1 / -1; margin-top: 28px; }
  .links, .mitte-spalte, .rechts, .unten { position: relative; z-index: 1; }

  .app { height: 30px; display: flex; align-items: center; gap: 8px; padding: 0 10px; border-radius: var(--r2); background: var(--karte); font-size: var(--klein); white-space: nowrap; min-width: 0; }
  .app b { font-weight: 600; overflow: hidden; text-overflow: ellipsis; }
  .app .was { margin-left: auto; color: var(--text-3); font-size: var(--marke); font-family: var(--schrift-zahl); }
  .app .was.laeuft { color: var(--akzent); }
  .fs { width: 20px; height: 20px; flex: none; }
  .fs i { font-size: 10px; }

  .mitte { border-radius: var(--r3); background: var(--karte); border: 1px solid color-mix(in srgb, var(--akzent) 55%, var(--rand)); padding: 12px 14px; display: flex; flex-direction: column; gap: 10px; }
  .mitte h3 { margin: 0; font-size: var(--titel); display: flex; align-items: center; gap: 8px; }
  .mitte h3 i { color: var(--akzent); }
  .drei { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 6px; }
  .drei div { background: var(--bereich); border-radius: var(--r2); padding: 5px 8px; min-width: 0; }
  .drei b { display: block; font-family: var(--schrift-zahl); font-size: var(--titel); }
  .drei span { font-size: var(--marke); color: var(--text-3); font-weight: 600; overflow: hidden; text-overflow: ellipsis; display: block; }
  .drei .laeuft b { color: var(--akzent); }
  .drei .wartet b { color: var(--himmel); }
  .schlange { display: flex; flex-direction: column; gap: 3px; font-size: var(--marke); }
  .schlange .k { color: var(--text-3); text-transform: uppercase; letter-spacing: 0.05em; font-weight: 700; margin-bottom: 2px; }
  .schlange div { display: flex; gap: 8px; align-items: center; white-space: nowrap; min-width: 0; }
  .schlange div b { font-weight: 600; color: var(--text); flex: none; }
  .schlange .grund { margin-left: auto; color: var(--himmel); overflow: hidden; text-overflow: ellipsis; min-width: 0; }
  .schlange .nr { width: 16px; height: 16px; border-radius: 4px; display: grid; place-items: center; background: var(--bereich); color: var(--text-2); font-family: var(--schrift-zahl); flex: none; }

  .rechner { border-radius: var(--r3); background: var(--karte); border: 1px solid var(--rand); padding: 10px 12px; min-width: 0; }
  .rechner.aus { opacity: 0.6; }
  .kopfz { display: flex; align-items: baseline; gap: 8px; }
  .kopfz b { font-size: var(--gross); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
  .kopfz .neben { margin-left: auto; font-size: var(--marke); color: var(--text-3); white-space: nowrap; }
  .sp { height: 8px; margin: 8px 0 5px; border-radius: 4px; background: var(--mulde); display: flex; gap: 1px; overflow: hidden; }
  .sp span { height: 100%; flex: none; }
  .sp .apps { background: var(--sand); opacity: 0.8; }
  .sp .system { background: var(--stahl); opacity: 0.75; }
  .sp-zahlen { display: flex; flex-wrap: wrap; gap: 2px 10px; font-size: var(--marke); color: var(--text-3); margin-bottom: 6px; }
  .sp-zahlen b { color: var(--text-2); font-family: var(--schrift-zahl); font-weight: 600; }
  .sp-zahlen .frei { margin-left: auto; }
  .sp-zahlen .frei b { color: var(--gut); }
  .m { min-height: 24px; display: flex; align-items: center; gap: 8px; font-size: var(--klein); white-space: nowrap; min-width: 0; }
  .m .fs { width: 18px; height: 18px; }
  .m .fs i { font-size: 9px; }
  .m .mn { overflow: hidden; text-overflow: ellipsis; min-width: 0; }
  .m .mini { margin-left: auto; width: 56px; height: 5px; border-radius: 3px; background: var(--mulde); overflow: hidden; flex: none; }
  .m .mini i { display: block; height: 100%; }
  .m .g { min-width: 56px; text-align: right; color: var(--text-3); font-size: var(--marke); font-family: var(--schrift-zahl); }
  .m .zst { font-size: var(--marke); min-width: 64px; justify-content: flex-end; }
  .m .mn + .zst { margin-left: auto; }
  .m.leer { color: var(--text-3); }

  .ruhend { display: flex; align-items: center; flex-wrap: wrap; gap: 8px 12px; padding: 8px 10px; border-radius: var(--r2); border: 1px dashed var(--rand);
            background: color-mix(in srgb, var(--karte) 55%, transparent); font-size: var(--marke); color: var(--text-3); }
  .ruhend .titel { color: var(--text-2); font-weight: 600; font-size: var(--klein); }
  .namen { display: flex; flex-wrap: wrap; gap: 4px; }
  .namen span { padding: 1px 6px; border-radius: 4px; background: var(--bereich); color: var(--text-2); }
  .namen span.gesperrt { color: var(--gefahr); text-decoration: line-through; }

  .l { fill: none; stroke-linejoin: round; }
  .l.grund { stroke: var(--rand-stark); stroke-width: 1.5; }
  .l.leise { stroke: var(--rand-stark); stroke-width: 1.5; stroke-dasharray: 3 5; }
  .l.laeuft { stroke: var(--f); stroke-width: 2.5; stroke-dasharray: 8 6; animation: fliessen 1.2s linear infinite; }
  .l.wartet { stroke: var(--f); stroke-width: 2.5; stroke-dasharray: 2 5; opacity: 0.75; }
  @keyframes fliessen { to { stroke-dashoffset: -28; } }
  @media (prefers-reduced-motion: reduce) { .l.laeuft { animation: none; } }
</style>
