# Den Datenhub auf GitHub betreiben

Der Hub verwendet zwei getrennte Repositories:

- **Code-Repo `gisma/ecowitt-datenhub`:** Programm, Stationsliste, Actions und bewusst veröffentlichte Datenreleases für die Auswertung.
- **Separates Datenrepository:** dauerhafter Arbeitsbestand mit unveränderten Rohantworten, Herkunft, Tabellen und allen Abrufberichten. Neue und geänderte Dateien werden als Git-Commit gesichert. Hier liegen keine ZIP-Vollkopien pro Lauf.

Der Abruf läuft stündlich; ein Datenrelease entsteht ausschließlich durch die manuell gestartete Action **Datenstand veröffentlichen**. Dein Rechner braucht keine Messdatenablage. Die Sichtbarkeit des Datenrepositorys bestimmt, wer den laufenden Bestand lesen kann; die Sichtbarkeit des Code-Repos bestimmt den Zugriff auf veröffentlichte Datenpakete. Ein privates Datenrepository kann mit öffentlichen, bewusst freigegebenen Releases kombiniert werden.

## 1. Dauerhaftes Datenrepository einrichten

Bei einer Umstellung zunächst im Code-Repo die Variable `ECOWITT_HUB_ENABLED` auf `false` setzen und einen laufenden Abruf beenden lassen. Vorhandene Releases behalten. Danach die neue Workflow-Version auf den Standardbranch übernehmen und den Speicher einrichten:

1. Ein **separates GitHub-Repository** anlegen und mit einer README auf dem Branch `main` initialisieren. Der Name ist frei wählbar; das Code-Repo selbst ist nicht zulässig. Keine Workflows oder Zugangsdaten hineinkopieren.
2. Einen **Fine-grained Personal Access Token** nur für dieses Datenrepository erstellen: Unter **Repository access → Only select repositories** das Datenrepository auswählen. Unter **Permissions → Add permissions** nach **Contents** suchen, hinzufügen und auf **Read and write** setzen. Ablaufdatum beachten. Der normale Workflow-Token des Code-Repos genügt nicht zum Schreiben in ein anderes Repository. [GitHub: eingeschränkter Workflow-Token](https://docs.github.com/en/actions/security-for-github-actions/security-guides/automatic-token-authentication), [Personal Access Token erstellen](https://docs.github.com/en/authentication/keeping-your-account-and-data-secure/managing-your-personal-access-tokens).
3. Im **Code-Repo** unter **Settings → Secrets and variables → Actions** anlegen:

| Art | Name | Wert |
|---|---|---|
| Repository variable | `ECOWITT_ARCHIVE_REPOSITORY` | Tatsächlicher Name des Datenrepositorys als `OWNER/NAME` |
| Repository variable, optional | `ECOWITT_ARCHIVE_BRANCH` | Archivbranch; ohne Angabe gilt `main` |
| Repository secret | `ECOWITT_ARCHIVE_TOKEN` | Der auf das Datenrepository beschränkte Token |

Das aktuelle Projektziel steht zusätzlich ohne Zugangsdaten in `config/archive.json`: `gisma/ecowitt-data`, Branch `main`. Eine verfügbare Actions-Variable überschreibt diesen Standard; explizite CLI-Argumente haben Vorrang. Ein leeres `HUB_ARCHIVE_REPOSITORY` im Laufprotokoll verwendet damit den sichtbaren Standard. Bei einem anderen Archiv die Konfiguration oder Repository-Variable ändern. Groß-/Kleinschreibung des GitHub-Konfigurationsvariablennamens ist bei der Referenzierung unerheblich. Bei älteren Workflow-Ständen ohne diesen Standard führt eine leere Übergabe zum Abbruch vor dem ersten Datenabruf. Die Änderung wirkt erst, wenn der neue Code-Stand auf GitHub ausgeführt wird.

Token direkt bei GitHub einfügen, niemals in Chat, URLs, Workflow-Eingaben oder Befehlszeilen. Die Action verwendet ihn über einen Git-Credential-Helper; weder Zugangskonfiguration noch `.git` werden als Fehlerartefakt hochgeladen. Die Datenablage muss für diesen Worker beschreibbar sein. Andere Programme dürfen ihre Rohantworten nicht verändern oder Dateien daraus löschen; bei Schreibkonflikten bricht die Sicherung ab, statt den entfernten Bestand zu überschreiben.

## 2. Ecowitt-Zugang einrichten

Öffne [die Actions Secrets des Code-Repos](https://github.com/gisma/ecowitt-datenhub/settings/secrets/actions). Über **New repository secret** diese beiden Einträge anlegen:

| Name | Inhalt |
|---|---|
| `ECOWITT_APPLICATION_KEY` | Dein Ecowitt Application Key |
| `ECOWITT_API_KEY` | Dein Ecowitt API Key |

Die Werte direkt bei GitHub einfügen. Bereits gespeicherte Secrets lassen sich ersetzen; sie müssen nicht lokal gespeichert werden.

Falls die Schlüssel fehlen: Bei [Ecowitt.net](https://www.ecowitt.net/) mit dem Eigentümerkonto anmelden und unter **User Profile** beide Schlüssel erstellen. [Ecowitt-Anleitung](https://ecowitt-subgqs9hhsx.gorgias.help/en-US/how-do-i-find-my-app-and-api-keys-564812) · [GitHub: Repository Secrets](https://docs.github.com/en/actions/how-tos/write-workflows/choose-what-workflows-do/use-secrets).

Unter **Actions → Ecowitt-Zugang prüfen → Run workflow** wird ausschließlich die Geräteliste abgefragt und deren Anzahl ausgegeben. Diese Action benötigt keine Gerätezuordnung und veröffentlicht keine Gerätekennungen oder Messdaten.

## 3. Die vier Stationen zuordnen

Die vom Betreiber benannten Stationen stehen in `config/stations.json`:

| Stations-ID | Name |
|---|---|
| `e-forest-one` | E-Forest One |
| `ws3900a-michelbach` | WS3900A-Michelbach |
| `langendorf-25b` | Langendorf 25B |
| `w1000-wifi23c6` | W1000-WIFI23C6 |

Das weitere Repository Secret `ECOWITT_DEVICES_JSON` im Code-Repo anlegen. Diese Struktur verwenden und **alle vier Platzhalter** durch die Gerätekennungen aus dem Ecowitt-Konto ersetzen:

```json
{
  "e-forest-one": {"mac": "MAC_VON_E_FOREST_ONE"},
  "ws3900a-michelbach": {"mac": "MAC_VON_WS3900A_MICHELBACH"},
  "langendorf-25b": {"mac": "MAC_VON_LANGENDORF_25B"},
  "w1000-wifi23c6": {"mac": "MAC_VON_W1000_WIFI23C6"}
}
```

Das sind ausdrücklich Platzhalter, keine ermittelten Kennungen. Mobilfunkgeräte können stattdessen eine `imei` verwenden; pro Station genau eine Kennung. Keine Kennungen im Code hinterlegen.

Die Stationen verwenden zunächst `fields: "all"`. Der Hub ermittelt die tatsächlich verfügbaren historischen Messgruppen über den offiziellen lesenden Endpunkt `device/callbacks` und archiviert dessen Originalantwort. Bei Sensoren an verschiedenen räumlichen Standorten ausdrücklich ausgewählte, belegte Gruppen verwenden. Ein Cloud-Kanal allein ist kein Messort. Kameramedien gehören nicht zum Messreihenarchiv. Geräte- und Standortwechsel benötigen eine zeitbezogene Zuordnung.

## 4. Erstabruf und Übernahme vorhandener Daten

1. Unter [Actions](https://github.com/gisma/ecowitt-datenhub/actions) **Wetterdaten abrufen → Run workflow** auf dem Standardbranch wählen.
2. Stations-ID, Zeitraum und Auflösung leer lassen: alle aktiven Stationen und verfügbaren historischen Auflösungen bearbeiten.
3. Im **Datenrepository** unter `data/reports/` den neuesten Abrufbericht prüfen. Der zugehörige Commit sichert den Arbeitsbestand. Dieser Lauf erzeugt kein Release.
4. Erst nach erfolgreicher Sicherung im Code-Repo `ECOWITT_HUB_ENABLED=true` setzen.

Beim ersten Lauf prüft der Worker, ob im Code-Repo ein veröffentlichtes `data-…`-Release existiert. Falls ja, übernimmt er dessen gesamte Stations-/Jahrespakete mit Prüfung von Paket- und Dateiprüfsummen sowie den zugehörigen Abrufbericht. Frühere Releases bleiben bestehen. Der Import ist erst mit erfolgreichem Push in das Datenrepository dauerhaft gesichert. Die früheren Berichte bleiben zusätzlich in ihren bisherigen Releases; importiert wird der Bericht des übernommenen Stands.

Ein Zugriffsfehler, ein unvollständiges Release oder eine falsche Prüfsumme bricht die Übernahme ab. Das wird nicht als leerer Erstbestand behandelt. Nur wenn tatsächlich kein Datenrelease existiert, beginnt ein neues Archiv. Nach der Initialisierung mit `data/archivstand.json` liest der reguläre Betrieb keine Releases mehr. Fehlerartefakte früherer Läufe werden nicht automatisch importiert.

Eine lokale Installation ist dafür nicht erforderlich. Gerätezuordnung, Kanalbedeutung, Einheiten und Zeitbezug müssen nach tatsächlichem Abruf fachlich geprüft werden.

## 5. Stündlich ergänzen und dauerhaft sichern

Der Zeitplan startet **stündlich zur Minute 17**. Jeder Lauf lädt den aktuellen Archivbranch aus dem Datenrepository, ergänzt fehlende Zeiträume und sichert neue Dateien und geänderte Tabellen in einem Commit. Unveränderte Dateien werden nicht erneut als vollständige ZIPs abgelegt. Ohne Änderungen entsteht kein neuer Commit.

Die historischen Auflösungen bleiben getrennt: 90 Tage `5min`, 365 Tage `30min`, 730 Tage `4hour` und 1460 Tage `1day`. Der letzte Tag am bisherigen Anschluss wird zusätzlich abgefragt, um verspätet gelieferte Werte zu übernehmen. Noch verfügbare Lücken werden nach Ausfällen nachgeholt. Erfolgreich geschriebene Originalantworten, Herkunft und sämtliche Tabellen bestätigen die Bearbeitung einer Anfrage; eine leere Antwort bestätigt keine Messwertvollständigkeit. [Ecowitt: Historische Daten](https://doctest.ecowitt.net/device-data-api/getting-device-history-data).

Der Worker bearbeitet höchstens **500 Historienanfragen pro Lauf**. Auch Teilfortschritt bei Anfragelimit oder regulärem Abruffehler wird im Datenrepository gesichert. Der nächste Lauf setzt anhand der Herkunftsdateien fort. Ein Abruffehler lässt die Action anschließend trotzdem fehlschlagen. Deaktivierte Stationsarchive und alte Rohantworten bleiben erhalten.

Maßgeblich ist nur der tatsächlich im Datenrepository gespeicherte Commit. Bei einem Speicherfehler bestätigt die Action die Sicherung nicht und versucht zusätzlich, `data/` sieben Tage als Fehlerartefakt zu sichern. Dieses Artefakt ist eine Notfallsicherung, kein dauerhafter Arbeitsspeicher, und wird nicht automatisch zurückgespielt. Harte Runner-Abbrüche oder Zeitüberschreitungen können diese Sicherung verhindern. Fehlende Intervalle werden beim nächsten Lauf erneut angefragt, soweit sie noch in der Cloud verfügbar sind.

GitHub kann Zeitplanläufe verzögern oder auslassen. Bereits aus der Cloud gelöschte Werte kann der Hub nicht zurückholen. [GitHub: Zeitpläne](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#schedule).

### Aufbau des Datenrepositorys

```text
README.md
data/
  .gitattributes               bewahrt Dateibytes auch bei Windows-Checkouts
  archivstand.json              Stationskonfiguration, Codeherkunft, einmaliger Import
  stations/
    <Stations-ID>/
      raw/<Jahr>/<Monat>/<Tag>/ unveränderte API-Antworten und Herkunft
      tables/<UTC-Datum>.csv    daraus abgeleitete Tabellen
  reports/<Abrufzeit>.json      Berichte aller neuen Läufe
```

Auf dem Runner liegt ein temporärer Checkout außerhalb des Code-Repos. Dauerhaft gespeichert wird der Arbeitsbestand durch den Push in das Datenrepository. `archivstand.json` enthält ausschließlich Stationsangaben und Herkunft, keine Zugangskonfiguration.

Ein Git-Datenrepository wächst ebenfalls mit Rohantworten und Tabellenhistorie. Es vermeidet die bisherigen stündlichen ZIP-Vollkopien, ist aber kein unbegrenzter Objektspeicher. GitHub blockiert Dateien über 100 MiB; der Worker lehnt Dateien ab 100 MiB vor dem Commit ab. GitHub empfiehlt kleine Repositories, idealerweise unter 1 GB. Bei weiter wachsendem Bestand die Speicherplanung prüfen und gegebenenfalls auf einen Objektspeicher wechseln. [GitHub: Datei- und Repositorygrößen](https://docs.github.com/en/repositories/working-with-files/managing-large-files/about-large-files-on-github).

## 6. Einen Datenstand bewusst veröffentlichen

Unter **Actions → Datenstand veröffentlichen → Run workflow** entsteht genau ein neues `data-…`-Release im Code-Repo:

1. Den bereits gesicherten Arbeitsbestand aus dem Datenrepository laden. Diese Action ruft Ecowitt nicht ab und verändert den Arbeitsbestand nicht.
2. ZIP-Dateien je Station und Kalenderjahr, `hub-index.json`, `abrufbericht.json` und `HINWEISE.txt` erstellen.
3. Alles zunächst als Entwurf hochladen und danach das Release veröffentlichen.

Der Paketindex und die Release-Beschreibung nennen Datenrepository und exakten Archivcommit. Die Stationsangaben stammen aus dem gesicherten Archivstand. Ein aktueller Code-Stand ändert sie bei der Freigabe nicht rückwirkend.

Fehler oder ausstehende Anfragen im letzten Abrufbericht blockieren die Freigabe standardmäßig. Soll dieser Stand bewusst bereitgestellt werden, bei **Run workflow** die Option **Teilstand … ausdrücklich freigeben** aktivieren. Der Release-Titel kennzeichnet ihn dann als Teilstand. Ein vollständiger Bearbeitungsstatus ist kein Nachweis lückenloser oder fachlich validierter Messungen.

Es gibt **keinen automatischen Veröffentlichungszeitplan**. Zwei manuelle Starts erzeugen zwei Releases, auch wenn sie denselben Archivcommit verwenden. Ein fehlgeschlagener Upload kann einen unveröffentlichten Entwurf hinterlassen. Alte veröffentlichte Stände werden nicht automatisch gelöscht. Der Downloadclient verwendet weiterhin die Datenreleases im Code-Repo; er braucht keinen Zugang zum laufenden Datenrepository.

Abruf und Veröffentlichung teilen eine Workflow-Sperre. Sie laufen nicht gleichzeitig; GitHub kann wartende Läufe durch neuere Starts ersetzen.

## Worker für eine einzelne Station aufrufen

Bei **Wetterdaten abrufen → Run workflow** kann `station` eine tatsächliche ID aus der Stationsliste enthalten. Ohne Zeitraum wird deren Historie inkrementell ergänzt. `cycle` begrenzt auf eine Auflösung; leer bedeutet alle vier.

Für einen gezielten Nachabruf `von` und `bis` gemeinsam mit UTC-Versatz angeben, beispielsweise im Format `2026-12-01T00:00:00Z`. `bis` ist exklusiv. Bei explizitem Zeitraum und leerer Auflösung gilt `5min`; für ältere Zeiträume eine passende Auflösung wählen. Unpassende Zeiträume werden abgelehnt und nicht stillschweigend vergröbert.

Der freiwillige lokale Betreiberaufruf unter Linux lautet `python3 -m ecowitt_hub abrufen --station DEINE-STATIONS-ID`. Er benötigt Betreiberzugang und schreibt lokal; für den GitHub-Betrieb ist er nicht erforderlich.

## Hub-Client für andere Projekte

Der Downloadclient lädt ausgewählte Stations-/Jahrespakete aus den ausdrücklich veröffentlichten Datenreleases im Code-Repo. Er greift nicht auf Ecowitt zu und benötigt keine Ecowitt-Schlüssel. [Client verwenden](downloads.md).

Ein Versions-Tag `v0.1.0` startet weiterhin separat **Hub-Client bereitstellen** und veröffentlicht eine WHL-Datei als Code-Release. Code-Releases werden beim Suchen eines Datenstands übersprungen.
