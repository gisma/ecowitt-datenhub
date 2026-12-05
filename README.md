# Ecowitt Data Hub

Der Datenhub archiviert historische Messreihen aus der offiziellen Ecowitt-Cloud-API v3. GitHub Actions ergänzt die verfügbaren Zeiträume schrittweise und schreibt die unveränderten API-Antworten, deren Herkunft und abgeleitete UTC-Tagestabellen in ein separates privates Git-Datenrepository. Der Betrieb benötigt keinen eigenen Datenbankserver.

Die Freigabedatei `config/freigabe.json` steuert den öffentlichen SQLite-Auszug, das Dashboard und die Downloads. Für E-Forest One, WS3900A-Michelbach, Langendorf 25B und W1000-WIFI23C6 gilt die Auswahl `outdoor_measurements`. Der Messgrößenkatalog grenzt die Auswahl auf dokumentierte Außenmessgrößen einschließlich unterstützter Bodenkanäle ein. `exclude_fields` kann einzelne API-Felder oder ganze Kanalpräfixe ausnehmen. Genaue Sensorpositionen benötigen eine ausdrückliche Freigabe je Messreihe. Gerätekennungen und Fotos gehören zur privaten Feldarbeit.

[Öffentliches Dashboard](https://gisma.github.io/ecowitt-datenhub/dashboard/) · [Feldformular](https://gisma.github.io/ecowitt-datenhub/) · [GitHub-Vorlage](https://github.com/gisma/ecowitt-datahub-template) · [Englische Einrichtungsanleitung](docs/setup-en.md)

## Betrieb und Veröffentlichung

1. Ein privates Datenrepository einrichten und Archivzugang, Ecowitt-Schlüssel und Gerätezuordnung als GitHub Actions Secrets hinterlegen. **Check Ecowitt credentials** prüft lesend den Zugang zur Geräteliste. [GitHub-Einrichtung](docs/github.md).
2. **Collect weather data** ausführen. `ECOWITT_HUB_ENABLED=true` aktiviert den stündlichen Zeitplan zur Minute 17. Der Workflow bearbeitet höchstens 500 Historienanfragen pro Lauf und sichert den erreichten Fortschritt.
3. Die Freigabe prüfen, für GitHub Pages die Quelle **GitHub Actions** wählen und **Publish public weather data** starten. Mit `"automatic": true` folgt die Veröffentlichung einem erfolgreichen Abruf auf dem Standardbranch. Offene Anfragen oder Fehler im letzten Bericht führen zum Überspringen der Veröffentlichung. Ein manueller Lauf kann einen Teilstand mit `teilstand` ausdrücklich freigeben. [Freigabe und Wiederherstellung](docs/sqlite.md).

Das private Archiv speichert unter `data/` die Originale in `stations/<Stations-ID>/raw/`, die UTC-Tagestabellen in `stations/<Stations-ID>/tables/`, die Abrufberichte in `reports/` und die Feldmetadaten in `field/<Stations-ID>/installation.json`. `.gitattributes` (`* -text`) schaltet die Git-Zeilenendennormalisierung aus. Der Sicherungsschritt weist Änderungen an bereits archivierten Rohdateien und Löschungen von Archivdateien ab. Bei gesetztem `RCLONE_CONFIG_GDRIVE_TOKEN` kann der Abrufworkflow den Arbeitsbestand zusätzlich per `rclone sync` nach Google Drive spiegeln.

Die Veröffentlichung erzeugt eine neue SQLite-Datei direkt aus den freigegebenen Stationstabellen. Das Dashboard lädt die benötigten Dateibereiche mit HTTP-Teilabrufen und bietet Tages-, Wochen- und Monatsansichten sowie CSV- und SQLite-Downloads. Die Oberfläche lässt sich zwischen Deutsch und Englisch umschalten. Zeitangaben können in UTC oder in der lokalen Browserzeitzone angezeigt werden. Datumsfilter und Exporte verwenden UTC. Der Downloadclient kann einen Datenstand festhalten und unterstützt auch ältere öffentliche ZIP-Releases. [Download-Anleitung](docs/downloads.md).

## Abruf und Herkunft

Der Erstabruf plant alle vier Auflösungen. Folgeläufe ergänzen Lücken und prüfen den letzten abgedeckten Tag am Anschluss nochmals. Der dokumentierte Cloud-Zeitraum hängt von der Auflösung ab.

| Auflösung | Aufbewahrung laut Ecowitt |
|---|---:|
| `5min` | 90 Tage |
| `30min` | 365 Tage |
| `4hour` | 730 Tage |
| `1day` | 1.460 Tage |

Die Originalantworten bleiben erhalten, auch wenn spätere Abrufe denselben Zeitraum anders befüllen. Die Tagestabellen verweisen mit SHA-256 auf die jeweilige Rohantwort. Bei `fields: "all"` wird zusätzlich die Antwort von `device/callbacks` archiviert. Einheiten stammen aus den API-Antworten, fehlende Einheiten bleiben unbekannt. Abrufabdeckung und fachliche Messqualität müssen getrennt beurteilt werden. [Datenformat und Zeitbezug](docs/daten.md) · [Ecowitt-Historienendpunkt](https://doctest.ecowitt.net/device-data-api/getting-device-history-data).

## Feldaufnahme

Die QGIS/QField-Vorlage (`feldaufnahme.gpkg` und `feldaufnahme.qgs`) und das offline nutzbare Webformular verwenden Schema v3 aus `ecowitt_hub/formular_schema.json`. Das QField-Projekt kann mit `--lang de|en` erzeugt werden. Das Webformular bietet eine Sprachumschaltung. Die Feldaufnahme dokumentiert Geräte, Messorte, Höhen oder Tiefen und zeitlich begrenzte Einsätze. Bestätigte Kanal- und Cloud-Feldzuordnungen verbinden diese Einsätze im lokalen SQLite-Vollbestand mit den Messreihen. [QField-Anleitung](docs/qfield.md).

`ecowitt-hub sync-field` (Alias `feld-sichern`) übernimmt eine geprüfte JSON- oder GeoPackage-Aufnahme. Im Git-Datenarchiv wird ausschließlich `installation.json` mit relativen Fotopfaden und SHA-256-Prüfsummen gespeichert. Die bestehende JSON-Datei wird atomar ersetzt. Originalaufnahme und referenzierte Fotos können mit einem konfigurierten `rclone`-Remote separat gespiegelt werden. [Feldsynchronisation und Medienspiegel](docs/sqlite.md#feldaufnahmen-übernehmen-und-medien-via-rclone-sichern).

## Tests und Bedienung

Die Kernfunktionen nutzen die Python-Standardbibliothek mit SQLite. Für die Erzeugung eines QGIS-Projekts und den GeoPackage-Austausch werden die passenden QGIS- bzw. GDAL-Bindings benötigt. QFieldCloud hat eine eigene optionale Paketabhängigkeit. Neben den englischen CLI-Befehlen wie `menu`, `collect`, `check-access` und `download` bleiben die deutschen Aliase `menue`, `abrufen`, `zugang-pruefen` und `laden` verfügbar.

```bash
python3 -m unittest discover -s tests -v
node tests/pruefe_dashboard.mjs
node tests/pruefe_formular_web.mjs
```

[Prüfstand mit GitHub-Actions- und Produktionsnachweisen](docs/pruefstand.md) · [Windows-Anleitung](docs/windows.md) · [MIT-Lizenz](LICENSE)
