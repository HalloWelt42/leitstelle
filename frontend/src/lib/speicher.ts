import type { KnotenSicht, ModellSicht } from './typen.gen';

/** Der Anteil System eines Rechners, geteilt in die Apps des Stellwerks und den Rest (Betriebssystem und übrige
 *  Programme). System ist gemessen (belegt minus Modelle und Dienste); die Apps stecken darin, beides misst der
 *  Maschinenraum. Ohne gemessene Apps bleibt System ungeteilt; mehr als System sind die Apps nie. */
export function systemteile(k: KnotenSicht): { apps: number; rest: number } {
  const apps = k.last.apps?.gemessen ? Math.min(k.last.apps.gb, k.system_gb) : 0;
  return { apps, rest: k.system_gb - apps };
}

/** Ein Vektorspeicher (HELF-521) wird wie ein Modell geführt, steht im Speicher aber für sich: er hält Daten statt zu rechnen */
export const istVektorspeicher = (m: ModellSicht): boolean => m.faehigkeiten.includes('vektorsuche');

/** Wer auf einem Rechner wie viel Speicher belegt (eine Rechnung für Speicherleiste und Balken, HELF-521): Modelle
 *  im Speicher, Vektorspeicher, Apps des Stellwerks, übriges System und was frei ist (gesamt minus alles davor). */
export interface Speicheranteile {
  gesamt: number; modelle: number; vektor: number; apps: number; system: number; frei: number; budget: number; frei_im_budget: number;
}

export function speicheranteile(k: KnotenSicht, modelle: ModellSicht[]): Speicheranteile {
  const geladen = modelle.filter((m) => m.knoten === k.kennung && m.zustand !== 'frei');
  const belegt = (m: ModellSicht) => m.gb_jetzt ?? m.gb;   // was es wirklich belegt, nicht sein Bedarf (HELF-724)
  const vektor = geladen.filter(istVektorspeicher).reduce((s, m) => s + belegt(m), 0);
  const alle = geladen.reduce((s, m) => s + belegt(m), 0);
  const system = systemteile(k);
  return {
    gesamt: k.speicher_gb, modelle: alle - vektor, vektor, apps: system.apps, system: system.rest,
    frei: Math.max(0, k.speicher_gb - alle - k.system_gb), budget: k.budget_gb, frei_im_budget: k.frei_gb,
  };
}
