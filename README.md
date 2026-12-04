# Ecowitt-Datenhub

Der Hub läuft als **GitHub Action unter Linux**. Er übernimmt beim Erstabruf die gesamte über die offizielle Ecowitt-API verfügbare Messhistorie und ergänzt danach inkrementell. Jede Station bekommt ein eigenes Archiv. Originalantworten, abgeleitete Tagestabellen und Abrufberichte liegen dauerhaft in einem **separaten GitHub-Datenrepository**. Datenpakete werden nur bei ausdrücklich gestarteter Freigabe als **GitHub Release** veröffentlicht. Auf deinem Rechner müssen keine Messdaten gespeichert werden.

**Du betreibst den Abruf mit deinen Ecowitt-Schlüsseln. Der Kandidat lädt die bereitgestellten Datenpakete herunter und benötigt diese Schlüssel nicht.** Das Messnetz wird von dir geplant. Die Felddokumentation beschreibt, wo welches Gerät wann stand; die Cloud liefert die Messwerte.

## Was du einmal einrichtest

1. In den [GitHub Actions Secrets](https://github.com/gisma/ecowitt-datenhub/settings/secrets/actions) `ECOWITT_APPLICATION_KEY` und `ECOWITT_API_KEY` anlegen. Die Schlüssel direkt bei GitHub einfügen.
2. Unter **Actions → Ecowitt-Zugang prüfen → Run workflow** den Zugang testen. Dafür ist noch keine Gerätezuordnung erforderlich; ausgegeben wird nur die Geräteanzahl.
3. Die vier benannten Stationen stehen in `config/stations.json`. Ihre tatsächlichen Geräte über das zusätzliche Secret `ECOWITT_DEVICES_JSON` zuordnen. [Format und Einrichtung](docs/github.md).
4. Ein separates, mit README initialisiertes Datenrepository einrichten. Das Projektziel ist in `config/archive.json` als `gisma/ecowitt-data` hinterlegt. Bei einem anderen Ziel die Datei oder die überschreibende Actions-Variable `ECOWITT_ARCHIVE_REPOSITORY=OWNER/NAME` ändern. Das Secret `ECOWITT_ARCHIVE_TOKEN` braucht Schreibrecht auf dieses Datenrepository. [Einrichtung und Umstellung](docs/github.md#1-dauerhaftes-datenrepository-einrichten).
5. Unter **Actions → Wetterdaten abrufen → Run workflow** den Erstabruf starten. Ein bisheriges Datenrelease wird einmalig geprüft übernommen. Bericht und Sicherungscommit im Datenrepository kontrollieren.
6. Die Repository-Variable `ECOWITT_HUB_ENABLED=true` setzen. Danach ergänzt der Workflow den Bestand stündlich zur Minute 17.
7. Bei Bedarf **Actions → Datenstand veröffentlichen → Run workflow** starten. Nur diese Action erzeugt ein Datenrelease für die Auswertung.

Für diesen Betrieb brauchst du lokal weder Python noch das Startmenü. Die Workflows müssen auf dem Standardbranch des GitHub-Repos vorhanden sein. [Vollständige Einrichtung](docs/github.md).

## So bleiben die Stationen getrennt

```text
data/                          dauerhaft im separaten Datenrepository
  stations/
    siefen-wiese/               Beispiel eines selbst gewählten Namens
      raw/2026/12/01/           unveränderte API-Antworten und Abrufherkunft
      tables/2026-12-01.csv     daraus abgeleitete UTC-Tabelle
    siefen-wald/
      raw/...
      tables/...
  reports/                     Abrufberichte über alle Stationen und Läufe
  archivstand.json             Stationskonfiguration und Herkunft des Arbeitsbestands
```

Die dargestellten Stationsnamen und Daten sind nur Beispiele. Tatsächliche Stationen werden erst bei der Einrichtung zugeordnet.

[Aufbau und Bedeutung der Daten](docs/daten.md) · [Datenpakete verwenden](docs/downloads.md) · [Prüfstand und offene Punkte](docs/pruefstand.md)

## Feldaufnahme im Web und mit QField

Das [Webformular](web/index.html) und die [leere QField-Vorlage](templates/qfield/) beschreiben eine Hub-Installation mit getrennten Sensorstandorten. Die 18 Sensorgruppentabs bilden die dokumentierte GW3000-Kapazitätsreferenz einschließlich Boden, Temperatur, Blattnässe, Luftqualität und IoT-Inventar ab. Modell und Firmware müssen am tatsächlichen Hub geprüft werden. Messgrößen und bestätigte Cloud-Zuordnungen werden je Sensorbelegung dokumentiert; ein Kombigerät kann dieselbe physische Sensor-ID in mehreren Gruppen führen.

[Anleitung für QField, Webformular und Austausch](docs/qfield.md). Vorlagen vor der Aufnahme vollständig in einen Ordner außerhalb des Code-Repos kopieren. Sie enthalten keine Messwerte. Die zeitabhängige Feldzuordnung dokumentiert den Einsatz und verändert den automatischen Messdatenabruf noch nicht.

## Automatischer Abruf auf GitHub

Jeder Lauf lädt den aktuellen Arbeitsbestand aus dem separaten Datenrepository, ermittelt fehlende erfolgreich archivierte Zeiträume je Station, Messgruppenauswahl und Auflösung und ergänzt bis zum aktuellen UTC-Zeitpunkt. Dabei wird der jüngste Tag am bisherigen Anschluss erneut abgefragt, damit verspätete Werte übernommen werden. Lücken nach Ausfällen werden innerhalb der Cloud-Aufbewahrung automatisch nachgeholt.

Beim Erstabruf werden alle verfügbaren Auflösungen separat angefordert:

| Auflösung | Dokumentierte Aufbewahrung |
|---|---|
| `5min` | 90 Tage |
| `30min` | 365 Tage |
| `4hour` | 730 Tage |
| `1day` | 1460 Tage |

Die Auflösungen bleiben getrennt; gröbere Werte ersetzen keine bereits archivierten feineren Werte. Der Hub fragt die verfügbaren historischen Messgruppen bei `fields: "all"` über den offiziellen lesenden Endpunkt `device/callbacks` ab. Er rät keine Kanäle oder Messorte. Kameramedien gehören nicht zum Messreihenarchiv.

Der stündliche Lauf sichert neue Rohantworten, geänderte Tabellen und den Abrufbericht als Commit im Datenrepository. Es entstehen keine stündlichen ZIP-Vollkopien oder Releases. Ein Lauf bearbeitet höchstens 500 Historienanfragen; größere Erstbestände und Teilfortschritt bei Abruffehlern werden aus dem gesicherten Arbeitsbestand fortgesetzt. Die Action meldet Abruffehler trotzdem. Schlüssel stehen ausschließlich in Actions Secrets.

Die separate manuelle Freigabe erstellt ZIP-Dateien je Station und Kalenderjahr, einen Prüfsummenindex und `abrufbericht.json`. Der Paketindex hält den genauen Archivcommit fest. Frühere Releases bleiben bestehen. Der Downloadclient verwendet weiterhin diese ausdrücklich freigegebenen Stände im Code-Repo. Teilstände benötigen eine ausdrückliche Freigabe.

Auch das Datenrepository wächst mit der Zeit; es vermeidet die stündlichen vollständigen Datenpakete. Die Größenbegrenzungen und die Umstellung sind in der [Betriebsanleitung](docs/github.md) beschrieben.

GitHub-Zeitpläne können sich verzögern oder ausfallen. Bereits aus der Cloud gelöschte Werte lassen sich nicht nachträglich wiederherstellen. Der Bericht weist erkannte überschrittene Aufbewahrungsgrenzen aus; ein erfolgreicher Abruf beweist keine lückenlosen Sensormessungen.

## Entwicklung und Quellen

```text
python3 -m unittest discover -s tests -v
```

Die Tests verwenden ausschließlich synthetische API-Antworten. Die GitHub-Testmatrix ist für Windows und Linux vorbereitet. Die neue Archivspeicherung ist mit temporären lokalen Git-Repositories geprüft; ein produktiver Lauf dieser Umstellung auf GitHub ist noch nicht nachgewiesen.

Die API-Anbindung ist ein neuer Adapter. Sie nutzt weder Kursdaten noch TLS-/RF-/PALM-Rechenlogik. Das Kursrepo `winterwald-palm` bleibt davon getrennt und kann später ausgewählte Datenpakete verwenden.

Für freiwillige lokale Entwicklung unter Linux steht die Kommandozeile bereit: `python3 -m ecowitt_hub --help`. Ein lokaler Betreiberabruf würde Daten außerhalb des Code-Repos schreiben; für den GitHub-Betrieb ist er nicht erforderlich.

Quellen: [Ecowitt API](https://doctest.ecowitt.net/), [Historische Daten](https://doctest.ecowitt.net/device-data-api/getting-device-history-data), [Geräteliste](https://doctest.ecowitt.net/device-data-api/getting-device-list), [GitHub Releases](https://docs.github.com/en/repositories/releasing-projects-on-github/about-releases).

## Trennung zwischen Worker und Projekten

- **Worker in diesem Repo:** ruft Ecowitt ab, archiviert alle konfigurierten Stationen oder gezielt eine Station und sichert den Arbeitsbestand im separaten Datenrepository. Eine eigene Action veröffentlicht bei Bedarf Datenstände.
- **Downloadclient aus diesem Repo:** wird einmal als WHL installiert und lädt eine explizit gewählte Station aus einem Datenstand. Er greift nicht auf das Ecowitt-Konto zu.
- **Kurs-/Analyseprojekte:** speichern nur ihre Stationsauswahl und rufen den Client auf. Für eine andere Station ändern sie die Auswahl; der Hub-Code wird nicht kopiert.

Der manuelle Worker-Start auf GitHub unterstützt die Stations-ID, Auflösung und einen gezielten Nachabrufzeitraum. Der stündliche Lauf bearbeitet alle aktiven Stationen. [Worker bedienen](docs/github.md#worker-für-eine-einzelne-station-aufrufen) · [Client aus anderen Projekten aufrufen](docs/downloads.md#aus-einem-anderen-projekt-gezielt-laden).
