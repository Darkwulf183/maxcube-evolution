# MAX! Cube Evolution

<img src="https://raw.githubusercontent.com/Darkwulf183/maxcube-evolution/main/icon.png" alt="MAX! Cube Evolution" width="160" align="right">

[![HACS Custom](https://img.shields.io/badge/HACS-Custom-41BDF5.svg)](https://hacs.xyz/)
[![Validate](https://github.com/Darkwulf183/maxcube-evolution/actions/workflows/validate.yml/badge.svg)](https://github.com/Darkwulf183/maxcube-evolution/actions/workflows/validate.yml)
[![Tests](https://github.com/Darkwulf183/maxcube-evolution/actions/workflows/tests.yml/badge.svg)](https://github.com/Darkwulf183/maxcube-evolution/actions/workflows/tests.yml)
![Version](https://img.shields.io/github/v/release/Darkwulf183/maxcube-evolution)

Home-Assistant-Integration für das **eQ-3 MAX! Cube LAN Gateway** mit Heizkörperthermostaten, Wandthermostaten und Fensterkontakten. Sie ist der Nachfolger der Core-Integration `maxcube`: komplett über die Oberfläche einrichtbar, mit **Thermostat-Parametern, Boost-Telegramm, Cube-Diagnose** und einer **Taste zum Übernehmen der alten Core-Entitäten**.

## Funktionen

- **Thermostate** als Klima-Entitäten: Automatik, Manuell, Aus, Boost, Komfort, Eco, Urlaub
- **Urlaubsmodus mit Enddatum** über die Aktion `maxcube_evolution.set_vacation`
- **Echter MAX!-Boost**: Es wird das Boost-Telegramm gesendet, keine Ersatz-Temperatur
- **Ventilöffnung** je Heizkörperthermostat als Sensor
- **Fensterkontakte** und **Batteriestatus** als Binärsensoren
- **Parameter der Heizkörperthermostate** einstellbar: Komfort-, Eco-, Min-/Max-Temperatur, Offset, Fenster-offen-Temperatur und -Dauer, Boost-Dauer (bis 60 min) und -Ventilöffnung, maximale Ventilöffnung, Ventil-Offset
- **Parameter der Wandthermostate** einstellbar: Komfort-, Eco-, Min-/Max-Temperatur, Offset, Fenster-offen-Temperatur
- **Anzeige am Wandthermostat** umschaltbar zwischen Ist- und Solltemperatur
- **Cube-Diagnose**: Störungen als lesbarer Text, Geräte mit Funkproblem, Funkauslastung (Duty Cycle), freie Speicherplätze, Befehlsfehler, Abweichung der Cube-Uhr, Firmware
- **Funk-Diagnose je Gerät** wie in MAX! Home Automation: Funkstatus mit Hinweis, Funkverbindung, Fehlerzustand, Bediensperre
- **Uhrzeit des Cubes setzen**, z. B. nach einem Stromausfall
- **Nicht synchrone Thermostate reparieren**: Konfiguration erneut senden, Gerät aufwecken
- **Diagnose herunterladen** mit allen Statusdaten für die Fehlersuche
- **Automatische Suche** des Cubes im Netzwerk. Ein über die Suche eingerichteter Cube wird nach einem IP-Wechsel (DHCP) wiedergefunden, und die neue Adresse wird gespeichert.
- **Tasten am Cube:** Neustart, Uhrzeit setzen, Fehler zurücksetzen; dazu Dienste zum Neuverbinden und Neustarten
- **Wochenprogramm grafisch bearbeiten:** eigene Seite in der Seitenleiste und Dashboard-Karte, Blöcke mit der Maus ziehen (5 Minuten genau) oder per Schieberegler, schonende Übertragung über eine Warteschlange
- **Sicherung und Wiederherstellung pro Gerät:** automatische Sicherung aller Parameter, Wochenprogramme, Räume und Namen ohne Funkverkehr; sehr langsame, geprüfte Wiederherstellung gegen „Cube-Alzheimer“
- **Automatischer Neustart:** startet den Cube per UDP neu, wenn er eine einstellbare Zeit nicht erreichbar war
- **Wartungsmodus:** Home Assistant vermittelt die MAX!-Software zum Cube, damit beide gleichzeitig laufen können (z. B. zum Anlernen)
- **Übernahme aus der Core-Integration**: Entitäts-IDs, Automationen, Dashboards und Verlauf bleiben erhalten

Das Funkprotokoll für Parameter und Boost stammt aus [MAX! Home Automation](http://www.dmitry-kazakov.de/ada/max_home_automation.htm) von Dmitry A. Kazakov und wurde Byte für Byte damit abgeglichen.

## Voraussetzungen

- Home Assistant **2024.12** oder neuer
- Ab **2026.3** wird das Integrations-Icon lokal angezeigt (Ordner `brand/`)
- Ein MAX! Cube im selben Netzwerk, TCP-Port **62910** und UDP-Port **23272** (Suche) erreichbar
- Der Cube erlaubt nur wenige gleichzeitige Verbindungen. Evolution hält **eine** Verbindung dauerhaft offen (wie die Core-Integration und die MAX!-Software) und schickt auch alle eigenen Befehle darüber. Es gibt kein regelmäßiges Neuverbinden: Häufige Neuverbindungen gelten im Forum als Auslöser für „Cube-Alzheimer“. Neu verbunden wird nur nach einem Fehler, nach dem Wartungsmodus, auf Knopfdruck oder einmal, wenn eine Warteschlange auf eine sinkende Funkauslastung wartet und der Wert älter als 15 Minuten ist. MAX! Home Automation oder die Core-Integration `maxcube` sollten nicht gleichzeitig laufen; die MAX!-Software nur über den **Wartungsmodus**.

## Installation

### Über HACS (empfohlen)

1. HACS öffnen → oben rechts **⋮** → **Benutzerdefinierte Repositories**
2. Repository: `https://github.com/Darkwulf183/maxcube-evolution`, Typ: **Integration** → **Hinzufügen**
3. Nach **MAX! Cube Evolution** suchen → **Herunterladen**
4. Home Assistant **neu starten**

[![In HACS öffnen](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=Darkwulf183&repository=maxcube-evolution&category=integration)

### Manuell

1. Den Ordner `custom_components/maxcube_evolution` aus dem [neuesten Release](https://github.com/Darkwulf183/maxcube-evolution/releases) nach `/config/custom_components/` kopieren
2. Home Assistant **neu starten**

## Einrichtung

1. **Einstellungen → Geräte & Dienste → Integration hinzufügen → MAX! Cube Evolution**

   [![Integration hinzufügen](https://my.home-assistant.io/badges/config_flow_start.svg)](https://my.home-assistant.io/redirect/config_flow_start/?domain=maxcube_evolution)

2. Den gefundenen Cube auswählen oder **IP-Adresse manuell eingeben** (Port Standard: `62910`)
3. Optional unter **Konfigurieren**: Abfrageintervall in Sekunden (30–600, Standard 60). Die Verbindung bleibt dazwischen offen; abgefragt wird in diesem Intervall.

### Thermostat-Parameter ändern

Die Parameter-Entitäten eines Heizkörper- oder Wandthermostats sind zuerst „nicht verfügbar“. Das ist Absicht, damit nichts Ungeprüftes geschrieben wird.

1. Am Thermostat-Gerät **Konfiguration laden** drücken
2. Danach den gewünschten Wert ändern. Die Integration liest die aktuelle Konfiguration vor dem Schreiben frisch ein, damit nichts anderes überschrieben wird, und liest sie danach zur Kontrolle noch einmal.

Jeder geänderte Wert ist ein Funkbefehl und zählt zur Funkauslastung des Cubes. Ab 80 % Funkauslastung lehnt die Integration Änderungen ab.

Die Boost-Dauer ist eine Auswahl, weil das Thermostat nur 0–30 Minuten in 5er-Schritten oder 60 Minuten kennt. Wandthermostate haben keine Fenster-offen-Dauer und keine Ventil-Einstellungen.

### Räume mit Wandthermostat

In einem Raum mit Wandthermostat gibt das Wandthermostat Modus und Solltemperatur vor und holt die Heizkörperthermostate wieder auf seinen Stand zurück. Wie in der Original-MAX!-Software gelten Temperatur, Modus (Auto/Heizen/Aus, Komfort, Eco) und Urlaub deshalb immer für den **ganzen Raum**: Egal welches Thermostat des Raums bedient wird, der Befehl geht (als ein Funkbefehl) an das Wandthermostat, und alle Thermostate des Raums zeigen sofort den neuen Wert. Räume ohne Wandthermostat werden wie bisher pro Gerät gesteuert. Boost bleibt pro Gerät.

### Anzeige am Wandthermostat

Mit den Tasten **Anzeige: Isttemperatur** und **Anzeige: Solltemperatur** am Wandthermostat stellst du ein, was das Display zeigt. Der Cube meldet die aktuelle Einstellung nicht zurück, deshalb sind es zwei Tasten statt eines Schalters.

### Urlaubsmodus mit Enddatum

Die Aktion `maxcube_evolution.set_vacation` setzt ein Thermostat bis zu einem Zeitpunkt in den Urlaubsmodus. Danach kehrt es selbst in den Automatikmodus zurück. Die Zeit wird auf 30 Minuten abgerundet.

```yaml
action: maxcube_evolution.set_vacation
target:
  entity_id: climate.bad_thermostat
data:
  end_time: "2026-12-27 18:00:00"
  temperature: 12
```

## Wochenprogramm

Die Thermostate speichern ihr Wochenprogramm selbst und heizen im Automatikmodus danach, auch wenn Home Assistant oder der Cube einmal ausfallen. MAX! Cube Evolution bearbeitet dieses Programm **pro Raum** (wie die Original-MAX!-Software): alle Thermostate eines Raums bekommen dasselbe Programm.

### Bedienen

- **Seitenleiste → MAX! Cube → Wochenprogramm:** alle Räume als Reiter, je Raum eine Wochenansicht wie bei der Fritz!Box.
  - **Ziehen:** die Grenze zwischen zwei Blöcken mit der Maus (oder dem Finger) verschieben, in 5-Minuten-Schritten.
  - **Klick auf einen Block:** Von/Bis und Temperatur (0,5 °C genau) einstellen oder den Block löschen.
  - **Doppelklick** (Handy: lange drücken): Block an dieser Stelle teilen.
  - **Kopieren…:** einen Tag auf Mo–Fr, Sa–So, alle oder einzelne Tage übertragen.
  - **Schieberegler:** oben rechts umschaltbar, für alle, die lieber Regler bedienen.
  - **Übertragen:** schickt nur die wirklich geänderten Tage.
- **Dashboard-Karte:** Karte hinzufügen → „MAX! Wochenprogramm“, oder in YAML:

  ```yaml
  type: custom:maxcube-week-card
  room: Wohnzimmer      # Raumname oder Raum-ID
  mode: drag            # oder: slider
  cube: KEQ1234567      # nur bei mehreren Cubes: Teil von Name oder Seriennummer
  ```

- **Mehrere Cubes:** Sind mehrere Cubes eingerichtet, erscheint oben auf der Seite **MAX! Cube** eine Auswahl der Cubes. Wochenprogramm und Sicherung zeigen dann den gewählten Cube; die Auswahl bleibt gespeichert. Ein Punkt am Cube zeigt wartende Wochenprogramme, ein roter Punkt eine laufende oder angehaltene Wiederherstellung. Der **Wartungsmodus** kann immer nur für einen Cube gleichzeitig eingeschaltet sein (er belegt die festen Ports der MAX!-Software).

Pro Tag sind höchstens **13 Blöcke** möglich, mehr Schaltpunkte speichern die Thermostate nicht. Temperaturen 4,5–30,5 °C.

### Schonende Übertragung

Jeder geänderte Tag braucht zwei Funkbefehle für den ganzen Raum. Viele Befehle in kurzer Zeit gelten in Foren als Auslöser dafür, dass der Cube seine Einstellungen verliert („Cube-Alzheimer“). Deshalb gehen Programme über eine **Warteschlange**:

- ein Tag nach dem anderen, mindestens 30 Sekunden Abstand,
- nur solange die Funkauslastung unter 50 % liegt (Raumbedienung hat immer Reserve),
- nicht, solange die MAX!-Software im Wartungsmodus verbunden ist oder der Raum gesperrt ist (offenes Fenster, Fensterkontakt ohne Daten),
- verwirft der Cube einen Befehl, wird der Tag später erneut versucht (bis zu 5-mal),
- die Warteschlange übersteht einen Neustart von Home Assistant.

Ein einzelner Raum ist meist in wenigen Minuten übertragen, ein komplett neues Haus kann mehrere Stunden dauern. Im Editor zeigt jeder Tag „wartet“ oder „wird gesendet“; der Sensor **Wochenprogramm ausstehend** zeigt die offenen Tage mit Restzeit.

## Sicherung und Wiederherstellung

Seitenleiste → **MAX! Cube** → **Sicherung**.

### Sichern

Gesichert wird **pro Gerät**: alle Parameter (Komfort, Eco, Min/Max, Offset, Fenster-offen, Boost, Entkalkung, Ventil) und das Wochenprogramm, dazu Räume und Gerätenamen. Die Daten stammen aus dem, was der Cube ohnehin schickt; eine Sicherung kostet **keinen Funkbefehl**.

- **Automatisch** nach jeder Änderung (bei mehreren Änderungen hintereinander einmal, wenn es ruhig ist). Ein unveränderter Stand wird täglich als „bestätigt“ vermerkt statt erneut gespeichert.
- **Jetzt sichern** legt eine Sicherung von Hand an. Mit ★ markierte Sicherungen bleiben dauerhaft, von den automatischen die letzten 30.
- **Herunterladen** speichert eine Sicherung als JSON-Datei, **Sicherung hochladen** liest sie wieder ein (z. B. nach einer Neuinstallation von Home Assistant).
- **Schutz bei Cube-Alzheimer:** Meldet der Cube plötzlich weniger Geräte als die letzte Sicherung, werden automatische Sicherungen angehalten, damit die gute Sicherung nicht überschrieben wird, und eine Benachrichtigung erscheint. Wurden Geräte absichtlich entfernt, „Jetzt sichern“ drücken.

### Wiederherstellen

**Wiederherstellen …** zeigt zuerst pro Gerät, was sich gegenüber dem Cube unterscheidet (Sicherung ↔ Cube jetzt). Geräte lassen sich abwählen. Gesendet werden **nur die Unterschiede**, und zwar absichtlich **sehr langsam**:

- immer nur **ein Befehl**, danach Warten auf das OK des Cubes,
- **30–60 Sekunden Pause** zwischen zwei Befehlen,
- nur solange die **Funkauslastung unter 30 %** liegt,
- jedes Gerät wird danach **nachgelesen** (nur Netzwerk, kein Funk); was nicht angekommen ist, wird wiederholt,
- **Stopp bei Warnzeichen:** Cube meldet weniger Geräte, verwirft wiederholt Befehle, kein freier Speicher, länger nicht erreichbar, oder ein Gerät übernimmt eine Einstellung auch nach 3 Versuchen nicht. **Fortsetzen** macht dort weiter, wo es aufgehört hat. Auch nach einem Neustart von Home Assistant geht es weiter.
- Vorher wird der jetzige Stand automatisch gesichert („vor Wiederherstellung“).

Während der Wiederherstellung zeigt eine große rote Meldung die **geschätzte Restzeit** und den Grund für das langsame Tempo: Viele Funkbefehle kurz hintereinander gelten im Forum als Auslöser für „Cube-Alzheimer“, eine schnelle Wiederherstellung kann den Cube gleich wieder abstürzen lassen. Ein komplettes Haus kann viele Stunden dauern. Wochenprogramme aus dem Editor warten so lange.

**Raum- und Gerätenamen** werden nur auf ausdrücklichen Knopfdruck zurückgeschrieben (nur Netzwerk, kein Funk) und nur, wenn im Cube dieselben Geräte angelernt sind wie in der Sicherung. Hat der Cube Geräte ganz vergessen, müssen sie zuerst mit der MAX!-Software (über den **Wartungsmodus**) neu angelernt werden; danach spielt die Wiederherstellung die Einstellungen zurück.

## Funkprobleme finden und beheben

Blinkt am Thermostat das Antennensymbol, hat das Gerät laut eQ-3-Anleitung die Verbindung zu angelernten MAX!-Komponenten verloren. Das kann der Cube sein, aber auch ein Partner im selben Raum (Fensterkontakt, Wandthermostat). Schnelles Blinken kann auch bedeuten, dass das Funkbudget (Duty Cycle) aufgebraucht ist.

Der Cube meldet bei jeder Abfrage für jedes Gerät seine Statusbits. MAX! Cube Evolution wertet sie so aus wie MAX! Home Automation und zeigt sie direkt am Gerät und gesammelt am Cube an. Dafür wird nichts zusätzlich gefunkt.

### Am Gerät

| Entität | Bedeutung |
|---|---|
| **Funkstatus** | `OK`, `Verknüpfungsfehler`, `Antwortet nicht`, `Antwortet nicht + Verknüpfungsfehler`, `Veraltet` oder `Keine Daten` (wie die Original-MAX!-Software: „Keine Daten“ entspricht ihrem Fragezeichen). In den Attributen stehen ein Hinweis, was zu tun ist, seit wann der Zustand besteht und alle Statusbits. |
| **Funkverbindung** | Aus = Verknüpfungsfehler (Link-Fehler) |
| **Fehler gemeldet** | An = Fehlerzustand, das Gerät antwortet nicht wie erwartet |
| **Bediensperre** | Die Tasten am Gerät sind gesperrt |

Was die Zustände bedeuten:

- **Verknüpfungsfehler:** Das Gerät kann mit seinen Partnern im Raum nicht richtig zusammenarbeiten. Ein Thermostat reagiert dann zum Beispiel nicht auf den Fensterkontakt, lässt sich aber weiter über den Cube steuern. Meist eine Konfigurationsfrage.
- **Antwortet nicht:** Der Cube meldet einen Fehlerzustand für das Gerät. Batterien, Funkweg und Funkauslastung prüfen.
- **Veraltet:** Der Cube kennt das Gerät, hat aber zuletzt keine aktuellen Daten bekommen. Die MAX!-Software zeigt dafür das Funkfehler-Symbol.
- **Keine Daten:** Der Cube hat seit seinem letzten Start nichts von dem Gerät gehört (in der MAX!-Software das Fragezeichen). Thermostate melden sich nach einem Neustart meist innerhalb weniger Minuten wieder. Fensterkontakte melden sich erst, wenn das Fenster einmal geöffnet oder geschlossen wird.
- **Meldet sich nicht:** Bleibt ein Thermostat länger als **1 Stunde** oder ein Fensterkontakt länger als **24 Stunden** ohne Daten, steht er unter **Störungen** (Batterie leer oder Funkweg gestört).

#### Raumsperre bei offenem Fenster oder Fensterkontakt ohne Daten

Wie die Original-MAX!-Software sperrt Evolution einen Raum für Temperatur, Modus, Boost und Urlaubsmodus,

- solange dort ein **Fenster offen** ist, oder
- solange sich ein **Fensterkontakt** des Raums seit dem letzten Start des Cubes **nicht gemeldet** hat (dann ist unklar, ob das Fenster offen ist).

Der Cube verwirft solche Befehle sonst und baut dabei die Verbindung neu auf. Die Klima-Entitäten zeigen die Sperre mit den Attributen `raum_gesperrt` und `sperrgrund`. **Abhilfe:** Fenster schließen. Bei einem Fensterkontakt ohne Daten das **Fenster einmal öffnen und wieder schließen** (die LED am Kontakt blinkt dabei einmal); dann ist der Raum frei. Meldet er sich nicht, die **Batterien prüfen** (2× AAA). Fensterkontakte lassen sich nicht aus der Ferne aufwecken, sie senden laut eQ-3 nur beim Öffnen und Schließen.

Ist ein Raum wegen eines stummen Fensterkontakts **länger als 3 Stunden** gesperrt und jemand versucht dort etwas einzustellen, erscheint zusätzlich eine **Benachrichtigung** in Home Assistant mit dem betroffenen Kontakt, einem Bild und genau diesen Schritten. Automationen, die Temperaturen setzen, sollten das berücksichtigen (z. B. Bedingung „Fenster geschlossen“), sonst melden sie einen Fehler.

### Am Cube

| Entität | Bedeutung |
|---|---|
| **Störungen** | Alles, was Aufmerksamkeit braucht, als lesbarer Text: Geräte mit Funkproblem, schwache Batterien, falsche Cube-Uhrzeit, unbekannte Geräte, Befehlsfehler. Sonst `Keine`. |
| **Geräte mit Funkproblem** | Anzahl der Geräte mit Verknüpfungsfehler, Fehlerzustand, veralteten Daten oder die sich zu lange nicht melden. Die Attribute listen die Geräte je Zustand, dazu Geräte ohne Daten, schwache Batterien und Geräte, die der Cube meldet, aber nicht kennt (verwaiste Geräte). |
| **Cube-Uhr Abweichung** | Wie viele Minuten die Uhr des Cubes von Home Assistant abweicht (normalerweise 0). Attribute: die Cube-Uhrzeit und wann sie gelesen wurde. Der Cube meldet seine Uhr beim Verbindungsaufbau, also auch nach jedem Neustart des Cubes. |

### Was hilft

1. **Funkauslastung** am Cube prüfen. Liegt sie hoch, erst warten.
2. Am Gerät **Aufwecken** drücken (ein Funkbefehl).
3. **Konfiguration erneut senden** drücken. Die Integration liest die im Cube gespeicherte Konfiguration und schickt sie noch einmal an das Thermostat, wie „An Gerät senden“ in der MAX!-Software. Das sind zwei Funkbefehle beim Heizkörperthermostat, einer beim Wandthermostat.
4. Bleibt der Fehler: Batterien tauschen, Funkweg prüfen.
5. Hilft das nicht, das Gerät löschen und neu anlernen, mit der MAX!-Software über den **Wartungsmodus** (siehe unten). Bei Verknüpfungsfehlern im Raum mit Wandthermostat am besten alle Geräte des Raums. Andere Programme wie MAX! Home Automation nur mit **deaktiviertem Evolution** benutzen, sonst kämpfen beide um die Verbindung zum Cube.

Alle Funkbefehle aus der Oberfläche werden abgelehnt, solange die Funkauslastung bei 80 % oder höher liegt. Meldet der Cube bei **Befehlsfehler** dauerhaft „Fehler“, setzt die Taste **Fehler zurücksetzen** am Cube den Fehlerzustand zurück.

### Uhrzeit des Cubes

Nach einem Stromausfall startet der Cube mit einer falschen Uhrzeit, oft im Jahr 2011. Thermostate im Automatikmodus folgen dann einer falschen Zeit. „Störungen“ meldet eine Abweichung von mehr als 10 Minuten. Die Taste **Uhrzeit setzen** am Cube stellt Uhrzeit und Zeitzone (MEZ/MESZ) auf die Ortszeit von Home Assistant, so wie MAX! Home Automation.

### Neustart des Cubes

Die Taste **Neustart** am Cube (oder die Aktion `maxcube_evolution.reboot`) startet den Cube per UDP neu. Das ist kein Werksreset: Räume, Geräte und Einstellungen bleiben erhalten. Danach geht die Uhr des Cubes meist falsch, also anschließend **Uhrzeit setzen** drücken. Die Geräte zeigen eine Weile „Keine Daten“, bis sie sich wieder melden.

### Automatischer Neustart

Mit dem Schalter **Automatischer Neustart** am Cube startet Evolution den Cube selbst neu, wenn er länger nicht erreichbar war. Die Zeit stellst du mit **Neustart nach** ein (5 bis 240 Minuten, Standard 30).

- Der Neustart geht per UDP an die Seriennummer, er funktioniert also auch, wenn die TCP-Verbindung hängt oder ein anderes Programm den Cube blockiert.
- Nach einem automatischen Neustart wartet Evolution mindestens die eingestellte Zeit, bevor es wieder neu startet. Ein Cube, der ganz ausgefallen ist, wird also nicht dauernd neu gestartet.
- Ist die Software im **Wartungsmodus** verbunden, startet Evolution nie neu.
- Geht die Uhr des Cubes nach dem Neustart falsch, setzt Evolution sie selbst.
- Jeder automatische Neustart erscheint als Benachrichtigung in Home Assistant. Die Attribute des Schalters zeigen, seit wann der Cube nicht erreichbar ist, wann zuletzt neu gestartet wurde und wie oft.

Der Schalter ist nach der Installation aus. Ein Cube, der ganz ohne Strom ist oder in einem anderen Netz (VLAN) steht, lässt sich so nicht neu starten.

### Fehlersuche im Detail

**Einstellungen → Geräte & Dienste → MAX! Cube Evolution → ⋮ → Diagnose herunterladen**. Die Datei enthält Funkstatus, Statusbits, Werte und geladene Konfigurationen aller Geräte sowie Uhrzeit und Firmware des Cubes. IP-Adresse und Cube-Seriennummer sind darin unkenntlich gemacht.

## Wartungsmodus: MAX!-Software neben Home Assistant

Der Cube nimmt kaum mehr als eine Verbindung gleichzeitig an, und Evolution hält seine Verbindung dauerhaft offen. Bisher musste Evolution deshalb deaktiviert werden, um mit der MAX!-Software Geräte anzulernen oder Räume zu ändern. Mit dem Schalter **Wartungsmodus** am Cube-Gerät übernimmt Home Assistant die Vermittlung:

1. **Wartungsmodus** einschalten.
2. MAX!-Software starten. Sie findet zwei Cubes: den echten und einen, dessen Seriennummer mit **HA** beginnt und der die Adresse von Home Assistant hat. **Diesen auswählen.**
3. Home Assistant reicht alles unverändert an den Cube durch. Was die Software vom Cube bekommt, liest Evolution mit; die Entitäten bleiben aktuell.
4. Solange die Software verbunden ist, sendet Evolution selbst nichts an den Cube; Befehle aus Home Assistant werden mit einem Hinweis abgelehnt.
5. Software **komplett** schließen (auch in der Taskleiste), dann **Wartungsmodus** ausschalten. Bleibt die Software offen, verbindet sie sich später direkt mit dem echten Cube und blockiert ihn.

Am Cube wird nichts verändert. Nach einem Neustart von Home Assistant ist der Wartungsmodus aus. Benutzt werden TCP-Port 62910 und UDP-Port 23272 auf Home Assistant.

## Umstieg von der Core-Integration `maxcube`

Die Core-Integration wird per YAML eingerichtet. Ihre Entitäten bleiben nach dem Entfernen als verwaiste Einträge stehen und blockieren die Entitäts-IDs. MAX! Cube Evolution kann sie übernehmen.

1. Den Abschnitt `maxcube:` aus der `configuration.yaml` entfernen
2. Home Assistant **neu starten**
3. MAX! Cube Evolution installieren und einrichten (siehe oben). Die neuen Entitäten heißen zunächst z. B. `climate.bad_thermostat_2`.
4. Am Gerät **MAX! Cube** die Taste **Entitäten aus Core-Integration übernehmen** drücken

Danach heißen die Entitäten wieder wie vorher, z. B. `climate.bad_thermostat`. Automationen, Dashboards und der Verlauf funktionieren weiter. Name, Symbol, Bereich, Aliase, Labels, Kategorien und „ausgeblendet“ der alten Entität werden übernommen. Eine Benachrichtigung zeigt, was übernommen und was übersprungen wurde.

Übernommen werden Klima-Entitäten, Fensterkontakte und Batteriesensoren. Die Taste ändert nur die Entitäts-Registry von Home Assistant und sendet nichts an den Cube. Sie lässt sich **einmal** nutzen: Sobald sie Entitäten übernommen hat, ist sie gesperrt; ihre Attribute zeigen, wann und wie viele übernommen wurden. Findet sie nichts, bleibt sie frei. Ein Backup vorher ist trotzdem empfehlenswert.

### Zurück zur Core-Integration

Nach einer Übernahme heißt dieselbe Taste **Entitäten an Core-Integration zurückgeben**. Sie ist abgesichert:

1. **Erster Druck:** Die Taste wird nur freigeschaltet. Ihr Name wechselt auf „Rückgabe bestätigen: erneut drücken“, eine Benachrichtigung erklärt, was passiert.
2. **Zweiter Druck innerhalb von 60 Sekunden:** Die Entitäten von Evolution werden in `…_evolution` umbenannt, die bisherigen Entitäts-IDs (mit Name, Symbol, Bereich, Aliassen, Labels) für die Core-Integration `maxcube` reserviert.
3. MAX! Cube Evolution unter Einstellungen → Geräte & Dienste **löschen**, `maxcube:` wieder in die `configuration.yaml` eintragen und Home Assistant **neu starten**.

Die Core-Integration nutzt dann wieder die alten Entitäts-IDs; Automationen, Dashboards und der Verlauf laufen weiter. Danach steht die Taste wieder auf „übernehmen“.

## Dienste

| Dienst | Wirkung |
|---|---|
| `maxcube_evolution.reconnect` | Trennt die TCP-Verbindung und aktualisiert den Cube |
| `maxcube_evolution.reboot` | Startet den Cube per UDP neu (kein Werksreset) |
| `maxcube_evolution.set_vacation` | Urlaubsmodus mit Enddatum für ein Thermostat (siehe oben) |

`reconnect` und `reboot` haben das optionale Feld `entry_id`. Ohne Angabe gilt der Dienst für alle eingerichteten Cubes.

## Funkauslastung (Duty Cycle)

Der Cube darf nur begrenzt funken. Erreicht die Funkauslastung **100 %**, sendet er etwa eine Stunde lang nichts mehr. Die Integration fragt den Cube nur über das Netzwerk ab und sendet Funkbefehle nur, wenn du etwas änderst oder eine Taste drückst. Funkauslastung und freie Speicherplätze meldet der Cube beim Verbindungsaufbau und in der Antwort auf jeden eigenen Befehl. In ruhigen Zeiten bleibt der zuletzt gemeldete Wert stehen; das Attribut **stand** zeigt, von wann er ist. Den Sensor **Funkauslastung** im Blick behalten, besonders beim Ändern vieler Parameter.

## Fehlerbehebung

- **Cube wird nicht gefunden:** UDP-Port 23272 muss erreichbar sein, Home Assistant und Cube im selben Netz. Sonst **IP-Adresse manuell eingeben**.
- **„Keine Verbindung zum Cube möglich“ / „Keine Verbindung zum MAX! Cube (Zeitüberschreitung)“:** Der Cube nimmt nur sehr wenige Verbindungen gleichzeitig an. Läuft noch die MAX!-Software, MAX! Home Automation, die MAX!-App, die Core-Integration `maxcube`, eine ältere Vorabversion (`maxcube_extended`) oder eine zweite Home-Assistant-Instanz mit Verbindung zum Cube? Diese beenden.
- **Parameter „nicht verfügbar“:** Zuerst **Konfiguration laden** drücken.
- **„Die Core-Integration maxcube ist noch aktiv“:** `maxcube:` aus der `configuration.yaml` entfernen und neu starten.
- **„Der Cube hat „…“ verworfen“ / Befehlsfehler:** Der Cube hat den Funkbefehl nicht ausgeführt. Die Meldung und die Attribute des Sensors **Befehlsfehler** nennen Befehl, Gerät, Zeit, Funkauslastung und einen Hinweis. Häufigster Grund nach einem Neustart des Cubes: Im Raum haben sich noch nicht alle Geräte wieder gemeldet (Funkstatus „Keine Daten“). Dann warten, bis sie „OK“ zeigen. Sonst Funkverbindung des Geräts oder Funkauslastung prüfen.
- **Boost gilt für den ganzen Raum:** Ein Boost an einem Thermostat erreicht alle Thermostate des Raums. Pro Raum genügt ein Boost; jeder weitere kostet nur Funkbudget.
- **Antennensymbol am Thermostat blinkt:** siehe [Funkprobleme finden und beheben](#funkprobleme-finden-und-beheben).
- Weitere Details stehen im Protokoll unter **Einstellungen → System → Protokolle**, Suchbegriffe `maxcube_evolution` und `maxcube`.

## Entwicklung

Die Tests laufen bei jedem Push auf GitHub. Lokal:

```bash
pip install "maxcube-api==0.4.3"
python tests/run_all.py
```

Die Tests prüfen unter anderem die Kodierung aller Funkbefehle gegen echte Cube-Antworten (aus der Testsuite von `maxcube-api`).

## Deinstallieren

1. Integration unter **Geräte & Dienste** löschen
2. Über HACS entfernen oder den Ordner löschen, dann neu starten

## Mitwirkende

| | Rolle |
|---|---|
| [@Darkwulf183](https://github.com/Darkwulf183) | Idee, Entwicklung, Tests, Maintainer |
| [Dmitry A. Kazakov](http://www.dmitry-kazakov.de/ada/max_home_automation.htm) | MAX!-Protokoll aus *MAX! Home Automation* (GPL), Grundlage für Parameter und Boost |
| [Home-Assistant-Integration eQ-3 MAX! (`maxcube`)](https://github.com/home-assistant/core/commits/dev/homeassistant/components/maxcube) und ihre Mitwirkenden | Vorlage für Klima-Entitäten, Modi, Presets, Fensterkontakte und Batteriesensoren (Apache-2.0) |
| [David Übelacker](https://github.com/uebelack/python-maxcube-api) und Mitwirkende von `maxcube-api` | Python-Bibliothek für die Cube-Verbindung, Geräte und Temperaturbefehle (MIT) |
| [ChatGPT](https://chatgpt.com) (OpenAI) | Entwicklung der Integration |
| [Claude](https://claude.ai) (Anthropic) | Code-Review, Fehlerbehebung, Migrationstaste, Icon, Repository-Einrichtung |

## Lizenz

[GPL-3.0-or-later](LICENSE). Die Kodierung der Thermostat-Parameter ist eine Python-Umsetzung aus *MAX! Home Automation* von Dmitry A. Kazakov (GPL-2.0-or-later, hier unter GPL-3.0 genutzt). Teile orientieren sich an der Home-Assistant-Integration `maxcube` (Apache-2.0, mit GPL-3.0 vereinbar). Hinweise zu Herkunft und Lizenzen stehen in [NOTICE](NOTICE).

eQ-3 und MAX! sind Marken der eQ-3 AG. Dieses Projekt steht in keiner Verbindung zu eQ-3.
