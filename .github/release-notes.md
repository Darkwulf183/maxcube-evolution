### Behoben
- **Boost wurde von den Thermostaten ignoriert.** Das Boost-Telegramm enthielt 0 °C als Temperatur; die Thermostate verwerfen das stillschweigend. Jetzt wird wie bei der Core-Integration (maxcube-api) die aktuelle Solltemperatur mitgeschickt.

### Neu (Test)
- Aktion **Portal-Mitschnitt** (`maxcube_evolution.portal_capture`): lauscht einige Minuten auf den Ports 80, 443 und 8080 und schreibt Anfragen an das abgeschaltete MAX!-Portal ins Protokoll. Antwortet nicht und ändert nichts am Cube. Läuft nur, wenn man sie startet.

### Verbessert
- Alle eigenen Befehle an den Cube und die `S:`-Antwort stehen im Debug-Log.

### Installation
HACS → ⋮ → Benutzerdefinierte Repositories → `https://github.com/Darkwulf183/maxcube-evolution` (Typ: Integration). Danach Home Assistant neu starten.
