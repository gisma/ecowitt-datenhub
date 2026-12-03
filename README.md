# Ecowitt-Datenhub

Der Hub holt Messreihen mehrerer Stationen aus der offiziellen Ecowitt-Cloud ab. Jede Station bekommt ein eigenes Verzeichnis. Die Originalantworten bleiben erhalten; daraus entstehen Tagestabellen und herunterladbare Datenpakete je Station und Jahr.

**Du betreibst den Abruf mit deinen Ecowitt-Schlüsseln. Der Kandidat lädt die bereitgestellten Datenpakete herunter und benötigt diese Schlüssel nicht.** Das Messnetz wird von dir geplant. Die Felddokumentation beschreibt, wo welches Gerät wann stand; die Cloud liefert die Messwerte.

## Was du einmal einrichtest

1. [Windows: Python installieren und den Hub starten](docs/windows.md).
2. Im Menü **Zugang einrichten** wählen und beide Ecowitt-Schlüssel lokal einfügen. Der Dialog prüft die Geräteliste, bevor er den Zugang speichert.
3. Für jede Station **Station hinzufügen** wählen. Du wählst das Gerät aus und vergibst den Verzeichnisnamen, etwa `siefen-wiese`. Der Hub enthält anfangs keine erfundenen Stationen.
4. **Letzte zwei vollständige UTC-Tage abrufen** wählen. Danach liegen Originalantworten und Tabellen im Datenordner.
5. [GitHub einrichten](docs/github.md), wenn der Abruf automatisch laufen und Datenpakete bereitstellen soll.

Unter Windows öffnet ein Doppelklick auf **[Start.cmd](Start.cmd)** das Menü. Unter Linux: `python3 -m ecowitt_hub menue`. Es werden keine zusätzlichen Python-Pakete benötigt.

## So bleiben die Stationen getrennt

```text
ecowitt-daten/                  außerhalb dieses Code-Repos
  stations/
    siefen-wiese/               Beispiel eines selbst gewählten Namens
      raw/2026/12/01/           unveränderte API-Antworten und Abrufherkunft
      tables/2026-12-01.csv     daraus abgeleitete UTC-Tabelle
    siefen-wald/
      raw/...
      tables/...
  reports/                     Abrufberichte über alle Stationen
```

Die dargestellten Stationsnamen und Daten sind nur Beispiele. Tatsächliche Stationen werden erst bei der Einrichtung zugeordnet.

[Aufbau und Bedeutung der Daten](docs/daten.md) · [Datenpakete verwenden](docs/downloads.md) · [Prüfstand und offene Punkte](docs/pruefstand.md)

## Automatischer Abruf auf GitHub

Der vorbereitete Workflow lädt den letzten veröffentlichten Datenstand, ergänzt täglich die letzten zwei vollständigen UTC-Tage und veröffentlicht anschließend einen neuen Datenstand als Release. Die ZIP-Dateien sind nach Station und Kalenderjahr getrennt. Der vorige Datenstand bleibt bestehen. Schlüssel stehen ausschließlich in Actions Secrets, nicht in den Releases.

Der automatische Zeitplan wird erst mit der Repository-Variable `ECOWITT_HUB_ENABLED=true` aktiviert. Vorher ist ein manueller Probelauf nötig. [Einrichtung mit Klickfolge](docs/github.md).

GitHub-Zeitpläne sind kein garantierter Archivierungsdienst. Ausfälle müssen anhand der Abrufberichte kontrolliert werden. Der Standardabruf verwendet ausdrücklich `5min`; er wechselt bei alten Daten nicht stillschweigend auf gröbere Mittelwerte. Für längere Ausfälle ist ein gezielter Nachabruf nötig.

## Entwicklung und Quellen

```text
python -m unittest discover -s tests -v
```

Die Tests verwenden ausschließlich synthetische API-Antworten. Die GitHub-Testmatrix ist für Windows und Linux vorbereitet. Ein echter Ecowitt-Abruf und der erste GitHub-Lauf stehen bis zur Einrichtung der Zugangsdaten aus.

Die API-Anbindung ist ein neuer Adapter. Sie nutzt weder Kursdaten noch TLS-/RF-/PALM-Rechenlogik. Das Kursrepo `winterwald-palm` bleibt davon getrennt und kann später ausgewählte Datenpakete verwenden.

Quellen: [Ecowitt API](https://doctest.ecowitt.net/), [Historische Daten](https://doctest.ecowitt.net/device-data-api/getting-device-history-data), [Geräteliste](https://doctest.ecowitt.net/device-data-api/getting-device-list), [GitHub Releases](https://docs.github.com/en/repositories/releasing-projects-on-github/about-releases).

## Trennung zwischen Worker und Projekten

- **Worker in diesem Repo:** ruft Ecowitt ab, archiviert alle konfigurierten Stationen oder gezielt eine Station und veröffentlicht Datenstände.
- **Downloadclient aus diesem Repo:** wird einmal als WHL installiert und lädt eine explizit gewählte Station aus einem Datenstand. Er greift nicht auf das Ecowitt-Konto zu.
- **Kurs-/Analyseprojekte:** speichern nur ihre Stationsauswahl und rufen den Client auf. Für eine andere Station ändern sie die Auswahl; der Hub-Code wird nicht kopiert.

Der manuelle Worker-Start auf GitHub unterstützt die Stations-ID und einen gezielten Nachabrufzeitraum. Der tägliche Lauf bearbeitet weiterhin alle aktiven Stationen. [Worker bedienen](docs/github.md#worker-für-eine-einzelne-station-aufrufen) · [Client aus anderen Projekten aufrufen](docs/downloads.md#aus-einem-anderen-projekt-gezielt-laden).
