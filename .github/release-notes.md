### Geändert
- **Dauerhafte Verbindung zum Cube** wie bei der Core-Integration und der MAX!-Software: Evolution hält die Verbindung offen und fragt im eingestellten Intervall ab (Standard 60 s). Alle 10 Minuten wird neu verbunden, um Funkauslastung, freie Plätze und Uhrzeit zu lesen. Für eigene Befehle (Konfiguration lesen/senden, Wecken, Uhrzeit, Boost …) wird die Verbindung kurz freigegeben.
- Die MAX!-Software kann damit nicht mehr nebenbei direkt an den Cube, nur noch über den **Wartungsmodus**. Danach die Software komplett schließen.

### Installation
HACS → ⋮ → Benutzerdefinierte Repositories → `https://github.com/Darkwulf183/maxcube-evolution` (Typ: Integration). Danach Home Assistant neu starten.
