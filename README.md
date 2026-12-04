# Ecowitt-Datenhub

Der Hub sichert die Messhistorie der vier konfigurierten Ecowitt-Stationen über **GitHub Actions**. Er ergänzt inkrementell, erhält Originalantworten und Herkunft und benötigt keinen eigenen Server. Messdaten liegen außerhalb dieses Code-Repos im getrennten Datenrepository.

Aus dem Vollbestand entsteht nach einer Freigabeliste eine **öffentliche SQLite-Datenbank mit Dashboard und Download**. Für E-Forest One, WS3900A-Michelbach, Langendorf 25B und W1000-WIFI23C6 sind die dokumentierten Außenmessreihen freigegeben. Indoor-, Batterie- und Diagnose-/Zusatzdaten bleiben ausgeschlossen. Präzise Feldstandorte, Gerätekennungen und Fotos werden nicht automatisch veröffentlicht.

**Umschaltung am 15.12.2026 um 00:00 Uhr Europe/Berlin:** Ab dann werden neue oder aktualisierte Vollbestände ausschließlich mit SQLCipher verschlüsselt dauerhaft gesichert. Bereits vorhandene Vorlaufbestände bleiben bestehen. Die Grenze gilt auch für nachgeladene alte Messwerte. Fehlende oder fehlerhafte Verschlüsselung führt zum Abbruch, nicht zu einer Klartext-Ersatzsicherung.

Für eine eigene Installation gibt es eine [englische Einrichtungsanleitung](docs/setup-en.md).

## Einrichtung und Bedienung

1. Die bestehende Ecowitt-/Archivkonfiguration einrichten: [GitHub-Betrieb](docs/github.md).
2. Das zusätzliche Actions Secret `ECOWITT_DATABASE_PASSPHRASE` vor dem Stichtag setzen. Es muss getrennt vom Datenrepository verwahrt werden; nicht hier oder in Befehlsargumenten eintragen.
3. Unter **Settings → Pages → Source** **GitHub Actions** wählen.
4. **Collect weather data** starten. Mit `ECOWITT_HUB_ENABLED=true` läuft der Abruf stündlich zur Minute 17.
5. **Publish public weather data** erstellt einen öffentlichen SQLite-Auszug und das Dashboard auf GitHub Pages. Mit `"automatic": true` in `config/publication.json` startet die Veröffentlichung nach erfolgreichen Abrufen auf dem Standardbranch automatisch. Unvollständige Stände benötigen eine ausdrückliche manuelle Freigabe.

[SQLite, Freigaben, Stichtag und Wiederherstellung](docs/sqlite.md) · [Daten herunterladen](docs/downloads.md) · [Prüfstand](docs/pruefstand.md)

## Datenweg

```text
Ecowitt-Cloud → inkrementeller Abruf → vollständiger Bestand
                                           │
                     ab dem Stichtag: verschlüsselte SQLite-Sicherung
                                           │
                              Freigabeliste für Außenmesswerte
                                           │
                           öffentlicher SQLite-Auszug
                                           │
                              Dashboard und Downloads
```

Der Vollbestand enthält stationsweise Originalantworten und Tabellen, Abrufberichte, Feldmetadaten und zeitabhängige Sensorzuordnungen. Ab dem Stichtag liegt er im Datenrepository unter `sealed/`: verschlüsselte Dateistücke und ein Prüfsummenmanifest ergeben zusammen eine vollständige SQLCipher-Datenbank. Der temporäre Klartext-Arbeitsbestand bleibt auf dem Runner. Fehlerartefakte enthalten ausschließlich eine erfolgreich geprüfte verschlüsselte Zusatzsicherung.

Das Dashboard bietet Stationswahl, Kacheln der freigegebenen Messgrößen, Zeitreihen, Datums-/Auflösungswahl, Messwerttabelle und CSV-/SQLite-Download. Es zeigt den tatsächlichen gespeicherten Datenstand, keine behauptete Live-Verbindung. Einheiten werden aus den Originalantworten übernommen. Eine fehlende Einheit bleibt unbekannt.

Der öffentliche Auszug wird als neue Datenbank aus erlaubten Messreihen gebaut. Vor dem Stichtag liest er direkt aus den Stationstabellen und baut keine verschlüsselte Vollkopie auf. Das Dashboard fragt die öffentliche SQLite-Datei direkt im Browser ab. Tag, Woche und Monat werden über indizierte Zeitbereiche geladen; HTTP-Range-Abfragen übertragen nur die benötigten Datenbankseiten. Zusätzliche JSON-Messreihenkopien entfallen. Identische bereits veröffentlichte Archiv- und Programmstände werden übersprungen. Der bisherige öffentliche ZIP-Ausgabeweg wird dadurch ersetzt. Vorhandene ZIP-Vorlaufreleases bleiben mit dem Downloadclient nutzbar. Öffentlich freigegebene Downloads enthalten keine privaten API-Originalantworten.

## Abruf und Herkunft

Der Erstabruf übernimmt die verfügbare Historie; weitere Läufe ergänzen Lücken und prüfen den letzten Anschlusstag erneut. Alle Auflösungen bleiben getrennt:

| Auflösung | Dokumentierte Cloud-Aufbewahrung |
|---|---|
| `5min` | 90 Tage |
| `30min` | 365 Tage |
| `4hour` | 730 Tage |
| `1day` | 1460 Tage |

Der Hub verwendet nur freigegebene lesende Ecowitt-Endpunkte. `device/callbacks` liefert die verfügbaren historischen Gruppen; deren Originalantwort wird ebenfalls erhalten. Kameramedien gehören nicht zum Messreihenarchiv. Ein Cloud-Kanal belegt keinen Messort. Änderungen der Sensorposition benötigen bestätigte Zuordnungen mit Gültigkeitszeiträumen.

Ein Lauf bearbeitet höchstens 500 Historienanfragen und sichert auch Teilfortschritt. GitHub-Zeitpläne können sich verzögern; nicht mehr in der Cloud vorhandene Messwerte lassen sich nicht zurückholen. Ein erfolgreicher Abruf beweist keine lückenlosen oder fachlich validierten Messungen.

## Feldaufnahme

Das [Webformular](web/index.html) und die [QField-Vorlage](templates/qfield/) beschreiben Hub und unabhängig verortete Sensoren. Die Modellreferenz ersetzt keine Prüfung des tatsächlichen Geräts. [QField-Anleitung](docs/qfield.md).

Geprüfte lokale Aufnahmen können mit `python -m ecowitt_hub.database feldaufnahme` in den privaten Vollbestand übernommen werden. Nur bestätigte Geräte-/Kanal- und Cloud-Zuordnungen verbinden Messwerte mit Sensorstandorten. Eine QFieldCloud-Verbindung ist nicht automatisch eingerichtet. [Übernahme und Datenbanksichten](docs/sqlite.md#feldaufnahmen-übernehmen).

## Entwicklung

```bash
python -m pip install '.[verschluesselung]'
python -m unittest discover -s tests -v
node tests/pruefe_dashboard.mjs
```

Die Zusatzabhängigkeit wird für die SQLCipher-Prüfungen benötigt; der öffentliche Downloadclient verwendet nur die Python-Standardbibliothek. Die Testdaten sind ausdrücklich synthetisch. Lokale Prüfungen ersetzen keinen produktiven GitHub-Actions-Lauf. [Prüfstand und Grenzen](docs/pruefstand.md).

Das Kursprojekt `winterwald-palm` verwendet den installierten Hub-Downloadclient und eine eigene Stationsauswahl. Es benötigt keine Ecowitt-Schlüssel. Der Client hält die gewählte Release-ID fest, bis ausdrücklich aktualisiert wird.

Quellen: [Ecowitt API](https://doctest.ecowitt.net/), [Historische Daten](https://doctest.ecowitt.net/device-data-api/getting-device-history-data), [SQLCipher](https://www.zetetic.net/sqlcipher/sqlcipher-api/), [GitHub Pages](https://docs.github.com/en/pages/getting-started-with-github-pages/what-is-github-pages).
