"""Einstellungen des Kern-Dienstes. Eine Quelle: Umgebungsvariablen mit der Vorsilbe LEITSTELLE_.

Fachliche Regeln (Budget, Fristen, Schwellen) stehen nicht hier, sondern im Regelwerk in der
Datenbank und sind in der Oberfläche einstellbar. Hier steht nur, was der Dienst zum Starten braucht.
"""

from __future__ import annotations

from ipaddress import ip_address, ip_network
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

from .ports.dienste.bilder import BildablaufEinstellung, BildformatAblauf, ComfyAblauf
from .kern.schleifenwaechter import Schleifenregel

WURZEL = Path(__file__).resolve().parents[2]


class Konfig(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="LEITSTELLE_", env_file=None, env_parse_none_str="null")

    daten: Path = Field(default=WURZEL / ".run" / "daten", description="Datenordner: Datenbank und Tresorschlüssel")
    host: str = "0.0.0.0"
    port: int = 8530
    oberflaeche: Path | None = Field(default=WURZEL / "frontend" / "dist", description="gebaute Oberfläche; fehlt der Ordner, liefert der Dienst nur die Schnittstellen")
    erlaubte_netze: list[str] = Field(
        default=["127.0.0.0/8", "::1/128", "10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16", "fd00::/8", "fe80::/10"],
        description="Netze, aus denen Oberfläche und Verwaltung erreichbar sind (Heimnetz und VPN)")
    vorschaltung: list[str] = Field(
        default=[],
        description="Adressen oder Netze des Vorschaltdienstes (HTTPS davor): nur von dort gilt X-Forwarded-For als "
                    "Herkunft, damit Netzprüfung und Prüfprotokoll den echten Aufrufer sehen. Leer: der Kopf zählt nie")
    dienst_takt_s: float = Field(default=5.0, description="Abstand der Zustandsabfrage je Dienst im eigenen Netz")
    extern_abgleich_s: float = Field(default=900.0, description="Abstand der Zustandsabfrage externer Anbieter, wenn sie gesund sind (jede Abfrage zählt für ihre Grenze)")
    pruefung_ab_s: float = Field(default=5.0, description="erster Abstand nach einem Fehlschlag; er verdoppelt sich mit jedem weiteren")
    pruefung_hoechstens_s: float = Field(default=86400.0, description="größter Abstand zwischen zwei Prüfungen eines ausgefallenen Dienstes (ein Tag)")
    ausfall_ab_fehlschlag: int = Field(default=5, description="ab so vielen Fehlschlägen in Folge heißt der Zustand Ausfall statt nicht erreichbar")
    steckbrief_takt_s: float = Field(default=300.0, description="so oft holt die Leitstelle die Messwerte der Steckbriefe aus dem Verlauf")
    ca_datei: Path | None = Field(default=None, description="Wurzel der Hausstelle (rootCA.pem): ihr vertraut die Leitstelle zusätzlich "
                                  "zu den üblichen Stellen, wenn sie Rechner im Heimnetz über TLS anspricht (Durchleitung)")
    uebersetzer_adresse: str = Field(default="", description="Übersetzer mit dem gemeinsamen Übersetzungsspeicher (UEB-2), https mit Namen; "
                                     "leer: nicht eingerichtet. Sein Schlüssel steht im Datenordner in uebersetzer.schluessel")
    uebersetzer_takt_s: float = Field(default=30.0, description="Abstand der Zustandsabfrage des Übersetzers")
    verbindung_s: float = Field(default=10.0, description="Grenze für den Verbindungsaufbau zu Diensten; Arbeit selbst hat keine Lese-Grenze")
    hinweis_s: float = Field(default=15.0, description="Abstand der Wartehinweise in Strömen der Fassade")
    wieder_s: float = Field(default=30.0, description="Retry-After bei 429 und 503: wann ein neuer Versuch Sinn hat")
    schlaf_wieder_s: float = Field(default=60.0, description="Retry-After, wenn der Rechner des Dienstes schläft (rechner_schlaeft); "
                                                              "er wacht selten in Sekunden auf")
    fremde_nachlauf_s: float = Field(default=60.0, description="so lange muss ein Zugriff am Leitstand vorbei fehlen, bis er als weg gemeldet wird; "
                                                                "ein Programm, das den Läufer immer wieder kurz anspricht, gilt so als ein Zugriff")
    faehigkeitsprobe_s: float = Field(default=120.0, description="so lange wartet die Leitstelle je Modell auf die Antwort einer Fähigkeitsprobe "
                                                                  "(von Hand am Dienst ausgelöst); danach ist das Ergebnis unklar und das bisherige bleibt")
    laeufer_befehl_s: float = Field(default=60.0, description="so lange wartet die Leitstelle auf die Antwort des Maschinenraums, wenn er einen "
                                                               "Arbeiter des Läufers beenden soll (er selbst wartet bis zu seiner Anhaltezeit)")
    schleifenwaechter: Schleifenregel = Field(default_factory=Schleifenregel, description="wann ein Antwortstrom als Schleife gilt und abgebrochen "
                                              "wird; nur für Anwendungen mit eingeschaltetem Schleifenwächter")
    bildablage_mb: int = Field(default=2048, ge=0, description="so viel Platz bekommen erzeugte Bilder, die auf die Abholung durch ein Bildarchiv "
                                                                 "warten (Anwendung mit dem Recht bildarchiv); darüber fallen die ältesten weg")
    bildablaeufe: dict[str, BildablaufEinstellung] = Field(
        default_factory=lambda: {"bildschmiede": ComfyAblauf()},
        description="je Bilddienst (Kennung im Maschinenraum) der Ablauf, mit dem `/v1/images/generations` dort Bilder erzeugt, wenn "
                    "er nicht die Vorgabe nutzt; als JSON, zum Beispiel {\"bildschmiede\": {\"art\": \"comfyui\", \"checkpoint\": "
                    "\"flux1-schnell-fp8.safetensors\"}}")
    bildablauf_vorgabe: BildablaufEinstellung | None = Field(
        default_factory=BildformatAblauf,
        description="Ablauf jedes Bilddienstes ohne eigenen Eintrag in `bildablaeufe`: das übliche Bildformat (POST "
                    "/v1/images/generations mit b64_json, Steckbrief unter GET /v1/models), wie es die Dienste des Bildwerks "
                    "sprechen; als JSON, null heißt: nur Dienste mit eigenem Eintrag")

    @property
    def datenbank(self) -> Path:
        return self.daten / "leitstelle.sqlite"

    @property
    def tresor_schluessel(self) -> Path:
        return self.daten / "tresor.schluessel"

    @property
    def uebersetzer_schluessel(self) -> Path:
        """App-Schlüssel der Kellerwolke für die App Leitstelle; damit lässt der Übersetzer sie ein."""
        return self.daten / "uebersetzer.schluessel"

    def erlaubt(self, adresse: str | None) -> bool:
        """Liegt die Herkunft in einem erlaubten Netz? Ohne Adresse (Tests im Prozess) gilt sie als lokal."""
        if not adresse:
            return True
        try:
            ip = ip_address(adresse)
        except ValueError:
            return adresse in ("testclient", "localhost")
        return any(ip in ip_network(n, strict=False) for n in self.erlaubte_netze)
