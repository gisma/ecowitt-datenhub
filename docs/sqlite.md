# Archiv, Freigabe, lokale SQLite-Datenbank und Dashboard

Der Hub führt das vollständige Archiv im privaten Git-Datenrepository (`data/`) und erzeugt daraus nach expliziter Freigabeliste (`config/freigabe.json`) einen kompakten öffentlichen SQLite-Auszug (`public-<Datenstand>.sqlite3`). Das Dashboard und seine Downloads verwenden diesen Auszug. Ein eigener Datenbankserver und SQLCipher sind nicht nötig.

## Einrichtung auf GitHub

1. Die bestehende Einrichtung für Ecowitt (`ECOWITT_APPLICATION_KEY`, `ECOWITT_API_KEY`, `ECOWITT_DEVICES_JSON`) und das private Datenrepository (`ECOWITT_ARCHIVE_TOKEN`) verwenden. Eine Datenbank-Passphrase wird nicht benötigt.
2. Unter **Settings → Pages → Build and deployment → Source** **GitHub Actions** wählen.
3. **Publish public weather data → Run workflow** starten. Der Lauf erstellt den freigegebenen SQLite-Auszug direkt aus `data/`, versioniert ihn als `data-…`-Release und veröffentlicht das Dashboard auf GitHub Pages.

Mit `"automatic": true` in `config/publication.json` startet die Veröffentlichung nach einem erfolgreichen Lauf von **Collect weather data** auf dem Standardbranch automatisch. Ein bereits erfolgreich veröffentlichter identischer Archiv-, Freigabe- und Programmstand wird übersprungen. Zeigt der letzte Bericht unter `data/reports/` noch offene `pending`-Einträge oder `errors`, überspringt der Veröffentlichungs-Workflow den Lauf sauber ohne roten Fehler; die bisherige öffentliche Version bleibt bestehen. Einen Teilstand nur manuell mit **Allow publishing a partial collection with failed or pending requests** freigeben.

## Was öffentlich wird (einschließlich `exclude_fields`)

Die vom Betreiber freigegebenen Stationen stehen in [config/freigabe.json](../config/freigabe.json):

- E-Forest One
- WS3900A-Michelbach
- Langendorf 25B
- W1000-WIFI23C6

Für jede gilt `series: "outdoor_measurements"`. Das veröffentlicht vorhandene Reihen aus dem dokumentierten Messgrößenkatalog: Außenklima, Temperatur-/Feuchtekanäle, Bodenfeuchte, Bodentemperatur/Leitfähigkeit, Blattnässe, Niederschlag, Wind, Luftdruck, Strahlung und weitere dort ausdrücklich aufgeführte Messgrößen. Eine Messreihe wird nur angelegt, wenn sie im Archiv tatsächlich existiert.

Der Messgrößenkatalog schließt `indoor`, `indoor_co2`, Batterie, Funk- und Betriebsdiagnose, AD-Rohwerte, Kameramedien, Komfortwerte wie „gefühlt“ und unbekannte Zusatzfelder aus. Die aktuelle Freigabe enthält keine Einsatzmetadaten oder genauen Sensorpositionen. Die Metadatenfreigabe erlaubt nur die unten aufgeführten Schlüssel. Gerätekennungen, Funk-IDs, Feldnotizen und Fotoverweise gehören zur privaten Feldaufnahme. Die Fotodateien werden außerhalb des Git-Datenarchivs aufbewahrt.

### Einzelne Sensoren oder Kanäle ausschließen (`exclude_fields`)

Bei `series: "outdoor_measurements"` kann pro Station optional `"exclude_fields"` angegeben werden, um einzelne Messfelder oder ganze Kanäle aus dem öffentlichen Auszug auszuschließen, während sie im privaten Archiv vollständig erhalten bleiben. Zulässig sind exakte API-Feldnamen (z. B. `"temp_and_humidity_ch1.temperature"`) und Gruppen-/Kanal-Präfixe mit `.*` (z. B. `"temp_and_humidity_ch1.*"` oder `"soil_ch3.*"`). Dieses Beispiel ist **synthetisch**:

```json
{
  "schema_version": 1,
  "stations": [{
    "station_id": "synthetisch",
    "public_id": "pruefstation",
    "name": "Synthetische Prüfstation",
    "series": "outdoor_measurements",
    "exclude_fields": ["temp_and_humidity_ch1.temperature", "soil_ch3.*"]
  }]
}
```

Für eine noch engere Freigabe kann `series` statt `"outdoor_measurements"` eine explizite Liste enthalten. Dieses Beispiel ist **synthetisch**:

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

## Ablauf der Archivierung und Veröffentlichung

1. Das private Datenrepository in einen frischen Runner-Ordner klonen.
2. Den bestehenden Klartext-Arbeitsbestand unter `data/` prüfen (oder beim ersten Lauf einmalig initialisieren).
3. Mit der inkrementellen Planung direkt nach `data/` abrufen. Unveränderte API-Antworten, Herkunft und stationsweise Tabellen bleiben erhalten.
4. Neue Dateien unter `data/` auf Zulässigkeit, Byte-Erhaltung (`.gitattributes`) und Unveränderlichkeit bestehender `/raw/`-Originale prüfen, committen und ohne erzwungenen Push sichern.
5. Für die Veröffentlichung über `public_archive.archive_source()` die freigegebenen Stationstabellen aus `data/` lesen. Der Export liest die zugehörigen Rohantworten zur Ermittlung der Einheit und übernimmt nur ausdrücklich freigegebene Einsatzmetadaten in die neue SQLite-Datei.

## Lokale SQLite-Vollbestandsdatenbank und Wiederherstellung

Für lokale Auswertungen mit SQL (einschließlich der Sicht `assigned_observations` für bestätigte Feldzuordnungen) lässt sich aus einem privaten `data/`-Ordner jederzeit eine gewöhnliche Standard-SQLite-Datei bauen, prüfen und bytegetreu wiederherstellen — ohne Zusatzabhängigkeiten:

```bash
python -m ecowitt_hub.database build --data /PFAD/ZUM/DATENREPO/data --database /PFAD/AUSSERHALB/vollbestand.sqlite3
python -m ecowitt_hub.database verify --database /PFAD/AUSSERHALB/vollbestand.sqlite3
python -m ecowitt_hub.database restore --database /PFAD/AUSSERHALB/vollbestand.sqlite3 --data /NEUER/PRIVATER/ARBEITSORDNER
```

Die bisherigen deutschen Unterbefehle und Schalter (`sichern`, `pruefen`, `wiederherstellen`, `--daten`, `--datenbank`) bleiben als Aliase erhalten. Alle Pfade sind Platzhalter. Die erzeugte Datei ist eine reguläre SQLite-3-Datenbank und lässt sich unter Linux und Windows mit jedem üblichen SQLite-Werkzeug, Python oder R öffnen. Sie enthält private Rohantworten und Feldaufnahmen und gehört daher niemals in öffentliche Repositories oder Releases.

## Feldaufnahmen übernehmen und Medien via `rclone` sichern

Unter `data/field/<station_id>/` speichert das private Git-Datenrepository ausschließlich die geprüfte Textdatei `installation.json`. `provenance` enthält den Dateinamen und die SHA-256-Prüfsumme der Originalaufnahme sowie die relativen Pfade und Prüfsummen der referenzierten Fotos. `check_files` weist weitere Dateien im Stationsordner sowie Bilddateien mit den gesperrten Endungen im gesamten Archiv ab.

Mit dem Ein-Befehl-Workflow `sync-field` (deutscher Alias: `feld-sichern`) werden Metadaten und Mediensicherung gemeinsam ausgeführt:

```bash
python -m ecowitt_hub sync-field --installation /PRIVAT/feldaufnahme.gpkg --data-root /PRIVAT/DATENREPO/data
# oder gleichwertig:
python -m ecowitt_hub.database sync-field --installation /PRIVAT/installation.json --data /PRIVAT/DATENREPO/data --rclone-remote gdrive:ecowitt-datenhub-backup
```

1. Der Befehl prüft die `.json`- oder `.gpkg`-Aufnahme und benötigt die referenzierten Fotodateien an ihren relativen Pfaden. Er berechnet die Prüfsummen und ersetzt eine vorhandene `installation.json` atomar. Schlägt das Ersetzen fehl, bleibt die vorherige Datei erhalten.
2. Ist `rclone` installiert und das Remote konfiguriert, spiegelt der Befehl anschließend Originalaufnahme (`original/…`), normalisierte `installation.json` und referenzierte Fotos nach `<remote>/field/<station_id>/`. Standardziel ist `gdrive:ecowitt-datenhub-backup`. Bei fehlendem `rclone` oder Remote wird der Medienspiegel übersprungen. Schlägt der Remote-Transfer fehl, meldet der Befehl einen Fehler. Die zuvor geschriebene lokale JSON-Datei bleibt erhalten.
3. Die lokale Änderung kann anschließend über die übliche Git-Sicherung übernommen werden. `sync-field` erstellt selbst keinen Commit und keinen Push.

Für die erstmalige Übernahme steht `import-field` (Alias `feldaufnahme`) bereit. `sync-field` ersetzt den gespeicherten Stand der Station vollständig. Soll die Einsatzgeschichte erhalten bleiben, muss die zu importierende Aufnahme die bisherigen Einsätze enthalten. Enthält ein älterer Stationsordner noch Originale, Fotos oder andere Dateien, bricht `sync-field` vor der Aktualisierung ab. Solche Dateien zuerst außerhalb des Git-Datenarchivs sichern und aus dem Stationsordner verschieben.

### Einmalige `rclone`-Einrichtung für Google Drive

1. Für den lokalen Feldabgleich `rclone config` ausführen und ein Drive-Remote einrichten. Der Standardname ist `gdrive`. Für ein anderes Ziel gibt es `--rclone-remote`.
2. Für den zusätzlichen Arbeitsbestandsspiegel in GitHub Actions ausschließlich den Wert `token` aus der lokalen `gdrive`-Konfiguration als `RCLONE_CONFIG_GDRIVE_TOKEN` hinterlegen. Der Workflow setzt Typ und Drive-Bereich, übergibt aber keine eigene OAuth-Client-ID und kein eigenes OAuth-Client-Secret. Für den Workflow in seiner aktuellen Form beim Einrichten des Remotes die Standardanmeldedaten von `rclone` verwenden. [Google-Drive-Konfiguration in rclone](https://rclone.org/drive/).
3. Der GitHub-Workflow spiegelt nach erfolgreicher Git-Sicherung `data/` nach `gdrive:ecowitt-datenhub-backup/data`. Lokaler Feldabgleich und Workflow verwenden `rclone sync`. Der Befehl kann Dateien am Ziel entfernen, wenn sie in der Quelle fehlen. Für ältere Stände einen getrennten Aufbewahrungsort verwenden. [Verhalten von `rclone sync`](https://rclone.org/commands/rclone_sync/).

## Datenformat und Grenzen

Der lokale SQLite-Vollbestand enthält `archive_files` mit Originalbytes und Prüfsummen, `observations`, `stations`, `hubs`, `deployments`, `mappings` und die Sicht `assigned_observations`. Die öffentliche Datenbank speichert Messwerte kompakt in `measurements` mit numerischen Verweisen auf Messreihe, Einheit, Auflösung und Empfangsstatus. Der Schlüssel `(series_key, cycle_key, time_utc)` erlaubt gezielte Zeitabfragen. Die Sicht `observations` stellt für externe Analysen weiterhin die bisherigen Spalten bereit. Hinzu kommen `stations`, `series`, freigegebene `periods` und Angaben zum Datenstand.

Einheiten werden aus den Originalantworten übernommen. Fehlt dort eine Einheit, bleibt sie unbekannt. Auflösungen und Einheiten bleiben getrennt. Das Dashboard verwendet SQLite/WebAssembly in einem Web Worker und fragt Tage, Wochen und Monate über HTTP-Range-Anfragen direkt aus der SQLite-Datei ab. Es bietet eine Sprachumschaltung (`DE | EN`) sowie eine umschaltbare Zeitanzeige (`UTC` oder lokale Browser-Zeitzone); Datumsfilter, CSV- und SQLite-Exporte verwenden stets UTC.

Der Downloadclient versteht neue SQLite-Releases und bestehende ZIP-Vorlaufreleases. Projekte halten ihre ausgewählte Release-ID fest, bis ausdrücklich aktualisiert wird. Öffentliche Daten tragen `public_version` als Herkunft; sie behaupten keinen Zugang zu privaten Rohantworten.

Technische Quellen: [Ecowitt-Historienfelder](https://doctest.ecowitt.net/device-data-api/getting-device-history-data), [GitHub Pages](https://docs.github.com/en/pages/getting-started-with-github-pages/github-pages-limits), [GitHub-Dateigrößen](https://docs.github.com/en/repositories/working-with-files/managing-large-files/about-large-files-on-github).

## SQLite im Browser bauen

Die ausgelieferten Browserdateien liegen unter `ecowitt_hub/dashboard/vendor/`. Verwendet wird `sql.js-httpvfs` 0.8.12 mit zugehörigen Lizenztexten. Für den Betrieb ist kein npm und kein Datenbankserver erforderlich. Ein Neubau der Browserdateien erfolgt bei Bedarf mit `npm ci --prefix scripts` und `npm run build --prefix scripts`.

Die öffentliche Datei trägt ihre Datenstandkennung im Namen. Dadurch liest eine geöffnete Sitzung keine Datenbankseiten eines späteren Stands unter derselben Adresse. Der Downloadclient verwendet den im Index angegebenen Dateinamen. Die Größenbegrenzung von GitHub Pages bleibt bestehen; die kompakte SQLite-Ablage vermeidet wiederholte Textkennungen und mehrfache Indizes pro Messwert.
