### Neu
- **Wandthermostate:** Komfort-, Eco-, Min-/Max-Temperatur, Offset und Fenster-offen-Temperatur einstellbar, dazu „Konfiguration laden“, „Konfiguration erneut senden“ und „Aufwecken“
- **Anzeige am Wandthermostat:** Tasten „Anzeige: Isttemperatur“ und „Anzeige: Solltemperatur“
- **Urlaubsmodus mit Enddatum:** neue Aktion `maxcube_evolution.set_vacation`
- **Fehler zurücksetzen:** Taste am Cube, setzt den Fehlerzustand des Cubes zurück (kein Funkbefehl)
- **Dunkle Icon-Varianten** für den Dark Mode (ab HA 2026.3)

### Korrekturen
- **Boost-Dauer** ist jetzt eine Auswahl und erlaubt auch **60 Minuten** (vorher nur bis 30). Die bisherige Zahl-Entität wird automatisch entfernt.
- **Neue IP-Adresse** des Cubes nach einem DHCP-Wechsel wird jetzt dauerhaft gespeichert, nicht nur bis zum nächsten Neustart.
- Alle Funkbefehle aus der Oberfläche werden ab 80 % Funkauslastung abgelehnt (vorher nur die Diagnose-Tasten).
- Fehlermeldungen sind jetzt verständlich auf Deutsch statt „Unbekannter Fehler“.

### Entwicklung
- Tests liegen jetzt im Repository (`tests/`) und laufen bei jedem Push auf GitHub.

### Installation
HACS → ⋮ → Benutzerdefinierte Repositories → `https://github.com/Darkwulf183/maxcube-evolution` (Typ: Integration). Danach Home Assistant neu starten.
