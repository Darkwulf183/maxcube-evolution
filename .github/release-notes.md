### Neu: Störungen auf einen Blick
- **Funkstatus je Gerät:** `OK`, `Verknüpfungsfehler`, `Antwortet nicht`, `Antwortet nicht + Verknüpfungsfehler` oder `Keine Daten`, eingeordnet wie in MAX! Home Automation. In den Attributen: ein Hinweis, was zu tun ist, seit wann der Zustand besteht, und alle Statusbits.
- **Störungen am Cube:** alles, was Aufmerksamkeit braucht, als lesbarer Text (Geräte mit Funkproblem, schwache Batterien, falsche Cube-Uhrzeit, unbekannte Geräte, Befehlsfehler).
- **Cube-Uhrzeit** als Sensor, mit Abweichung zur Ortszeit
- Taste **Uhrzeit setzen** am Cube: stellt Uhrzeit und Zeitzone (MEZ/MESZ) wie MAX! Home Automation. Wichtig nach einem Stromausfall, wenn der Cube im Jahr 2011 startet.
- **Unbekannte (verwaiste) Geräte**, die der Cube meldet, aber nicht kennt, werden angezeigt.
- **Firmware** des Cubes am Gerät

### Korrigiert
- **Geräte mit Funkproblem** zählt jetzt Verknüpfungsfehler **und** Fehlerzustand. Geräte ohne Daten (z. B. Fensterkontakte nach einem Cube-Neustart) zählen nicht mehr als Problem und stehen in einer eigenen Liste. Vorher wurden Thermostate mit Fehlerzustand übersehen und harmlose Fensterkontakte mitgezählt.
- **Klare Meldung**, wenn der Cube belegt ist: Statt „timed out“ ein Hinweis auf andere Programme mit Verbindung zum Cube.
- **Temperaturen** werden in Home Assistant 2026.11+ über `native_current_temperature` / `native_target_temperature` geliefert (die alten Namen fallen mit 2027.11 weg). Ältere Versionen funktionieren weiter.

### Installation
HACS → ⋮ → Benutzerdefinierte Repositories → `https://github.com/Darkwulf183/maxcube-evolution` (Typ: Integration). Danach Home Assistant neu starten.
