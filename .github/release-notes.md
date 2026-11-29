### Verbessert: Anzeige nach Modus- und Temperaturbefehlen
- Ein neuer Modus (z. B. **Auto**) oder eine neue Temperatur erscheint **sofort beim Klick**, ohne Zwischenzustand.
- Bisher sprang die Anzeige kurz zurück, weil direkt nach dem Befehl noch der alte Stand vom Cube kam (das Thermostat hatte noch nicht geantwortet). Jetzt bleibt der gesendete Wert stehen, bis der Cube ihn bestätigt, höchstens 90 Sekunden. Danach gilt wieder, was der Cube meldet.
- Verwirft der Cube den Befehl, springt die Anzeige zurück und die Fehlermeldung erscheint.

Hinweis: In Räumen mit **Wandthermostat** gibt das Wandthermostat den Modus vor. Wird nur ein Heizkörperthermostat auf Auto gestellt, holt das Wandthermostat es wieder auf seinen Modus zurück. Dann das Wandthermostat umstellen.

(Alles aus 0.9.0: Sicherung und Wiederherstellung, nur noch eine Verbindung zum Cube.)
