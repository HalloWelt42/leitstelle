<script lang="ts">
  import { gb } from '../lib/format';
  import { speicheranteile } from '../lib/speicher';
  import type { KnotenSicht, ModellSicht } from '../lib/typen.gen';
  import Speicherbalken from './Speicherbalken.svelte';

  // Speicher je Rechner (HELF-521): Name und Gesamt, wer wie viel belegt, frei gesamt und im Budget. eng: für halbe Karten,
  // Name und frei oben, der Balken darunter über die volle Breite.
  // titel: statt des Rechnernamens (auf der Karte eines Rechners steht der Name schon im Kopf).
  let { knoten, modelle, eng = false, titel = '' }: { knoten: KnotenSicht[]; modelle: ModellSicht[]; eng?: boolean; titel?: string } = $props();
</script>

<div class="speicherliste" class:eng>
  {#each knoten as k (k.kennung)}
    {@const s = speicheranteile(k, modelle)}
    {@const grafik = k.speicherlage.budget.grafik_grenze_gb}
    <div class="sl">
      <div class="wer"><b>{titel || k.name}</b><span><span class="zahl">{gb(s.gesamt)}</span> gesamt{#if grafik}, Grafik bis <span class="zahl">{gb(grafik)}</span>{/if}</span></div>
      <div>
        <Speicherbalken knoten={k} {modelle} budgetmarke />
        <div class="legende">
          <span><i class="fa-solid fa-square c-modelle"></i>Modelle<b>{gb(s.modelle)}</b></span>
          {#if s.vektor > 0}<span><i class="fa-solid fa-square c-vektor"></i>Vektorspeicher<b>{gb(s.vektor)}</b></span>{/if}
          {#if s.apps > 0}<span title="Apps des Stellwerks: vom Stellwerk gestartet, kein KI-Dienst"><i class="fa-solid fa-square c-apps"></i>Apps<b>{gb(s.apps)}</b></span>{/if}
          <span title="Betriebssystem und übrige Programme"><i class="fa-solid fa-square c-system"></i>System<b>{gb(s.system)}</b></span>
        </div>
      </div>
      <div class="frei" class:warn={s.frei_im_budget < 0}>
        <b>{gb(s.frei)}</b> <em>frei</em>
        <span title="So viel darf die Leitstelle noch an Modellen laden, ohne Platz zu machen">{#if s.frei_im_budget < 0}kein Platz für Modelle{:else}<span class="zahl">{gb(s.frei_im_budget)}</span> für Modelle{/if}</span>
      </div>
    </div>
  {/each}
</div>
