<script lang="ts">
  import type { Faehigkeit } from '../lib/typen.gen';
  import { FAEHIGKEIT } from '../lib/wort';

  // Fähigkeiten als kleine Symbole für dichte Listen; das Wort steht im Schwebehinweis
  let { liste }: { liste: Faehigkeit[] } = $props();
</script>

<span class="symbole">{#each liste as f (f)}<span class="fs" style:--fs-farbe={FAEHIGKEIT[f].farbe} title={FAEHIGKEIT[f].wort} aria-label={FAEHIGKEIT[f].wort}><i class="fa-solid {FAEHIGKEIT[f].symbol}"></i></span>{/each}</span>
