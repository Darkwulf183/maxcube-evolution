### Behoben
- **Boost wurde von den Thermostaten ignoriert.** Das Boost-Telegramm enthielt 0 °C als Temperatur; die Thermostate verwerfen das stillschweigend. Jetzt wird wie bei der Core-Integration (maxcube-api) die aktuelle Solltemperatur mitgeschickt.

### Verbessert
- Alle eigenen Befehle an den Cube (Boost, Wecken, Uhrzeit setzen, Parameter usw.) und die `S:`-Antwort des Cubes stehen im Debug-Log.

### Installation
HACS → ⋮ → Benutzerdefinierte Repositories → `https://github.com/Darkwulf183/maxcube-evolution` (Typ: Integration). Danach Home Assistant neu starten.
