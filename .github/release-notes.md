### Neu
- **Raumsperre wie in der Original-MAX!-Software:** Hat sich ein Fensterkontakt eines Raums seit dem letzten Cube-Start nicht gemeldet, sendet Evolution für diesen Raum keine Temperatur-, Modus-, Boost- oder Urlaubsbefehle. Die Meldung sagt, welcher Fensterkontakt fehlt; Abhilfe: Fenster einmal öffnen und schließen. Klima-Entitäten zeigen `raum_gesperrt` und `sperrgrund`.
- **Funkstatus „Veraltet“** (gültig, aber nicht aktuell), wie das Funkfehler-Symbol der MAX!-Software.
- **Geräte, die sich nicht melden:** Thermostate nach 1 Stunde, Fensterkontakte nach 24 Stunden ohne Daten erscheinen unter **Störungen** und zählen bei **Geräte mit Funkproblem**.

### Geändert
- „Keine Daten“ richtet sich wie in der MAX!-Software allein nach dem Bit „gültig“ (entspricht dem Fragezeichen).

### Installation
HACS → ⋮ → Benutzerdefinierte Repositories → `https://github.com/Darkwulf183/maxcube-evolution` (Typ: Integration). Danach Home Assistant neu starten.
