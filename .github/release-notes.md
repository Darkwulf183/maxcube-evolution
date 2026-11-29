### Neu: Sicherung und Wiederherstellung (Seitenleiste „MAX! Cube“ → Sicherung)
- **Sicherung pro Gerät** ohne Funkverkehr: Parameter, Wochenprogramm, Räume und Namen. Automatisch nach jeder Änderung, täglich bestätigt, die letzten 30 automatischen plus dauerhaft markierte (★). Herunterladen als JSON und wieder hochladen.
- **Schutz bei Cube-Alzheimer:** Meldet der Cube plötzlich weniger Geräte, werden keine automatischen Sicherungen mehr angelegt und eine Benachrichtigung erscheint.
- **Wiederherstellung absichtlich sehr langsam:** Vorschau der Unterschiede pro Gerät, nur Unterschiede senden, ein Befehl nach dem anderen mit OK des Cubes, 30–60 s Pause, Funkauslastung unter 30 %, Nachlesen jedes Geräts, Stopp bei Warnzeichen und Fortsetzen an derselben Stelle (auch nach Neustart). Große rote Meldung mit Restzeit und dem Grund für das Tempo.
- **Raum- und Gerätenamen** nur auf ausdrücklichen Knopfdruck und nur bei denselben angelernten Geräten.

### Geändert: nur noch eine Verbindung zum Cube
- Alle eigenen Befehle (Temperatur, Boost, Wochenprogramm, Parameter usw.) laufen jetzt über die **dauerhaft offene Verbindung**, wie bei der Core-Integration und der Original-Software. Bisher öffnete jeder Befehl eine eigene Verbindung, danach wurde neu verbunden.
- **Kein regelmäßiges Neuverbinden** mehr (bisher alle 10 Minuten). Häufige Neuverbindungen gelten als Auslöser für Cube-Alzheimer.
- Die Funkauslastung kommt aus der Antwort auf jeden eigenen Befehl; Attribut **stand** zeigt, von wann der Wert ist. Nur wenn eine Warteschlange auf eine sinkende Funkauslastung wartet und der Wert älter als 15 Minuten ist, wird einmal neu verbunden.
- Ein verworfener Temperaturbefehl wird nicht mehr 30 Sekunden lang wiederholt (maxcube-api), sondern einmal gemeldet.
- Die Seite in der Seitenleiste heißt jetzt **MAX! Cube** mit den Bereichen Wochenprogramm und Sicherung.

### Installation
HACS → ⋮ → Benutzerdefinierte Repositories → `https://github.com/Darkwulf183/maxcube-evolution` (Typ: Integration). Danach Home Assistant neu starten.
