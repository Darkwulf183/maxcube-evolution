### Neu
- **Automatischer Neustart** (Schalter am Cube) mit **Neustart nach** (5–240 min, Standard 30): Ist der Cube so lange nicht erreichbar, startet Evolution ihn per UDP neu. Danach wartet es mindestens die eingestellte Zeit, bevor es wieder neu startet; im Wartungsmodus mit verbundener Software nie. Geht die Uhr des Cubes danach falsch, wird sie automatisch gesetzt. Jeder Neustart erscheint als Benachrichtigung. Standardmäßig aus.

### Geändert
- **Entitäten aus Core-Integration übernehmen** ist einmalig: Nach einer Übernahme ist die Taste gesperrt (Attribute zeigen Zeitpunkt und Anzahl). Ein Lauf ohne Fund lässt sie frei.

### Installation
HACS → ⋮ → Benutzerdefinierte Repositories → `https://github.com/Darkwulf183/maxcube-evolution` (Typ: Integration). Danach Home Assistant neu starten.
