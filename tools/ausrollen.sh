#!/usr/bin/env bash
# Leitstelle auf einen Rechner im Netz ausrollen: hochladen, dort holen, bauen, starten.
# Nutzung: tools/ausrollen.sh                        Ziel, Ordner und Datenordner des Hauses aus der privaten Wahrheit
#                                                     (handbuch ziel leitstelle)
#          ZIEL=benutzer@rechner ANMELDUNG=offen tools/ausrollen.sh   ein anderer Rechner; ORDNER=/pfad DATEN=/pfad
#                                                     zusätzlich möglich
# Anmeldung (LS-43): im Haus steht die Verwaltung hinter dem Konto der Kellerwolke (ANMELDUNG=posten, Adresse aus
# handbuch ziel kellerwolke). Auf einem anderen Rechner sagt ANMELDUNG es ausdrücklich: posten (dazu KELLERWOLKE=https://...)
# oder offen. Die Werte schreibt es dort in die .env des Klons, damit auch ein docker compose von Hand sie nimmt. Nach dem
# Start prüft es, dass die Verwaltung ohne Anmeldung wirklich zu ist.
# Ausgerollt wird nur, was im Repository liegt. Der Bau scheitert, wenn ein Test rot ist;
# dann läuft der alte Stand weiter. Gebaut wird, während der alte Stand weiterläuft; neu gestartet erst, wenn
# kein Auftrag mehr über die Leitstelle läuft (Lagebild: laeuft oder zugeteilt), damit keine Anfrage einer App
# mitten im Rechnen abreißt, höchstens WARTEN_S Sekunden (Vorgabe 600). SOFORT=1 tools/ausrollen.sh startet ohne zu warten.
# Das Zertifikat der Hausstelle für HTTPS (Vorschaltdienst auf dem Port vorne) stellt es am Mac mit mkcert aus, wenn es
# fehlt oder in weniger als 60 Tagen abläuft, mit den Namen aus dem Ziel und leitstelle.local; es liegt auf dem
# Zielrechner in <Ordner>/zertifikate.
# Nach einem gelungenen Ausrollen (neuer Stand läuft, Version antwortet) räumt es auf dem Zielrechner Docker auf:
# verwaiste Abbilder ohne Namen und den Baucache bis auf BAUCACHE_GB (Vorgabe 20 GB). Bei einem Fehlschlag bleibt alles
# stehen. Grund: Docker auf dem Pi lief mit 239 GB Baucache voll, weil kein Ausrollen je aufräumte (27.10.2026).
set -euo pipefail
BAUCACHE_GB="${BAUCACHE_GB:-20}"          # so viel Baucache darf nach dem Aufräumen bleiben, in GB
case "$BAUCACHE_GB" in
  ''|*[!0-9]*) echo "Abbruch: BAUCACHE_GB ist eine ganze Zahl in GB, nicht '$BAUCACHE_GB'" >&2; exit 1 ;;
esac
# >>> handbuch: vorher Seite, Einrichtungsskript, Probelauf und Bau des Handbuchs (eingesetzt von "handbuch einbinden")
handbuch_befehl="$(command -v handbuch || true)"
[ -n "$handbuch_befehl" ] || handbuch_befehl="$HOME/.local/bin/handbuch"
if [ ! -x "$handbuch_befehl" ]; then
  echo "Abbruch: das Werkzeug handbuch fehlt (Handbuch, Grundlage Mac)" >&2
  exit 1
fi
"$handbuch_befehl" freigabe "$(git -C "$(dirname "${BASH_SOURCE[0]}")" rev-parse --show-toplevel)" || {
  echo "Abbruch: das Handbuch ist nicht in Ordnung, nichts ausgerollt" >&2
  exit 1
}
# <<< handbuch
HIER="$(git -C "$(dirname "${BASH_SOURCE[0]}")" rev-parse --show-toplevel)"
ziel_wert() {
  "$handbuch_befehl" ziel leitstelle "$1" || { echo "Abbruch: $1 fehlt im Ziel (handbuch ziel leitstelle)" >&2; exit 1; }
}
if [ -z "${ZIEL:-}" ]; then
  ZIEL="$(ziel_wert rechner)"
  ORDNER="${ORDNER:-$(ziel_wert wurzel)}"
  DATEN="${DATEN:-$(ziel_wert LEITSTELLE_DATENORDNER)}"
  NAMEN="${NAMEN:-$(ziel_wert namen)}"
  UEBERSETZER="$(ziel_wert LEITSTELLE_UEBERSETZER_ADRESSE)"
  ANMELDUNG="${ANMELDUNG:-posten}"
  KELLERWOLKE="${KELLERWOLKE:-$("$handbuch_befehl" ziel kellerwolke adresse)}"
fi
case "${ANMELDUNG:-}" in
  offen) ;;
  posten) [ -n "${KELLERWOLKE:-}" ] || { echo "Abbruch: ANMELDUNG=posten braucht KELLERWOLKE=https://..." >&2; exit 1; } ;;
  *) echo "Abbruch: ANMELDUNG ist posten oder offen, nicht '${ANMELDUNG:-}'" >&2; exit 1 ;;
esac
VORNE_PORT="$(ziel_wert port:vorne)"
ENTWUERFE_PORT="$(ziel_wert port:entwuerfe)"
ORDNER="${ORDNER:-/home/${ZIEL%@*}/leitstelle}"
DATEN="${DATEN:-$ORDNER/daten}"
QUELLE="$(git -C "$HIER" remote get-url origin)"

if [ -n "$(git -C "$HIER" status --porcelain)" ]; then
  echo "Abbruch: es gibt nicht eingecheckte Änderungen; erst committen." >&2
  exit 1
fi
git -C "$HIER" push --quiet origin HEAD

echo "Rolle aus: $(git -C "$HIER" log -1 --format='%h %s' | cut -c1-80)"
ssh "$ZIEL" "set -e
  mkdir -p '$DATEN'
  if [ ! -d '$ORDNER/.git' ]; then rm -rf '$ORDNER' && git clone --quiet '$QUELLE' '$ORDNER'; fi
  cd '$ORDNER' && git fetch --quiet origin && git reset --quiet --hard origin/main"

# Einstellungen des Betriebs in die .env auf dem Zielrechner; übrige Zeilen dort bleiben
PROFIL=""; if [ "$ANMELDUNG" = posten ]; then PROFIL=posten; fi
ssh "$ZIEL" "cd '$ORDNER' && umask 077 && python3 -c '
import sys
neu = dict(z.split(\"=\", 1) for z in sys.stdin.read().splitlines() if \"=\" in z)
try:
    alt = open(\".env\").read().splitlines()
except FileNotFoundError:
    alt = []
open(\".env\", \"w\").write(\"\".join(z + chr(10) for z in [z for z in alt if z.split(\"=\", 1)[0] not in neu] + [k + \"=\" + w for k, w in neu.items()]))
'" <<UMGEBUNG
LEITSTELLE_DATENORDNER=$DATEN
LEITSTELLE_UEBERSETZER_ADRESSE=${UEBERSETZER:-}
LEITSTELLE_ANMELDUNG=$ANMELDUNG
LEITSTELLE_KELLERWOLKE_ADRESSE=${KELLERWOLKE:-}
COMPOSE_PROFILES=$PROFIL
UMGEBUNG
ssh "$ZIEL" "cd '$ORDNER' && docker compose build"

PI_HOST="${ZIEL#*@}"
NAMEN="${NAMEN:-$PI_HOST}"

# Zertifikat der Hausstelle für den Vorschaltdienst, noch mindestens 60 Tage gültig, sonst neu ausgestellt
HAUSSTELLE="$(mkcert -CAROOT)/rootCA.pem"
[ -f "$HAUSSTELLE" ] || { echo "Abbruch: die Hausstelle fehlt ($HAUSSTELLE)" >&2; exit 1; }
if ssh "$ZIEL" "openssl x509 -in '$ORDNER/zertifikate/leitstelle.pem' -noout -checkend 5184000" >/dev/null 2>&1; then
  echo "Zertifikat: vorhanden, noch mindestens 60 Tage gültig"
else
  ARBEIT="$(mktemp -d)"
  trap 'rm -rf "$ARBEIT"' EXIT
  # shellcheck disable=SC2086  # NAMEN ist eine Liste
  (cd "$ARBEIT" && mkcert -cert-file leitstelle.pem -key-file leitstelle-schluessel.pem $NAMEN leitstelle.local >/dev/null 2>&1)
  cp "$HAUSSTELLE" "$ARBEIT/rootCA.pem"
  ssh "$ZIEL" "mkdir -p '$ORDNER/zertifikate'"
  scp -q "$ARBEIT/leitstelle.pem" "$ARBEIT/leitstelle-schluessel.pem" "$ARBEIT/rootCA.pem" "$ZIEL:$ORDNER/zertifikate/"
  ssh "$ZIEL" "chmod 644 '$ORDNER/zertifikate/leitstelle.pem' '$ORDNER/zertifikate/rootCA.pem' && chmod 640 '$ORDNER/zertifikate/leitstelle-schluessel.pem'"
  echo "Zertifikat: ausgestellt für $NAMEN leitstelle.local, gültig bis $(openssl x509 -in "$ARBEIT/leitstelle.pem" -noout -enddate | cut -d= -f2)"
fi
HTTPS="https://$PI_HOST:$VORNE_PORT"
# Laufende Aufträge, im Container gefragt (die Verwaltung steht außen hinter der Anmeldung); eine Zahl, auch wenn keiner
# antwortet (sonst meldete pipefail zwei Zeilen und das Warten liefe bis zur Grenze)
laufend() {
  { ssh "$ZIEL" "docker exec leitstelle python -c 'import urllib.request as u; print(u.urlopen(\"http://127.0.0.1:8530/api/lage\", timeout=10).read().decode())'" 2>/dev/null || true; } | python3 -c 'import sys, json
try:
    print(sum(1 for a in json.load(sys.stdin).get("auftraege", []) if a.get("zustand") in ("laeuft", "zugeteilt")))
except ValueError:
    print(0)' || echo 0
}
if [ "${SOFORT:-}" != 1 ]; then
  # höchstens WARTEN_S (Vorgabe 600 s): Apps mit stetigem Strom lassen sonst nie einen ruhigen Moment; danach wird
  # ausgerollt, die Apps warten über den Appkern und versuchen erneut
  if [ "$(laufend)" != 0 ]; then echo "Wartet auf einen Moment ohne laufenden Auftrag (höchstens ${WARTEN_S:-600} s) ..."; fi
  BIS=$(( $(date +%s) + ${WARTEN_S:-600} ))
  while [ "$(laufend)" != 0 ] && [ "$(date +%s)" -lt "$BIS" ]; do sleep 1; done
fi
# Der Vorschaltdienst liest seine Datei nur beim Start, und Docker bemerkt eine geänderte Datei nicht: darum immer neu
ssh "$ZIEL" "set -e; cd '$ORDNER' && docker compose up -d && docker compose up -d --no-deps --force-recreate vorne && docker compose ps"

# Aufräumen auf dem Zielrechner, nur nach gelungenem Ausrollen: verwaiste Abbilder ohne Namen (docker image prune) und
# der Baucache bis auf die Grenze; benannte Abbilder und laufende Container bleiben. Gibt den freigegebenen Platz aus.
# Scheitert das Aufräumen, ist das Ausrollen trotzdem gelungen.
aufraeumen() {
  echo "Räumt Docker auf $PI_HOST auf: verwaiste Abbilder, Baucache bis $BAUCACHE_GB GB ..."
  ssh "$ZIEL" "set -eo pipefail
    abbilder=\$(docker image prune -f | sed -n 's/^Total reclaimed space: //p')
    baucache=\$(docker builder prune -f --max-used-space '${BAUCACHE_GB}GB' | sed -n 's/^Total:[[:space:]]*//p')
    echo \"Aufgeräumt: verwaiste Abbilder \${abbilder:-0B}, Baucache \${baucache:-0B} freigegeben (Grenze ${BAUCACHE_GB} GB)\"" \
    || echo "Aufräumen auf $PI_HOST gescheitert; das Ausrollen selbst ist gelungen" >&2
}

# Gesund heißt: der Kern antwortet über HTTPS mit Prüfung gegen die Hausstelle (direkt ist er seit LS-6 von außen nicht
# erreichbar) und die Entwürfe antworten
gesund() {
  curl -fsS --cacert "$HAUSSTELLE" "$HTTPS/gesundheit" >/dev/null 2>&1 \
    && curl -fsS "http://$PI_HOST:$ENTWUERFE_PORT/gesundheit" >/dev/null 2>&1
}
# Die Anmeldung gilt wirklich: ohne sie antwortet die Verwaltung mit 401. Sonst ist das Ausrollen gescheitert.
anmeldung_pruefen() {
  [ "$ANMELDUNG" = posten ] || return 0
  local pfad code
  for pfad in /api/lage /api/pruefprotokoll /; do
    code="$(curl -s -o /dev/null -m 10 -w '%{http_code}' --cacert "$HAUSSTELLE" "$HTTPS$pfad" || true)"
    if [ "$code" != 401 ]; then
      echo "Abbruch: $pfad antwortet ohne Anmeldung mit $code statt 401; die Anmeldung greift nicht" >&2
      return 1
    fi
  done
  echo "Anmeldung: Oberfläche und Verwaltung sind ohne Anmeldung zu"
}
for _ in $(seq 1 240); do
  if gesund; then
    anmeldung_pruefen || exit 1
    echo "Läuft: Leitstelle $HTTPS/  Entwürfe http://$PI_HOST:$ENTWUERFE_PORT/  (Version $(curl -fsS --cacert "$HAUSSTELLE" "$HTTPS/gesundheit" | python3 -c 'import sys,json; print(json.load(sys.stdin)["version"])'))"
    aufraeumen
    exit 0
  fi
  sleep 1
done
echo "Abbruch: Gesundheit auf $PI_HOST antwortet nicht (HTTPS :$VORNE_PORT oder Entwürfe :$ENTWUERFE_PORT)" >&2
exit 1
