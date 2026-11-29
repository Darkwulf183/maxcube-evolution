### Neu: Wochenprogramm grafisch
- **Seitenleiste „MAX! Wochenprogramm“** und **Dashboard-Karte** (`custom:maxcube-week-card`): Wochenprogramm pro Raum bearbeiten wie bei der Fritz!Box. Grenzen mit der Maus ziehen (5 Minuten genau), Klick auf einen Block für Zeit und Temperatur (0,5 °C), Doppelklick bzw. langes Drücken zum Teilen, Tage kopieren (Mo–Fr, Sa–So, alle). Wahlweise Bedienung per Schieberegler.
- Bis zu **13 Blöcke pro Tag** und halbe Grad (maxcube-api konnte nur 7 und ganze Grad).
- **Schonende Übertragung über eine Warteschlange:** nur geänderte Tage, ein Tag nach dem anderen, mindestens 30 s Abstand, nur unter 50 % Funkauslastung, nicht bei gesperrtem Raum oder im Wartungsmodus, Wiederholung bei verworfenen Befehlen, übersteht Neustarts. Sensor **Wochenprogramm ausstehend** mit Restzeit.

### Außerdem
- Benachrichtigung bei lange gesperrtem Raum mit Bild des Fensterkontakts (aus 0.7.9).

### Installation
HACS → ⋮ → Benutzerdefinierte Repositories → `https://github.com/Darkwulf183/maxcube-evolution` (Typ: Integration). Danach Home Assistant neu starten. Die Seite „MAX! Wochenprogramm“ erscheint in der Seitenleiste (für Administratoren).
