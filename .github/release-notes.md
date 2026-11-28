### Neu
- **Wartungsmodus** (Schalter am Cube): Home Assistant vermittelt die MAX!-Software zum Cube. Software und Home Assistant laufen gleichzeitig; zum Anlernen muss Evolution nicht mehr deaktiviert werden. In der Software den Cube wählen, dessen Seriennummer mit **HA** beginnt. Am Cube wird nichts verändert.

### Behoben
- **Boost wurde von den Thermostaten ignoriert.** Das Boost-Telegramm enthält jetzt wie bei der Core-Integration die aktuelle Solltemperatur.

### Entfernt
- Die Test-Aktion **Portal-Mitschnitt** aus 0.7.1.1. Das MAX!-Portal ist seit 2023 abgeschaltet.

### Verbessert
- Alle eigenen Befehle an den Cube und die `S:`-Antwort stehen im Debug-Log.

### Installation
HACS → ⋮ → Benutzerdefinierte Repositories → `https://github.com/Darkwulf183/maxcube-evolution` (Typ: Integration). Danach Home Assistant neu starten.
