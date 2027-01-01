# ETF Freistellungsauftragsrechner

Eine kleine App zur optimalen Ausnutzung des Freistellungsauftrags mit Rebalancing-Optionen mit Berücksichtigung der Vorabpauschale aus einer Trade-Republic-Transaktions-CSV. 


## Funktionen

- Import einer Trade-Republic-Transaktionsdatei im CSV-Format
- Auswahl des Fonds aus einer Liste aller Fonds in der Datei
- Berechnung des verbleibenden ETF-Bestands, der gesamten Anschaffungskosten und des durchschnittlichen Kaufpreises
- Schätzung der zu verkaufenden Anteile zur Nutzung des verbleibenden Freistellungsauftrags
- Abzug der Vorabpauschalen vom steuerpflichtigen Gewinn, damit sie nicht doppelt besteuert werden
- Abzug der Gebühr, die dein Broker beim Verkauf berechnet
- Rechenweg des Verkaufs Schritt für Schritt, zum Vergleich mit der Abrechnung deines Brokers
- Anzeige, wie viel Steuern der vorgeschlagene Verkauf spart
- Rebalancing Optionen mit Nutzung des verbleibenden Freistellungsauftrags
- Übersicht, wie viel vom neuen Freistellungsauftrag die Vorabpauschale im Januar verbraucht
- Beispiel mit erfundenen Fonds zum Ausprobieren
- Kurze Erklärungen zu Freistellungsauftrag, Vorabpauschale, Teilfreistellung und FIFO für alle, die neu im Thema sind
- Export aller Eingaben und Transaktionen in eine Datei, die sich später wieder importieren lässt

## Im Browser öffnen

Die Anwendung läuft auch als Webseite: https://luihtz.github.io/Freistellungsauftrags-Rechner/

Python brauchst du dafür nicht. Die Abschnitte „Voraussetzungen“ bis „Anwendung starten“ gelten nur für den Start auf deinem eigenen Rechner.

- **Start:** Der Browser lädt Python und Streamlit selbst (über [stlite](https://github.com/whitphx/stlite), rund 30 MB). Das dauert etwa 10 Sekunden, beim ersten Mal je nach Verbindung länger.
- **Deine Daten:** Die CSV wird nur in deinem Browser gelesen und nirgendwohin hochgeladen.
- **Eingaben sichern:** Beim Neuladen oder Schließen der Seite gehen sie verloren. Speichere sie vorher mit „Alle Daten exportieren“.

### Webseite ändern

Die Seite steht in `index.html` und lädt die Python-Dateien, die daneben liegen. Änderst du den Python-Code auf GitHub, erscheint die neue Version nach einigen Minuten von selbst. Kommt eine Datei oder ein Paket dazu, das die Anwendung braucht, trage es zusätzlich in `index.html` ein, unter `files` oder `requirements`.

Zum Testen auf deinem Rechner starte im Projektordner `python -m http.server` und öffne http://localhost:8000. Ein Doppelklick auf `index.html` reicht nicht, weil der Browser die Python-Dateien dann nicht laden darf.

## Voraussetzungen

- Python 3.9 oder neuer (empfohlen)
- `pandas`
- `streamlit` (getestet mit 1.36 bis 1.69)
- Eine passende Trade-Republic-Transaktions-CSV (eine Beispieldatei ist angehängt)

## Installation

1. Repository bzw. Projektordner herunterladen und im Terminal öffnen.

2. Benötigte Pakete installieren:

   ```bash
   pip install pandas streamlit
   ```

## Anwendung starten

Wechsle im Terminal in den Ordner, in dem sich die Python-Datei befindet. Wenn die Datei `main.py` heißt, starte die Anwendung mit:

```bash
streamlit run main.py
```

Streamlit öffnet die Anwendung normalerweise im Browser. Falls nicht, zeigt das Terminal eine lokale URL an, die du im Browser öffnen kannst.

## Verwendung

Links stehen deine Daten und die Einstellungen, rechts davon die Eingaben für den Verkauf und direkt darunter das Ergebnis. Das Fragezeichen neben einer Eingabe oder einem Ergebnis erklärt, was gemeint ist.

Zum Kennenlernen klickst du auf der Startseite auf „Beispiel laden“. Das Beispiel verschwindet, sobald du deine eigene Datei lädst oder auf „Beispiel schließen“ klickst.

1. **Daten laden:** Lade links unter „Daten“ deine Transaktions-CSV von Trade Republic hoch. Hast du deine Daten schon einmal exportiert, lade im selben Feld die JSON-Datei.
2. **Einstellungen prüfen:** Wähle links die Teilfreistellung, die Gebühr je Verkauf und das Jahr des Verkaufs. Voreingestellt ist 1 € Gebühr, wie bei Trade Republic. Vom Jahr hängt ab, welche Vorabpauschalen schon abgezogen werden dürfen.
3. **Fonds wählen:** Die Liste enthält alle Fonds aus der Datei.
4. **Aktuellen Kurs und verbleibenden Freistellungsauftrag eingeben:** Den Kurs merkt sich die Anwendung für jeden Fonds einzeln. Wie viel vom Freistellungsauftrag übrig ist, steht nicht in der CSV. Die App von Trade Republic zeigt es in den Einstellungen unter „Steuern“ an. Nach einem Verkauf steht es auch auf der Abrechnung, unter „Verrechnungstöpfe“ in der Spalte „Nachher“.
5. **Fondsdaten eintragen:** Der Bereich unter den Eingaben ist aufgeklappt, wenn dort noch etwas fehlt.
   - Trage für jedes angezeigte Jahr den ersten und letzten Kurs des Fonds ein, bei ausschüttenden Fonds auch die Ausschüttungen je Anteil. Der Basiszins ist vorbelegt.
6. **Ergebnis ablesen:** Der Verkaufsvorschlag nennt die Zahl der Anteile und zeigt, wie viel vom Freistellungsauftrag er nutzt. Daneben steht der Rechenweg. Darunter folgen die gesparte Steuer, deine aktuelle Position und ihr gesamter Gewinn. Fehlt noch eine Eingabe, steht dort, welche.
7. **Details ansehen:** Unten auf der Seite gibt es drei Reiter. „Kauf-Lots“ zeigt auch, welche Anteile verkauft werden, „Vorabpauschale“ die Beträge je Jahr und „Transaktionen“ alle Buchungen des Fonds.
8. **Rebalancing:** Schalte oben von „Verkauf eines Fonds“ auf „Rebalancing“ um, wenn du mehrere ETFs auf ein Zielgewicht bringen willst.
9. **Vorabpauschale im Januar:** Schalte oben auf „Vorabpauschale im Januar“ um, wenn du wissen willst, wie viel vom neuen Freistellungsauftrag sie verbraucht. Trage dafür für jeden Fonds den ersten und letzten Kurs des Jahres ein. Kurse, die du beim Verkauf schon eingetragen hast, sind übernommen.
10. **Daten exportieren:** „Alle Daten exportieren“ speichert links alle Eingaben und Transaktionen in einer Datei, die du beim nächsten Mal wieder laden kannst.

## Erwartete CSV-Spalten

Die Anwendung erwartet in der CSV mindestens die folgenden Spaltennamen:

| Spalte | Verwendung |
|---|---|
| `type` | Transaktionstyp, z. B. `BUY`, `MERGER` oder `SELL` |
| `symbol` | ISIN bzw. Symbol des Fonds |
| `shares` | Anzahl der Anteile |
| `price` | Preis je Anteil. Bei einem `MERGER` fehlt er, du trägst ihn in der Anwendung ein. |
| `date` (optional) | Datum im Format `JJJJ-MM-TT`. Nur damit kann die Vorabpauschale berechnet werden. |
| `name` (optional) | Name des Fonds für die Auswahlliste. Ohne die Spalte steht dort nur die ISIN. |

Die Spaltennamen müssen so vorhanden sein, wie sie im Code angegeben sind. Mit der Spalte `date` sortiert die Anwendung die Transaktionen selbst nach Datum, ohne sie zählt die Reihenfolge in der Datei und die Vorabpauschale wird dann nicht berücksichtigt. Zusätzliche Spalten werden beim Einlesen nicht weiterverwendet. Die Anwendung setzt außerdem voraus, dass die Werte in `shares` und `price` numerisch eingelesen werden können.

## Berechnungslogik

### Bestand und Anschaffungskosten

Der Code berücksichtigt Kauf- (`BUY`), Fusions-/Umtausch- (`MERGER`) und Verkaufsbuchungen (`SELL`). Verkäufe werden anhand der Reihenfolge der Transaktionen mit früheren Kaufpositionen verrechnet. Anschließend berechnet die Anwendung aus den verbleibenden Kauf-Lots:

- **Anteile:** Summe der verbleibenden Anteile
- **Anschaffungskosten:** Summe aus verbleibenden Anteilen multipliziert mit dem jeweiligen Kaufpreis
- **Durchschnittlicher Kaufpreis:** Anschaffungskosten geteilt durch die verbleibenden Anteile

### Aktueller Gewinn

Der Wert aller Anteile ist der Bestand multipliziert mit dem eingegebenen aktuellen Kurs. Der angezeigte Gewinn ergibt sich aus diesem Wert minus den ermittelten Anschaffungskosten. Die Gebühr ist hier noch nicht abgezogen.

### Vorabpauschale

Die Berechnung steht in `vorabpauschale.py` und folgt §§ 18 und 19 InvStG:

1. **Je Anteil und Jahr:** Basisertrag = erster Kurs des Jahres × 70 % × Basiszins, höchstens aber die Wertsteigerung des Jahres plus Ausschüttungen. Davon werden die Ausschüttungen abgezogen, das Ergebnis ist nie negativ. Es wird nicht gerundet.
2. **Je Kauf-Lot:** Im Kaufjahr entfällt ein Zwölftel für jeden vollen Monat vor dem Kaufmonat. Danach zählt jedes Jahr voll.
3. **Beim Verkauf:** Steuerlicher Gewinn = (Verkaufswert − Anschaffungskosten − Gebühr − Vorabpauschalen) × (1 − Teilfreistellung).

Abgezogen wird immer die volle Vorabpauschale und nicht die gezahlte Steuer. Das gilt auch, wenn wegen des Freistellungsauftrags gar keine Steuer angefallen ist.

Die Vorabpauschale eines Jahres gilt erst am ersten Werktag des Folgejahres als zugeflossen. Bei einem Verkauf im Jahr 2026 zählen deshalb die Jahre bis 2025. Jahre mit negativem Basiszins (2021 und 2022) haben keine Vorabpauschale und werden nicht abgefragt.

**Welche Kurse?** Maßgeblich sind der erste und der letzte Rücknahmepreis (NAV) des Jahres in Euro. Bei Fonds in Fremdwährung wird mit dem EZB-Kurs des jeweiligen Tages umgerechnet. Wurde der Fonds erst im Lauf des Jahres aufgelegt, zählt der erste verfügbare Kurs.

**Zum Ausprobieren:** Mit testdata.json ist eine Datei angehängt, die direkt als Test genutzt werden kann. Dort sind bereits alle Einstellungen gespeichert. Der Knopf „Beispiel laden“ öffnet dieselbe Datei. Ihre Kurse enden mit 2026, deshalb rechnet das Beispiel immer mit dem Stand 15.12.2026. Alternativ kann testdata.csv genutzt und die Daten für die Vorabpauschale, Freistellungsauftrag und aktueller Kurs manuell eingegeben werden.

### Freistellungsauftrag

Es wird eine Teilfreistellung, welcher manuell ausgewählt werden kann, beim Verkauf der Anteile berücksichtigt.

Die Anwendung verkauft die ältesten Kauf-Lots zuerst, bis der Freistellungsauftrag ausgeschöpft ist. Reichen alle Anteile dafür nicht aus, schlägt sie alle vor. Das gilt auch, wenn die neuesten Käufe im Minus liegen und den steuerlichen Gewinn senken. Dann nennt sie zusätzlich die Anteilszahl, mit der er am höchsten wäre. Nur wenn der Verkauf aller Anteile gar keinen steuerlichen Gewinn ergibt, endet der Vorschlag schon bei dieser Anteilszahl. Deckt der Gewinn nicht einmal die Gebühr, schlägt sie keinen Verkauf vor.

### Gesparte Steuer

Gesparte Steuer = genutzter Freistellungsauftrag × 26,375 %. Das sind 25 % Abgeltungsteuer und darauf 5,5 % Solidaritätszuschlag. Mit Kirchensteuer sparst du etwas mehr.

### Vorabpauschale im Januar

Dein Broker verrechnet die Vorabpauschale eines Jahres im Januar danach mit dem neuen Freistellungsauftrag. Die Anwendung berechnet sie für alle Anteile, die laut Datei am 31.12. im Depot sind, zieht die Teilfreistellung ab und zählt alle Fonds zusammen. Reicht der Freistellungsauftrag nicht aus, zeigt sie die Steuer auf den Rest.

Im Januar geht es um die Abrechnung in diesem Monat, ab Februar um die im nächsten Januar. Für alle Fonds gilt die Teilfreistellung, die links eingestellt ist.

### Rebalancing-Optionen

Das Rebalancing erfolgt dem Prinzip des Verkaufs bis zum optimalen Zielgewicht und dem anschließenden Verkaufs/Kaufs weiterer Anteile bis zum Ausnutzen des Freistellungsauftrags. Auch hier werden alle Anteile verkauft, wenn sie den Freistellungsauftrag nicht ausschöpfen. Die Gebühr zählt einmal je verkauftem Fonds.

## Export und Import

Der Export ist eine JSON-Datei. Sie enthält:

- alle Eingaben: Fonds, Kurse, Freistellungsauftrag (auch für das neue Jahr), Gebühr, Teilfreistellung, Verkaufsjahr, Fondsdaten, `MERGER`-Preise und Rebalancing-Einstellungen
- alle Käufe, Fusionen und Verkäufe aus der CSV

Kontodaten und andere Buchungen wie Kartenzahlungen sind nicht enthalten.

Wird die Datei importiert, ersetzt sie alle jetzigen Eingaben und Transaktionen, eine CSV ist dann nicht nötig. Wird danach eine neuere CSV hochgeladen, gelten deren Transaktionen, und die Eingaben bleiben erhalten. Nur die Eingaben des Beispiels werden dabei entfernt.

Exporte aus früheren Versionen der Anwendung lassen sich weiterhin laden. Umgekehrt kann eine frühere Version die neuen Exporte nicht lesen.

## Hinweise und Einschränkungen

- Die Ergebnisse hängen von der Vollständigkeit und korrekten Struktur der CSV-Datei ab.
- Der eingegebene Kurs ist eine manuelle Eingabe und wird nicht automatisch von einer Börse abgerufen.
- Die Anwendung dient der Orientierung und ersetzt keine Steuerberatung.
- Berücksichtigt ist nur die Gebühr beim Verkauf. Gebühren beim Kauf liest die Anwendung nicht aus der CSV, sie würden den steuerlichen Gewinn zusätzlich etwas verringern.
- Alle Steuerbeträge sind ohne Kirchensteuer gerechnet.
- Prüfe die Ergebnisse und die verwendeten Annahmen vor einer tatsächlichen Verkaufsentscheidung.
- Die im Code verwendeten Transaktionstypen und, ohne die Spalte `date`, die Reihenfolge der CSV-Daten beeinflussen das Ergebnis.

## Projektstruktur

Beispiel für eine minimale Projektstruktur:

```text
projektordner/
├── index.html
├── main.py
├── explanations.py
├── vorabpauschale.py
├── saved_data.py
├── README.md
├── testdata.csv
└── testdata.json
```

## Fehlerbehebung

**Die Anwendung startet nicht**
- Prüfe, ob du im richtigen Ordner bist.
- Prüfe, ob die Datei tatsächlich `main.py` heißt und die anderen Python-Dateien daneben liegen.
- Installiere die Abhängigkeiten mit `pip install pandas streamlit`.

**Die Webseite lädt nicht**
- Prüfe, ob ein Werbeblocker oder dein Netzwerk `cdn.jsdelivr.net`, `pypi.org` oder `files.pythonhosted.org` sperrt. Von dort kommen Python und die Pakete.

**Das Beispiel lässt sich nicht laden**
- Prüfe, ob `testdata.json` im selben Ordner wie `main.py` liegt.

**Ein Fonds fehlt in der Liste**
- Prüfe, ob die CSV Käufe dieses Fonds enthält und in der Spalte `symbol` seine ISIN steht.

**Statt des Vorschlags erscheint nur ein Hinweis**
- Der Hinweis nennt den Grund, meist fehlt noch eine Eingabe. Den Preis für einen `MERGER` trägst du bei den Fondsdaten ein.

**Das Ergebnis passt nicht zum Broker**
- Vergleiche den Rechenweg neben dem Vorschlag mit deiner Abrechnung.
- Prüfe, ob die CSV deine letzten Verkäufe schon enthält. Dann gehört oben der Freistellungsauftrag hinein, der danach noch übrig ist.
- Prüfe den Preis der `MERGER`-Anteile, den aktuellen Kurs und die Gebühr.

**Die Vorabpauschale wird nicht berechnet**
- Prüfe, ob die CSV die Spalte `date` im Format `JJJJ-MM-TT` enthält.
- Prüfe, ob für alle angezeigten Jahre Kurse eingetragen sind.

**Die Datei lässt sich nicht laden**
- Die Meldung unter dem Upload nennt den Grund.
- Nimm die CSV so, wie Trade Republic sie exportiert. Hast du sie vorher in Excel gespeichert, stehen darin oft Semikolons und Dezimalkommas.
- Nimm als JSON-Datei nur eine, die du mit „Alle Daten exportieren“ gespeichert hast.
