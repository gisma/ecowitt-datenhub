# Vollbestand, Freigabe und Dashboard

Der Hub führt einen vollständigen Bestand und erzeugt daraus einen öffentlichen SQLite-Auszug. Das Dashboard und seine Downloads verwenden diesen Auszug. Ein eigener Datenbankserver ist nicht nötig.

**Verbindliche Umschaltung: 15.12.2026, 00:00 Uhr Europe/Berlin**, entsprechend 14.12.2026, 23:00 Uhr UTC. Die Grenze richtet sich nach dem Speichern, auch bei nachgeladenen alten Messwerten. Vorher gesicherte Vorlaufbestände bleiben bestehen; Git-Historie und alte Releases werden nicht rückwirkend entfernt.

## Einmal auf GitHub einrichten

1. Im Code-Repository unter **Settings → Secrets and variables → Actions → New repository secret** das Secret `ECOWITT_DATABASE_PASSPHRASE` anlegen. Eine eigene lange Passphrase verwenden und getrennt vom Datenrepository verwahren. Nicht in Chat, Workflow-Eingaben oder Befehlsargumente eintragen. Das Secret bereits vor dem Stichtag bereitstellen; seine Einrichtung verschiebt den Umschalttermin nicht.
2. Unter **Settings → Pages → Build and deployment → Source** **GitHub Actions** wählen.
3. Die bestehende Einrichtung für Ecowitt und das Datenrepository beibehalten. Die neuen Workflow-Dateien müssen auf dem Standardbranch liegen.
4. **Publish public weather data → Run workflow** starten. Der Lauf erstellt den freigegebenen SQLite-Auszug, versioniert ihn als `data-…`-Release und veröffentlicht das Dashboard auf GitHub Pages.

Mit `"automatic": true` in `config/publication.json` startet die Veröffentlichung nach einem erfolgreichen Lauf von **Collect weather data** auf dem Standardbranch automatisch. Ein bereits erfolgreich veröffentlichter identischer Archiv-, Freigabe- und Programmstand wird übersprungen; dabei wird nur eine kleine Veröffentlichungsmarkierung gespeichert. Entfällt diese Markierung aus dem GitHub-Cache, wird der Auszug erneut erstellt. Ein Teilstand mit ausstehenden Anfragen oder Abruffehlern wird standardmäßig nicht veröffentlicht; die bisherige öffentliche Version bleibt bestehen. Einen solchen Stand nur über den manuellen Veröffentlichungslauf mit **Allow publishing a partial collection with failed or pending requests** bereitstellen.

Die GitHub-Einrichtung und ein produktiver Lauf sind durch lokale Tests nicht nachgewiesen. Die Passphrase lässt sich nicht aus einem bereits gespeicherten Actions Secret auslesen.

## Was öffentlich wird

Die vom Betreiber freigegebenen Stationen stehen in [config/freigabe.json](../config/freigabe.json):

- E-Forest One
- WS3900A-Michelbach
- Langendorf 25B
- W1000-WIFI23C6

Für jede gilt `series: "outdoor_measurements"`. Das veröffentlicht vorhandene Reihen aus dem dokumentierten Messgrößenkatalog: Außenklima, Temperatur-/Feuchtekanäle, Bodenfeuchte, Bodentemperatur/Leitfähigkeit, Blattnässe, Niederschlag, Wind, Luftdruck, Strahlung und weitere dort ausdrücklich aufgeführte Messgrößen. Eine Messreihe wird nur angelegt, wenn sie im Archiv tatsächlich existiert. Die derzeitige Bezeichnung der vierten Station bleibt unverändert; aus dem Screenshot wird keine neue Gerätezuordnung abgeleitet.

**Ausgeschlossen:** `indoor`, `indoor_co2`, Batterie, Funk-/Betriebsdiagnose, AD-Rohwerte, Kameramedien, abgeleitete Komfortwerte wie „gefühlt“, unbekannte Zusatzfelder und nicht ausdrücklich aufgenommene Gruppen. Die Freigabe ersetzt keine Bestätigung, wo ein zusätzlicher Kanal physisch aufgestellt ist. Der Katalog beschreibt API-Felder, keine Sensorpositionen.

Genaue Sensorpositionen, Gerätekennungen, Aufklebercodes, Funk-IDs, Fotos, Namen und Feldnotizen werden durch diese Stationsfreigabe nicht veröffentlicht. Sie bleiben im verschlüsselten Vollbestand. Eine geänderte Freigabe wirkt auf neue Auszüge; alte Downloads und Vorlaufbestände bleiben erhalten.

Für eine engere Freigabe kann `series` statt des Kürzels eine Liste enthalten. Dieses Beispiel ist **synthetisch**:

```json
{
  "schema_version": 1,
  "stations": [{
    "station_id": "synthetisch",
    "public_id": "pruefstation",
    "name": "Synthetische Prüfstation",
    "series": [{
      "field": "outdoor.temperature",
      "public_id": "temperatur",
      "label": "Synthetische Außentemperatur",
      "unit_label": "",
      "cycles": ["5min"],
      "metadata": []
    }]
  }]
}
```

Das vollständige API-Feld muss tatsächlich vorliegen. Falsche Stationen und leere explizit freigegebene Reihen führen zum Abbruch. `stations: []` erzeugt einen leeren öffentlichen Auszug. Unbekannte Freigabeoptionen werden abgewiesen. Neue Sensortypen benötigen eine geprüfte Ergänzung in `measurement_catalog.py`; sie werden nicht automatisch freigeschaltet.

Einsatzmetadaten können je expliziter Reihe über `metadata` freigegeben werden: `model`, `height_m`, `depth_m`, `start_utc`, `end_utc`, `longitude`, `latitude`. Jede Metadatenfreigabe benötigt die beiden Zeitgrenzen; Koordinaten werden nur gemeinsam erlaubt. Es werden ausschließlich bestätigte Geräte-/Kanal- und Cloud-Zuordnungen übernommen. Für die vier Stationen ist derzeit keine solche Metadatenfreigabe gesetzt.

## Ablauf der Sicherung

1. Das Datenrepository in einen frischen Runner-Ordner klonen.
2. Vor dem Stichtag den bestehenden Vorlaufbestand lesen. Ab dem Stichtag den letzten verschlüsselten Vollbestand prüfen und in einen getrennten, flüchtigen Arbeitsordner wiederherstellen. Beim erstmaligen Wechsel den bisherigen Vorlaufbestand vollständig übernehmen.
3. Mit der bisherigen inkrementellen Planung weiter abrufen. Unveränderte API-Antworten, Herkunft und stationsweise Tabellen erhalten.
4. Ab dem Stichtag eine neue SQLCipher-Datenbank schreiben, wieder öffnen und auf Struktur und Integrität prüfen. Anschließend ausschließlich verschlüsselte Dateien ins Datenrepository committen und ohne erzwungenen Push sichern.
5. Den öffentlichen Auszug als neue Datei aus den erlaubten Messreihen erstellen. Vor dem Stichtag werden die Stationstabellen direkt gelesen, ohne dafür einen verschlüsselten Vollbestand aufzubauen. Danach werden die benötigten Reihen aus dem vorhandenen verschlüsselten Vollbestand gelesen.

Vor dem Stichtag wird der bisherige Arbeitsbestand weiter gesichert. Eine bereits vorhandene verschlüsselte Sicherung wird immer weiterverwendet. Private Feldmetadaten dürfen auch vorher ausschließlich in eine verschlüsselte Sicherung eingehen.

Im Datenrepository liegt der neue Bestand unter `sealed/`. Die verschlüsselte Datenbank wird in 64-MiB-Stücke zerlegt, damit jede Datei unter der GitHub-Dateigrenze bleibt. `manifest.json` enthält Format, Zeit, Größen und Prüfsummen; keine Messwerte, Standorte oder Zugangsdaten. Zusammengesetzt ergeben die Stücke **eine** vollständige SQLCipher-Datenbank. Rohantworten und Tabellen bleiben darin unter ihren getrennten Stationspfaden erhalten.

Ab dem Stichtag verhindern fehlende Passphrase, fehlender SQLCipher-Treiber, falscher Schlüssel oder beschädigte Sicherung eine neue unverschlüsselte Speicherung. Der alte ZIP-Export ist dann auch auf der Kommandozeile gesperrt. Fehlerartefakte enthalten ausschließlich eine erfolgreich geprüfte verschlüsselte Zusatzsicherung. Kann diese nicht erstellt werden, wird kein Vollbestand als Artefakt hochgeladen. Bei hartem Runner-Abbruch kann ungesicherter Teilfortschritt verloren gehen; verfügbare Zeiträume werden erneut angefragt.

## Lokale Prüfung und Wiederherstellung

Die automatisierte Sicherung läuft unter Linux. Dort einmal in einer eigenen Python-Umgebung installieren:

```bash
python -m pip install '.[verschluesselung]'
```

Für lokale Betreiberaufrufe kann die bestehende Zugangskonfiguration außerhalb des Repos um `database_passphrase` ergänzt werden. Alternativ wird `ECOWITT_DATABASE_PASSPHRASE` aus der Umgebung gelesen. Die Passphrase niemals als Befehlsargument übergeben. Für den reinen Download öffentlicher Daten ist SQLCipher nicht erforderlich.

Einen vollständigen verschlüsselten Snapshot aus einem lokalen Checkout des Datenrepositorys in eine Datei zusammensetzen:

```bash
python -m ecowitt_hub.database zusammensetzen --archivcheckout /PFAD/ZUM/DATENREPO --datenbank /PFAD/AUSSERHALB/vollbestand.sqlite3
python -m ecowitt_hub.database pruefen --datenbank /PFAD/AUSSERHALB/vollbestand.sqlite3
python -m ecowitt_hub.database wiederherstellen --datenbank /PFAD/AUSSERHALB/vollbestand.sqlite3 --daten /NEUER/PRIVATER/ARBEITSORDNER
```

Alle Pfade sind Platzhalter. Das Zusammensetzen prüft die Stück- und Gesamtprüfsummen; `pruefen` öffnet zusätzlich mit der Passphrase und prüft Datenbank und Verschlüsselung. Der Wiederherstellungsordner darf noch nicht existieren. Er enthält danach Klartext für die lokale Verarbeitung und ist entsprechend privat zu behandeln.

Unter Windows lässt sich die zusammengesetzte Datei mit einem **SQLCipher-4-fähigen** SQLite-Werkzeug öffnen; ein gewöhnlicher SQLite-Treiber genügt nicht. Die konkrete Windows-Werkzeuginstallation wurde hier nicht geprüft. Die öffentliche `public.sqlite3` braucht dagegen keine Passphrase und lässt sich mit üblichen SQLite-Werkzeugen oder R/Python lesen.

## Feldaufnahmen übernehmen

Die Web-/QField-Aufnahme muss eine bestätigte Hub-Stations-ID enthalten. Eine vollständige Aufnahme mit ihrer Einsatzgeschichte lokal in einen temporären Arbeitsbestand übernehmen:

```bash
python -m ecowitt_hub.database feldaufnahme --installation /PRIVAT/installation.json --daten /PRIVAT/ARBEITSBESTAND
python -m ecowitt_hub.database sichern --daten /PRIVAT/ARBEITSBESTAND --datenbank /PRIVAT/vollbestand.sqlite3
```

Statt JSON wird auch das GeoPackage unterstützt, sofern QGIS/GDAL installiert ist. Originalaufnahme, normalisierte Felder und referenzierte Anhänge werden erhalten. Pro Station wird eine vollständige Einsatzgeschichte übernommen; ein vorhandener Stand wird nicht stillschweigend ersetzt. Die Verbindung von Messwert, Sensor und Messort verwendet bestätigte Zuordnungen und `[Beginn, Ende)` am Messzeitstempel. Sie behauptet nicht, dass ein über ein Intervall aggregierter Wert vollständig am selben Messort entstand.

Eine QFieldCloud-Verbindung ist damit nicht automatisch eingerichtet. Die Übernahme vorhandener lokaler Feldaufnahmen funktioniert unabhängig davon.

## Datenformat und Grenzen

Der Vollbestand enthält `archive_files` mit Originalbytes und Prüfsummen, `observations`, `stations`, `hubs`, `deployments`, `mappings` und die Sicht `assigned_observations`. Die öffentliche Datenbank speichert Messwerte kompakt in `measurements` mit numerischen Verweisen auf Messreihe, Einheit, Auflösung und Empfangsstatus. Der Schlüssel `(series_key, cycle_key, time_utc)` erlaubt gezielte Zeitabfragen. Die Sicht `observations` stellt für externe Analysen weiterhin die bisherigen Spalten bereit. Hinzu kommen `stations`, `series`, freigegebene `periods` und Angaben zum Datenstand. Geräte-/Kontokennungen und Originalantworten gehören nicht in den öffentlichen Auszug.

Einheiten werden aus den Originalantworten übernommen. Fehlt dort eine Einheit, bleibt sie unbekannt. Auflösungen und Einheiten bleiben getrennt. Das Dashboard verwendet SQLite/WebAssembly in einem Web Worker und fragt Tage, Wochen und Monate direkt aus der SQLite-Datei ab. HTTP-Range-Anfragen übertragen nur benötigte Datenbankseiten. Die Messdaten werden nicht zusätzlich als JSON-Historie gespeichert. Ein kleiner JSON-Index liefert Stationswahl, verfügbare Zeiträume und die letzten Werte. SHA-Prüfungen im Browser entfallen. Der SQLite-Download läuft direkt über den Browser. Eine Zeitkennung wie `data-20261204T120000000000Z` bezeichnet den öffentlichen Datenstand, auch in den abgeleiteten CSV-Dateien. Die Prüfungen der vollständigen privaten Sicherung bleiben davon getrennt.

Der Downloadclient versteht neue SQLite-Releases und bestehende ZIP-Vorlaufreleases. Projekte halten ihre ausgewählte Release-ID fest, bis ausdrücklich aktualisiert wird. Öffentliche Daten tragen `public_version` als Herkunft; sie behaupten keinen Zugang zu privaten Rohantworten.

Jede Sicherung schreibt einen neuen verschlüsselten Snapshot. Dadurch wächst die Git-Historie erheblich; die Aufteilung löst die Dateigrenze, nicht das Speicherwachstum. Für große Bestände sollte derselbe verschlüsselte Snapshot in einen geeigneten Objektspeicher überführt werden. Eine produktive Dateigrößen- und Laufzeitprüfung steht aus. GitHub Pages und Releases haben eigene Grenzen; der öffentliche Auszug ist auf unter 1 GB begrenzt.

Technische Quellen: [SQLCipher-Schlüssel und Integritätsprüfung](https://www.zetetic.net/sqlcipher/sqlcipher-api/), [Ecowitt-Historienfelder](https://doctest.ecowitt.net/device-data-api/getting-device-history-data), [GitHub Pages](https://docs.github.com/en/pages/getting-started-with-github-pages/github-pages-limits), [GitHub-Dateigrößen](https://docs.github.com/en/repositories/working-with-files/managing-large-files/about-large-files-on-github).

## SQLite im Browser bauen

Die ausgelieferten Browserdateien liegen unter `ecowitt_hub/dashboard/vendor/`. Verwendet wird `sql.js-httpvfs` 0.8.12 mit zugehörigen Lizenztexten. Für den Betrieb ist kein npm und kein Datenbankserver erforderlich. Ein Neubau der Browserdateien erfolgt bei Bedarf mit `npm ci --prefix scripts` und `npm run build --prefix scripts`.

Die öffentliche Datei trägt ihre Datenstandkennung im Namen. Dadurch liest eine geöffnete Sitzung keine Datenbankseiten eines späteren Stands unter derselben Adresse. Der Downloadclient verwendet den im Index angegebenen Dateinamen. Die Größenbegrenzung von GitHub Pages bleibt bestehen; die kompakte SQLite-Ablage vermeidet wiederholte Textkennungen und mehrfache Indizes pro Messwert.
