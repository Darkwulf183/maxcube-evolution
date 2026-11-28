### Neu: Funk-Diagnose
- **Je Gerät** neue Diagnose-Entitäten aus den Statusdaten des Cubes: **Funkverbindung**, **Fehler gemeldet**, **Bediensperre**. Alle Statusbits (z. B. „Cube bekannt“, „initialisiert“) stehen als Attribute an der Funkverbindung.
- **Am Cube** der Sensor **Geräte mit Funkproblem**: Anzahl und Namen der Geräte mit Verbindungsfehler oder verlorener Kopplung.
- Taste **Konfiguration erneut senden** je Heizkörperthermostat: schickt die im Cube gespeicherte Konfiguration noch einmal an das Gerät, um ein nicht synchrones Thermostat wieder auf den Stand des Cubes zu bringen.
- Taste **Aufwecken** je Thermostat
- Beide Tasten werden bei einer Funkauslastung ab 80 % abgelehnt.
- **Diagnose herunterladen** auf der Integrationsseite, IP-Adresse und Seriennummer unkenntlich gemacht

### Verbessert
- Funkauslastung und freie Speicherplätze werden jetzt bei jeder Abfrage aktualisiert, ohne zusätzliche Verbindung zum Cube (vorher nur bei jeder fünften Abfrage über eine eigene Verbindung).

Für die Statusdaten wird nichts zusätzlich gefunkt. Details stehen in der README unter „Funkprobleme finden und beheben“.

### Installation
HACS → ⋮ → Benutzerdefinierte Repositories → `https://github.com/Darkwulf183/maxcube-evolution` (Typ: Integration). Danach Home Assistant neu starten.
