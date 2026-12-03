# Auf GitHub betreiben

Der Hub wird in einem eigenen Repository betrieben, vorgeschlagener Name: `gisma/ecowitt-datenhub`. So bleiben Wetterdaten und Zugangskonfiguration vom Winterwald-Kurs unabhängig. Die Sichtbarkeit des Repos bestimmt, wer die Release-Dateien herunterladen kann. Für ein öffentliches Repo sind auch die Datenpakete öffentlich.

## 1. Code und Stationsliste übertragen

Lege auf GitHub ein leeres Repo an und übertrage diesen Code einschließlich `.github/workflows/` und deiner Datei `config/stations.json`. Keine Rohdaten und keine lokale Datei `zugang.json` hinzufügen. Wenn GitHub CLI eingerichtet ist, kann der erste Upload beispielsweise so erfolgen:

```text
gh repo create gisma/ecowitt-datenhub --private --source . --remote origin --push
```

Der Befehl erzeugt ein privates Repo. Er wird hier nicht automatisch ausgeführt. Ein bereits vorhandenes Remote wird nicht überschrieben.

## 2. Drei Actions Secrets eintragen

Öffne im GitHub-Repo **Settings → Secrets and variables → Actions → Secrets → New repository secret**. Lege folgende Einträge an:

| Name | Inhalt |
|---|---|
| `ECOWITT_APPLICATION_KEY` | Dein Application Key |
| `ECOWITT_API_KEY` | Dein API Key |
| `ECOWITT_DEVICES_JSON` | Zuordnung der Stationsverzeichnisse zu den Ecowitt-Geräten |

Der dritte Eintrag hat beispielsweise diese Struktur; die Gerätekennung ist ausdrücklich ein Platzhalter:

```json
{
  "siefen-wiese": {"mac": "DEINE_GERAETE_MAC"},
  "siefen-wald": {"mac": "ANDERE_GERAETE_MAC"}
}
```

Die Namen links müssen genau mit den IDs deiner `config/stations.json` übereinstimmen. Bei Mobilfunkgeräten kann statt `mac` eine `imei` eingetragen werden. Die Auswahl der Geräte erfolgt ausdrücklich durch dich; es werden nicht automatisch alle Kontogeräte in den Hub aufgenommen. Für mehrere räumliche Stationen an einem Gateway kann dieselbe Gerätekennung mehrfach verwendet werden, dann mit getrennten Messgruppenauswahlen je Station.

Der Workflow benötigt Schreibrecht auf Repository-Inhalte, um Releases anzulegen. Das ist in der Workflowdatei als `contents: write` angegeben. Die Ecowitt-Schlüssel sind nur im Abrufschritt verfügbar. API-URLs einschließlich Schlüssel werden nicht protokolliert.

[GitHub: Secrets anlegen](https://docs.github.com/en/actions/how-tos/write-workflows/choose-what-workflows-do/use-secrets).

## 3. Ersten Abruf manuell starten

1. Öffne **Actions**.
2. Wähle links **Wetterdaten abrufen**.
3. Klicke auf **Run workflow**, wähle `main` und starte den Lauf.
4. Öffne den Lauf. Die Schritte müssen erfolgreich enden: Tests, vorigen Datenstand laden, Ecowitt abrufen, Pakete erstellen, Release veröffentlichen.
5. Öffne anschließend **Releases**. Ein neuer Datenstand beginnt im Namen mit `data-`.
6. Lade ein Stationspaket herunter und prüfe Station, Zeitraum, Kanäle und Einheiten gegen die Ecowitt-Ansicht.

Ein erfolgreicher Testlauf mit künstlichen Antworten bestätigt noch keine Verbindung zu deinem Konto. Der erste reale Abruf muss zusätzlich auf Vollständigkeit geprüft werden.

## 4. Täglichen Abruf aktivieren

Gehe zu **Settings → Secrets and variables → Actions → Variables → New repository variable**. Lege `ECOWITT_HUB_ENABLED` mit Wert `true` an.

Der vorbereitete Zeitplan lautet **03:17 UTC täglich**. Jeder Lauf holt die beiden letzten vollständigen UTC-Tage in `5min`-Auflösung. Ein Tag Überlappung fängt einen einzelnen ausgefallenen Tageslauf auf. Für längere Ausfälle ist ein gezielter Nachabruf erforderlich. GitHub kann Zeitplanläufe verzögern oder auslassen; in öffentlichen Repos können sie nach längerer Inaktivität deaktiviert werden. Kontrolliere die letzten erfolgreichen Datenstände regelmäßig.

[GitHub: Zeitpläne](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#schedule).

## Was ein Lauf bewahrt

Ein GitHub-Rechner ist pro Lauf frisch. Deshalb lädt der Workflow zuerst den letzten veröffentlichten `data-`-Datenstand und stellt die geprüften Stationsarchive wieder her. Erst danach ergänzt er neue Daten. Stationen, die später deaktiviert werden, bleiben in den Archiven erhalten.

Der neue Stand wird zunächst als Entwurf angelegt und erst nach vollständigem Upload veröffentlicht. Der vorige Stand bleibt bestehen. Bei einem Fehler werden bereits empfangene Originale zusätzlich für sieben Tage als Actions-Artefakt gesichert; es wird kein erfolgreicher vollständiger Datenstand vorgetäuscht. Kosten und Speicherverbrauch müssen bei langen Archiven und vielen Stationen mitbeobachtet werden; alte veröffentlichte Datenstände löscht der Hub nicht automatisch.

## Worker für eine einzelne Station aufrufen

Beim manuellen Start von **Wetterdaten abrufen** gibt es die Felder `station`, `von` und `bis`. Bei `station` trägst du eine ID aus deiner Stationsliste ein. Bleibt das Feld leer, verarbeitet der Worker alle aktiven Stationen. Beginn und Ende sind optional und müssen gemeinsam angegeben werden. Ohne Zeitangaben werden die letzten zwei vollständigen UTC-Tage geladen.

Der entsprechende lokale Betreiberaufruf lautet:

```text
python -m ecowitt_hub abrufen --station DEINE-STATIONS-ID --tage 2
```

`DEINE-STATIONS-ID` ist ein Platzhalter und wird durch die tatsächlich eingerichtete ID ersetzt. Für eine andere Station ändert sich nur dieses Argument. Das verlangt die Ecowitt-Schlüssel des Betreibers. Der Kursaufruf zum Laden bereits bereitgestellter Daten ist davon getrennt.

## Hub-Client für Kursprojekte bereitstellen

Das Python-Paket enthält zusätzlich einen lesenden Downloadclient. Er benötigt keine Ecowitt-Schlüssel und lädt nur angeforderte Stations-/Jahrespakete aus einem Datenrelease. Sein Quellcode bleibt in diesem Hub-Repo.

Ein Git-Tag `v0.1.0` löst den Workflow **Hub-Client bereitstellen** aus. Dieser baut eine WHL-Datei und hängt sie an ein Code-Release. Code-Releases werden nicht als neue Wetterdatenstände behandelt. Das Datenrepo muss dafür auf GitHub existieren und die Workflows müssen dort ausgeführt werden.

Lokal bauen und prüfen lässt sich der Client mit den Standardwerkzeugen:

```text
python -m pip wheel --no-deps . --wheel-dir dist
```

Die erste WHL-Datei ist lokal gebaut und geprüft; sie ist noch nicht auf GitHub veröffentlicht.
