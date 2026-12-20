<script lang="ts">
  import { gb } from '../lib/format';
  import { speicheranteile } from '../lib/speicher';
  import type { KnotenSicht, ModellSicht } from '../lib/typen.gen';

  // Speicher eines Rechners als ein Balken: Modelle, Vektorspeicher, Apps des Stellwerks, System, frei; optional die
  // Budgetmarke. Die Rechnung steht in speicher.ts (eine Wahrheit mit der Legende der Speicherleiste).
  let { knoten, modelle, budgetmarke = false }: { knoten: KnotenSicht; modelle: ModellSicht[]; budgetmarke?: boolean } = $props();

  const s = $derived(speicheranteile(knoten, modelle));
  const anteil = (g: number) => `${Math.min(100, (g / Math.max(s.gesamt, 0.1)) * 100).toFixed(2)}%`;
</script>

<div class="sp-balken" class:mit-marke={budgetmarke}
     title="{knoten.name}: {gb(s.modelle)} Modelle{s.vektor ? `, ${gb(s.vektor)} Vektorspeicher` : ''}{s.apps ? `, ${gb(s.apps)} Apps` : ''}, {gb(s.system)} System, {gb(s.frei)} frei">
  {#if s.modelle > 0}<span class="b-modelle" style:width={anteil(s.modelle)}></span>{/if}
  {#if s.vektor > 0}<span class="b-vektor" style:width={anteil(s.vektor)}></span>{/if}
  {#if s.apps > 0}<span class="b-apps" style:width={anteil(s.apps)}></span>{/if}
  <span class="b-system" style:width={anteil(s.system)}></span>
  {#if budgetmarke}
    <span class="budget" style:left={anteil(s.budget)} data-wert="Budget {gb(s.budget)}"
          title="Budget für Modelle auf {knoten.name}: {gb(s.budget)}; darüber macht die Leitstelle zuerst Platz, bevor sie lädt"></span>
  {/if}
</div>
