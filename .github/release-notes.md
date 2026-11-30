### Geändert: Sensor „Cube-Uhr Abweichung“ statt „Cube-Uhrzeit“
- Der Sensor zeigt jetzt die **Abweichung der Cube-Uhr in Minuten** (normalerweise 0). Bisher zeigte er die mitlaufende Uhrzeit, die sich jede Minute änderte und Logbuch und Verlauf füllte.
- Die Cube-Uhrzeit und wann sie gelesen wurde stehen als Attribute dabei. Der alte Sensor wird automatisch entfernt.

### Behoben
- Nach **„Uhrzeit setzen“** zeigen Sensor und „Störungen“ sofort die richtige Uhrzeit. Seit 0.9.0 (kein regelmäßiges Neuverbinden mehr) blieb die alte Abweichung bis zum nächsten Verbindungsaufbau stehen.

### Aus 0.9.2
- Räume mit Wandthermostat werden wie in der Original-Software als ganzer Raum über das Wandthermostat gesteuert.
