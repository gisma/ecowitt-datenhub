# Den Datenhub auf GitHub betreiben

Der Abruf läuft in `gisma/ecowitt-datenhub`, der vollständige Datenbestand liegt im separaten, zugriffsgeschützten privaten Git-Datenrepository `gisma/ecowitt-data` als Klartext-Archiv unter `data/`. Der öffentliche SQLite-Auszug versorgt Dashboard und Downloads. [Ablauf, Freigaben und lokale SQLite-Tools](sqlite.md).

## 1. Dauerhaftes Datenrepository einrichten

Das Datenrepository muss bereits existieren und beispielsweise mit einer README auf `main` initialisiert sein. Das Code-Repo ist als Datenablage nicht zulässig.

Im **Code-Repo** unter **Settings → Secrets and variables → Actions** einrichten:

| Art | Name | Inhalt |
|---|---|---|
| Secret | `ECOWITT_ARCHIVE_TOKEN` | Auf das Datenrepository beschränkter Token mit **Contents: Read and write** |
| Variable, optional | `ECOWITT_ARCHIVE_REPOSITORY` | Abweichendes Archivziel als `OWNER/NAME` |
| Variable, optional | `ECOWITT_ARCHIVE_BRANCH` | Abweichender Branch; Standard `main` |
| Secret, optional | `RCLONE_CONFIG_GDRIVE_TOKEN` | OAuth-Token-JSON eines lokalen `gdrive`-Remotes für die zusätzliche `rclone`-Sicherung |

Das sichtbare Archivziel steht in `config/archive.json`. Eine nichtleere Actions-Variable überschreibt es; explizite CLI-Argumente haben Vorrang. Ein leer übergebener Repositoryname verwendet den sichtbaren Standard. Groß-/Kleinschreibung des Actions-Variablennamens ist bei der Referenzierung unerheblich.

Den Token direkt bei GitHub eingeben. Keine Schlüssel in Chat, Workflow-Eingaben, URLs oder Befehlsargumente eintragen. Der normale Workflow-Token des Code-Repos genügt nicht zum Schreiben in ein anderes Repository.

Bei Speicher- oder Schreibkonflikten bricht die Sicherung ab. Der Hub verwendet keinen erzwungenen Push und überschreibt keinen konkurrierenden entfernten Archivstand.

## 2. Ecowitt-Zugang einrichten

In den [Actions Secrets](https://github.com/gisma/ecowitt-datenhub/settings/secrets/actions) zusätzlich `ECOWITT_APPLICATION_KEY` und `ECOWITT_API_KEY` anlegen. Die Werte stammen aus dem Eigentümerkonto bei Ecowitt.

**Actions → Check Ecowitt credentials → Run workflow** fragt lesend die Geräteliste ab und zeigt nur die Geräteanzahl. Dieser Test prüft noch keinen Messdatenabruf und keine Archivberechtigung.

Zum Test einer konkreten Fassung den ausgewählten Branch und die Commit-ID des Laufs prüfen. Der Workflow **Tests** führt die Python- und JavaScript-Prüfungen auf Ubuntu und Windows mit synthetischen Daten aus. **Collect weather data** verwendet dagegen das konfigurierte private Archivziel. Ein manuell gestarteter **Publish public weather data** kann Release und Pages aktualisieren. [Verifizierte Läufe und Quellstände](pruefstand.md#gemergte-fassung-und-produktiver-betrieb).

Quellen: [Ecowitt-Schlüssel](https://ecowitt-subgqs9hhsx.gorgias.help/en-US/how-do-i-find-my-app-and-api-keys-564812), [GitHub Secrets](https://docs.github.com/en/actions/how-tos/write-workflows/choose-what-workflows-do/use-secrets).

## 3. Die vier Stationen zuordnen

Die vom Betreiber benannten Stationen stehen in `config/stations.json`:

| Stations-ID | Name |
|---|---|
| `e-forest-one` | E-Forest One |
| `ws3900a-michelbach` | WS3900A-Michelbach |
| `langendorf-25b` | Langendorf 25B |
| `w1000-wifi23c6` | W1000-WIFI23C6 |

Das Secret `ECOWITT_DEVICES_JSON` ordnet diese IDs den tatsächlichen Geräten im Ecowitt-Konto zu. Die folgende Struktur enthält **ausschließlich Platzhalter**:

```json
{
  "e-forest-one": {"mac": "MAC_VON_E_FOREST_ONE"},
  "ws3900a-michelbach": {"mac": "MAC_VON_MICHELBACH"},
  "langendorf-25b": {"mac": "MAC_VON_LANGENDORF"},
  "w1000-wifi23c6": {"mac": "MAC_VON_W1000"}
}
```

Pro Station genau eine `mac` oder `imei`. Keine Gerätekennung in der Code-Konfiguration speichern. Das Foto eines Dashboards oder Sensoraufklebers ersetzt keine bestätigte Geräte-/Kanalzuordnung.

`fields: "all"` betrifft den **internen Abruf**. Die öffentliche Auswahl steht unabhängig davon in `config/freigabe.json`. Der interne Vollbestand darf beispielsweise Batteriedaten enthalten, obwohl diese öffentlich ausgeschlossen sind. Kameramedien gehören nicht zum Messreihenarchiv.

## 4. Erstabruf und Übernahme vorhandener Daten

1. Die neuen Workflow-Dateien auf den Standardbranch übernehmen.
2. Unter **Settings → Pages → Build and deployment → Source** **GitHub Actions** wählen.
3. **Collect weather data → Run workflow** starten. Stations-ID, Zeitraum und Auflösung für alle aktiven Stationen leer lassen.
4. Den erfolgreichen Sicherungsschritt und den neuen Commit im Datenrepository kontrollieren.
5. Für den stündlichen Abruf `ECOWITT_HUB_ENABLED=true` setzen.

Beim ersten Lauf übernimmt der Worker ein vorhandenes altes Datenrelease samt Prüfsummen und Abrufbericht. Ein Zugriffs- oder Formatfehler wird nicht als leerer Bestand behandelt. Liegt schon ein gesicherter Arbeitsbestand unter `data/` vor, wird dieser direkt fortgesetzt.

Der Abrufbericht liegt im privaten Datenrepository unter `data/reports/`. Die öffentliche Ausgabe enthält einen reduzierten Abrufstatus und Aktualisierungszeitpunkt.

## 5. Stündlich ergänzen und dauerhaft sichern

Der Zeitplan startet stündlich zur Minute 17. Alle Auflösungen bleiben getrennt: `5min`, `30min`, `4hour`, `1day`. Der bisherige Anschlusstag wird für verspätete Werte erneut geprüft; fehlende noch verfügbare Zeiträume werden nachgeholt. Ein Lauf bearbeitet höchstens 500 Historienanfragen.

Der Workflow versucht den Teilfortschritt auch bei einem fehlgeschlagenen Abrufschritt zu sichern. Anschließend meldet er den Abruffehler. Ein erfolgreicher Sicherungsschritt belegt, dass Git den Archivstand angenommen hat. Ob der Lauf neue Originaldateien hinzugefügt hat, lässt sich am Archivcommit prüfen.

Das private Datenrepository speichert die Archivdateien direkt unter `data/`:

```text
data/
  .gitattributes               erhält Rohdaten-Bytes (* -text)
  archivstand.json             Archivmetadaten und geprüfte Stationsliste
  reports/                     Abrufberichte je Lauf
  stations/<Stations-ID>/
    raw/YYYY/MM/DD/…           unveränderte Originalantworten (.json, .request.json, .callbacks.json)
    tables/YYYY-MM-DD.csv      abgeleitete UTC-Tagestabellen
  field/<Stations-ID>/
    installation.json          geprüfte Feldaufnahme ohne Binärfotos (mit SHA-256-Fotoprüfsummen)
```

Der Sicherungsschritt weist Änderungen an bereits gesicherten Dateien unter `raw/` und Löschungen von Archivdateien ab. Die Prüfung erlaubt im Feldaufnahmeordner ausschließlich `installation.json`. Ist `RCLONE_CONFIG_GDRIVE_TOKEN` gesetzt, spiegelt der Workflow nach erfolgreicher Git-Sicherung zusätzlich `$RUNNER_TEMP/archive/data` mit `rclone sync` nach `gdrive:ecowitt-datenhub-backup/data`. Bei leerem Secret wird der Schritt übersprungen. Dieser Arbeitsbestand enthält Dateinamen und Prüfsummen von Feldfotos. Die Originalfotos werden über den separaten lokalen Feldabgleich gespiegelt. [Drive-Einrichtung und Feldsynchronisation](sqlite.md#feldaufnahmen-übernehmen-und-medien-via-rclone-sichern).

GitHub-Zeitpläne können sich verzögern oder ausfallen. Bereits aus der Cloud entfernte Messwerte lassen sich nicht nachholen. [Zeitpläne](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#schedule).

## 6. Datenstand veröffentlichen

Die Veröffentlichung **Publish public weather data** läuft mit `"automatic": true` in `config/publication.json` nach erfolgreichen Abrufen auf dem Standardbranch automatisch oder manuell über **Run workflow**:

1. Den gesicherten Arbeitsbestand aus dem Datenrepository lesen; keine erneute Ecowitt-Abfrage.
2. Den letzten Bericht unter `data/reports/` prüfen: Bei offenen `pending`-Einträgen oder `errors` (z. B. während mehrstufiger Nachabrufe) wird der Lauf ohne roten Fehler sauber übersprungen, sofern nicht manuell `teilstand` aktiviert wurde.
3. `config/freigabe.json` (einschließlich optionaler `exclude_fields`-Ausschlüsse) anwenden und eine neue öffentliche `public-<Datenstand>.sqlite3` direkt aus `data/` erstellen.
4. Die SQLite-Datei und `public-index.json` als versioniertes `data-…`-Release bereitstellen.
5. Das zweisprachige Dashboard (`DE | EN`, UTC/Lokalzeit) und das Webformular auf GitHub Pages veröffentlichen.

Identische bereits veröffentlichte Archiv-, Freigabe- und Programmstände werden anhand einer kleinen Cache-Markierung übersprungen. Die technischen Tests laufen im eigenen Testworkflow (`test.yml`) bei Codeänderungen; sie werden nicht für jede Abruf- oder Veröffentlichungsrunde wiederholt.

Falls ein Teilstand ausdrücklich veröffentlicht werden soll, manuell **Allow publishing a partial collection with failed or pending requests** aktivieren. Öffentlicher Index und Dashboard zeigen den Teilstatus. Ein vollständiger Abrufstatus ist kein Nachweis lückenloser oder validierter Messungen.

Abruf und Veröffentlichung teilen eine Sperre. Zwei Veröffentlichungsstarts können zwei Releases erzeugen; alte Stände werden nicht automatisch gelöscht. Release-Erstellung und Pages-Veröffentlichung sind getrennte GitHub-Schritte: Scheitert Pages nach dem Release-Upload, ist das neue Release bereits verfügbar, während die Website noch den vorherigen Stand zeigt. Jede Fassung weist ihre eigene Datenversion aus; ein erneuter Veröffentlichungslauf stellt wieder einen gemeinsamen Stand her.

## Worker für eine einzelne Station aufrufen

Bei **Collect weather data → Run workflow** kann `station` eine ID aus der Stationsliste enthalten. Ohne Zeitraum ergänzt der Worker inkrementell; `cycle` begrenzt auf eine Auflösung.

Für einen gezielten Nachabruf `von` und `bis` gemeinsam mit UTC-Versatz angeben. `bis` ist exklusiv. Bei explizitem Zeitraum und leerer Auflösung gilt `5min`. Ein nicht zur Cloud-Aufbewahrung passender Zeitraum wird abgewiesen, nicht stillschweigend vergröbert.

Der lokale CLI-Schalter `--fluechtig` (`--ephemeral`) bleibt als wirkungsloser Kompatibilitätsschalter erhalten.

## Hub-Client für andere Projekte

Der öffentliche Download benötigt weder Archivtoken noch Ecowitt-Schlüssel. Der Client lädt festgehaltene Datenreleases und erzeugt die ausgewählten Stationstabellen. [Download-Anleitung](downloads.md).

Ein Versions-Tag `v…` startet separat **Build the download client**. Eine lokal geänderte Versionsnummer allein veröffentlicht noch keine neue WHL.
